"""Structure and store-compatibility checks on the generated outputs.

The checks run on the graph the files describe: the N-Triples and the JSON-LD
are parsed back, must be isomorphic, and must satisfy the rules the
regulatory store's verification queries rely on.
"""

from __future__ import annotations

from pathlib import Path

from rdflib import Graph, URIRef
from rdflib.compare import isomorphic

from .emit_nt import build_graph
from .schema import LN, CanonicalDocument


def _p(local: str) -> URIRef:
    return URIRef(f"{LN}{local}")


def check_graph(doc: CanonicalDocument, graph: Graph) -> list[str]:
    """Problems found in ``graph`` (empty list when everything holds)."""

    errors: list[str] = []
    column_iris = {URIRef(c.iri) for c in doc.columns}
    transformation_iris = {URIRef(t.iri) for t in doc.transformations}
    citation_iris = {URIRef(c.id) for c in doc.citations}
    join_iris = {URIRef(j.id) for j in doc.joins}

    for column in doc.columns:
        for label, value in (
            ("database", column.database),
            ("table", column.table),
            ("name", column.name),
        ):
            if not value:
                errors.append(f"column {column.iri} has an empty {label}")

    for transformation in doc.transformations:
        target = URIRef(transformation.target.iri)
        formula = URIRef(transformation.iri)

        if target not in column_iris:
            errors.append(f"{transformation.name}: target column is missing")

        if (target, _p("hasTransformation"), formula) not in graph:
            errors.append(
                f"{transformation.name}: no hasTransformation link from "
                f"{transformation.target.iri}"
            )

    for derivation in doc.derivations:
        target = URIRef(derivation.target.iri)
        source = URIRef(derivation.source.iri)

        if target not in column_iris or source not in column_iris:
            errors.append(
                f"derivation {derivation.target.iri} <- {derivation.source.iri}"
                " refers to a column that is not in the document"
            )
        elif (target, _p("derivedFrom"), source) not in graph:
            errors.append(
                f"missing derivedFrom {derivation.target.iri} -> "
                f"{derivation.source.iri}"
            )

    for join in doc.joins:
        for side in (join.left, join.right):
            if URIRef(side.iri) not in column_iris:
                errors.append(f"join {join.id} refers to missing {side.iri}")

    for subject in set(graph.subjects()):
        if subject in citation_iris or subject in join_iris:
            continue

        for label in ("name", "table", "database"):
            if (subject, _p(label), None) in graph and subject not in column_iris:
                errors.append(
                    f"{subject} carries urn:lineage:{label} but is not a column"
                )

    for subject, _, _ in graph.triples((None, _p("formula"), None)):
        if subject not in transformation_iris:
            errors.append(f"{subject} has urn:lineage:formula but is not a formula node")

    for _, _, target in graph.triples((None, _p("hasTransformation"), None)):
        if target not in transformation_iris:
            errors.append(f"hasTransformation points at {target}, which is not a formula node")

    for citation in doc.citations:
        if not citation.quote.strip():
            errors.append(f"citation {citation.id} has no quote")

    return errors


def check_files(
    doc: CanonicalDocument,
    nt_path: str | Path,
    jsonld_path: str | Path,
) -> dict:
    nt_graph = Graph().parse(str(nt_path), format="nt")
    json_graph = Graph().parse(str(jsonld_path), format="json-ld")

    errors: list[str] = []

    if not isomorphic(nt_graph, json_graph):
        errors.append("the N-Triples and the JSON-LD describe different graphs")

    expected = build_graph(doc)

    if not isomorphic(nt_graph, expected):
        errors.append("the N-Triples file differs from the canonical model")

    errors.extend(check_graph(doc, nt_graph))

    return {
        "valid": not errors,
        "errors": errors,
        "triples": len(nt_graph),
        "columns": len(doc.columns),
        "transformations": len(doc.transformations),
        "derivations": len(doc.derivations),
        "joins": len(doc.joins),
        "citations": len(doc.citations),
        "versions": len(doc.versions),
    }


__all__ = ["check_files", "check_graph"]
