"""PDF text extraction and the rule-based parser.

The parser reads the pattern used by the SQL Transformation Knowledge
Document:

* a ``Database: <db>`` / ``Table: <table>`` header,
* ``Direct mappings: a, b, c`` lists,
* ``name = expression`` formulas and ``INNER JOIN t1.c1 = t2.c2`` joins,
* a closing "Key Transformations" section that restates the formulas.

Anything else raises :class:`ParseError`, so content is never dropped
silently. Unqualified names in a formula are resolved through the joins
declared in the same block (breadth first, in declaration order).
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import BinaryIO

from .schema import (
    LN,
    CanonicalDocument,
    Citation,
    Column,
    ColumnRef,
    Derivation,
    Join,
    Page,
    Transformation,
    Version,
)


class ParseError(ValueError):
    """The PDF text contains something the parser does not understand."""


END_SECTION = "End-to-End Lineage"
KEY_SECTION = "Key Transformations"

HEADER = re.compile(r"Database:\s*(\S+)\s+Table:\s*(\S+)")
STATEMENT = re.compile(r"[^;]+")
DIRECT = re.compile(r"^Direct mappings:\s*(.+)$")
JOIN = re.compile(r"^INNER JOIN\s+(\w+)\.(\w+)\s*=\s*(\w+)\.(\w+)$")
FACTOR = re.compile(
    r"^(\w+)\s+multiplication factor\s*[=:]\s*(\d+(?:\.\d+)?)$",
    re.IGNORECASE,
)
FORMULA = re.compile(r"^(\w+)\s*=\s*(.+)$")
KEY_ITEM = re.compile(r"(\w+)\s*=\s*(.+?)(?=\s+\w+\s*=\s|$)")
DOUBLE_QUOTED = re.compile(r'"([^"]*)"')
SINGLE_QUOTED = re.compile(r"'[^']*'")
IDENTIFIER = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")

ARITHMETIC = {
    "+": "ARITHMETIC_ADDITION",
    "-": "ARITHMETIC_SUBTRACTION",
    "*": "ARITHMETIC_MULTIPLICATION",
    "/": "ARITHMETIC_DIVISION",
}


# ---------------------------------------------------------------- pages


def pages_from_pdf(source: str | Path | BinaryIO | bytes | bytearray) -> list[Page]:
    """Text of every page of a PDF, via PyMuPDF (open source).

    ``source`` is a path, bytes, or a binary file object.
    """

    import pymupdf

    if isinstance(source, (bytes, bytearray)):
        doc = pymupdf.open(stream=bytes(source), filetype="pdf")
    elif hasattr(source, "read"):
        data = source.read()
        if hasattr(source, "seek"):
            try:
                source.seek(0)
            except Exception:  # noqa: BLE001
                pass
        doc = pymupdf.open(stream=data, filetype="pdf")
    else:
        doc = pymupdf.open(str(source))

    with doc:
        return [
            Page(page=index, text=page.get_text("text") or "")
            for index, page in enumerate(doc, start=1)
        ]


def pages_from_json(path: str | Path) -> list[Page]:
    """Pre-extracted page text: ``[{"page": 1, "text": "..."}, ...]``."""

    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return [Page(**item) for item in data]


# ---------------------------------------------------------------- helpers


def normalise_expression(text: str) -> str:
    """Collapse whitespace and turn SQL double-quoted literals into single quotes.

    Double quotes are identifiers in standard SQL, so a string such as
    ``"NORM-"`` is written ``'NORM-'``.
    """

    collapsed = " ".join(text.split())
    return DOUBLE_QUOTED.sub(lambda m: "'" + m.group(1) + "'", collapsed)


def classify(expression: str) -> str:
    if re.search(r"\bCONCAT\s*\(", expression, re.IGNORECASE):
        return "STRING_CONCATENATION"
    body = SINGLE_QUOTED.sub("", expression)
    for operator, kind in ARITHMETIC.items():
        if operator in body:
            return kind
    return "EXPRESSION"


def _suffix(kind: str) -> str:
    if kind == "STRING_CONCATENATION":
        return "_generation"
    if kind.startswith("ARITHMETIC"):
        return "_calculation"
    return "_expression"


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def _combine(pages: list[Page]) -> tuple[str, list[tuple[int, int]]]:
    """All pages joined into one string, plus each page's start offset."""

    parts: list[str] = []
    starts: list[tuple[int, int]] = []
    position = 0

    for page in pages:
        text = " ".join(page.text.split())
        starts.append((position, page.page))
        parts.append(text)
        position += len(text) + 1

    return " ".join(parts), starts


def _page_at(offset: int, starts: list[tuple[int, int]]) -> int:
    page = starts[0][1]

    for start, number in starts:
        if start <= offset:
            page = number
        else:
            break

    return page


# ---------------------------------------------------------------- parser


def parse_pages(
    pages: list[Page],
    document: str,
    revision: str | None = None,
) -> CanonicalDocument:
    """Turn extracted page text into the canonical model."""

    text, starts = _combine(pages)
    slug = _slug(document)

    end_at = text.find(END_SECTION)
    main_end = end_at if end_at != -1 else len(text)
    key_at = text.find(KEY_SECTION)

    # ---- 1. blocks: Database / Table headers and their bodies
    headers = list(HEADER.finditer(text, 0, main_end))
    if not headers:
        raise ParseError("no 'Database: ... Table: ...' header found")

    tables: dict[str, str] = {}
    blocks: list[tuple[str, str, int, int]] = []

    for index, header in enumerate(headers):
        database, table = header.group(1), header.group(2)

        if tables.get(table, database) != database:
            raise ParseError(f"table {table!r} appears in two databases")

        tables[table] = database
        body_end = (
            headers[index + 1].start()
            if index + 1 < len(headers)
            else main_end
        )
        blocks.append((database, table, header.end(), body_end))

    # ---- 2. statements, classified by their shape
    directs: list[tuple[str, str, list[str], str, int]] = []
    joins_raw: list[tuple[str, str, tuple[str, str, str, str], str, int]] = []
    factors: list[tuple[str, str, str, str, str, int]] = []
    formulas: list[tuple[str, str, str, str, str, int]] = []

    for database, table, start, stop in blocks:
        for match in STATEMENT.finditer(text, start, stop):
            raw = match.group().strip()

            if not raw:
                continue

            offset = match.start() + (
                len(match.group()) - len(match.group().lstrip())
            )
            page = _page_at(offset, starts)

            if direct := DIRECT.match(raw):
                names = [
                    name.strip()
                    for name in direct.group(1).split(",")
                    if name.strip()
                ]

                for name in names:
                    if not IDENTIFIER.fullmatch(name):
                        raise ParseError(
                            f"page {page}: bad column name {name!r}"
                        )

                directs.append((database, table, names, raw, offset))

            elif join := JOIN.match(raw):
                joins_raw.append(
                    (database, table, join.groups(), raw, offset)
                )

            elif factor := FACTOR.match(raw):
                factors.append(
                    (
                        database,
                        table,
                        factor.group(1),
                        factor.group(2),
                        raw,
                        offset,
                    )
                )

            elif formula := FORMULA.match(raw):
                formulas.append(
                    (
                        database,
                        table,
                        formula.group(1),
                        normalise_expression(formula.group(2)),
                        raw,
                        offset,
                    )
                )

            else:
                raise ParseError(
                    f"page {page}: unrecognised statement {raw!r}"
                )

    # ---- 3. register columns (direct and formula targets resolve names)
    col_map: dict[tuple[str, str, str], Column] = {}
    registry: dict[str, set[str]] = {table: set() for table in tables}

    def add(database: str, table: str, name: str, kind: str) -> Column:
        key = (database, table, name)

        if key in col_map:
            existing = col_map[key]

            if kind != "referenced" and existing.kind not in (kind, "referenced"):
                raise ParseError(f"column {key} declared as both {existing.kind} and {kind}")

            if kind != "referenced":
                existing.kind = kind
                registry[table].add(name)

            return existing

        column = Column(database=database, table=table, name=name, kind=kind)
        col_map[key] = column

        if kind != "referenced":
            registry[table].add(name)

        return column

    for database, table, names, _raw, _offset in directs:
        for name in names:
            add(database, table, name, "direct")

    for database, table, target, _expr, _raw, _offset in formulas:
        add(database, table, target, "derived")

    # ---- 4. joins and their scope
    neighbours: dict[str, list[str]] = {table: [] for table in tables}

    joins: list[Join] = []
    citations: list[Citation] = []

    def cite(page: int, quote: str) -> str:
        cid = f"{LN}citation:{slug}:p{page}:{len(citations) + 1}"
        citations.append(
            Citation(id=cid, document=document, page=page, quote=quote)
        )
        return cid

    def ref(table: str, name: str) -> ColumnRef:
        if table not in tables:
            raise ParseError(f"join refers to unknown table {table!r}")

        return ColumnRef(database=tables[table], table=table, name=name)

    for block_db, block_table, (t1, c1, t2, c2), raw, offset in joins_raw:
        for other in (t1, t2):
            if other != block_table and other not in neighbours[block_table]:
                neighbours[block_table].append(other)

        left = ref(t1, c1)
        right = ref(t2, c2)
        add(left.database, left.table, left.name, "referenced")
        add(right.database, right.table, right.name, "referenced")

        cid = cite(_page_at(offset, starts), raw)
        col_map[left.key()].citations.append(cid)
        col_map[right.key()].citations.append(cid)
        joins.append(
            Join(
                id=f"{LN}join:{slug}:{len(joins) + 1}",
                condition=f"{t1}.{c1} = {t2}.{c2}",
                left=left,
                right=right,
                citations=[cid],
            )
        )

    def scope(table: str) -> list[str]:
        order = [table]
        queue = [table]

        while queue:
            current = queue.pop(0)

            for nxt in neighbours.get(current, []):
                if nxt not in order:
                    order.append(nxt)
                    queue.append(nxt)

        return order

    def resolve(table: str, name: str, where: str) -> ColumnRef:
        for candidate in scope(table):
            if name in registry[candidate]:
                return ColumnRef(
                    database=tables[candidate],
                    table=candidate,
                    name=name,
                )

        raise ParseError(f"cannot resolve {name!r} from {table} ({where})")

    # ---- 5. formulas, derivations, transformations
    transformations: list[Transformation] = []
    by_target: dict[str, Transformation] = {}
    derivations: list[Derivation] = []
    seen_pairs: set[tuple] = set()

    for database, table, target, expression, raw, offset in formulas:
        if target in by_target:
            raise ParseError(f"two formulas for {target!r}")

        kind = classify(expression)
        target_ref = ColumnRef(database=database, table=table, name=target)
        cid = cite(_page_at(offset, starts), raw)

        transformation = Transformation(
            name=f"{target}{_suffix(kind)}",
            type=kind,
            expression=expression,
            target=target_ref,
            citations=[cid],
        )
        transformations.append(transformation)
        by_target[target] = transformation
        col_map[target_ref.key()].citations.append(cid)

        stripped = SINGLE_QUOTED.sub("", expression)

        for match in IDENTIFIER.finditer(stripped):
            name = match.group()

            if stripped[match.end():].lstrip().startswith("("):
                continue  # a function name such as CONCAT

            source = resolve(table, name, raw)

            if source.key() == target_ref.key():
                raise ParseError(f"{target!r} refers to itself")

            pair = (target_ref.key(), source.key())

            if pair not in seen_pairs:
                seen_pairs.add(pair)
                derivations.append(Derivation(target=target_ref, source=source))

    # ---- 6. Key Transformations restates formulas: cite, and check they agree
    if key_at != -1:
        key_start = key_at + len(KEY_SECTION)

        for match in KEY_ITEM.finditer(text, key_start):
            name = match.group(1)
            expression = normalise_expression(match.group(2))
            transformation = by_target.get(name)

            if transformation is None:
                raise ParseError(
                    f"{KEY_SECTION} names {name!r}, which has no formula in the body"
                )

            if transformation.expression != expression:
                raise ParseError(
                    f"{name!r} differs between the body and {KEY_SECTION}: "
                    f"{transformation.expression!r} vs {expression!r}"
                )

            cid = cite(
                _page_at(match.start(), starts),
                " ".join(match.group(0).split()),
            )
            transformation.citations.append(cid)
            col_map[transformation.target.key()].citations.append(cid)

    # ---- 7. measured values (multiplication factors), citations
    for database, table, name, value, raw, offset in factors:
        key = (database, table, name)

        if key not in col_map:
            raise ParseError(f"factor for unknown column {key}")

        col_map[key].value = value
        col_map[key].citations.append(cite(_page_at(offset, starts), raw))

    for database, table, names, raw, offset in directs:
        cid = cite(_page_at(offset, starts), raw)

        for name in names:
            col_map[(database, table, name)].citations.append(cid)

    # ---- 8. revision: one Version node, attached to every column and formula
    versions: list[Version] = []

    if revision:
        version_id = f"{LN}version:{slug}:{_slug(revision)}"
        versions.append(
            Version(id=version_id, label=revision, document=document)
        )

        for column in col_map.values():
            column.versions.append(version_id)

        for transformation in transformations:
            transformation.versions.append(version_id)

    return CanonicalDocument(
        document=document,
        revision=revision,
        columns=[col_map[key] for key in sorted(col_map)],
        transformations=sorted(transformations, key=lambda t: t.name),
        derivations=sorted(
            derivations,
            key=lambda d: (d.target.key(), d.source.key()),
        ),
        joins=joins,
        citations=citations,
        versions=versions,
    )


__all__ = [
    "ParseError",
    "pages_from_json",
    "pages_from_pdf",
    "parse_pages",
]
