"""Read-only comparison of generated graph data with the regulatory store.

Nodes are identified by ``(database, table, name)`` for columns and by the
formula name for transformations. Only the properties the store holds
(``database``, ``table``, ``name``, ``type``, ``formula``) and the two link
kinds (``derivedFrom``, ``hasTransformation``) are compared. The query is a
``MATCH`` only, so nothing in the store changes.
"""

from __future__ import annotations

from rdflib import Graph, Literal, URIRef

from .schema import LN


STORE_PROPS = ("database", "table", "name", "type", "formula")
STORE_EDGES = ("derivedFrom", "hasTransformation")

STORE_QUERY = (
    "CYPHER 5\n"
    "MATCH (n:Resource) OPTIONAL MATCH (n)-[r]->(m) "
    "RETURN properties(n) AS n, type(r) AS rel, properties(m) AS m"
)


def _key(iri: str):
    text = str(iri)

    if text.startswith(LN + "column:"):
        parts = text[len(LN + "column:"):].split(":")

        if len(parts) == 3:
            return ("column", *parts)

    if text.startswith(LN + "transformation:"):
        return ("transformation", text[len(LN + "transformation:"):])

    return None


def snapshot_store(rows: list[dict]):
    """Properties, edges and raw relationship names from store rows."""

    props: set = set()
    edges: set = set()
    rel_names: set = set()

    for row in rows:
        node = row.get("n") or {}
        key = _key(node.get("uri", ""))

        if key is None:
            continue

        for prop in STORE_PROPS:
            value = node.get(LN + prop)

            if value is not None:
                props.add((key, prop, str(value)))

        rel = row.get("rel")

        if rel:
            rel_names.add(rel)
            local = rel.replace(LN, "")
            target = _key((row.get("m") or {}).get("uri", ""))

            if local in STORE_EDGES and target is not None:
                edges.add((key, local, target))

    return props, edges, rel_names


def snapshot_graph(graph: Graph):
    """Same shape as :func:`snapshot_store`, read from generated triples."""

    props: set = set()
    edges: set = set()
    rel_names: set = set()

    for subject, predicate, obj in graph:
        text = str(predicate)

        if not text.startswith(LN):
            continue

        local = text[len(LN):]
        key = _key(subject)

        if key is None:
            continue

        if local in STORE_PROPS and isinstance(obj, Literal):
            props.add((key, local, str(obj)))

        if local in STORE_EDGES and isinstance(obj, URIRef):
            target = _key(obj)

            if target is not None:
                edges.add((key, local, target))
                rel_names.add(text)

    return props, edges, rel_names


def _keys(props: set, edges: set) -> set:
    found = {key for key, _, _ in props}

    for source, _, target in edges:
        found.add(source)
        found.add(target)

    return found


def compare(store_rows: list[dict], graph: Graph) -> dict:
    """What the generated graph would add to, or change in, the store."""

    store_props, store_edges, store_rels = snapshot_store(store_rows)
    file_props, file_edges, file_rels = snapshot_graph(graph)

    store_keys = _keys(store_props, store_edges)
    file_keys = _keys(file_props, file_edges)

    missing_props = store_props - file_props
    missing_edges = store_edges - file_edges
    changed_on_existing = {
        item for item in (file_props - store_props) if item[0] in store_keys
    }
    added_edges_on_existing = {
        edge for edge in (file_edges - store_edges) if edge[0] in store_keys
    }
    new_keys = file_keys - store_keys

    def text(item) -> str:
        return " | ".join(
            ":".join(part) if isinstance(part, tuple) else str(part)
            for part in item
        )

    return {
        "store_nodes": len(store_keys),
        "store_properties": len(store_props),
        "store_edges": len(store_edges),
        "store_relationship_names": sorted(store_rels),
        "file_relationship_names": sorted(file_rels),
        "missing_from_file": sorted(text(i) for i in missing_props | missing_edges),
        "changed_on_existing_nodes": sorted(
            text(i) for i in changed_on_existing | added_edges_on_existing
        ),
        "new_nodes": sorted(
            ":".join(map(str, key)) for key in new_keys
        ),
        "new_properties_or_edges_on_new_nodes": len(
            [i for i in file_props if i[0] in new_keys]
        )
        + len([e for e in file_edges if e[0] in new_keys]),
        "ok": not (missing_props or missing_edges or changed_on_existing or added_edges_on_existing),
    }


def read_store() -> list[dict]:
    """Rows from the regulatory store. Read-only."""

    from modules.reg_verification import client

    return client.run(STORE_QUERY)


__all__ = ["STORE_QUERY", "compare", "read_store", "snapshot_graph", "snapshot_store"]
