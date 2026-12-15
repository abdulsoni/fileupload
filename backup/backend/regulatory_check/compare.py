"""Decide the status of one document rule against the system metadata.

The comparison covers the formula only, never data values. Semantic
similarity is never used as proof: the only accepted equality is a
canonical comparison (with ``CONCAT`` and ``||`` unified) or a strict
input-name mapping onto the target's registered input columns.

Every result carries a stable reason code next to the prose explanation.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import asdict, dataclass
from itertools import permutations
from pathlib import Path
from typing import Any

import sqlglot
from sqlglot import exp

from modules.reg_verification import canonical

from .extract import classify
from .meta import utcnow, write_json
from .system_store import (
    SystemAttribute,
    SystemIndex,
    name_key,
    system_key,
    table_key,
)

ENGINE_VERSION = "1.0"

_STATUSES = (
    "exact",
    "equivalent",
    "partial",
    "conflict",
    "missing",
    "review_required",
    "unchecked",
)


@dataclass(frozen=True)
class RuleView:
    """The fields matching needs, plus the display fields the view reuses."""

    rule_id: str
    expression: str | None
    target_system: str | None = None
    target_table: str | None = None
    target_column: str | None = None
    confidence: float = 0.0
    quote_verified: bool = True
    flags: tuple[str, ...] = ()
    page: int = 1
    line_start: int | None = None
    line_end: int | None = None
    requirement_text: str = ""
    source_quote: str = ""
    requirement_type: str = "other"


@dataclass(frozen=True)
class Resolution:
    state: str
    attribute: SystemAttribute | None = None
    candidates: tuple[SystemAttribute, ...] = ()


@dataclass(frozen=True)
class Comparison:
    rule_id: str
    status: str
    reason_code: str
    explanation: str
    target: str | None = None
    system_citation: dict[str, Any] | None = None
    candidates: tuple[str, ...] = ()
    evidence_used: dict[str, Any] | None = None

    def as_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        payload["candidates"] = list(self.candidates)
        return payload


# ---------------------------------------------------------------- expressions


def _rewrite_pipes(tree: exp.Expression) -> exp.Expression:
    """Treat ``a || b`` as ``CONCAT(a, b)`` for comparison."""

    pipe = getattr(exp, "DPipe", None)

    if pipe is None:
        return tree

    def visit(node: exp.Expression) -> exp.Expression:
        if isinstance(node, pipe):
            return exp.Concat(
                expressions=[node.this, node.expression],
                safe=True,
                coalesce=True,
            )

        return node

    try:
        return tree.transform(visit)
    except Exception:  # noqa: BLE001 - an unusual tree still compares by text
        return tree


def parse_expression(text: object) -> exp.Expression | None:
    raw = "" if text is None else str(text).strip()

    if not raw:
        return None

    try:
        tree = sqlglot.parse_one(raw, read="sqlite")
    except Exception:  # noqa: BLE001 - malformed SQL is a state, not a crash
        return None

    if tree is None:
        return None

    return _rewrite_pipes(tree)


def canonical_text(tree: exp.Expression | None) -> str:
    if tree is None:
        return ""

    try:
        return canonical.canonicalize(tree.sql(dialect="sqlite"))
    except Exception:  # noqa: BLE001
        return ""


def _columns(tree: exp.Expression) -> list[str]:
    names: list[str] = []

    for column in tree.find_all(exp.Column):
        name = (column.name or "").strip().casefold()

        if name:
            names.append(name)

    return names


def _unique(values: list[str]) -> list[str]:
    seen: set[str] = set()
    ordered: list[str] = []

    for value in values:
        if value not in seen:
            seen.add(value)
            ordered.append(value)

    return ordered


def _literals(tree: exp.Expression) -> list[str]:
    values: list[str] = []

    for literal in tree.find_all(exp.Literal):
        values.append(str(literal.this).strip().casefold())

    return sorted(values)


def _operators(tree: exp.Expression) -> list[str]:
    names: list[str] = []

    for node in tree.walk():
        if isinstance(node, (exp.Binary, exp.Func)) and not isinstance(
            node, (exp.Column, exp.Literal)
        ):
            names.append(type(node).__name__.casefold())

    return sorted(names)


def _shape(tree: exp.Expression) -> str:
    """The expression with names and values abstracted away."""

    def visit(node: exp.Expression) -> exp.Expression:
        if isinstance(node, exp.Column):
            return exp.column("col")

        if isinstance(node, exp.Literal):
            return exp.Literal.string("lit")

        return node

    try:
        replaced = tree.transform(visit)
        return canonical.canonicalize(replaced.sql(dialect="sqlite"))
    except Exception:  # noqa: BLE001
        return ""


def _has(tree: exp.Expression, *kinds: type) -> bool:
    return any(isinstance(node, kinds) for node in tree.walk())


def _rounding(tree: exp.Expression) -> set[str]:
    kinds: set[str] = set()

    for name in ("Round", "Cast", "TryCast", "Ceil", "Floor"):
        kind = getattr(exp, name, None)

        if kind is not None and _has(tree, kind):
            kinds.add(name)

    return kinds


def _conditions(tree: exp.Expression) -> set[str]:
    kinds: set[str] = set()

    for name in ("Case", "If", "Where", "Filter"):
        kind = getattr(exp, name, None)

        if kind is not None and _has(tree, kind):
            kinds.add(name)

    return kinds


def _input_names(tree: exp.Expression) -> list[str]:
    """The expression's input columns, keyed the way system metadata is keyed."""

    return _unique([name_key(name) for name in _columns(tree)])


def _rename(tree: exp.Expression, mapping: dict[str, str]) -> exp.Expression:
    def visit(node: exp.Expression) -> exp.Expression:
        if isinstance(node, exp.Column):
            key = name_key(node.name)
            return exp.column(mapping.get(key, node.name or ""))

        return node

    try:
        return tree.transform(visit)
    except Exception:  # noqa: BLE001
        return tree


def _mapped_equal(
    document: exp.Expression,
    system: exp.Expression,
    registered_inputs: tuple[str, ...],
) -> bool:
    """Same expression after renaming the document's inputs to the system's.

    Equivalence is only proven through the inputs the system metadata
    registers. Nothing is inferred from the names inside the system formula.
    """

    if not registered_inputs:
        return False

    document_columns = _input_names(document)
    inputs = _unique([str(item).strip() for item in registered_inputs if str(item).strip()])
    registered = {name_key(item): item for item in inputs}

    if len(document_columns) != len(inputs) or len(registered) != len(inputs):
        return False

    target = canonical_text(system)

    if not target:
        return False

    # A document name that is itself a registered input keeps that name.
    # Renaming ``last_name`` to ``first_name`` would "prove" a reversed
    # ``CONCAT``, which changes the value, so it is never equivalence.
    fixed = {key: registered[key] for key in document_columns if key in registered}
    remaining = [key for key in document_columns if key not in fixed]
    free = [item for key, item in registered.items() if key not in fixed]

    attempts = (
        permutations(free)
        if len(free) <= 4
        else [tuple(sorted(free))]
    )

    for order in attempts:
        rewritten = _rename(document, {**fixed, **dict(zip(remaining, order))})

        if canonical_text(rewritten) == target:
            return True

    return False


# ---------------------------------------------------------------- resolution


def _resolve(rule: RuleView, index: SystemIndex) -> Resolution:
    if rule.target_system and rule.target_table and rule.target_column:
        key = (
            system_key(rule.target_system),
            table_key(rule.target_table),
            name_key(rule.target_column),
        )
        attribute = index.by_key.get(key)

        if attribute is not None:
            return Resolution("found", attribute)

        return Resolution("not_found")

    if rule.target_column:
        candidates = index.by_name.get(name_key(rule.target_column), ())

        if len(candidates) == 1:
            return Resolution("found", candidates[0])

        if len(candidates) > 1:
            return Resolution("ambiguous", candidates=candidates)

        return Resolution("not_found")

    return Resolution("not_found")


def _citation(attribute: SystemAttribute) -> dict[str, Any]:
    return {
        "system": attribute.system,
        "systemLabel": attribute.system_label,
        "table": attribute.table,
        "attribute": attribute.column,
        "transformation": attribute.transformation,
        "inputs": list(attribute.inputs),
        "graphRef": attribute.graph_ref,
    }


def _evidence(rule: RuleView) -> dict[str, Any]:
    return {
        "pageNumber": rule.page,
        "lineStart": rule.line_start,
        "lineEnd": rule.line_end,
    }


def _result(
    rule: RuleView,
    status: str,
    code: str,
    explanation: str,
    *,
    target: str | None = None,
    citation: dict[str, Any] | None = None,
    candidates: tuple[str, ...] = (),
) -> Comparison:
    return Comparison(
        rule_id=rule.rule_id,
        status=status,
        reason_code=code,
        explanation=explanation,
        target=target,
        system_citation=citation,
        candidates=candidates,
        evidence_used=_evidence(rule),
    )


def _unchecked(rule: RuleView, code: str, explanation: str) -> Comparison:
    return _result(rule, "unchecked", code, explanation)


# ---------------------------------------------------------------- decision


def compare_one(rule: RuleView, index: SystemIndex, report_name: str | None) -> Comparison:
    if not report_name:
        return _unchecked(rule, "NO_REPORT", "Select a report to check this rule.")

    if not index.available:
        return _unchecked(
            rule,
            "METADATA_UNAVAILABLE",
            f"The system metadata could not be loaded: {index.unavailable_reason}",
        )

    if not rule.target_column:
        return _result(
            rule,
            "review_required",
            "NO_TARGET",
            "The rule names no output attribute, so it cannot be matched.",
        )

    expression = (rule.expression or "").strip()

    if not expression:
        return _result(
            rule,
            "review_required",
            "NO_FORMULA",
            "The document states no formula for this rule.",
        )

    document = parse_expression(expression)

    if document is None:
        return _result(
            rule,
            "review_required",
            "UNPARSEABLE_FORMULA",
            "The document formula could not be parsed.",
        )

    if not rule.quote_verified or "quote_unverified" in rule.flags or (
        "low_confidence" in rule.flags or rule.confidence < 0.5
    ):
        return _result(
            rule,
            "review_required",
            "EVIDENCE_UNVERIFIED",
            "The supporting quote could not be verified or the extraction is low confidence.",
        )

    resolution = _resolve(rule, index)

    if resolution.state == "ambiguous":
        candidates = tuple(item.target for item in resolution.candidates)
        return _result(
            rule,
            "review_required",
            "AMBIGUOUS_TARGET",
            "More than one system attribute matches this output name.",
            candidates=candidates,
        )

    if resolution.state == "not_found" or resolution.attribute is None:
        return _result(
            rule,
            "missing",
            "TARGET_NOT_REGISTERED",
            f"{rule.target_column} is not registered in the selected report.",
        )

    attribute = resolution.attribute
    citation = _citation(attribute)

    if not attribute.transformation:
        return _result(
            rule,
            "missing",
            "NO_TRANSFORMATION",
            f"No transformation is registered for {attribute.target}.",
            target=attribute.target,
            citation=citation,
        )

    system = parse_expression(attribute.transformation)

    if system is None:
        if canonical_text(document) == str(attribute.transformation).strip().casefold():
            return _result(
                rule,
                "exact",
                "EXACT",
                "The document formula equals the registered transformation.",
                target=attribute.target,
                citation=citation,
            )

        return _result(
            rule,
            "review_required",
            "UNPARSEABLE_SYSTEM_FORMULA",
            "The registered transformation could not be parsed for comparison.",
            target=attribute.target,
            citation=citation,
        )

    document_text = canonical_text(document)
    system_text = canonical_text(system)

    if document_text and document_text == system_text:
        return _result(
            rule,
            "exact",
            "EXACT",
            "The document formula equals the registered transformation.",
            target=attribute.target,
            citation=citation,
        )

    if _input_names(document) and not attribute.inputs:
        return _result(
            rule,
            "review_required",
            "NO_INPUT_METADATA",
            (
                "The document formula reads inputs, but the system registers "
                "no input columns for this attribute."
            ),
            target=attribute.target,
            citation=citation,
        )

    if _mapped_equal(document, system, attribute.inputs):
        return _result(
            rule,
            "equivalent",
            "EQUIVALENT_INPUT_MAPPING",
            (
                "The formulas are equal after mapping the document's attribute "
                "names to the registered input columns."
            ),
            target=attribute.target,
            citation=citation,
        )

    document_inputs = Counter(_input_names(document))
    system_inputs = Counter(
        name_key(item) for item in (attribute.inputs or tuple(_input_names(system)))
    )

    if document_inputs and system_inputs and not (
        set(document_inputs) & set(system_inputs)
    ):
        return _result(
            rule,
            "conflict",
            "CONFLICT_INPUTS_DIFF",
            "The document and the system use different input columns.",
            target=attribute.target,
            citation=citation,
        )

    if document_inputs and system_inputs and (
        set(document_inputs) != set(system_inputs)
    ):
        return _result(
            rule,
            "partial",
            "PARTIAL_INPUTS_PARTIAL",
            "Some input columns match but the two formulas read different sets.",
            target=attribute.target,
            citation=citation,
        )

    if classify(expression) != classify(attribute.transformation):
        return _result(
            rule,
            "conflict",
            "CONFLICT_KIND_DIFF",
            "One formula is a string operation and the other an arithmetic one.",
            target=attribute.target,
            citation=citation,
        )

    if _operators(document) != _operators(system):
        return _result(
            rule,
            "partial",
            "PARTIAL_OPERATOR_DIFF",
            "The same inputs are combined with different operators.",
            target=attribute.target,
            citation=citation,
        )

    if _literals(document) != _literals(system):
        return _result(
            rule,
            "partial",
            "PARTIAL_CONSTANT_DIFF",
            "The same inputs and operators use different constants.",
            target=attribute.target,
            citation=citation,
        )

    if _rounding(document) != _rounding(system):
        return _result(
            rule,
            "partial",
            "PARTIAL_ROUNDING_DIFF",
            "The formulas differ in rounding or type conversion.",
            target=attribute.target,
            citation=citation,
        )

    if _conditions(document) != _conditions(system):
        return _result(
            rule,
            "partial",
            "PARTIAL_CONDITION_DIFF",
            "The formulas apply different conditions.",
            target=attribute.target,
            citation=citation,
        )

    if _shape(document) == _shape(system):
        return _result(
            rule,
            "partial",
            "PARTIAL_UNCLASSIFIED",
            "The formulas have the same structure but differ in detail.",
            target=attribute.target,
            citation=citation,
        )

    return _result(
        rule,
        "conflict",
        "CONFLICT_UNCLASSIFIED",
        "The document formula differs from the registered transformation.",
        target=attribute.target,
        citation=citation,
    )


def compare_rules(
    rules: list[RuleView],
    index: SystemIndex,
    report_name: str | None,
) -> list[Comparison]:
    return [compare_one(rule, index, report_name) for rule in rules]


def summary(results: list[Comparison]) -> dict[str, int]:
    counts = {status: 0 for status in _STATUSES}

    for result in results:
        counts[result.status] = counts.get(result.status, 0) + 1

    return counts


def comparison_payload(
    report_name: str | None,
    index: SystemIndex,
    results: list[Comparison],
) -> dict[str, Any]:
    return {
        "reportName": report_name,
        "validatedAt": utcnow(),
        "metadata": {
            "version": index.metadata_version,
            "generatedAt": index.generated_at,
        },
        "engine": {
            "name": "regulatory-check-compare",
            "version": ENGINE_VERSION,
            "canonicalizer": "sqlglot/sqlite",
        },
        "summary": summary(results),
        "results": [result.as_dict() for result in results],
    }


def write_comparison(
    folder: str | Path,
    report_name: str | None,
    index: SystemIndex,
    results: list[Comparison],
) -> dict[str, Any]:
    payload = comparison_payload(report_name, index, results)
    write_json(Path(folder) / "comparison.json", payload)
    return payload


__all__ = [
    "ENGINE_VERSION",
    "Comparison",
    "Resolution",
    "RuleView",
    "canonical_text",
    "compare_one",
    "compare_rules",
    "comparison_payload",
    "parse_expression",
    "summary",
    "write_comparison",
]
