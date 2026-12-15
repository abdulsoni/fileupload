"""Load the rules of a run, from the ATLAS JSON-LD or the canonical fallback.

New runs read ``regulatory.jsonld``. Older runs and the SQL/guide parsers
only have ``canonical.json``; they still produce a usable view through the
fallback.
"""

from __future__ import annotations

from pathlib import Path

from . import meta
from .compare import RuleView
from .requirement import RegulatoryDocument, Requirement
from .schema import CanonicalDocument


def load_regulatory(folder: str | Path) -> RegulatoryDocument | None:
    data = meta.read_json(Path(folder) / "regulatory.jsonld", default=None)

    if not isinstance(data, dict):
        return None

    try:
        return RegulatoryDocument.model_validate(data)
    except Exception:  # noqa: BLE001 - a corrupt artifact falls back to canonical
        return None


def load_canonical(folder: str | Path) -> CanonicalDocument | None:
    path = Path(folder) / "canonical.json"

    if not path.is_file():
        return None

    try:
        return CanonicalDocument.model_validate_json(
            path.read_text(encoding="utf-8")
        )
    except Exception:  # noqa: BLE001
        return None


def views_from_requirements(requirements: list[Requirement]) -> list[RuleView]:
    views: list[RuleView] = []

    for requirement in requirements:
        target = requirement.target
        views.append(
            RuleView(
                rule_id=requirement.id,
                expression=requirement.normalised_expression,
                target_system=target.system if target else None,
                target_table=target.table if target else None,
                target_column=target.attribute if target else requirement.output_attribute.attribute,
                confidence=requirement.confidence,
                quote_verified="quote_unverified" not in requirement.flags,
                flags=tuple(requirement.flags),
                page=requirement.evidence.page_number,
                line_start=requirement.evidence.line_start,
                line_end=requirement.evidence.line_end,
                requirement_text=requirement.requirement_text,
                source_quote=requirement.source_quote,
                requirement_type=requirement.requirement_type,
            )
        )

    return views


def views_from_canonical(doc: CanonicalDocument) -> list[RuleView]:
    citations = {citation.id: citation for citation in doc.citations}
    views: list[RuleView] = []

    for transformation in doc.transformations:
        citation = citations.get(transformation.citations[0]) if transformation.citations else None
        views.append(
            RuleView(
                rule_id=transformation.name,
                expression=transformation.expression,
                target_system=transformation.target.database,
                target_table=transformation.target.table,
                target_column=transformation.target.name,
                confidence=1.0,
                quote_verified=True,
                page=citation.page if citation else 1,
                line_start=None,
                line_end=None,
                requirement_text=citation.quote if citation else "",
                source_quote=citation.quote if citation else "",
                requirement_type=transformation.type,
            )
        )

    return views


def load_rule_views(folder: str | Path) -> tuple[list[RuleView], str]:
    """``(rules, source)`` where source is ``regulatory`` or ``canonical``."""

    regulatory = load_regulatory(folder)

    if regulatory is not None:
        return views_from_requirements(regulatory.requirements), "regulatory"

    canonical = load_canonical(folder)

    if canonical is not None:
        return views_from_canonical(canonical), "canonical"

    return [], "none"


__all__ = [
    "load_canonical",
    "load_regulatory",
    "load_rule_views",
    "views_from_canonical",
    "views_from_requirements",
]
