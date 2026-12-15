"""A small bounded executor for ingestion runs.

A PDF extraction calls an LLM and can take minutes. Running it in the request
would block a worker and time out the browser, so the upload returns as soon
as the run folder exists and the actual work happens here.

The pool is deliberately small: the LLM quota, the PDF parser and the file
system are shared, and an unbounded queue would only turn overload into a
memory leak. Callers receive :class:`QueueFull` and can retry.
"""

from __future__ import annotations

import logging
import os
import threading
from collections import Counter
from concurrent.futures import Future, ThreadPoolExecutor
from pathlib import Path
from typing import Any, Callable

from . import meta


logger = logging.getLogger(__name__)


def _integer(name: str, default: int, minimum: int = 1) -> int:
    try:
        value = int(os.getenv(name, str(default)))
    except (TypeError, ValueError):
        return default

    return max(minimum, value)


MAX_WORKERS = _integer("REGULATORY_CHECK_WORKERS", 2)
MAX_TOTAL = _integer("REGULATORY_CHECK_MAX_JOBS", 16)
MAX_PER_USER = _integer("REGULATORY_CHECK_MAX_JOBS_PER_USER", 3)

_lock = threading.Lock()
_executor = ThreadPoolExecutor(
    max_workers=MAX_WORKERS,
    thread_name_prefix="regulatory-check",
)
_pending = 0
_by_user: Counter[str] = Counter()


class QueueFull(RuntimeError):
    """The worker pool is at its job or per-user limit."""


def _run(
    run_id: str,
    func: Callable[..., Any],
    args: tuple[Any, ...],
    kwargs: dict[str, Any],
    user_key: str,
) -> Any:
    global _pending

    try:
        return func(*args, **kwargs)
    except Exception:  # noqa: BLE001 - the manifest carries the failure
        logger.exception("regulatory-check run %s failed", run_id)
        raise
    finally:
        with _lock:
            _pending = max(0, _pending - 1)
            _by_user[user_key] -= 1

            if _by_user[user_key] <= 0:
                _by_user.pop(user_key, None)


def submit(
    run_id: str,
    func: Callable[..., Any],
    /,
    *args: Any,
    user_id: str | None = None,
    **kwargs: Any,
) -> Future:
    """Queue ``func`` and return its future, or raise :class:`QueueFull`."""

    global _pending
    user_key = str(user_id or "")

    with _lock:
        if _pending >= MAX_TOTAL:
            raise QueueFull(
                f"The processing queue is full ({MAX_TOTAL} jobs). Try again shortly."
            )

        if _by_user[user_key] >= MAX_PER_USER:
            raise QueueFull(
                "You already have "
                f"{MAX_PER_USER} documents being processed. Try again when one finishes."
            )

        _pending += 1
        _by_user[user_key] += 1

    try:
        future = _executor.submit(_run, run_id, func, args, kwargs, user_key)
    except Exception:
        with _lock:
            _pending = max(0, _pending - 1)
            _by_user[user_key] -= 1

            if _by_user[user_key] <= 0:
                _by_user.pop(user_key, None)

        raise

    return future


def sweep(root: str | Path) -> list[str]:
    """Mark runs left ``QUEUED``/running by a previous process as failed."""

    swept = meta.sweep_interrupted(root)

    if swept:
        logger.warning(
            "marked %d interrupted regulatory-check run(s) as failed: %s",
            len(swept),
            ", ".join(swept),
        )

    return swept


def pending() -> int:
    with _lock:
        return _pending


def shutdown(wait: bool = False) -> None:
    _executor.shutdown(wait=wait, cancel_futures=True)


__all__ = [
    "MAX_PER_USER",
    "MAX_TOTAL",
    "MAX_WORKERS",
    "QueueFull",
    "pending",
    "shutdown",
    "submit",
    "sweep",
]
