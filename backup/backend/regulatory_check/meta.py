"""Run manifest, atomic JSON files and the per-run lock.

Every write goes to a temporary file in the same folder and is then moved
into place with :func:`os.replace`, so a status file is never read half
written. A process-wide lock per run serialises the writer (the background
job) and the readers (status, view, review).
"""

from __future__ import annotations

import json
import os
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

STATUSES = (
    "QUEUED",
    "PARSING",
    "EXTRACTING",
    "GENERATING_JSONLD",
    "MATCHING",
    "COMPLETED",
    "FAILED",
)

#: Statuses that mean the job is still running (or waiting to run).
IN_PROGRESS = STATUSES[:5]

_LOCK_GUARD = threading.Lock()
_LOCKS: dict[str, threading.RLock] = {}


def utcnow() -> str:
    """An ISO-8601 timestamp in UTC."""

    return datetime.now(timezone.utc).isoformat()


def _lock_for(folder: Path) -> threading.RLock:
    key = str(folder.resolve())

    with _LOCK_GUARD:
        lock = _LOCKS.get(key)

        if lock is None:
            lock = threading.RLock()
            _LOCKS[key] = lock

        return lock


@contextmanager
def run_lock(folder: Path) -> Iterator[None]:
    """Serialise reads and writes for one run folder in this process."""

    lock = _lock_for(folder)
    lock.acquire()

    try:
        yield
    finally:
        lock.release()


def read_json(path: str | Path, default: Any = None) -> Any:
    target = Path(path)

    try:
        return json.loads(target.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def write_json(path: str | Path, data: Any) -> Path:
    """Write JSON atomically (temporary file, then ``os.replace``)."""

    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_name(f".{target.name}.{uuid4().hex}.tmp")
    temporary.write_text(
        json.dumps(data, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    os.replace(temporary, target)
    return target


def write_text(path: str | Path, text: str) -> Path:
    """Write text atomically."""

    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_name(f".{target.name}.{uuid4().hex}.tmp")
    temporary.write_text(text, encoding="utf-8")
    os.replace(temporary, target)
    return target


def write_bytes(path: str | Path, data: bytes) -> Path:
    """Write binary data atomically."""

    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_name(f".{target.name}.{uuid4().hex}.tmp")
    temporary.write_bytes(data)
    os.replace(temporary, target)
    return target


def read_meta(folder: str | Path) -> dict[str, Any]:
    data = read_json(Path(folder) / "meta.json", default=None)
    return data if isinstance(data, dict) else {}


def new_meta(
    *,
    run_id: str,
    document_name: str,
    file_name: str | None,
    sha256: str | None,
    bytes_: int | None,
    page_count: int | None,
    report_name: str | None,
    uploader: dict[str, str] | None,
    source: str,
) -> dict[str, Any]:
    return {
        "documentId": run_id,
        "documentName": document_name,
        "fileName": file_name,
        "sha256": sha256,
        "bytes": bytes_,
        "pageCount": page_count,
        "reportName": report_name,
        "uploader": uploader,
        "uploadedAt": utcnow(),
        "status": "QUEUED",
        "step": None,
        "startedAt": None,
        "finishedAt": None,
        "error": None,
        "timings": {},
        "source": source,
        "model": None,
        "promptVersion": None,
        "parserVersion": None,
        "schemaVersion": None,
    }


def update_meta(folder: str | Path, **fields: Any) -> dict[str, Any]:
    """Merge fields into ``meta.json`` under the run lock."""

    path = Path(folder)

    with run_lock(path):
        meta = read_meta(path)
        meta.update(fields)
        write_json(path / "meta.json", meta)
        return meta


def transition(
    folder: str | Path,
    status: str,
    *,
    step: str | None = None,
    started: bool = False,
    finished: bool = False,
    **extra: Any,
) -> dict[str, Any]:
    """Move a run to ``status`` and stamp the matching timestamp."""

    if status not in STATUSES:
        raise ValueError(f"unknown status: {status!r}")

    fields: dict[str, Any] = {
        "status": status,
        "step": step or status,
        **extra,
    }

    if started:
        fields["startedAt"] = utcnow()

    if finished:
        fields["finishedAt"] = utcnow()

    return update_meta(folder, **fields)


def iter_metas(root: str | Path) -> Iterator[tuple[Path, dict[str, Any]]]:
    """Yield ``(run_folder, meta)`` for runs that have a manifest."""

    base = Path(root)

    if not base.is_dir():
        return

    for folder in sorted(base.iterdir(), reverse=True):
        if not folder.is_dir():
            continue

        meta = read_meta(folder)

        if meta:
            yield folder, meta


def sweep_interrupted(root: str | Path) -> list[str]:
    """Mark runs left in progress by a previous process as interrupted.

    A background thread cannot survive a restart. Without this sweep a run
    stays ``EXTRACTING`` forever and the page polls for ever.
    """

    swept: list[str] = []

    for folder, meta in iter_metas(root):
        status = meta.get("status")

        if status not in IN_PROGRESS:
            continue

        update_meta(
            folder,
            status="FAILED",
            step=meta.get("step") or status,
            finishedAt=utcnow(),
            error={
                "step": meta.get("step") or status,
                "message": "The server restarted before the run finished.",
            },
        )
        swept.append(folder.name)

    return swept


__all__ = [
    "IN_PROGRESS",
    "STATUSES",
    "iter_metas",
    "new_meta",
    "read_json",
    "read_meta",
    "run_lock",
    "sweep_interrupted",
    "transition",
    "update_meta",
    "utcnow",
    "write_json",
    "write_text",
]
