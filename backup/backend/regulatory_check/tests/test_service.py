"""Run manifests, ownership, listing and lifecycle helpers."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from modules.regulatory_check import jobs, meta, service

from .helpers import manifest


def make_run(
    root: Path,
    run_id: str,
    *,
    user_id: str = "user-1",
    status: str = "COMPLETED",
    report: str | None = "Retail Credit Risk",
    uploaded_at: str = "2026-01-01T00:00:00+00:00",
    sha256: str = "b" * 64,
) -> Path:
    folder = root / run_id
    folder.mkdir()
    data = manifest(run_id, user_id=user_id)
    data.update(
        status=status,
        reportName=report,
        uploadedAt=uploaded_at,
        sha256=sha256,
    )
    meta.write_json(folder / "meta.json", data)
    return folder


class ServiceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.original = service.RUNS_DIR
        service.RUNS_DIR = self.root

    def tearDown(self) -> None:
        service.RUNS_DIR = self.original
        self.temporary.cleanup()

    def test_legacy_run_without_a_manifest_is_reachable(self) -> None:
        folder = self.root / "20260101-000000-aaaaaaaa"
        folder.mkdir()
        resolved, data = service.load_run(folder.name, "any-user")
        self.assertEqual(resolved, folder)
        self.assertEqual(data, {})

    def test_owned_run_is_private(self) -> None:
        make_run(self.root, "20260101-000000-aaaaaaaa", user_id="owner")
        with self.assertRaises(PermissionError):
            service.load_run("20260101-000000-aaaaaaaa", "someone-else")
        self.assertEqual(
            service.load_run("20260101-000000-aaaaaaaa", "owner")[0].name,
            "20260101-000000-aaaaaaaa",
        )

    def test_unknown_run_is_missing(self) -> None:
        with self.assertRaises(FileNotFoundError):
            service.load_run("20260101-000000-ffffffff", "user-1")

    def test_listing_is_newest_first_and_marks_the_latest(self) -> None:
        make_run(
            self.root,
            "20260101-000000-aaaaaaaa",
            uploaded_at="2026-01-01T00:00:00+00:00",
        )
        make_run(
            self.root,
            "20260102-000000-bbbbbbbb",
            uploaded_at="2026-01-02T00:00:00+00:00",
        )
        make_run(
            self.root,
            "20260103-000000-cccccccc",
            user_id="other",
            uploaded_at="2026-01-03T00:00:00+00:00",
        )
        (self.root / "20260104-000000-dddddddd").mkdir()  # legacy, no manifest

        rows = service.list_runs("Retail Credit Risk", "user-1")

        self.assertEqual(
            [row["run_id"] for row in rows],
            ["20260102-000000-bbbbbbbb", "20260101-000000-aaaaaaaa"],
        )
        self.assertTrue(rows[0]["is_latest"])
        self.assertFalse(rows[1]["is_latest"])
        self.assertEqual(rows[0]["document_id"], rows[0]["run_id"])

    def test_listing_can_filter_by_report(self) -> None:
        make_run(self.root, "20260101-000000-aaaaaaaa", report="Report A")
        make_run(self.root, "20260102-000000-bbbbbbbb", report="Report B")
        rows = service.list_runs("report a", "user-1")
        self.assertEqual([row["run_id"] for row in rows], ["20260101-000000-aaaaaaaa"])

    def test_reusable_run_requires_same_file_report_and_owner(self) -> None:
        make_run(
            self.root,
            "20260101-000000-aaaaaaaa",
            sha256=service.sha256_hex(b"payload"),
        )
        self.assertEqual(
            service.find_reusable_run(b"payload", "Retail Credit Risk", "user-1"),
            "20260101-000000-aaaaaaaa",
        )
        self.assertIsNone(service.find_reusable_run(b"payload", "Other", "user-1"))
        self.assertIsNone(service.find_reusable_run(b"payload", "Retail Credit Risk", "other"))

    def test_status_maps_internal_steps_to_the_page(self) -> None:
        make_run(self.root, "20260101-000000-aaaaaaaa", status="QUEUED")
        status = service.run_status("20260101-000000-aaaaaaaa", "user-1")
        self.assertEqual(status["status"], "PENDING")
        self.assertEqual(status["document_id"], status["run_id"])

        make_run(self.root, "20260102-000000-bbbbbbbb", status="GENERATING_JSONLD")
        status = service.run_status("20260102-000000-bbbbbbbb", "user-1")
        self.assertEqual(status["status"], "GENERATING")

    def test_failed_status_carries_the_step_and_reason(self) -> None:
        folder = make_run(self.root, "20260101-000000-aaaaaaaa", status="FAILED")
        meta.update_meta(
            folder,
            step="EXTRACTING",
            error={"step": "EXTRACTING", "message": "model timeout"},
        )
        status = service.run_status(folder.name, "user-1")
        self.assertEqual(status["status"], "FAILED")
        self.assertEqual(status["failed_step"], "EXTRACTING")
        self.assertEqual(status["reason"], "model timeout")

    def test_create_run_writes_the_source_and_a_queued_manifest(self) -> None:
        data = b"%PDF-1.4 test"
        created = service.create_run(
            data=data,
            file_name="return.pdf",
            document_name="Quarterly return",
            report_name="Retail Credit Risk",
            uploader_record={"userId": "user-1", "username": "u", "name": "U"},
        )
        folder = self.root / created["documentId"]
        self.assertTrue((folder / "source.pdf").is_file())
        self.assertEqual(meta.read_meta(folder)["status"], "QUEUED")
        self.assertEqual(created["sha256"], service.sha256_hex(data))

    def test_mark_failed_records_a_queue_error(self) -> None:
        folder = make_run(self.root, "20260101-000000-aaaaaaaa", status="QUEUED")
        service.mark_failed(folder.name, "queue is full")
        data = meta.read_meta(folder)
        self.assertEqual(data["status"], "FAILED")
        self.assertEqual(data["error"]["message"], "queue is full")

    def test_artifact_list_only_lists_known_present_files(self) -> None:
        folder = make_run(self.root, "20260101-000000-aaaaaaaa")
        self.assertEqual(service.artifact_list(folder), [])
        (folder / "canonical.json").write_text("{}", encoding="utf-8")
        (folder / "notes.txt").write_text("not an artifact", encoding="utf-8")
        self.assertEqual(service.artifact_list(folder), ["canonical.json"])

    def test_uploader_and_reviewer_records(self) -> None:
        user = SimpleNamespace(id=7, username="ada", full_name="Ada Lovelace")
        self.assertEqual(
            service.uploader(user),
            {"userId": "7", "username": "ada", "name": "Ada Lovelace"},
        )
        self.assertEqual(service.reviewer(user)["name"], "Ada Lovelace")


class JobSweepTests(unittest.TestCase):
    def test_jobs_sweep_uses_the_manifest_sweep(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            folder = root / "20260101-000000-aaaaaaaa"
            folder.mkdir()
            data = manifest(folder.name)
            data["status"] = "MATCHING"
            meta.write_json(folder / "meta.json", data)

            swept = jobs.sweep(root)

            self.assertEqual(swept, [folder.name])
            self.assertEqual(meta.read_meta(folder)["status"], "FAILED")


if __name__ == "__main__":
    unittest.main()
