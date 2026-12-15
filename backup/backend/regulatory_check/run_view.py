"""Page view of one ingestion run: rules, comparison, reviews and previews.

The page draws its rules from ``regulatory.jsonld``. Older runs fall back to
``canonical.json`` so a direct link still opens. Statuses come from the stored
``comparison.json`` when it belongs to the requested report; otherwise they
are computed for display without writing anything.

Backend status ``review_required`` is exposed as ``needs_review`` because that
is the value the page understands. The raw backend value is kept next to it in
``comparisonStatus`` and the review decision is a separate field.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from . import meta, reviews, service
from .compare import (
    Comparison,
    RuleView,
    compare_rules,
    comparison_payload,
)
from .extract import pages_from_pdf
from .layout import PageLayout, layout_from_pdf, read_pages
from .requirement import Requirement, RegulatoryDocument
from .ruleset import (
    load_canonical,
    load_regulatory,
    views_from_canonical,
    views_from_requirements,
)
from .schema import CanonicalDocument
from .system_store import SystemIndex, load_index


STATUS_VIEW = {"review_required": "needs_review"}
REVIEW_VIEW = {
    "approved": "approved",
    "rejected": "rejected",
    "review_required": "requested",
}
REVIEW_LABEL = {
    "approved": "Approved",
    "rejected": "Rejected",
    "review_required": "Requested review",
}


@dataclass
class RuleSource:
    kind: str = "none"
    views: list[RuleView] = field(default_factory=list)
    extras: dict[str, dict[str, Any]] = field(default_factory=dict)
    document_name: str = ""
    page_count: int = 0


# ---------------------------------------------------------------- source


def _target_text(reference: Any) -> str | None:
    if reference is None:
        return None

    system = getattr(reference, "system", None)
    table = getattr(reference, "table", None)
    attribute = getattr(reference, "attribute", None)

    if system and table and attribute:
        return f"{system}.{table}.{attribute}"

    return attribute or None


def _requirement_extra(requirement: Requirement) -> dict[str, Any]:
    inputs = [item.attribute for item in requirement.input_attributes if item.attribute]
    return {
        "section": requirement.requirement_type,
        "requirement": requirement.requirement_text,
        "page": requirement.evidence.page_number,
        "line_start": requirement.evidence.line_start,
        "line_end": requirement.evidence.line_end,
        "document_formula": requirement.normalised_expression or "",
        "source_quote": requirement.source_quote,
        "confidence": requirement.confidence,
        "quote_unverified": "quote_unverified" in requirement.flags,
        "target": _target_text(requirement.target),
        "inputs": inputs,
        "flags": list(requirement.flags),
    }


def _canonical_extra(
    document: CanonicalDocument,
    transformation: Any,
) -> dict[str, Any]:
    citations = {citation.id: citation for citation in document.citations}
    citation = (
        citations.get(transformation.citations[0])
        if transformation.citations
        else None
    )
    inputs = [
        derivation.source.name
        for derivation in document.derivations
        if derivation.target.key() == transformation.target.key()
    ]
    return {
        "section": transformation.type,
        "requirement": citation.quote if citation else "",
        "page": citation.page if citation else 1,
        "line_start": None,
        "line_end": None,
        "document_formula": transformation.expression,
        "source_quote": citation.quote if citation else "",
        "confidence": 1.0,
        "quote_unverified": False,
        "target": (
            f"{transformation.target.database}."
            f"{transformation.target.table}.{transformation.target.name}"
        ),
        "inputs": inputs,
        "flags": [],
    }


def load_source(folder: str | Path) -> RuleSource:
    path = Path(folder)
    regulatory: RegulatoryDocument | None = load_regulatory(path)

    if regulatory is not None:
        return RuleSource(
            kind="regulatory",
            views=views_from_requirements(regulatory.requirements),
            extras={
                requirement.id: _requirement_extra(requirement)
                for requirement in regulatory.requirements
            },
            document_name=regulatory.document_name,
            page_count=regulatory.page_count,
        )

    canonical: CanonicalDocument | None = load_canonical(path)

    if canonical is not None:
        return RuleSource(
            kind="canonical",
            views=views_from_canonical(canonical),
            extras={
                transformation.name: _canonical_extra(canonical, transformation)
                for transformation in canonical.transformations
            },
            document_name=canonical.document,
            page_count=0,
        )

    return RuleSource()


# ---------------------------------------------------------------- comparison


def _report_key(value: str | None) -> str:
    return (value or "").strip().casefold()


def _select_comparison(
    folder: Path,
    report_name: str | None,
    views: list[RuleView],
) -> tuple[dict[str, Any], str | None]:
    stored = meta.read_json(folder / "comparison.json", default=None)

    if isinstance(stored, dict) and isinstance(stored.get("results"), list):
        # No report on the request means "show what was stored". A different
        # explicit report is recomputed for display and only persisted by the
        # validate endpoint.
        if report_name is None or _report_key(stored.get("reportName")) == _report_key(
            report_name
        ):
            return stored, stored.get("validatedAt")

    index = (
        load_index(report_name)
        if report_name and report_name.strip()
        else SystemIndex.empty("Select a report")
    )
    results = compare_rules(views, index, report_name)
    return comparison_payload(report_name, index, results), None


# ---------------------------------------------------------------- reviews


def _by(record: Any) -> str:
    if isinstance(record, dict):
        return str(
            record.get("name")
            or record.get("username")
            or record.get("userId")
            or ""
        )

    return "" if record is None else str(record)


def _decision_maps(
    folder: Path,
) -> tuple[dict[str, dict[str, Any]], dict[str, list[dict[str, Any]]]]:
    latest: dict[str, dict[str, Any]] = {}
    history: dict[str, list[dict[str, Any]]] = {}

    for entry in reviews.read_decisions(folder):
        rule_id = entry.get("ruleId")

        if not isinstance(rule_id, str) or not rule_id:
            continue

        latest[rule_id] = entry
        history.setdefault(rule_id, []).append(entry)

    return latest, history


def _review(entry: dict[str, Any] | None) -> dict[str, Any] | None:
    if not entry:
        return None

    decision = str(entry.get("decision") or "")

    return {
        "status": REVIEW_VIEW.get(decision, decision or None),
        "by": _by(entry.get("by")),
        "comment": entry.get("comment") or None,
        "at": entry.get("at"),
    }


def _audit(entries: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        {
            "at": str(entry.get("at") or ""),
            "by": _by(entry.get("by")),
            "action": REVIEW_LABEL.get(
                str(entry.get("decision") or ""),
                str(entry.get("decision") or ""),
            ),
        }
        for entry in entries
    ]


# ---------------------------------------------------------------- rules


def _rule(
    view: RuleView,
    extra: dict[str, Any],
    comparison: dict[str, Any],
    latest: dict[str, Any] | None,
    history: list[dict[str, Any]],
) -> dict[str, Any]:
    raw_status = str(comparison.get("status") or "unchecked")
    citation = comparison.get("system_citation") or {}
    target = comparison.get("target") or extra.get("target")
    inputs = citation.get("inputs") or extra.get("inputs") or []
    system_formula = citation.get("transformation")
    line_start = view.line_start if view.line_start is not None else extra.get("line_start")
    line_end = view.line_end if view.line_end is not None else extra.get("line_end")
    explanation = str(comparison.get("explanation") or "")

    return {
        "id": view.rule_id,
        "section": str(extra.get("section") or view.requirement_type or ""),
        "status": STATUS_VIEW.get(raw_status, raw_status),
        "comparisonStatus": raw_status,
        "reasonCode": comparison.get("reason_code"),
        "requirement": str(extra.get("requirement") or view.requirement_text or ""),
        "page": view.page or extra.get("page") or 1,
        "lineStart": line_start,
        "lineEnd": line_end if line_end != line_start else None,
        "line": line_start,
        "target": target,
        "systemCitation": (
            {
                "attribute": target,
                "sourceColumns": [str(item) for item in inputs],
            }
            if target
            else None
        ),
        "systemFormula": system_formula,
        "documentFormula": str(
            extra.get("document_formula") or view.expression or ""
        ),
        "explanation": explanation,
        "note": explanation,
        "confidence": view.confidence,
        "sourceQuote": str(view.source_quote or extra.get("source_quote") or ""),
        "quoteUnverified": (
            not view.quote_verified or "quote_unverified" in view.flags
        ),
        "review": _review(latest),
        "audit": _audit(history),
        "candidates": list(comparison.get("candidates") or []),
    }


def _build(
    folder: Path,
    report_name: str | None,
    source: RuleSource | None = None,
    comparison: dict[str, Any] | None = None,
) -> tuple[list[dict[str, Any]], dict[str, Any], str | None]:
    source = source or load_source(folder)

    if comparison is None:
        comparison, checked = _select_comparison(folder, report_name, source.views)
    else:
        checked = comparison.get("validatedAt")

    results = {
        str(result.get("rule_id")): result
        for result in comparison.get("results") or []
        if isinstance(result, dict)
    }
    latest, history = _decision_maps(folder)
    empty_comparison = {
        "status": "unchecked",
        "reason_code": "NOT_COMPARED",
        "explanation": "This rule has not been compared yet.",
    }
    rules = [
        _rule(
            view,
            source.extras.get(view.rule_id, {}),
            results.get(view.rule_id) or empty_comparison,
            latest.get(view.rule_id),
            history.get(view.rule_id, []),
        )
        for view in source.views
    ]

    return rules, comparison, checked


def build_rules(
    folder: str | Path,
    report_name: str | None = None,
    comparison: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    rules, _, _ = _build(Path(folder), report_name, comparison=comparison)
    return rules


# ---------------------------------------------------------------- previews


def _rule_at_line(
    rules: list[dict[str, Any]],
    page: int,
    line: int,
) -> str | None:
    for rule in rules:
        if int(rule.get("page") or 0) != page:
            continue

        start = rule.get("lineStart")

        if start is None:
            continue

        end = rule.get("lineEnd") or start

        if int(start) <= line <= int(end):
            return str(rule.get("id"))

    return None


def _previews(
    folder: Path,
    rules: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], int]:
    pages: list[PageLayout] = read_pages(folder / "pages.json")
    source = folder / "source.pdf"

    if not pages and source.is_file():
        try:
            pages = layout_from_pdf(source)
        except Exception:  # noqa: BLE001 - fall back to text only
            try:
                pages = service.simple_layout(pages_from_pdf(source))
            except Exception:  # noqa: BLE001 - a broken PDF has no preview
                pages = []

    previews: list[dict[str, Any]] = []

    for page in pages:
        lines = [line for line in page.lines if line.text.strip()]
        heading = lines[0].text.strip()[:120] if lines else f"Page {page.page}"
        previews.append(
            {
                "page": page.page,
                "heading": heading,
                "rows": [
                    {
                        "section": "",
                        "text": line.text,
                        "line": line.number,
                        "lineEnd": None,
                        "ruleId": _rule_at_line(rules, page.page, line.number),
                    }
                    for line in lines
                ],
            }
        )

    return previews, len(pages)


# ---------------------------------------------------------------- document


def _uploaded_at(run_id: str, manifest: dict[str, Any]) -> str:
    stored = manifest.get("uploadedAt")

    if stored:
        return str(stored)

    try:
        stamp = run_id.split("-")[0] + run_id.split("-")[1]
        return datetime.strptime(stamp, "%Y%m%d%H%M%S").astimezone().isoformat()
    except (IndexError, ValueError):
        return ""


def _human_size(size: int) -> str:
    if size >= 1024 * 1024:
        return f"{size / (1024 * 1024):.1f} MB"

    return f"{max(size // 1024, 1)} KB"


def _document(
    folder: Path,
    run_id: str,
    manifest: dict[str, Any],
    source: RuleSource,
    previews: list[dict[str, Any]],
    preview_pages: int,
) -> dict[str, Any]:
    source_pdf = folder / "source.pdf"
    size = int(manifest.get("bytes") or 0)

    if not size and source_pdf.is_file():
        size = source_pdf.stat().st_size

    status = str(
        manifest.get("status")
        or ("COMPLETED" if source.kind != "none" else "FAILED")
    )
    page_count = (
        manifest.get("pageCount")
        or source.page_count
        or preview_pages
        or 0
    )

    return {
        "fileName": (
            manifest.get("fileName")
            or manifest.get("documentName")
            or source.document_name
            or "Regulatory document"
        ),
        "fileSize": _human_size(size) if size else "",
        "source": "Uploaded PDF" if source_pdf.is_file() else "Pre-extracted pages",
        "documentType": "Regulatory document",
        "pageCount": int(page_count),
        "status": status,
        "uploadedAt": _uploaded_at(run_id, manifest),
    }


# ---------------------------------------------------------------- public


def run_view(
    run_id: str,
    report_name: str | None = None,
    *,
    user_id: str | None = None,
) -> dict[str, Any]:
    folder, manifest = service.load_run(run_id, user_id)
    source = load_source(folder)
    rules, _, checked = _build(folder, report_name, source=source)
    previews, preview_pages = _previews(folder, rules)

    return {
        "id": run_id,
        "reportName": (
            report_name if report_name is not None else manifest.get("reportName")
        ),
        "document": _document(
            folder,
            run_id,
            manifest,
            source,
            previews,
            preview_pages,
        ),
        "rules": rules,
        "previews": previews,
        "lastCheckedAt": checked,
        "artifacts": service.artifact_list(folder),
    }


def one_rule(
    run_id: str,
    rule_id: str,
    report_name: str | None = None,
    *,
    user_id: str | None = None,
) -> dict[str, Any]:
    folder, _ = service.load_run(run_id, user_id)
    rules = build_rules(folder, report_name)

    for rule in rules:
        if rule.get("id") == rule_id:
            return rule

    raise KeyError(rule_id)


__all__ = [
    "RuleSource",
    "build_rules",
    "load_source",
    "one_rule",
    "run_view",
]
