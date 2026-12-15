"""Reviewer decisions are append-only and the latest one wins."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from modules.regulatory_check import reviews


class ReviewTests(unittest.TestCase):
    def test_decisions_are_appended_never_replaced(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary)
            first = reviews.append(
                folder,
                rule_id="r-1",
                decision="review_required",
                comment="Need the source rule.",
                user={"name": "Ada"},
            )
            second = reviews.append(
                folder,
                rule_id="r-1",
                decision="approved",
                comment="Looks right now.",
                user={"name": "Grace"},
            )

            self.assertEqual(len(reviews.read_decisions(folder)), 2)
            self.assertNotEqual(first["at"], "")
            self.assertEqual(reviews.latest(folder)["r-1"], second)

    def test_latest_keeps_one_entry_per_rule(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary)
            reviews.append(folder, rule_id="r-1", decision="rejected")
            reviews.append(folder, rule_id="r-2", decision="approved")
            latest = reviews.latest(folder)
            self.assertEqual(set(latest), {"r-1", "r-2"})

    def test_unknown_decision_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            with self.assertRaises(ValueError):
                reviews.append(Path(temporary), rule_id="r-1", decision="maybe")

    def test_rule_id_is_required(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            with self.assertRaises(ValueError):
                reviews.append(Path(temporary), rule_id="", decision="approved")

    def test_missing_or_broken_file_reads_as_empty(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary)
            self.assertEqual(reviews.read_decisions(folder), [])
            (folder / "reviews.json").write_text("[]", encoding="utf-8")
            self.assertEqual(reviews.read_decisions(folder), [])


if __name__ == "__main__":
    unittest.main()
