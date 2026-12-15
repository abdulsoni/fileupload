"""Read the system metadata once and index it for matching.

Lookups use the primary system-metadata graph (``load_metadata``), never the
separate regulatory instance. A report that is not synced, or a Neo4j that
is unreachable, produces an index with ``unavailable_reason`` set: every
rule then becomes ``unchecked`` and is never reported as ``missing``.
"""

from __future__ import annotations

import re
from collections import defaultdict
from collections.abc import Mapping
from dataclasses import dataclass, field

_SUFFIXES = (".sqlite3", ".sqlite", ".db")
_NON_ALNUM = re.compile(r"[^a-z0-9]+")


def system_key(value: object) -> str:
    """A system name without a ``.db``/``.sqlite`` suffix, case-folded."""

    text = "" if value is None else str(value).strip().casefold()

    for suffix in _SUFFIXES:
        if text.endswith(suffix):
            return text[: -len(suffix)]

    return text


def table_key(value: object) -> str:
    return "" if value is None else str(value).strip().casefold()


def name_key(value: object) -> str:
    """Ignore case, underscores and camel humps: ``customer_name`` == ``customerName``."""

    text = "" if value is None else str(value).strip().casefold()
    return _NON_ALNUM.sub("", text)


def table_name(table_id: object) -> str:
    text = "" if table_id is None else str(table_id).strip()
    return text.split(":", 1)[-1] if ":" in text else text


def _text(value: object) -> str:
    return "" if value is None else str(value).strip()


@dataclass(frozen=True)
class SystemAttribute:
    system: str
    table: str
    column: str
    transformation: str | None
    inputs: tuple[str, ...] = ()
    graph_ref: str = ""
    system_label: str | None = None

    @property
    def target(self) -> str:
        return f"{self.system}.{self.table}.{self.column}"


@dataclass(frozen=True)
class SystemIndex:
    by_key: Mapping[tuple[str, str, str], SystemAttribute] = field(default_factory=dict)
    by_name: Mapping[str, tuple[SystemAttribute, ...]] = field(default_factory=dict)
    metadata_version: str = ""
    generated_at: str | None = None
    unavailable_reason: str | None = None

    @property
    def available(self) -> bool:
        return self.unavailable_reason is None

    @classmethod
    def empty(cls, reason: str | None = None) -> "SystemIndex":
        return cls(
            by_key={},
            by_name={},
            metadata_version="",
            generated_at=None,
            unavailable_reason=reason,
        )


def build_index(metadata: dict) -> SystemIndex:
    """Index the ``load_metadata`` contract. Pure, so tests need no Neo4j."""

    labels: dict[str, str] = {}

    for system in metadata.get("systems") or []:
        if not isinstance(system, dict):
            continue

        identifier = system_key(system.get("id"))

        if identifier:
            labels[identifier] = _text(system.get("label")) or identifier

    attributes: dict[tuple[str, str, str], SystemAttribute] = {}
    by_name: dict[str, list[SystemAttribute]] = defaultdict(list)

    for table in metadata.get("tables") or []:
        if not isinstance(table, dict):
            continue

        system = _text(table.get("systemId")) or _text(table.get("system"))
        table_name_value = _text(table.get("name")) or table_name(table.get("id"))
        system_id = system_key(system)
        table_id = table_key(table_name_value)

        for item in table.get("attributes") or []:
            if not isinstance(item, dict):
                continue

            column = _text(item.get("name")) or _text(item.get("id"))

            if not column:
                continue

            key = (system_id, table_id, name_key(column))

            if key in attributes:
                continue

            attributes[key] = SystemAttribute(
                system=system or system_id,
                table=table_name_value,
                column=column,
                transformation=_text(item.get("transformation")) or None,
                system_label=labels.get(system_id),
                graph_ref=(
                    f"urn:lineage:column:{system or system_id}:"
                    f"{table_name_value}:{column}"
                ),
            )

    inputs: dict[tuple[str, str, str], list[str]] = defaultdict(list)

    for edge in metadata.get("lineageEdges") or []:
        if not isinstance(edge, dict):
            continue

        target = edge.get("target") or {}
        source = edge.get("source") or {}
        source_name = _text(source.get("attributeId")) or _text(source.get("name"))

        if not source_name:
            continue

        key = (
            system_key(target.get("systemId")),
            table_key(table_name(target.get("tableId"))),
            name_key(target.get("attributeId")),
        )

        if source_name not in inputs[key]:
            inputs[key].append(source_name)

    ordered: dict[tuple[str, str, str], SystemAttribute] = {}

    for key, attribute in attributes.items():
        ordered[key] = SystemAttribute(
            system=attribute.system,
            table=attribute.table,
            column=attribute.column,
            transformation=attribute.transformation,
            inputs=tuple(sorted(inputs.get(key, ()))),
            graph_ref=attribute.graph_ref,
            system_label=attribute.system_label,
        )
        by_name[name_key(attribute.column)].append(ordered[key])

    metadata_header = metadata.get("metadata") or {}

    return SystemIndex(
        by_key=ordered,
        by_name={key: tuple(value) for key, value in by_name.items()},
        metadata_version=_text(metadata.get("version")),
        generated_at=_text(metadata_header.get("generatedAt")) or None,
        unavailable_reason=None,
    )


def load_index(report_name: str) -> SystemIndex:
    """Load the metadata for one report and index it.

    Any failure is reported through ``unavailable_reason``; it is never
    turned into ``missing`` by the matcher.
    """

    if not report_name.strip():
        return SystemIndex.empty("Select a report")

    try:
        from modules.neo4j_lineage import load_metadata

        return build_index(load_metadata(report_name))
    except Exception as exc:  # noqa: BLE001 - unreachable Neo4j is a state, not a crash
        return SystemIndex.empty(f"{type(exc).__name__}: {exc}")


__all__ = [
    "SystemAttribute",
    "SystemIndex",
    "build_index",
    "load_index",
    "name_key",
    "system_key",
    "table_key",
    "table_name",
]
