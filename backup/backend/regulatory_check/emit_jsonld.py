"""Write the canonical model as JSON-LD, using the same graph as the N-Triples.

The context maps the short property names to ``urn:lineage:`` terms and
declares the link properties as ``@id`` values, so the file reads like the
store's data and parses back to the same triples.
"""

from __future__ import annotations

from pathlib import Path

from .emit_nt import build_graph
from .meta import write_text
from .schema import LN, CanonicalDocument


_ID_LINK = {"@type": "@id"}

CONTEXT: dict = {
    "lineage": LN,
    "database": "lineage:database",
    "table": "lineage:table",
    "name": "lineage:name",
    "type": "lineage:type",
    "formula": "lineage:formula",
    "value": "lineage:value",
    "condition": "lineage:condition",
    "page": "lineage:page",
    "quote": "lineage:quote",
    "document": "lineage:document",
    "documentName": "lineage:documentName",
    "versionLabel": "lineage:versionLabel",
    "derivedFrom": {"@id": "lineage:derivedFrom", **_ID_LINK},
    "hasTransformation": {"@id": "lineage:hasTransformation", **_ID_LINK},
    "hasCitation": {"@id": "lineage:hasCitation", **_ID_LINK},
    "hasVersion": {"@id": "lineage:hasVersion", **_ID_LINK},
    "joinLeft": {"@id": "lineage:joinLeft", **_ID_LINK},
    "joinRight": {"@id": "lineage:joinRight", **_ID_LINK},
}


def write_jsonld(doc: CanonicalDocument, path: str | Path) -> Path:
    text = build_graph(doc).serialize(
        format="json-ld",
        context=CONTEXT,
        indent=2,
    )

    return write_text(path, text)


__all__ = ["CONTEXT", "write_jsonld"]
