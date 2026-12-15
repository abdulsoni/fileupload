"""Canonical model for one PDF-derived lineage document.

This model is the single source for both the JSON-LD and the N-Triples
output, so the two files cannot drift apart. IRIs and property names follow
the regulatory Neo4j store: ``urn:lineage:column:<db>:<table>:<name>``,
``urn:lineage:transformation:<name>`` and ``urn:lineage:<property>``.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


LN = "urn:lineage:"


class Page(BaseModel):
    """Extracted text of one PDF page."""

    page: int
    text: str


class ColumnRef(BaseModel):
    database: str
    table: str
    name: str

    @property
    def iri(self) -> str:
        return f"{LN}column:{self.database}:{self.table}:{self.name}"

    def key(self) -> tuple[str, str, str]:
        return (self.database, self.table, self.name)


class Citation(BaseModel):
    """A page and the sentence it came from."""

    id: str
    document: str
    page: int
    quote: str


class Version(BaseModel):
    id: str
    label: str
    document: str


class Column(ColumnRef):
    kind: Literal["source", "direct", "derived", "referenced"]
    value: str | None = None
    citations: list[str] = Field(default_factory=list)
    versions: list[str] = Field(default_factory=list)


class Transformation(BaseModel):
    """One formula that produces a column."""

    name: str
    type: str
    expression: str
    target: ColumnRef
    citations: list[str] = Field(default_factory=list)
    versions: list[str] = Field(default_factory=list)

    @property
    def iri(self) -> str:
        return f"{LN}transformation:{self.name}"


class Derivation(BaseModel):
    """``target`` is derived from ``source`` (a ``derivedFrom`` edge)."""

    target: ColumnRef
    source: ColumnRef


class Join(BaseModel):
    id: str
    condition: str
    left: ColumnRef
    right: ColumnRef
    citations: list[str] = Field(default_factory=list)


class CanonicalDocument(BaseModel):
    document: str
    revision: str | None = None
    columns: list[Column] = Field(default_factory=list)
    transformations: list[Transformation] = Field(default_factory=list)
    derivations: list[Derivation] = Field(default_factory=list)
    joins: list[Join] = Field(default_factory=list)
    citations: list[Citation] = Field(default_factory=list)
    versions: list[Version] = Field(default_factory=list)
