"""The ATLAS requirement model written to ``regulatory.jsonld``.

The JSON-LD is the page's source of truth: every extracted requirement is
kept here, including rules that name no system, table or column. The
canonical model (:mod:`modules.regulatory_check.schema`) holds only rules
whose target is fully known, so the store-compatible outputs stay strict.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel

from .layout import Evidence

RequirementType = Literal[
    "calculation",
    "aggregation",
    "filtering",
    "rounding",
    "currency_conversion",
    "validation",
    "mapping",
    "masking",
    "other",
]

FLAGS = (
    "quote_unverified",
    "page_out_of_range",
    "ambiguous_target",
    "no_formula",
    "unparseable_formula",
    "low_confidence",
    "no_target",
)


class _Model(BaseModel):
    model_config = ConfigDict(
        alias_generator=to_camel,
        populate_by_name=True,
        extra="forbid",
    )


class AttributeRef(_Model):
    system: str | None = None
    table: str | None = None
    attribute: str
    iri: str | None = None


class Requirement(_Model):
    id: str
    kind: Literal["transformation"] = "transformation"
    requirement_type: RequirementType = "other"
    requirement_text: str
    source_quote: str
    normalised_expression: str | None = None
    conditions: list[str] = Field(default_factory=list)
    input_attributes: list[AttributeRef] = Field(default_factory=list)
    output_attribute: AttributeRef
    target: AttributeRef | None = None
    confidence: float = 0.0
    extraction_status: Literal["complete", "partial", "failed"] = "complete"
    review_status: Literal["pending", "approved", "rejected", "review_required"] = (
        "pending"
    )
    flags: list[str] = Field(default_factory=list)
    evidence: Evidence


class ExtractionInfo(_Model):
    method: Literal["llm"] = "llm"
    model: str
    prompt_version: str
    parser_version: str
    extracted_at: str
    chunk_count: int = 0
    usage: dict[str, int | None] | None = None


def _context() -> dict[str, Any]:
    return {
        "@vocab": "https://atlas.example/regulatory#",
        "lineage": "urn:lineage:",
        "requirements": {"@container": "@set"},
    }


class RegulatoryDocument(_Model):
    context: dict[str, Any] = Field(alias="@context", default_factory=_context)
    type: Literal["RegulatoryDocument"] = Field(
        alias="@type", default="RegulatoryDocument"
    )
    schema_version: str = "1.0"
    document_id: str
    document_name: str
    document_hash: str
    report_name: str | None = None
    page_count: int
    extraction: ExtractionInfo
    requirements: list[Requirement] = Field(default_factory=list)

    def payload(self) -> dict[str, Any]:
        return self.model_dump(by_alias=True, mode="json")

    def by_id(self) -> dict[str, Requirement]:
        return {requirement.id: requirement for requirement in self.requirements}


def summary_counts(requirements: list[Requirement]) -> dict[str, int]:
    """Counts by extraction state, used while saving."""

    counts = {"complete": 0, "partial": 0, "failed": 0}

    for requirement in requirements:
        counts[requirement.extraction_status] = (
            counts.get(requirement.extraction_status, 0) + 1
        )

    return counts


__all__ = [
    "FLAGS",
    "AttributeRef",
    "ExtractionInfo",
    "RegulatoryDocument",
    "Requirement",
    "RequirementType",
    "summary_counts",
]
