"""The ingestion run shared by the CLI, the background worker and the API.

A run keeps everything it produces in one folder:

* ``source.pdf`` — the uploaded PDF,
* ``pages.json`` — text lines and word boxes per page,
* ``regulatory.jsonld`` — the ATLAS requirement document (LLM parser),
* ``canonical.json`` and ``lineage.nt``/``lineage.jsonld`` — only the rules
  whose target system, table and column are fully known,
* ``comparison.json`` — the last matching result against system metadata,
* ``validation.json`` and ``meta.json``.

Every file is written atomically. Nothing here writes to a database: the
system metadata is read-only.
"""

from __future__ import annotations

import hashlib
import re
import time
from collections.abc import Callable
from datetime import datetime
from io import BytesIO
from pathlib import Path
from typing import Any
from uuid import uuid4

from rdflib import Graph

from . import meta
from .compare import compare_rules, write_comparison
from .diff_store import compare, read_store
from .emit_jsonld import write_jsonld
from .emit_nt import write_nt
from .emit_regulatory import write_regulatory
from .extract import ParseError, Page, pages_from_pdf, parse_pages
from .layout import (
    Line,
    PageLayout,
    layout_from_pdf,
    read_pages,
    render_page_png,
    write_pages,
)
from .requirement import RegulatoryDocument
from .ruleset import (
    load_regulatory,
    views_from_canonical,
    views_from_requirements,
)
from .schema import CanonicalDocument
from .system_store import SystemIndex, load_index
from .validate import check_files


BACKEND_ROOT = Path(__file__).resolve().parents[2]
RUNS_DIR = BACKEND_ROOT / "data" / "pdf_lineage_ingest" / "runs"

RUN_ID = re.compile(r"^\d{8}-\d{6}-[0-9a-f]{8}$")

#: File name -> media type. The API only serves files listed here.
ARTIFACTS = {
    "regulatory.jsonld": "application/ld+json",
    "canonical.json": "application/json",
    "lineage.nt": "application/n-triples",
    "lineage.jsonld": "application/ld+json",
    "validation.json": "application/json",
    "comparison.json": "application/json",
    "store_diff.json": "application/json",
    "pages.json": "application/json",
    "content.json": "application/json",
    "parsing.json": "application/json",
    "source.pdf": "application/pdf",
}

#: Backend status -> status the page understands.
PUBLIC_STATUS = {
    "QUEUED": "PENDING",
    "GENERATING_JSONLD": "GENERATING",
}

_PARSERS: dict[str, Callable[..., CanonicalDocument]] = {}


def new_run_id() -> str:
    return f"{datetime.now():%Y%m%d-%H%M%S}-{uuid4().hex[:8]}"


def run_directory(run_id: str) -> Path:
    if not RUN_ID.fullmatch(run_id):
        raise ValueError(f"not a run id: {run_id!r}")

    return RUNS_DIR / run_id


def default_document_name(file_name: str | None) -> str:
    if not file_name:
        return "Untitled document"

    return re.sub(r"[_\s]+", " ", Path(file_name).stem).strip() or "Untitled document"


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def page_count_from_pdf(data: bytes) -> int | None:
    """The number of pages in ``data``, or ``None`` if the PDF is unreadable."""

    try:
        import pymupdf

        with pymupdf.open(stream=data, filetype="pdf") as pdf:
            return len(pdf)
    except Exception:  # noqa: BLE001 - a broken outline must not stop the upload
        return None


def simple_layout(pages: list[Page]) -> list[PageLayout]:
    """A line-only layout, used when word boxes cannot be extracted."""

    result: list[PageLayout] = []

    for page in pages:
        lines = [
            Line(number=number, text=line.strip())
            for number, line in enumerate(page.text.splitlines(), start=1)
            if line.strip()
        ]
        result.append(PageLayout(page=page.page, lines=lines))

    return result


def artifact_list(folder: str | Path) -> list[str]:
    path = Path(folder)
    return sorted(name for name in ARTIFACTS if (path / name).is_file())


def uploader(user: Any) -> dict[str, str]:
    """The ownership record stored in ``meta.json``."""

    username = getattr(user, "username", "") or ""
    name = getattr(user, "full_name", None) or username
    return {
        "userId": str(getattr(user, "id", "") or ""),
        "username": username,
        "name": name,
    }


def reviewer(user: Any) -> dict[str, str]:
    record = uploader(user)

    if not record["name"]:
        record["name"] = record["userId"]

    return record


# ---------------------------------------------------------------- ownership


def _owner_id(manifest: dict[str, Any]) -> str:
    record = manifest.get("uploader") or {}

    if not isinstance(record, dict):
        return ""

    return str(record.get("userId") or record.get("user_id") or "")


def metadata_visible(manifest: dict[str, Any], user_id: str) -> bool:
    """Owned runs are private; a legacy run without an owner stays reachable."""

    owner = _owner_id(manifest)

    if not owner:
        return True

    return owner == str(user_id)


def load_run(run_id: str, user_id: str | None = None) -> tuple[Path, dict[str, Any]]:
    """Resolve a run folder and enforce ownership for a signed-in user.

    A legacy folder with no ``meta.json`` is unowned and reachable by any
    signed-in user. An owned folder is private to its uploader.
    """

    folder = run_directory(run_id)

    if not folder.is_dir():
        raise FileNotFoundError(run_id)

    manifest = meta.read_meta(folder)

    if user_id is not None and manifest and not metadata_visible(manifest, user_id):
        raise PermissionError(run_id)

    return folder, manifest


def _report_key(value: str | None) -> str:
    return (value or "").strip().casefold()


def run_status(run_id: str, user_id: str | None = None) -> dict[str, Any]:
    folder, manifest = load_run(run_id, user_id)
    status = str(manifest.get("status") or "")

    if not status:
        status = "COMPLETED" if (folder / "canonical.json").is_file() else "FAILED"

    step = manifest.get("step") or status
    error = manifest.get("error") or {}

    if not isinstance(error, dict):
        error = {"message": str(error)}

    failed_step = error.get("step") if status == "FAILED" else None

    return {
        "run_id": run_id,
        "document_id": run_id,
        "status": PUBLIC_STATUS.get(status, status),
        "step": PUBLIC_STATUS.get(str(step), str(step)),
        "failed_step": PUBLIC_STATUS.get(str(failed_step), failed_step),
        "reason": error.get("message") if status == "FAILED" else None,
        "uploaded_at": manifest.get("uploadedAt"),
        "finished_at": manifest.get("finishedAt"),
    }


def list_runs(report_name: str | None, user_id: str) -> list[dict[str, Any]]:
    """Completed and in-progress runs owned by ``user_id`` for one report.

    Legacy folders with no ``meta.json`` have no owner, so they are deliberately
    left out here even though a direct link still opens them.
    """

    wanted = _report_key(report_name)
    rows: list[dict[str, Any]] = []

    for folder, manifest in meta.iter_metas(RUNS_DIR):
        if _owner_id(manifest) != str(user_id):
            continue

        if wanted and _report_key(manifest.get("reportName")) != wanted:
            continue

        status = str(manifest.get("status") or "COMPLETED")
        rows.append(
            {
                "run_id": folder.name,
                "document_id": folder.name,
                "file_name": (
                    manifest.get("fileName")
                    or manifest.get("documentName")
                    or "Regulatory document"
                ),
                "uploaded_at": manifest.get("uploadedAt") or "",
                "status": PUBLIC_STATUS.get(status, status),
                "is_latest": False,
                "report_name": manifest.get("reportName"),
                "page_count": manifest.get("pageCount"),
                "artifacts": artifact_list(folder),
            }
        )

    rows.sort(
        key=lambda item: (str(item.get("uploaded_at") or ""), item["run_id"]),
        reverse=True,
    )

    if rows:
        rows[0]["is_latest"] = True

    return rows


def find_reusable_run(
    data: bytes,
    report_name: str | None,
    user_id: str,
) -> str | None:
    """The newest completed run with the same file, report and owner."""

    digest = sha256_hex(data)
    wanted_report = _report_key(report_name)

    for folder, manifest in meta.iter_metas(RUNS_DIR):
        if str(manifest.get("status") or "") != "COMPLETED":
            continue

        if str(manifest.get("sha256") or "") != digest:
            continue

        if _owner_id(manifest) != str(user_id):
            continue

        if _report_key(manifest.get("reportName")) != wanted_report:
            continue

        return folder.name

    return None


# ---------------------------------------------------------------- creation


def create_run(
    *,
    data: bytes,
    file_name: str | None,
    document_name: str,
    report_name: str | None,
    uploader_record: dict[str, str] | None,
    source: str = "upload",
) -> dict[str, Any]:
    """Create the folder and manifest for an asynchronous run."""

    run_id = new_run_id()
    folder = run_directory(run_id)
    folder.mkdir(parents=True, exist_ok=False)

    meta.write_bytes(folder / "source.pdf", data)
    manifest = meta.new_meta(
        run_id=run_id,
        document_name=document_name,
        file_name=file_name,
        sha256=sha256_hex(data),
        bytes_=len(data),
        page_count=page_count_from_pdf(data),
        report_name=report_name,
        uploader=uploader_record,
        source=source,
    )
    meta.write_json(folder / "meta.json", manifest)
    return manifest


def mark_failed(run_id: str, message: str, *, step: str = "QUEUED") -> None:
    folder = run_directory(run_id)
    meta.update_meta(
        folder,
        status="FAILED",
        finishedAt=meta.utcnow(),
        error={"step": step, "type": "QueueFull", "message": message},
    )


# ---------------------------------------------------------------- parsing


def _parser(name: str) -> Callable[..., CanonicalDocument]:
    if name not in _PARSERS:
        if name == "llm":
            from . import llm_parser

            _PARSERS[name] = llm_parser.parse_with_llm
        elif name == "guide":
            from .plain_guide import parse_plain_guide

            _PARSERS[name] = parse_plain_guide
        elif name == "sql":
            _PARSERS[name] = parse_pages
        else:
            raise ValueError(f"unknown parser: {name!r}")

    return _PARSERS[name]


def _layout_for(data: bytes | None, pages: list[Page]) -> list[PageLayout]:
    if data is not None:
        try:
            return layout_from_pdf(data)
        except Exception:  # noqa: BLE001 - layout is best effort
            pass

    return simple_layout(pages)


def _content_document(layout: list[PageLayout], *, sha256: str | None = None) -> dict[str, Any]:
    """Normalised, coordinate-bearing parse output for highlighting/debugging."""

    return {
        "version": "1.0",
        "parser": {"name": "pymupdf"},
        "sha256": sha256,
        "pageCount": len(layout),
        "pages": [
            {
                "page": page.page,
                "width": page.width,
                "height": page.height,
                "source": "text",
                "lines": [line.model_dump(mode="json") for line in page.lines],
                "words": [word.model_dump(mode="json") for word in page.words],
            }
            for page in layout
        ],
    }


def parsing_report(layout: list[PageLayout], *, sha256: str | None = None) -> dict[str, Any]:
    return {
        "parser": "pymupdf",
        "sha256": sha256,
        "pageCount": len(layout),
        "pages": [
            {
                "page": page.page,
                "width": page.width,
                "height": page.height,
                "lineCount": len(page.lines),
                "wordCount": len(page.words),
                "hasText": bool(page.text.strip()),
            }
            for page in layout
        ],
    }


def _store_diff(folder: Path, nt_path: Path) -> dict[str, Any] | None:
    try:
        return compare(read_store(), Graph().parse(str(nt_path), format="nt"))
    except Exception as exc:  # noqa: BLE001 - the store is optional
        meta.write_json(
            folder / "store_diff.json",
            {"ok": False, "error": f"{type(exc).__name__}: {exc}"},
        )
        return None


def process_run(
    run_id: str,
    *,
    report_name: str | None = None,
    revision: str | None = None,
    parser: str = "llm",
    check_store: bool = False,
) -> dict[str, Any]:
    """Parse, extract, write and compare one run in the background.

    The manifest's status is the only progress signal the page polls. Every
    failure is recorded on the manifest and re-raised for the job log.
    """

    folder, manifest = load_run(run_id)
    report_name = report_name if report_name is not None else manifest.get("reportName")
    document_name = manifest.get("documentName") or default_document_name(
        manifest.get("fileName")
    )
    source = folder / "source.pdf"
    started_at = time.perf_counter()
    timings: dict[str, float] = {}

    if not source.is_file():
        raise FileNotFoundError(f"run {run_id} has no source PDF")

    data = source.read_bytes()

    try:
        meta.transition(folder, "PARSING", started=True)
        pages = pages_from_pdf(BytesIO(data))
        timings["parsing"] = round(time.perf_counter() - started_at, 3)
        meta.update_meta(folder, pageCount=max(len(pages), 1))

        meta.transition(folder, "EXTRACTING")
        extract_started = time.perf_counter()
        layout = _layout_for(data, pages)
        write_pages(layout, folder / "pages.json")
        meta.write_json(
            folder / "content.json",
            _content_document(layout, sha256=str(manifest.get("sha256") or sha256_hex(data))),
        )
        meta.write_json(
            folder / "parsing.json",
            parsing_report(layout, sha256=str(manifest.get("sha256") or sha256_hex(data))),
        )

        regulatory: RegulatoryDocument | None = None

        if parser == "llm":
            from . import llm_parser

            regulatory = llm_parser.build_regulatory(
                pages,
                document=document_name,
                document_id=run_id,
                document_hash=str(manifest.get("sha256") or sha256_hex(data)),
                report_name=report_name,
                layout=layout,
            )
            write_regulatory(regulatory, folder / "regulatory.jsonld")
            canonical = llm_parser.to_canonical(
                regulatory,
                document=document_name,
                revision=revision,
            )
            views = views_from_requirements(regulatory.requirements)
            extra = {
                "model": regulatory.extraction.model,
                "promptVersion": regulatory.extraction.prompt_version,
                "parserVersion": regulatory.extraction.parser_version,
                "schemaVersion": regulatory.schema_version,
                "pageCount": regulatory.page_count,
            }
        else:
            canonical = _parser(parser)(pages, document=document_name, revision=revision)
            views = views_from_canonical(canonical)
            extra = {"parserVersion": f"{parser}-1.0", "schemaVersion": "1.0"}

        timings["extracting"] = round(time.perf_counter() - extract_started, 3)

        meta.transition(folder, "GENERATING_JSONLD")
        generate_started = time.perf_counter()
        meta.write_json(folder / "canonical.json", canonical.model_dump(mode="json"))
        nt_path = write_nt(canonical, folder / "lineage.nt")
        jsonld_path = write_jsonld(canonical, folder / "lineage.jsonld")
        validation = check_files(canonical, nt_path, jsonld_path)
        meta.write_json(folder / "validation.json", validation)

        if check_store:
            diff = _store_diff(folder, nt_path)

            if diff is not None:
                meta.write_json(folder / "store_diff.json", diff)

        timings["generating"] = round(time.perf_counter() - generate_started, 3)

        meta.transition(folder, "MATCHING")
        match_started = time.perf_counter()
        index = (
            load_index(report_name)
            if report_name and report_name.strip()
            else SystemIndex.empty("Select a report")
        )
        results = compare_rules(views, index, report_name)
        comparison = write_comparison(folder, report_name, index, results)
        timings["matching"] = round(time.perf_counter() - match_started, 3)
        timings["total"] = round(time.perf_counter() - started_at, 3)

        meta.update_meta(
            folder,
            **{
                **extra,
                "documentId": run_id,
                "status": "COMPLETED",
                "step": "COMPLETED",
                "finishedAt": meta.utcnow(),
                "lastCheckedAt": comparison.get("validatedAt"),
                "timings": timings,
            },
        )

        return {
            "run_id": run_id,
            "document_id": run_id,
            "status": "COMPLETED",
            "validation": validation,
            "comparison": comparison,
            "artifacts": artifact_list(folder),
        }
    except Exception as exc:
        current = meta.read_meta(folder)
        meta.update_meta(
            folder,
            status="FAILED",
            finishedAt=meta.utcnow(),
            timings={**timings, "total": round(time.perf_counter() - started_at, 3)},
            error={
                "step": current.get("step") or "PARSING",
                "type": type(exc).__name__,
                "message": str(exc),
            },
        )
        raise


# ---------------------------------------------------------------- validation


def validate_run(
    run_id: str,
    report_name: str | None,
    user_id: str | None = None,
) -> tuple[Path, dict[str, Any]]:
    """Re-run matching for a completed run and persist ``comparison.json``."""

    folder, manifest = load_run(run_id, user_id)
    status = str(manifest.get("status") or "")

    if status and status != "COMPLETED":
        raise ValueError("the run has not finished")

    regulatory = load_regulatory(folder)

    if regulatory is not None:
        views = views_from_requirements(regulatory.requirements)
    else:
        from .ruleset import load_canonical

        canonical = load_canonical(folder)

        if canonical is None:
            raise FileNotFoundError(run_id)

        views = views_from_canonical(canonical)

    index = (
        load_index(report_name)
        if report_name and report_name.strip()
        else SystemIndex.empty("Select a report")
    )
    results = compare_rules(views, index, report_name)
    comparison = write_comparison(folder, report_name, index, results)
    meta.update_meta(folder, lastCheckedAt=comparison.get("validatedAt"))
    return folder, comparison


# ---------------------------------------------------------------- legacy sync


def ingest_pages(
    pages: list[Page],
    *,
    document: str,
    revision: str | None,
    run_dir: Path,
    check_store: bool,
    source_pdf: bytes | None = None,
    parser: Callable[..., CanonicalDocument] = parse_pages,
    meta_fields: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Parse, write, validate and (optionally) compare one document synchronously.

    ``parser`` turns the pages into the canonical model; the default reads the
    technical SQL document, and ``plain_guide.parse_plain_guide`` reads the
    complete plain-language guide. Parsing happens before the directory is
    created, so a rejected document leaves nothing behind. A store that cannot
    be reached does not fail the run; the reason is returned as ``store_error``.
    """

    doc: CanonicalDocument = parser(pages, document=document, revision=revision)

    run_dir.mkdir(parents=True, exist_ok=True)

    if source_pdf is not None:
        meta.write_bytes(run_dir / "source.pdf", source_pdf)

    meta.write_json(run_dir / "canonical.json", doc.model_dump(mode="json"))
    nt_path = write_nt(doc, run_dir / "lineage.nt")
    jsonld_path = write_jsonld(doc, run_dir / "lineage.jsonld")
    layout = simple_layout(pages)
    write_pages(layout, run_dir / "pages.json")
    meta.write_json(
        run_dir / "content.json",
        _content_document(layout, sha256=sha256_hex(source_pdf) if source_pdf else None),
    )
    meta.write_json(run_dir / "parsing.json", parsing_report(layout))

    validation = check_files(doc, nt_path, jsonld_path)
    meta.write_json(run_dir / "validation.json", validation)

    result: dict[str, Any] = {
        "run_id": run_dir.name,
        "output_dir": str(run_dir.resolve()),
        "document": document,
        "revision": revision,
        "validation": validation,
        "store_diff": None,
        "store_error": None,
    }

    if check_store:
        try:
            report = compare(read_store(), Graph().parse(str(nt_path), format="nt"))
        except Exception as exc:  # noqa: BLE001 - the store is optional
            result["store_error"] = str(exc)
        else:
            result["store_diff"] = report
            meta.write_json(run_dir / "store_diff.json", report)

    result["artifacts"] = artifact_list(run_dir)

    if meta_fields is not None:
        fields = dict(meta_fields)
        manifest = meta.new_meta(
            run_id=run_dir.name,
            document_name=fields.pop("documentName", document),
            file_name=fields.pop("fileName", None),
            sha256=fields.pop("sha256", None),
            bytes_=fields.pop("bytes", None),
            page_count=fields.pop("pageCount", len(pages)),
            report_name=fields.pop("reportName", None),
            uploader=fields.pop("uploader", None),
            source=fields.pop("source", "pages"),
        )
        manifest.update(fields)
        manifest.update(
            status="COMPLETED",
            step="COMPLETED",
            finishedAt=meta.utcnow(),
            documentId=run_dir.name,
        )
        meta.write_json(run_dir / "meta.json", manifest)

    return result


__all__ = [
    "ARTIFACTS",
    "PUBLIC_STATUS",
    "RUNS_DIR",
    "artifact_list",
    "create_run",
    "default_document_name",
    "find_reusable_run",
    "ingest_pages",
    "list_runs",
    "load_run",
    "mark_failed",
    "metadata_visible",
    "new_run_id",
    "page_count_from_pdf",
    "process_run",
    "reviewer",
    "run_directory",
    "run_status",
    "sha256_hex",
    "simple_layout",
    "uploader",
    "validate_run",
]
