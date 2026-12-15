"""Validate and write ``regulatory.jsonld`` (the ATLAS requirement schema).

JSON Schema covers shape and types. The checks below cover the rules the
schema language cannot express: unique ids, line-range consistency, pages
inside the document, and the evidence/confidence policy.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .requirement import RegulatoryDocument

SCHEMA_PATH = Path(__file__).with_name("schemas") / "regulatory_document.schema.json"


class RegulatorySchemaError(ValueError):
    """The requirement document does not satisfy its own contract."""


def schema() -> dict[str, Any]:
    return json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))


def check_payload(payload: dict[str, Any], page_count: int) -> list[str]:
    """Schema errors, then the cross-field rules."""

    errors: list[str] = []

    try:
        from jsonschema import Draft202012Validator

        validator = Draft202012Validator(schema())
        errors.extend(
            f"{'/'.join(str(part) for part in error.absolute_path) or '<root>'}: "
            f"{error.message}"
            for error in sorted(
                validator.iter_errors(payload),
                key=lambda item: list(item.absolute_path),
            )
        )
    except ImportError:  # pragma: no cover - deployment always installs it
        errors.append(
            "jsonschema is not installed, so regulatory.jsonld cannot be validated"
        )

    requirements = payload.get("requirements")

    if not isinstance(requirements, list):
        return errors

    seen: set[str] = set()

    for index, item in enumerate(requirements):
        if not isinstance(item, dict):
            continue

        label = item.get("id") or f"requirements[{index}]"
        rule_id = item.get("id")

        if isinstance(rule_id, str):
            if rule_id in seen:
                errors.append(f"{label}: duplicate requirement id")
            seen.add(rule_id)

        evidence = item.get("evidence") or {}
        line_start = evidence.get("lineStart")
        line_end = evidence.get("lineEnd")

        if (line_start is None) != (line_end is None):
            errors.append(f"{label}: lineStart and lineEnd must both be set or both null")

        if (
            isinstance(line_start, int)
            and isinstance(line_end, int)
            and line_end < line_start
        ):
            errors.append(f"{label}: lineEnd is before lineStart")

        page = evidence.get("pageNumber")

        if isinstance(page, int) and page > page_count:
            errors.append(f"{label}: page {page} is beyond the document ({page_count})")

        page_end = evidence.get("pageEnd")

        if isinstance(page, int) and isinstance(page_end, int) and page_end < page:
            errors.append(f"{label}: pageEnd is before pageNumber")

        for box in evidence.get("boundingBoxes") or []:
            if not isinstance(box, dict):
                continue

            if isinstance(page, int) and isinstance(box.get("page"), int) and (
                box["page"] < page
                or (isinstance(page_end, int) and box["page"] > page_end)
            ):
                errors.append(f"{label}: a bounding box is outside the evidence page range")

            try:
                if float(box["x1"]) <= float(box["x0"]):
                    errors.append(f"{label}: a bounding box has x1 <= x0")
                if float(box["bottom"]) <= float(box["top"]):
                    errors.append(f"{label}: a bounding box has bottom <= top")
            except (KeyError, TypeError, ValueError):
                errors.append(f"{label}: a bounding box has invalid coordinates")

        flags = set(item.get("flags") or [])

        if item.get("normalisedExpression") is None and "no_formula" not in flags:
            errors.append(f"{label}: a null expression must carry the no_formula flag")

        if "quote_unverified" in flags and float(item.get("confidence") or 0) > 0.5:
            errors.append(f"{label}: an unverified quote must have confidence <= 0.5")

        if item.get("extractionStatus") == "complete":
            if item.get("normalisedExpression") is None:
                errors.append(f"{label}: a complete requirement needs an expression")
            if item.get("target") is None:
                errors.append(f"{label}: a complete requirement needs a target")
            if "quote_unverified" in flags:
                errors.append(f"{label}: a complete requirement cannot have an unverified quote")

    return errors


def write_regulatory(doc: RegulatoryDocument, path: str | Path) -> Path:
    """Validate, then write atomically. Invalid output is never saved."""

    payload = doc.payload()
    errors = check_payload(payload, doc.page_count)

    if errors:
        raise RegulatorySchemaError(
            "regulatory.jsonld is invalid: " + "; ".join(errors)
        )

    from .meta import write_json

    return write_json(path, payload)


__all__ = [
    "SCHEMA_PATH",
    "RegulatorySchemaError",
    "check_payload",
    "schema",
    "write_regulatory",
]
