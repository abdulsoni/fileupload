"""Run manifest, atomic writes and the startup sweep."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from modules.regulatory_check import meta


class AtomicJsonTests(unittest.TestCase):
    def test_write_then_read_round_trips(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary)
            path = folder / "nested" / "state.json"
            meta.write_json(path, {"a": 1, "text": "café"})
            self.assertEqual(meta.read_json(path), {"a": 1, "text": "café"})
            self.assertEqual(list(path.parent.glob("*.tmp")), [])

    def test_overwrite_replaces_the_previous_content(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "state.json"
            meta.write_json(path, {"a": 1})
            meta.write_json(path, {"b": 2})
            self.assertEqual(meta.read_json(path), {"b": 2})

    def test_missing_or_broken_json_returns_the_default(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary)
            self.assertEqual(meta.read_json(folder / "missing.json", "fallback"), "fallback")
            (folder / "broken.json").write_text("{not json", encoding="utf-8")
            self.assertEqual(meta.read_json(folder / "broken.json", None), None)

    def test_text_and_bytes_are_atomic(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary)
            meta.write_text(folder / "a.txt", "hello")
            meta.write_bytes(folder / "b.bin", b"\x00\x01")
            self.assertEqual((folder / "a.txt").read_text(encoding="utf-8"), "hello")
            self.assertEqual((folder / "b.bin").read_bytes(), b"\x00\x01")


class ManifestTests(unittest.TestCase):
    def test_new_meta_starts_queued(self) -> None:
        data = meta.new_meta(
            run_id="run-1",
            document_name="Doc",
            file_name="doc.pdf",
            sha256="a" * 64,
            bytes_=10,
            page_count=2,
            report_name="Report",
            uploader={"userId": "u"},
            source="upload",
        )
        self.assertEqual(data["status"], "QUEUED")
        self.assertIsNone(data["step"])
        self.assertEqual(data["documentId"], "run-1")

    def test_update_meta_merges_fields(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary)
            meta.write_json(folder / "meta.json", {"a": 1, "b": 2})
            merged = meta.update_meta(folder, b=3, c=4)
            self.assertEqual(merged, {"a": 1, "b": 3, "c": 4})
            self.assertEqual(meta.read_meta(folder), merged)

    def test_transition_stamps_start_and_finish(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary)
            meta.write_json(folder / "meta.json", meta.new_meta(
                run_id="run-1",
                document_name="Doc",
                file_name=None,
                sha256=None,
                bytes_=None,
                page_count=None,
                report_name=None,
                uploader=None,
                source="upload",
            ))
            started = meta.transition(folder, "PARSING", started=True)
            self.assertEqual(started["status"], "PARSING")
            self.assertEqual(started["step"], "PARSING")
            self.assertTrue(started["startedAt"])

            finished = meta.transition(folder, "COMPLETED", finished=True)
            self.assertEqual(finished["status"], "COMPLETED")
            self.assertTrue(finished["finishedAt"])

    def test_unknown_status_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            with self.assertRaises(ValueError):
                meta.transition(Path(temporary), "DONE")

    def test_read_meta_of_an_empty_folder_is_empty(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            self.assertEqual(meta.read_meta(temporary), {})


class SweepTests(unittest.TestCase):
    def make_run(self, root: Path, run_id: str, status: str) -> Path:
        folder = root / run_id
        folder.mkdir()
        data = meta.new_meta(
            run_id=run_id,
            document_name="Doc",
            file_name=None,
            sha256=None,
            bytes_=None,
            page_count=None,
            report_name=None,
            uploader=None,
            source="upload",
        )
        data["status"] = status
        data["step"] = status if status != "QUEUED" else None
        meta.write_json(folder / "meta.json", data)
        return folder

    def test_interrupted_runs_become_failed(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            pending = self.make_run(root, "20260101-000000-aaaaaaaa", "QUEUED")
            running = self.make_run(root, "20260101-000001-bbbbbbbb", "EXTRACTING")
            completed = self.make_run(root, "20260101-000002-cccccccc", "COMPLETED")

            swept = meta.sweep_interrupted(root)

            self.assertEqual(
                sorted(swept),
                [pending.name, running.name],
            )
            self.assertEqual(meta.read_meta(pending)["status"], "FAILED")
            self.assertEqual(meta.read_meta(running)["status"], "FAILED")
            self.assertIn("restarted", meta.read_meta(running)["error"]["message"])
            self.assertEqual(meta.read_meta(completed)["status"], "COMPLETED")

    def test_missing_root_is_not_an_error(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            self.assertEqual(meta.sweep_interrupted(Path(temporary) / "nope"), [])


if __name__ == "__main__":
    unittest.main()
