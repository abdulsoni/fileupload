"""Reader for the complete plain-language guide.

The guide states each fact in one of a few fixed sentence patterns, so this
reader matches those patterns rather than guessing at other wording. It is not
a general reader. Any line that matches no pattern raises ParseError, so
nothing is dropped silently.

Narrative text is read but not used as data: the title and intro (whose counts
are checked), the flow paragraph in section 1, and the lead-in to section 4.
Every count the guide states (the intro, the section 2 table sizes, the
section 5 totals) is checked against the detail that follows.

The output is the canonical model that parse_pages returns, so the same
emitters, validator and store comparison apply. In the shape the regulatory
store uses:

* a stored value   -> column kind "source", no transformation node
* a copied column  -> column kind "direct", derivedFrom its source, no transformation node
* a calculated one -> column kind "derived", one transformation node, derivedFrom each input
* a join           -> one Join node; its citation is on the join and on both of its columns
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field

from .extract import ParseError, _slug, _suffix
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


SECTIONS = {
    1: "How the data flows",
    2: "The databases and their tables",
    3: "Where each column comes from",
    4: "How the tables are joined",
    5: "Totals",
}

JOIN_LEAD = "A join matches rows from two tables. Only rows that match in both tables are kept."

INTRO = re.compile(r"There are (\d+) databases with one table each, and (\d+) columns in total\.")
SECTION = re.compile(r"^(\d)\. (.+)$")
TABLE = re.compile(r"^Table (\w+) \((\w+\.db)\)\.$")
DATABASE = re.compile(r"^Database (\w+\.db), table (\w+): (\d+) columns \(([^()]*)\)\.$")
STORED = re.compile(
    r"^(\w+): a stored value\. Nothing is calculated; "
    r"the value is kept as it is in the (\w+) table\.$"
)
COPIED = re.compile(r"^(\w+): copied directly from (\w+)\.(\w+) in (\w+\.db)\.$")
JOIN = re.compile(
    r"^In the (\w+) table, rows are kept only where (\w+) in (\w+) matches (\w+) in (\w+)\.$"
)
TOTAL = re.compile(
    r"^(\d+) columns in total: (\d+) stored base values, "
    r"(\d+) columns copied directly from another table, and (\d+) calculated columns\.$"
)


def _input(tag: str) -> str:
    """A named input of a calculation: ``name (from table.column in db.db)``."""

    return (
        rf"(?P<{tag}_name>\w+) \(from (?P<{tag}_table>\w+)\.(?P<{tag}_column>\w+) "
        rf"in (?P<{tag}_db>\w+\.db)\)"
    )


ADDITION = re.compile(rf"^(\w+): calculated by adding {_input('a')} and {_input('b')}\.$")
MULTIPLICATION = re.compile(
    rf"^(\w+): calculated by multiplying {_input('a')} by {_input('b')}\.$"
)
CONCATENATION = re.compile(rf"^(\w+): the text '([^']*)' followed by {_input('a')}\.$")


@dataclass
class _Line:
    page: int
    kind: str  # "section", "table", "bullet" or "para"
    text: str


@dataclass
class _Fact:
    """One column sentence in section 3, under its Table header."""

    page: int
    table: str
    database: str
    name: str
    kind: str  # source | direct | derived
    sentence: str
    calculation: str | None = None
    expression: str | None = None
    inputs: list[tuple[str | None, ColumnRef]] = field(default_factory=list)

    @property
    def ref(self) -> ColumnRef:
        return ColumnRef(database=self.database, table=self.table, name=self.name)


@dataclass
class _JoinFact:
    page: int
    sentence: str
    left: tuple[str, str]  # (table, column)
    right: tuple[str, str]


@dataclass
class _Guide:
    intro: tuple[int, int] | None = None  # (databases, columns) as stated
    sections: list[int] = field(default_factory=list)
    listed: list[tuple[int, str, str, int, list[str]]] = field(default_factory=list)
    headers: list[tuple[int, str, str]] = field(default_factory=list)
    facts: list[_Fact] = field(default_factory=list)
    joins: list[_JoinFact] = field(default_factory=list)
    totals: tuple[int, int, int, int] | None = None  # (total, stored, copied, calculated)


# ---------------------------------------------------------------- lines


def _lines(pages: list[Page]) -> list[_Line]:
    """Rejoin wrapped lines: a bullet or paragraph runs until the next marker."""

    lines: list[_Line] = []

    for page in pages:
        for raw in page.text.splitlines():
            text = " ".join(raw.split())

            if not text:
                continue

            section = SECTION.match(text)

            if section and SECTIONS.get(int(section.group(1))) == section.group(2):
                lines.append(_Line(page.page, "section", text))
            elif TABLE.match(text):
                lines.append(_Line(page.page, "table", text))
            elif text.startswith("- "):
                lines.append(_Line(page.page, "bullet", text[2:]))
            elif lines and lines[-1].kind in ("bullet", "para"):
                lines[-1].text += " " + text
            else:
                lines.append(_Line(page.page, "para", text))

    return lines


# ---------------------------------------------------------------- reading


def _calculated(
    line: _Line,
    table: tuple[str, str],
    found: re.Match[str],
    calculation: str,
    expression: str,
    tags: tuple[str, ...],
) -> _Fact:
    """A calculated column. Each input's leading name must match its column."""

    inputs: list[tuple[str | None, ColumnRef]] = []

    for tag in tags:
        leading = found.group(f"{tag}_name")
        ref = ColumnRef(
            database=found.group(f"{tag}_db"),
            table=found.group(f"{tag}_table"),
            name=found.group(f"{tag}_column"),
        )

        if leading != ref.name:
            raise ParseError(
                f"page {line.page}: {leading!r} is described as {ref.name!r}"
            )

        inputs.append((leading, ref))

    return _Fact(
        page=line.page,
        table=table[0],
        database=table[1],
        name=found.group(1),
        kind="derived",
        sentence=line.text,
        calculation=calculation,
        expression=expression,
        inputs=inputs,
    )


def _fact(line: _Line, table: tuple[str, str]) -> _Fact:
    """Read one column sentence under its Table header."""

    table_name, database = table
    text = line.text

    if found := STORED.match(text):
        if found.group(2) != table_name:
            raise ParseError(
                f"page {line.page}: {found.group(1)} is said to be in "
                f"{found.group(2)}, but it sits under {table_name}"
            )

        return _Fact(
            page=line.page,
            table=table_name,
            database=database,
            name=found.group(1),
            kind="source",
            sentence=text,
        )

    if found := COPIED.match(text):
        source = ColumnRef(
            database=found.group(4), table=found.group(2), name=found.group(3)
        )

        return _Fact(
            page=line.page,
            table=table_name,
            database=database,
            name=found.group(1),
            kind="direct",
            sentence=text,
            inputs=[(None, source)],
        )

    if found := ADDITION.match(text):
        expression = f"{found.group('a_name')} + {found.group('b_name')}"
        return _calculated(
            line, table, found, "ARITHMETIC_ADDITION", expression, ("a", "b")
        )

    if found := MULTIPLICATION.match(text):
        expression = f"{found.group('a_name')} * {found.group('b_name')}"
        return _calculated(
            line, table, found, "ARITHMETIC_MULTIPLICATION", expression, ("a", "b")
        )

    if found := CONCATENATION.match(text):
        expression = f"'{found.group(2)}' || {found.group('a_name')}"
        return _calculated(
            line, table, found, "STRING_CONCATENATION", expression, ("a",)
        )

    raise ParseError(f"page {line.page}: unrecognised column sentence: {text!r}")


def _read(lines: list[_Line]) -> _Guide:
    """First pass: sort every line into its section and check its shape."""

    guide = _Guide()
    section = 0
    table: tuple[str, str] | None = None  # (table, database) under the current header

    for line in lines:
        if line.kind == "section":
            number = int(SECTION.match(line.text).group(1))

            if number != section + 1:
                raise ParseError(f"page {line.page}: section {number} is out of order")

            section = number
            guide.sections.append(number)
            table = None
            continue

        if section == 0:  # title and intro
            if line.kind != "para":
                raise ParseError(
                    f"page {line.page}: unexpected text before section 1: {line.text!r}"
                )

            if found := INTRO.search(line.text):
                guide.intro = (int(found.group(1)), int(found.group(2)))
            continue

        if section == 1:  # narrative flow paragraph
            if line.kind != "para":
                raise ParseError(
                    f"page {line.page}: unexpected text in section 1: {line.text!r}"
                )
            continue

        if section == 2:
            found = DATABASE.match(line.text) if line.kind == "bullet" else None

            if not found:
                raise ParseError(
                    f"page {line.page}: not a database line: {line.text!r}"
                )

            names = [name.strip() for name in found.group(4).split(",")]
            guide.listed.append(
                (line.page, found.group(1), found.group(2), int(found.group(3)), names)
            )
            continue

        if section == 3:
            if line.kind == "table":
                found = TABLE.match(line.text)
                table = (found.group(1), found.group(2))
                guide.headers.append((line.page, found.group(1), found.group(2)))
                continue

            if line.kind != "bullet" or table is None:
                raise ParseError(
                    f"page {line.page}: unexpected text in section 3: {line.text!r}"
                )

            guide.facts.append(_fact(line, table))
            continue

        if section == 4:
            if line.kind == "para" and line.text == JOIN_LEAD:
                continue

            found = JOIN.match(line.text) if line.kind == "bullet" else None

            if not found:
                raise ParseError(f"page {line.page}: not a join line: {line.text!r}")

            guide.joins.append(
                _JoinFact(
                    page=line.page,
                    sentence=line.text,
                    left=(found.group(3), found.group(2)),
                    right=(found.group(5), found.group(4)),
                )
            )
            continue

        # section 5: the totals sentence
        found = TOTAL.match(line.text) if line.kind == "para" else None

        if not found:
            raise ParseError(f"page {line.page}: unexpected text in section 5: {line.text!r}")

        guide.totals = tuple(int(group) for group in found.groups())

    missing = [number for number in SECTIONS if number not in guide.sections]

    if missing:
        raise ParseError(f"sections missing: {missing}")

    if guide.intro is None:
        raise ParseError("the intro sentence (databases and columns) was not found")

    return guide


# ---------------------------------------------------------------- checks


def _tables(guide: _Guide) -> tuple[dict[str, str], dict[str, list[str]]]:
    """Section 2: table -> database, and table -> the column names it lists."""

    database_of: dict[str, str] = {}
    listed: dict[str, list[str]] = {}

    for page, database, table, count, names in guide.listed:
        if table in database_of:
            raise ParseError(f"page {page}: table {table!r} is listed twice")

        if count != len(names):
            raise ParseError(
                f"page {page}: {table} says {count} columns but lists {len(names)}"
            )

        database_of[table] = database
        listed[table] = names

    header_tables = set()

    for page, table, database in guide.headers:
        if database_of.get(table) != database:
            raise ParseError(
                f"page {page}: Table {table} ({database}) does not match section 2"
            )
        header_tables.add(table)

    if header_tables != set(database_of):
        raise ParseError(
            f"section 2 lists {sorted(database_of)} but section 3 has "
            f"{sorted(header_tables)}"
        )

    return database_of, listed


def _declared(
    guide: _Guide, listed: dict[str, list[str]]
) -> dict[tuple[str, str, str], _Fact]:
    """Section 3: every column once, and the same names as section 2 lists."""

    declared: dict[tuple[str, str, str], _Fact] = {}

    for fact in guide.facts:
        key = fact.ref.key()

        if key in declared:
            raise ParseError(f"page {fact.page}: {fact.table}.{fact.name} is described twice")

        declared[key] = fact

    for table, names in listed.items():
        described = sorted(key[2] for key in declared if key[1] == table)

        if described != sorted(names):
            raise ParseError(
                f"table {table}: section 2 lists {sorted(names)} "
                f"but section 3 describes {described}"
            )

    return declared


def _check_references(
    guide: _Guide,
    database_of: dict[str, str],
    declared: dict[tuple[str, str, str], _Fact],
) -> None:
    """Every column a sentence or join names must be one that is described."""

    for fact in guide.facts:
        for _, source in fact.inputs:
            if source.key() not in declared:
                raise ParseError(
                    f"page {fact.page}: {source.table}.{source.name} in "
                    f"{source.database} is not described in section 3"
                )

            if source.key() == fact.ref.key():
                raise ParseError(f"page {fact.page}: {fact.name} is calculated from itself")

    for join in guide.joins:
        for table, column in (join.left, join.right):
            key = (database_of.get(table), table, column)

            if key not in declared:
                raise ParseError(
                    f"page {join.page}: join uses {table}.{column}, which is not described"
                )


def _check_totals(
    guide: _Guide,
    database_of: dict[str, str],
    declared: dict[tuple[str, str, str], _Fact],
) -> None:
    """The intro and section 5 must state the counts the detail gives."""

    stated_databases, stated_columns = guide.intro

    if (stated_databases, stated_columns) != (len(database_of), len(declared)):
        raise ParseError(
            f"the intro says {stated_databases} databases and {stated_columns} "
            f"columns, but the guide has {len(database_of)} and {len(declared)}"
        )

    kinds = Counter(fact.kind for fact in declared.values())
    actual = (len(declared), kinds["source"], kinds["direct"], kinds["derived"])

    if guide.totals != actual:
        raise ParseError(
            f"section 5 says {guide.totals} (total, stored, copied, calculated) "
            f"but the guide has {actual}"
        )


# ---------------------------------------------------------------- build


def _build(guide: _Guide, document: str, revision: str | None) -> CanonicalDocument:
    database_of, listed = _tables(guide)
    declared = _declared(guide, listed)
    _check_references(guide, database_of, declared)
    _check_totals(guide, database_of, declared)

    slug = _slug(document)
    citations: list[Citation] = []

    def cite(page: int, quote: str) -> str:
        cid = f"{LN}citation:{slug}:p{page}:{len(citations) + 1}"
        citations.append(Citation(id=cid, document=document, page=page, quote=quote))
        return cid

    columns: dict[tuple[str, str, str], Column] = {}
    cited: dict[tuple[str, str, str], str] = {}

    for fact in guide.facts:
        cid = cite(fact.page, fact.sentence)
        cited[fact.ref.key()] = cid
        columns[fact.ref.key()] = Column(
            database=fact.database,
            table=fact.table,
            name=fact.name,
            kind=fact.kind,
            citations=[cid],
        )

    transformations: list[Transformation] = []
    derivations: list[Derivation] = []

    for fact in guide.facts:
        target = fact.ref

        for _, source in fact.inputs:
            derivations.append(Derivation(target=target, source=source))

        if fact.calculation:
            transformations.append(
                Transformation(
                    name=f"{fact.name}{_suffix(fact.calculation)}",
                    type=fact.calculation,
                    expression=fact.expression,
                    target=target,
                    citations=[cited[target.key()]],
                )
            )

    joins: list[Join] = []

    for number, join in enumerate(guide.joins, start=1):
        left, right = sorted(
            (
                ColumnRef(database=database_of[table], table=table, name=column)
                for table, column in (join.left, join.right)
            ),
            key=lambda ref: f"{ref.table}.{ref.name}",
        )
        cid = cite(join.page, join.sentence)
        columns[left.key()].citations.append(cid)
        columns[right.key()].citations.append(cid)
        joins.append(
            Join(
                id=f"{LN}join:{slug}:{number}",
                condition=f"{left.table}.{left.name} = {right.table}.{right.name}",
                left=left,
                right=right,
                citations=[cid],
            )
        )

    versions: list[Version] = []

    if revision:
        version_id = f"{LN}version:{slug}:{_slug(revision)}"
        versions.append(Version(id=version_id, label=revision, document=document))

        for column in columns.values():
            column.versions.append(version_id)

        for transformation in transformations:
            transformation.versions.append(version_id)

    return CanonicalDocument(
        document=document,
        revision=revision,
        columns=[columns[key] for key in sorted(columns)],
        transformations=sorted(transformations, key=lambda t: t.name),
        derivations=sorted(
            derivations,
            key=lambda d: (d.target.key(), d.source.key()),
        ),
        joins=joins,
        citations=citations,
        versions=versions,
    )


def parse_plain_guide(
    pages: list[Page],
    document: str,
    revision: str | None = None,
) -> CanonicalDocument:
    """Turn the pages of the complete plain-language guide into the canonical model."""

    lines = _lines(pages)

    if not lines:
        raise ParseError("the PDF has no text")

    return _build(_read(lines), document, revision)


__all__ = ["parse_plain_guide"]
