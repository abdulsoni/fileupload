"""The regulatory.jsonld contract rejects output the page cannot trust."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from modules.regulatory_check.emit_regulatory import (
    RegulatorySchemaError,
    check_payload,
    write_regulatory,
)
from modules.regulatory_check.meta import read_json
from modules.regulatory_check.requirement import RegulatoryDocument

from .helpers import regulatory_payload, requirement


def checked(raw: dict, page_count: int = 1) -> list[str]:
    """Validate the document the way ``write_regulatory`` does."""

    document = RegulatoryDocument.model_validate(raw)
    return check_payload(document.payload(), page_count=page_count)


class CheckPayloadTests(unittest.TestCase):
    def test_a_complete_requirement_passes(self) -> None:
        self.assertEqual(checked(regulatory_payload()), [])

    def test_duplicate_requirement_ids_are_rejected(self) -> None:
        payload = regulatory_payload(requirements=[requirement(), requirement()])
        errors = checked(payload)
        self.assertTrue(any("duplicate requirement id" in error for error in errors))

    def test_a_null_expression_needs_the_no_formula_flag(self) -> None:
        errors = checked(regulatory_payload(requirements=[requirement(expression=None)]))
        self.assertTrue(any("no_formula" in error for error in errors))

        flagged = requirement(expression=None, flags=["no_formula"])
        flagged["extractionStatus"] = "partial"
        flagged["target"] = None
        self.assertEqual(
            checked(regulatory_payload(requirements=[flagged])),
            [],
        )

    def test_a_page_outside_the_document_is_rejected(self) -> None:
        errors = checked(regulatory_payload(), page_count=0)
        self.assertTrue(any("beyond the document" in error for error in errors))

    def test_half_a_line_range_is_rejected(self) -> None:
        item = requirement()
        item["evidence"]["lineEnd"] = None
        errors = checked(regulatory_payload(requirements=[item]))
        self.assertTrue(any("both be set or both null" in error for error in errors))

    def test_unverified_quote_needs_low_confidence(self) -> None:
        item = requirement(confidence=0.9, flags=["quote_unverified"])
        item["extractionStatus"] = "partial"
        item["target"] = None
        errors = checked(regulatory_payload(requirements=[item]))
        self.assertTrue(any("confidence" in error for error in errors))

    def test_an_empty_quote_fails_the_schema(self) -> None:
        item = requirement()
        item["sourceQuote"] = ""
        errors = checked(regulatory_payload(requirements=[item]))
        self.assertTrue(errors)


class WriteTests(unittest.TestCase):
    def test_valid_output_is_written_with_camel_case_keys(self) -> None:
        document = RegulatoryDocument.model_validate(regulatory_payload())

        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "regulatory.jsonld"
            write_regulatory(document, path)
            written = read_json(path)

        self.assertEqual(written["@type"], "RegulatoryDocument")
        self.assertEqual(
            written["requirements"][0]["normalisedExpression"],
            "a + b",
        )

    def test_invalid_output_is_never_written(self) -> None:
        payload = regulatory_payload(requirements=[requirement(expression=None)])
        document = RegulatoryDocument.model_validate(payload)

        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "regulatory.jsonld"
            with self.assertRaises(RegulatorySchemaError):
                write_regulatory(document, path)
            self.assertFalse(path.exists())


if __name__ == "__main__":
    unittest.main()
