"""Append-only reviewer decisions for one run.

A decision never edits a rule or a previous decision. The view merges the
latest decision per rule; the audit trail is the full list.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from . import meta

DECISIONS = ("approved", "rejected", "review_required")
FILE = "reviews.json"


def read_decisions(folder: str | Path) -> list[dict[str, Any]]:
    data = meta.read_json(Path(folder) / FILE, default=None)

    if isinstance(data, dict):
        decisions = data.get("decisions")
        return decisions if isinstance(decisions, list) else []

    if isinstance(data, list):
        return data

    return []


def latest(folder: str | Path) -> dict[str, dict[str, Any]]:
    """The most recent decision per rule id."""

    result: dict[str, dict[str, Any]] = {}

    for decision in read_decisions(folder):
        rule_id = decision.get("ruleId")

        if isinstance(rule_id, str) and rule_id:
            result[rule_id] = decision

    return result


def append(
    folder: str | Path,
    *,
    rule_id: str,
    decision: str,
    comment: str = "",
    user: dict[str, str] | None = None,
) -> dict[str, Any]:
    if decision not in DECISIONS:
        raise ValueError(f"decision must be one of {', '.join(DECISIONS)}")

    if not rule_id:
        raise ValueError("rule_id is required")

    path = Path(folder)
    entry = {
        "ruleId": rule_id,
        "decision": decision,
        "comment": (comment or "").strip(),
        "at": meta.utcnow(),
        "by": user or {},
    }

    with meta.run_lock(path):
        decisions = read_decisions(path)
        decisions.append(entry)
        meta.write_json(path / FILE, {"decisions": decisions})

    return entry


__all__ = ["DECISIONS", "append", "latest", "read_decisions"]
