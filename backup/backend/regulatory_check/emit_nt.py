"""Build the RDF graph from the canonical model, and write it as N-Triples.

The graph uses the regulatory store's shape:

* column nodes: ``urn:lineage:database``, ``table``, ``name`` (and ``value``
  when the PDF gives a multiplication factor),
* transformation nodes: ``urn:lineage:type`` and ``urn:lineage:formula``,
* ``urn:lineage:derivedFrom`` between columns,
* ``urn:lineage:hasTransformation`` from a column to its formula node.

Citation, join and version nodes carry no ``name``, ``table`` or ``database``
property, so the store's column matching is not affected by them.
"""

from __future__ import annotations

from pathlib import Path

from rdflib import Graph, Literal, URIRef
from rdflib.namespace import XSD

from .meta import write_text
from .schema import LN, CanonicalDocument


def _p(local: str) -> URIRef:
    return URIRef(f"{LN}{local}")


def build_graph(doc: CanonicalDocument) -> Graph:
    graph = Graph()

    for column in doc.columns:
        subject = URIRef(column.iri)
        graph.add((subject, _p("database"), Literal(column.database)))
        graph.add((subject, _p("table"), Literal(column.table)))
        graph.add((subject, _p("name"), Literal(column.name)))

        if column.value is not None:
            graph.add((subject, _p("value"), Literal(column.value)))

        for cid in column.citations:
            graph.add((subject, _p("hasCitation"), URIRef(cid)))

        for vid in column.versions:
            graph.add((subject, _p("hasVersion"), URIRef(vid)))

    for transformation in doc.transformations:
        subject = URIRef(transformation.iri)
        graph.add((subject, _p("type"), Literal(transformation.type)))
        graph.add((subject, _p("formula"), Literal(transformation.expression)))
        graph.add(
            (
                URIRef(transformation.target.iri),
                _p("hasTransformation"),
                subject,
            )
        )

        for cid in transformation.citations:
            graph.add((subject, _p("hasCitation"), URIRef(cid)))

        for vid in transformation.versions:
            graph.add((subject, _p("hasVersion"), URIRef(vid)))

    for derivation in doc.derivations:
        graph.add(
            (
                URIRef(derivation.target.iri),
                _p("derivedFrom"),
                URIRef(derivation.source.iri),
            )
        )

    for join in doc.joins:
        subject = URIRef(join.id)
        graph.add((subject, _p("condition"), Literal(join.condition)))
        graph.add((subject, _p("joinLeft"), URIRef(join.left.iri)))
        graph.add((subject, _p("joinRight"), URIRef(join.right.iri)))

        for cid in join.citations:
            graph.add((subject, _p("hasCitation"), URIRef(cid)))

    for citation in doc.citations:
        subject = URIRef(citation.id)
        graph.add((subject, _p("document"), Literal(citation.document)))
        graph.add(
            (
                subject,
                _p("page"),
                Literal(citation.page, datatype=XSD.integer),
            )
        )
        graph.add((subject, _p("quote"), Literal(citation.quote)))

    for version in doc.versions:
        subject = URIRef(version.id)
        graph.add((subject, _p("versionLabel"), Literal(version.label)))
        graph.add((subject, _p("documentName"), Literal(version.document)))

    return graph


def write_nt(doc: CanonicalDocument, path: str | Path) -> Path:
    """Write the graph as sorted N-Triples with a short provenance header."""

    lines = sorted(
        line
        for line in build_graph(doc).serialize(format="nt").splitlines()
        if line.strip()
    )
    header = [
        f"# document: {doc.document}",
        f"# revision: {doc.revision or ''}",
        "# generated from the canonical model by modules.regulatory_check",
    ]

    return write_text(path, "\n".join(header + lines) + "\n")


__all__ = ["build_graph", "write_nt"]
