"""System metadata index tests: pure, no Neo4j."""

from __future__ import annotations

import unittest

from modules.regulatory_check.system_store import (
    SystemIndex,
    build_index,
    name_key,
    system_key,
    table_key,
    table_name,
)

from .helpers import system_metadata


class KeyTests(unittest.TestCase):
    def test_system_key_drops_database_suffix_and_case(self) -> None:
        self.assertEqual(system_key("Credit.DB"), "credit")
        self.assertEqual(system_key("credit.sqlite3"), "credit")
        self.assertEqual(system_key(None), "")

    def test_table_key_is_case_folded_but_keeps_spaces(self) -> None:
        self.assertEqual(table_key(" T_Loan "), "t_loan")

    def test_name_key_ignores_case_and_separators(self) -> None:
        self.assertEqual(name_key("customer_name"), "customername")
        self.assertEqual(name_key("customerName"), "customername")
        self.assertEqual(name_key("customer-name"), "customername")

    def test_table_name_strips_the_namespace(self) -> None:
        self.assertEqual(table_name("credit:t_loan"), "t_loan")
        self.assertEqual(table_name("t_loan"), "t_loan")

    def test_empty_index_reports_a_reason(self) -> None:
        index = SystemIndex.empty("boom")
        self.assertFalse(index.available)
        self.assertEqual(index.unavailable_reason, "boom")


class BuildIndexTests(unittest.TestCase):
    def setUp(self) -> None:
        self.index = build_index(system_metadata())

    def test_metadata_header_is_preserved(self) -> None:
        self.assertTrue(self.index.available)
        self.assertEqual(self.index.metadata_version, "3.1")
        self.assertEqual(self.index.generated_at, "2026-01-01T00:00:00Z")

    def test_attribute_is_keyed_by_system_table_and_normalised_column(self) -> None:
        attribute = self.index.by_key[("credit", "t_loan", "customername")]
        self.assertEqual(attribute.system, "credit.db")
        self.assertEqual(attribute.table, "t_loan")
        self.assertEqual(attribute.column, "customer_name")
        self.assertEqual(attribute.system_label, "Credit")

    def test_registered_inputs_come_from_the_lineage_edges(self) -> None:
        attribute = self.index.by_key[("credit", "t_loan", "customername")]
        self.assertEqual(attribute.inputs, ("first_name", "last_name"))

    def test_column_without_a_transformation_stays_none(self) -> None:
        attribute = self.index.by_key[("credit", "t_loan", "balance")]
        self.assertIsNone(attribute.transformation)
        self.assertEqual(attribute.inputs, ())

    def test_same_column_name_in_two_systems_is_ambiguous_by_name(self) -> None:
        candidates = self.index.by_name["balance"]
        self.assertEqual(len(candidates), 2)
        self.assertEqual(
            {candidate.target for candidate in candidates},
            {"credit.db.t_loan.balance", "fx.rates.balance"},
        )

    def test_graph_reference_matches_the_store_iri(self) -> None:
        attribute = self.index.by_key[("fx", "rates", "balance")]
        self.assertEqual(
            attribute.graph_ref,
            "urn:lineage:column:fx:rates:balance",
        )

    def test_bad_entries_are_skipped(self) -> None:
        index = build_index(
            {
                "systems": ["not-a-dict"],
                "tables": [
                    "not-a-dict",
                    {"systemId": "s", "name": "t", "attributes": [None, {}, {"name": ""}]},
                ],
                "lineageEdges": ["not-a-dict", {}],
            }
        )
        self.assertTrue(index.available)
        self.assertEqual(dict(index.by_key), {})


if __name__ == "__main__":
    unittest.main()
