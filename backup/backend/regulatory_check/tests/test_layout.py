"""Quote location never invents a line."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from modules.regulatory_check.layout import (
    Line,
    PageLayout,
    locate_quote,
    normalise_text,
    read_pages,
    write_pages,
)


def page(number: int, *lines: str) -> PageLayout:
    return PageLayout(
        page=number,
        lines=[
            Line(number=index, text=text)
            for index, text in enumerate(lines, start=1)
        ],
    )


class NormaliseTests(unittest.TestCase):
    def test_case_spacing_ligatures_and_quotes_are_normalised(self) -> None:
        self.assertEqual(
            normalise_text("  The ﬁnal   amount’s  value "),
            "the final amount's value",
        )

    def test_empty_text_is_empty(self) -> None:
        self.assertEqual(normalise_text(""), "")


class LocateTests(unittest.TestCase):
    def setUp(self) -> None:
        self.pages = [
            page(1, "Section 4", "Total is a plus b."),
            page(2, "Adjusted total", "is a plus b plus c."),
        ]

    def test_quote_on_the_stated_page_reports_its_line(self) -> None:
        evidence = locate_quote(self.pages, 1, "Total is a plus b.")
        self.assertIsNotNone(evidence)
        assert evidence is not None
        self.assertEqual(evidence.page_number, 1)
        self.assertEqual(evidence.line_start, 2)
        self.assertEqual(evidence.line_end, 2)

    def test_a_quote_that_spans_two_lines_is_located(self) -> None:
        evidence = locate_quote(self.pages, 1, "Section 4 Total is a plus b.")
        self.assertIsNotNone(evidence)
        assert evidence is not None
        self.assertEqual(evidence.line_start, 1)
        self.assertEqual(evidence.line_end, 2)

    def test_a_neighbouring_page_is_checked(self) -> None:
        evidence = locate_quote(self.pages, 1, "is a plus b plus c.")
        self.assertIsNotNone(evidence)
        assert evidence is not None
        self.assertEqual(evidence.page_number, 2)

    def test_an_absent_quote_returns_none(self) -> None:
        self.assertIsNone(locate_quote(self.pages, 1, "Never written on this page."))

    def test_an_empty_quote_returns_none(self) -> None:
        self.assertIsNone(locate_quote(self.pages, 1, "   "))

    def test_no_pages_returns_none(self) -> None:
        self.assertIsNone(locate_quote([], 1, "anything"))


class PageFileTests(unittest.TestCase):
    def test_pages_round_trip_and_bad_entries_are_skipped(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "pages.json"
            write_pages([page(1, "Hello")], path)
            self.assertEqual(read_pages(path)[0].lines[0].text, "Hello")

            path.write_text(
                '[{"page": 1, "lines": []}, {"page": "bad"}]',
                encoding="utf-8",
            )
            pages = read_pages(path)
            self.assertEqual([item.page for item in pages], [1])

    def test_a_missing_file_reads_as_no_pages(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            self.assertEqual(read_pages(Path(temporary) / "pages.json"), [])


if __name__ == "__main__":
    unittest.main()
