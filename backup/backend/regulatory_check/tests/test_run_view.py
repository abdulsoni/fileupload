"""The page view: stored comparison, status mapping, reviews and fallbacks."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest import mock

from modules.regulatory_check import meta, reviews, run_view, service
from modules.regulatory_check.layout import Line, PageLayout, write_pages
from modules.regulatory_check.system_store import SystemIndex

from . import helpers


class RunViewTests(unittest.TestCase):
    run_id = helpers.RUN_ID

    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.original = service.RUNS_DIR
        service.RUNS_DIR = self.root
        self.folder = self.root / self.run_id
        self.folder.mkdir()

    def tearDown(self) -> None:
        service.RUNS_DIR = self.original
        self.temporary.cleanup()

    def install_regulatory(self, *, user_id: str = "user-1") -> None:
        meta.write_json(self.folder / "meta.json", helpers.manifest(self.run_id, user_id=user_id))
        meta.write_json(self.folder / "regulatory.jsonld", helpers.regulatory_payload(self.run_id))

    def install_comparison(self, **overrides) -> dict:
        data = helpers.comparison_payload(**overrides)
        meta.write_json(self.folder / "comparison.json", data)
        return data

    def install_pages(self) -> None:
        write_pages(
            [
                PageLayout(
                    page=1,
                    lines=[
                        Line(number=1, text="Section 4"),
                        Line(number=2, text="Total is a plus b."),
                    ],
                )
            ],
            self.folder / "pages.json",
        )

    def test_review_required_is_exposed_as_needs_review(self) -> None:
        self.install_regulatory()
        stored = self.install_comparison(status="review_required")

        view = run_view.run_view(self.run_id, None, user_id="user-1")
        rule = view["rules"][0]

        self.assertEqual(rule["status"], "needs_review")
        self.assertEqual(rule["comparisonStatus"], "review_required")
        self.assertEqual(rule["reasonCode"], "AMBIGUOUS_TARGET")
        self.assertEqual(rule["target"], "sys.t.total")
        self.assertEqual(rule["systemCitation"]["sourceColumns"], ["a", "b"])
        self.assertEqual(rule["page"], 1)
        self.assertEqual(rule["lineStart"], 2)
        self.assertIsNone(rule["lineEnd"])
        self.assertEqual(view["lastCheckedAt"], stored["validatedAt"])

    def test_document_summary_comes_from_the_manifest(self) -> None:
        self.install_regulatory()
        self.install_comparison()

        document = run_view.run_view(self.run_id, None, user_id="user-1")["document"]

        self.assertEqual(document["fileName"], "return.pdf")
        self.assertEqual(document["status"], "COMPLETED")
        self.assertEqual(document["pageCount"], 3)
        self.assertEqual(document["fileSize"], "4 KB")
        self.assertEqual(document["source"], "Pre-extracted pages")

    def test_a_newer_explicit_report_ignores_the_stored_result(self) -> None:
        self.install_regulatory()
        self.install_comparison(report_name="Other report")

        with mock.patch.object(
            run_view,
            "load_index",
            lambda name: SystemIndex.empty("test store"),
        ):
            view = run_view.run_view(
                self.run_id,
                "Retail Credit Risk",
                user_id="user-1",
            )

        self.assertEqual(view["rules"][0]["status"], "unchecked")
        self.assertEqual(
            view["rules"][0]["comparisonStatus"],
            "unchecked",
        )

    def test_a_rule_without_a_result_is_never_guessed(self) -> None:
        self.install_regulatory()
        stored = helpers.comparison_payload()
        stored["results"] = []
        meta.write_json(self.folder / "comparison.json", stored)

        rule = run_view.run_view(self.run_id, None, user_id="user-1")["rules"][0]

        self.assertEqual(rule["status"], "unchecked")
        self.assertEqual(rule["reasonCode"], "NOT_COMPARED")

    def test_review_decisions_are_merged_without_touching_status(self) -> None:
        self.install_regulatory()
        self.install_comparison(status="partial")
        reviews.append(
            self.folder,
            rule_id="req-001",
            decision="approved",
            comment="Checked against policy.",
            user={"name": "Ada"},
        )

        rule = run_view.run_view(self.run_id, None, user_id="user-1")["rules"][0]

        self.assertEqual(rule["status"], "partial")
        self.assertEqual(rule["comparisonStatus"], "partial")
        self.assertEqual(rule["review"]["status"], "approved")
        self.assertEqual(rule["review"]["by"], "Ada")
        self.assertEqual(rule["review"]["comment"], "Checked against policy.")
        self.assertEqual(len(rule["audit"]), 1)
        self.assertEqual(rule["audit"][0]["action"], "Approved")

    def test_requested_review_uses_the_page_vocabulary(self) -> None:
        self.install_regulatory()
        self.install_comparison()
        reviews.append(
            self.folder,
            rule_id="req-001",
            decision="review_required",
        )

        rule = run_view.run_view(self.run_id, None, user_id="user-1")["rules"][0]
        self.assertEqual(rule["review"]["status"], "requested")

    def test_legacy_canonical_run_still_opens(self) -> None:
        meta.write_json(self.folder / "meta.json", helpers.manifest(self.run_id))
        meta.write_json(self.folder / "canonical.json", helpers.canonical_payload())

        view = run_view.run_view(self.run_id, None, user_id="user-1")
        rule = view["rules"][0]

        self.assertEqual(rule["id"], "total")
        self.assertEqual(rule["documentFormula"], "a + b")
        self.assertEqual(rule["status"], "unchecked")
        self.assertEqual(rule["comparisonStatus"], "unchecked")
        self.assertEqual(rule["requirement"], "Total is a plus b.")

    def test_previews_carry_the_rule_id_for_the_right_line(self) -> None:
        self.install_regulatory()
        self.install_comparison()
        self.install_pages()

        view = run_view.run_view(self.run_id, None, user_id="user-1")
        preview = view["previews"][0]

        self.assertEqual(preview["page"], 1)
        self.assertEqual(preview["heading"], "Section 4")
        self.assertIsNone(preview["rows"][0]["ruleId"])
        self.assertEqual(preview["rows"][1]["ruleId"], "req-001")

    def test_another_user_cannot_open_the_run(self) -> None:
        self.install_regulatory(user_id="owner")
        with self.assertRaises(PermissionError):
            run_view.run_view(self.run_id, None, user_id="someone-else")

    def test_one_rule_returns_the_rule_or_raises(self) -> None:
        self.install_regulatory()
        self.install_comparison()

        rule = run_view.one_rule(self.run_id, "req-001", user_id="user-1")
        self.assertEqual(rule["id"], "req-001")

        with self.assertRaises(KeyError):
            run_view.one_rule(self.run_id, "req-999", user_id="user-1")


if __name__ == "__main__":
    unittest.main()
