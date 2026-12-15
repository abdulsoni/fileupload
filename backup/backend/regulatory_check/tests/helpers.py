"""Shared payload builders for the regulatory-check tests."""

from __future__ import annotations

from typing import Any

RUN_ID = "20260101-120000-abcdef12"


def system_metadata() -> dict[str, Any]:
    """The ``load_metadata`` contract, small enough to reason about by hand."""

    return {
        "version": "3.1",
        "metadata": {"generatedAt": "2026-01-01T00:00:00Z"},
        "systems": [
            {"id": "credit.db", "label": "Credit"},
            {"id": "fx", "label": "FX"},
        ],
        "tables": [
            {
                "id": "credit:t_loan",
                "name": "t_loan",
                "systemId": "credit.db",
                "attributes": [
                    {
                        "name": "customer_name",
                        "transformation": "CONCAT(first_name, last_name)",
                    },
                    {"name": "balance", "transformation": None},
                ],
            },
            {
                "id": "fx:rates",
                "name": "rates",
                "systemId": "fx",
                "attributes": [
                    {"name": "balance", "transformation": "amount * rate"},
                ],
            },
        ],
        "lineageEdges": [
            {
                "source": {"attributeId": "first_name"},
                "target": {
                    "systemId": "credit.db",
                    "tableId": "credit:t_loan",
                    "attributeId": "customer_name",
                },
            },
            {
                "source": {"attributeId": "last_name"},
                "target": {
                    "systemId": "credit.db",
                    "tableId": "credit:t_loan",
                    "attributeId": "customer_name",
                },
            },
            {
                "source": {"attributeId": "amount"},
                "target": {
                    "systemId": "fx",
                    "tableId": "fx:rates",
                    "attributeId": "balance",
                },
            },
            {
                "source": {"attributeId": "rate"},
                "target": {
                    "systemId": "fx",
                    "tableId": "fx:rates",
                    "attributeId": "balance",
                },
            },
        ],
    }


def requirement(
    rule_id: str = "req-001",
    *,
    expression: str | None = "a + b",
    target: dict[str, Any] | None = None,
    confidence: float = 0.9,
    flags: list[str] | None = None,
) -> dict[str, Any]:
    if target is None:
        target = {"system": "sys", "table": "t", "attribute": "total"}

    return {
        "id": rule_id,
        "requirementType": "calculation",
        "requirementText": "Total is a plus b.",
        "sourceQuote": "Total is a plus b.",
        "normalisedExpression": expression,
        "outputAttribute": {"attribute": "total"},
        "target": target,
        "confidence": confidence,
        "extractionStatus": "complete",
        "flags": flags or [],
        "evidence": {
            "pageNumber": 1,
            "lineStart": 2,
            "lineEnd": 2,
            "text": "Total is a plus b.",
        },
    }


def regulatory_payload(
    run_id: str = RUN_ID,
    *,
    requirements: list[dict[str, Any]] | None = None,
    page_count: int = 1,
) -> dict[str, Any]:
    return {
        "@context": {
            "@vocab": "https://atlas.example/regulatory#",
            "lineage": "urn:lineage:",
        },
        "@type": "RegulatoryDocument",
        "schemaVersion": "1.0",
        "documentId": run_id,
        "documentName": "Quarterly return",
        "documentHash": "a" * 64,
        "reportName": "Retail Credit Risk",
        "pageCount": page_count,
        "extraction": {
            "method": "llm",
            "model": "gpt-4o-mini",
            "promptVersion": "1.0",
            "parserVersion": "1.0",
            "extractedAt": "2026-01-01T00:00:00+00:00",
        },
        "requirements": requirements if requirements is not None else [requirement()],
    }


def canonical_payload() -> dict[str, Any]:
    return {
        "document": "Quarterly return",
        "revision": None,
        "columns": [],
        "transformations": [
            {
                "name": "total",
                "type": "ARITHMETIC_ADDITION",
                "expression": "a + b",
                "target": {
                    "database": "sys",
                    "table": "t",
                    "name": "total",
                },
                "citations": ["cite-1"],
            }
        ],
        "derivations": [],
        "joins": [],
        "citations": [
            {
                "id": "cite-1",
                "document": "Quarterly return",
                "page": 1,
                "quote": "Total is a plus b.",
            }
        ],
        "versions": [],
    }


def comparison_payload(
    rule_id: str = "req-001",
    *,
    status: str = "review_required",
    report_name: str | None = None,
) -> dict[str, Any]:
    return {
        "reportName": report_name,
        "validatedAt": "2026-01-02T00:00:00+00:00",
        "metadata": {"version": "3.1", "generatedAt": "2026-01-01T00:00:00Z"},
        "engine": {"name": "regulatory-check-compare", "version": "1.0"},
        "summary": {status: 1},
        "results": [
            {
                "rule_id": rule_id,
                "status": status,
                "reason_code": "AMBIGUOUS_TARGET",
                "explanation": "More than one system attribute matches.",
                "target": "sys.t.total",
                "system_citation": {
                    "system": "sys",
                    "table": "t",
                    "attribute": "total",
                    "transformation": "a + b",
                    "inputs": ["a", "b"],
                },
                "candidates": ["sys.t.total", "other.t.total"],
                "evidence_used": {"pageNumber": 1, "lineStart": 2, "lineEnd": 2},
            }
        ],
    }


def manifest(run_id: str = RUN_ID, *, user_id: str = "user-1") -> dict[str, Any]:
    return {
        "documentId": run_id,
        "documentName": "Quarterly return",
        "fileName": "return.pdf",
        "sha256": "b" * 64,
        "bytes": 4096,
        "pageCount": 3,
        "reportName": "Retail Credit Risk",
        "uploader": {
            "userId": user_id,
            "username": "reviewer",
            "name": "Reviewer",
        },
        "uploadedAt": "2026-01-01T00:00:00+00:00",
        "status": "COMPLETED",
        "step": "COMPLETED",
        "startedAt": "2026-01-01T00:00:00+00:00",
        "finishedAt": "2026-01-01T00:01:00+00:00",
        "error": None,
        "timings": {},
        "source": "upload",
        "model": "gpt-4o-mini",
        "promptVersion": "1.0",
        "parserVersion": "1.0",
        "schemaVersion": "1.0",
    }
