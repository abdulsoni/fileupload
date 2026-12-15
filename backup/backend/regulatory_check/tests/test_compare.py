"""Comparison engine tests: pure decision tables, no Neo4j and no LLM."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from modules.regulatory_check.compare import (
    RuleView,
    compare_one,
    compare_rules,
    comparison_payload,
    parse_expression,
    summary,
    write_comparison,
)
from modules.regulatory_check.meta import read_json
from modules.regulatory_check.system_store import SystemIndex, build_index


def match_metadata() -> dict:
    return {
        "version": "1.0",
        "systems": [{"id": "sys", "label": "System"}],
        "tables": [
            {
                "id": "sys:t",
                "name": "t",
                "systemId": "sys",
                "attributes": [
                    {
                        "name": "customer_name",
                        "transformation": "CONCAT(first_name, last_name)",
                    },
                    {"name": "total", "transformation": "a + b + c"},
                    {"name": "constant", "transformation": "a + 1"},
                    {"name": "no_transformation", "transformation": None},
                    {"name": "unmapped", "transformation": "round(x + y, 2)"},
                ],
            }
        ],
        "lineageEdges": [
            {
                "source": {"attributeId": name},
                "target": {
                    "systemId": "sys",
                    "tableId": "sys:t",
                    "attributeId": "customer_name",
                },
            }
            for name in ("first_name", "last_name")
        ]
        + [
            {
                "source": {"attributeId": name},
                "target": {"systemId": "sys", "tableId": "sys:t", "attributeId": "total"},
            }
            for name in ("a", "b", "c")
        ]
        + [
            {
                "source": {"attributeId": "a"},
                "target": {
                    "systemId": "sys",
                    "tableId": "sys:t",
                    "attributeId": "constant",
                },
            }
        ],
    }


def rule(expression: str | None, column: str = "total", **overrides) -> RuleView:
    fields = {
        "rule_id": "r-1",
        "expression": expression,
        "target_system": "sys",
        "target_table": "t",
        "target_column": column,
        "confidence": 1.0,
        "quote_verified": True,
    }
    fields.update(overrides)
    return RuleView(**fields)


class ExactTests(unittest.TestCase):
    def setUp(self) -> None:
        self.index = build_index(match_metadata())

    def status(self, expression: str | None, column: str = "total", **overrides):
        return compare_one(rule(expression, column, **overrides), self.index, "Report")

    def test_identical_formula_is_exact(self) -> None:
        result = self.status("a + b + c")
        self.assertEqual(result.status, "exact")
        self.assertEqual(result.reason_code, "EXACT")

    def test_pipes_and_concat_are_the_same_formula(self) -> None:
        self.assertEqual(self.status("CONCAT(first_name, last_name)", "customer_name").status, "exact")
        self.assertEqual(self.status("first_name || last_name", "customer_name").status, "exact")

    def test_reordered_concat_changes_the_value(self) -> None:
        result = self.status("CONCAT(last_name, first_name)", "customer_name")
        self.assertNotIn(result.status, {"exact", "equivalent"})
        self.assertEqual(result.status, "partial")


class EquivalenceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.index = build_index(match_metadata())

    def test_aliases_map_onto_the_registered_inputs(self) -> None:
        result = compare_one(
            rule("fname || lname", "customer_name"),
            self.index,
            "Report",
        )
        self.assertEqual(result.status, "equivalent")
        self.assertEqual(result.reason_code, "EQUIVALENT_INPUT_MAPPING")

    def test_unknown_alias_names_still_map_onto_the_registered_inputs(self) -> None:
        result = compare_one(
            rule("first + second + third", "total"),
            self.index,
            "Report",
        )
        self.assertEqual(result.status, "equivalent")

    def test_unmapped_inputs_without_metadata_need_a_reviewer(self) -> None:
        result = compare_one(rule("a * b", "unmapped"), self.index, "Report")
        self.assertEqual(result.status, "review_required")
        self.assertEqual(result.reason_code, "NO_INPUT_METADATA")

    def test_a_different_arity_is_not_equivalent(self) -> None:
        result = compare_one(
            rule("first_name || last_name || extra", "customer_name"),
            self.index,
            "Report",
        )
        self.assertNotEqual(result.status, "equivalent")


class DecisionTableTests(unittest.TestCase):
    def setUp(self) -> None:
        self.index = build_index(match_metadata())

    def test_no_report_is_unchecked(self) -> None:
        result = compare_one(rule("a + b + c"), self.index, None)
        self.assertEqual(result.status, "unchecked")
        self.assertEqual(result.reason_code, "NO_REPORT")

    def test_unavailable_metadata_is_unchecked_never_missing(self) -> None:
        result = compare_one(
            rule("a + b + c"),
            SystemIndex.empty("neo4j is down"),
            "Report",
        )
        self.assertEqual(result.status, "unchecked")
        self.assertEqual(result.reason_code, "METADATA_UNAVAILABLE")

    def test_rule_without_a_target_needs_a_reviewer(self) -> None:
        result = compare_one(rule("a + b + c", None), self.index, "Report")
        self.assertEqual(result.status, "review_required")
        self.assertEqual(result.reason_code, "NO_TARGET")

    def test_rule_without_a_formula_needs_a_reviewer(self) -> None:
        for expression in (None, "", "   "):
            result = compare_one(rule(expression), self.index, "Report")
            self.assertEqual(result.status, "review_required")
            self.assertEqual(result.reason_code, "NO_FORMULA")

    def test_unparseable_formula_needs_a_reviewer(self) -> None:
        self.assertIsNone(parse_expression("("))
        result = compare_one(rule("("), self.index, "Report")
        self.assertEqual(result.status, "review_required")
        self.assertEqual(result.reason_code, "UNPARSEABLE_FORMULA")

    def test_unverified_quote_needs_a_reviewer(self) -> None:
        result = compare_one(
            rule("a + b + c", quote_verified=False),
            self.index,
            "Report",
        )
        self.assertEqual(result.reason_code, "EVIDENCE_UNVERIFIED")

    def test_low_confidence_needs_a_reviewer(self) -> None:
        result = compare_one(rule("a + b + c", confidence=0.2), self.index, "Report")
        self.assertEqual(result.reason_code, "EVIDENCE_UNVERIFIED")

    def test_unregistered_target_is_missing(self) -> None:
        result = compare_one(rule("a + b + c", "not_registered"), self.index, "Report")
        self.assertEqual(result.status, "missing")
        self.assertEqual(result.reason_code, "TARGET_NOT_REGISTERED")

    def test_registered_column_without_a_formula_is_missing(self) -> None:
        result = compare_one(rule("a + b", "no_transformation"), self.index, "Report")
        self.assertEqual(result.status, "missing")
        self.assertEqual(result.reason_code, "NO_TRANSFORMATION")

    def test_ambiguous_name_needs_a_reviewer(self) -> None:
        index = build_index(
            {
                "systems": [{"id": "one"}, {"id": "two"}],
                "tables": [
                    {
                        "systemId": "one",
                        "name": "t",
                        "attributes": [{"name": "balance", "transformation": "a"}],
                    },
                    {
                        "systemId": "two",
                        "name": "t",
                        "attributes": [{"name": "balance", "transformation": "a"}],
                    },
                ],
            }
        )
        result = compare_one(
            RuleView(
                rule_id="r",
                expression="a",
                target_column="balance",
                confidence=1.0,
            ),
            index,
            "Report",
        )
        self.assertEqual(result.status, "review_required")
        self.assertEqual(result.reason_code, "AMBIGUOUS_TARGET")
        self.assertEqual(len(result.candidates), 2)

    def test_disjoint_inputs_are_a_conflict(self) -> None:
        result = compare_one(rule("x * y", "total"), self.index, "Report")
        self.assertEqual(result.status, "conflict")
        self.assertEqual(result.reason_code, "CONFLICT_INPUTS_DIFF")

    def test_same_inputs_different_operators_are_partial(self) -> None:
        result = compare_one(rule("a + b - c", "total"), self.index, "Report")
        self.assertEqual(result.status, "partial")
        self.assertEqual(result.reason_code, "PARTIAL_OPERATOR_DIFF")

    def test_same_inputs_different_constants_are_partial(self) -> None:
        result = compare_one(rule("a + 2", "constant"), self.index, "Report")
        self.assertEqual(result.status, "partial")
        self.assertEqual(result.reason_code, "PARTIAL_CONSTANT_DIFF")


class AggregateTests(unittest.TestCase):
    def test_summary_counts_every_status(self) -> None:
        index = build_index(match_metadata())
        results = compare_rules(
            [rule("a + b + c"), rule("x * y", "total"), rule(None, "total")],
            index,
            "Report",
        )
        counts = summary(results)
        self.assertEqual(counts["exact"], 1)
        self.assertEqual(counts["conflict"], 1)
        self.assertEqual(counts["review_required"], 1)
        self.assertEqual(sum(counts.values()), 3)

    def test_payload_and_atomic_write(self) -> None:
        index = build_index(match_metadata())
        results = [compare_one(rule("a + b + c"), index, "Report")]

        payload = comparison_payload("Report", index, results)
        self.assertEqual(payload["reportName"], "Report")
        self.assertEqual(payload["engine"]["name"], "regulatory-check-compare")
        self.assertTrue(payload["validatedAt"])
        self.assertEqual(payload["results"][0]["status"], "exact")

        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary)
            written = write_comparison(folder, "Report", index, results)
            self.assertEqual(read_json(folder / "comparison.json"), written)
            self.assertEqual(written["summary"]["exact"], 1)


if __name__ == "__main__":
    unittest.main()
