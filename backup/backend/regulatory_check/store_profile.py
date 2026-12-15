"""Reduce a parsed document to exactly the shape the regulatory store holds.

The store has 10 lineage nodes (7 columns and 3 formulas), 5 derivedFrom
edges and 3 hasTransformation edges. It has no join, citation or version
nodes. This profile keeps only what the store has, so the generated .nt can be
compared with the store and loaded without adding anything new.

The full canonical document is still written in full elsewhere. This profile
is a view of it, not a replacement.
"""

from __future__ import annotations

from .schema import CanonicalDocument


def store_profile(doc: CanonicalDocument) -> CanonicalDocument:
    """Columns that take part in a derivation or formula, with their links."""

    in_lineage: set[tuple[str, str, str]] = set()

    for derivation in doc.derivations:
        in_lineage.add(derivation.target.key())
        in_lineage.add(derivation.source.key())

    for transformation in doc.transformations:
        in_lineage.add(transformation.target.key())

    columns = [
        column.model_copy(update={"citations": [], "versions": []})
        for column in doc.columns
        if column.key() in in_lineage
    ]
    transformations = [
        transformation.model_copy(update={"citations": [], "versions": []})
        for transformation in doc.transformations
    ]

    return CanonicalDocument(
        document=doc.document,
        revision=None,
        columns=columns,
        transformations=transformations,
        derivations=list(doc.derivations),
        joins=[],
        citations=[],
        versions=[],
    )


__all__ = ["store_profile"]
