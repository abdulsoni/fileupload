"""HTTP API for regulatory-document ingestion and matching.

The page uploads a PDF, polls a run, reads the rules and stores review
decisions. Ingestion writes files only, never a database. Matching reads the
system metadata from Neo4j (or its configured store) and is read-only.

The long LLM extraction happens in :mod:`modules.regulatory_check.jobs`; the
upload returns the run id immediately. The ``sql`` and ``guide`` parsers keep
their original synchronous response.
"""

from __future__ import annotations

import logging
from io import BytesIO
from typing import Any, Literal

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, Field

from modules.users.dependencies import current_user
from modules.users.model import User

from . import jobs, meta, plain_guide, reviews, run_view, service
from .extract import ParseError, pages_from_pdf, parse_pages
from .schema import Page


logger = logging.getLogger(__name__)

PARSERS = {
    "sql": parse_pages,
    "guide": plain_guide.parse_plain_guide,
}

router = APIRouter(
    prefix="/pdf-lineage",
    tags=["PDF Lineage Ingestion"],
)
alias_router = APIRouter(
    prefix="/regulatory-check/documents",
    tags=["Regulatory Check"],
)

MAX_PDF_BYTES = 20 * 1024 * 1024


class PagesIngestRequest(BaseModel):
    """Pre-extracted page text. Use this to test without a PDF file."""

    document: str = Field(
        ...,
        min_length=1,
        examples=["Demo document"],
    )
    revision: str | None = Field(
        None,
        examples=["demo-1"],
    )
    report_name: str | None = Field(
        None,
        examples=["Retail Credit Risk"],
    )
    pages: list[Page] = Field(
        ...,
        min_length=1,
        examples=[
            [
                {
                    "page": 1,
                    "text": (
                        "Database: fx_rate.db\n"
                        "Table: fx_rate\n"
                        "Direct mappings: currency, fx_rate;\n"
                        "Database: adj.db\n"
                        "Table: adj\n"
                        "INNER JOIN fx_rate.currency = adj.currency; "
                        "adjusted_local = fx_rate * 2"
                    ),
                }
            ]
        ],
    )
    check_store: bool = Field(
        False,
        description="Compare with the regulatory store (read-only).",
    )


class IngestResponse(BaseModel):
    run_id: str
    output_dir: str = Field(
        ...,
        description="Absolute folder holding this run's files (lineage.nt, lineage.jsonld, ...).",
    )
    document: str
    revision: str | None
    validation: dict[str, Any]
    store_diff: dict[str, Any] | None = None
    store_error: str | None = Field(
        None,
        description="Why the store comparison did not run. The files are still written.",
    )
    artifacts: list[str]


class RunSummary(BaseModel):
    run_id: str
    document_id: str | None = None
    file_name: str
    uploaded_at: str
    status: str
    is_latest: bool = False
    report_name: str | None = None
    page_count: int | None = None
    artifacts: list[str] = Field(default_factory=list)


class RunStatusResponse(BaseModel):
    run_id: str
    document_id: str
    status: str
    step: str | None = None
    failed_step: str | None = None
    reason: str | None = None
    uploaded_at: str | None = None
    finished_at: str | None = None


class RuleReviewRequest(BaseModel):
    action: Literal["approve", "reject", "request_review"]
    comment: str = ""


def _not_found() -> HTTPException:
    return HTTPException(status_code=404, detail="Unknown run.")


def _load(run_id: str, user: User):
    try:
        return service.load_run(run_id, str(user.id))
    except (ValueError, FileNotFoundError) as exc:
        raise _not_found() from exc
    except PermissionError as exc:
        raise _not_found() from exc


def _meta_fields(
    *,
    data: bytes | None,
    file_name: str | None,
    document_name: str,
    report_name: str | None,
    user: User,
    source: str,
    page_count: int,
) -> dict[str, Any]:
    return {
        "documentName": document_name,
        "fileName": file_name,
        "sha256": service.sha256_hex(data) if data is not None else None,
        "bytes": len(data) if data is not None else None,
        "pageCount": page_count,
        "reportName": report_name,
        "uploader": service.uploader(user),
        "source": source,
    }


def _sync_ingest(
    *,
    pages: list[Any],
    document_name: str,
    revision: str | None,
    report_name: str | None,
    check_store: bool,
    user: User,
    parser: str,
    source_pdf: bytes | None = None,
    file_name: str | None = None,
) -> dict[str, Any]:
    run_dir = service.RUNS_DIR / service.new_run_id()

    try:
        return service.ingest_pages(
            pages,
            document=document_name,
            revision=revision,
            run_dir=run_dir,
            check_store=check_store,
            source_pdf=source_pdf,
            parser=PARSERS[parser],
            meta_fields=_meta_fields(
                data=source_pdf,
                file_name=file_name,
                document_name=document_name,
                report_name=report_name,
                user=user,
                source="upload" if source_pdf is not None else "pages",
                page_count=len(pages),
            ),
        )
    except ParseError as exc:
        raise HTTPException(
            status_code=422,
            detail=f"Cannot read the lineage: {exc}",
        ) from exc
    except Exception as exc:  # noqa: BLE001 - report the parser failure
        logger.exception("PDF lineage ingest failed (parser=%s)", parser)
        raise HTTPException(
            status_code=502,
            detail=f"The {parser} parser failed: {type(exc).__name__}: {exc}",
        ) from exc


@router.post(
    "/ingest",
    summary="Upload a regulatory PDF",
    description=(
        "With ``parser=llm`` (the Regulatory Check page) the PDF is stored and "
        "processed in the background: the response is the run id to poll. The "
        "legacy ``sql``/``guide`` parsers still return the completed run."
    ),
)
@alias_router.post(
    "/ingest",
    summary="Upload a regulatory PDF (alias)",
    include_in_schema=True,
)
def ingest_pdf(
    pdf: UploadFile = File(..., description="The PDF to ingest (max 20 MB)."),
    document: str | None = Form(
        None,
        description="Document name. Defaults to the file name.",
    ),
    revision: str | None = Form(
        None,
        description="Revision label. Adds a Version node.",
    ),
    report_name: str | None = Form(
        None,
        description="Report this document belongs to. Never guessed from the file name.",
    ),
    check_store: bool = Form(
        False,
        description="Compare with the regulatory store (read-only, legacy parsers).",
    ),
    parser: str = Form(
        "sql",
        description=(
            "llm (any plain-English PDF, background), sql (technical SQL "
            "document) or guide (plain-language guide, fixed patterns)."
        ),
    ),
    user: User = Depends(current_user),
):
    if parser not in {"sql", "guide", "llm"}:
        raise HTTPException(status_code=400, detail="parser must be sql, guide or llm.")

    data = pdf.file.read(MAX_PDF_BYTES + 1)

    if len(data) > MAX_PDF_BYTES:
        raise HTTPException(status_code=413, detail="The PDF is larger than 20 MB.")

    if not data:
        raise HTTPException(status_code=400, detail="The uploaded file is empty.")

    if not data.startswith(b"%PDF"):
        raise HTTPException(status_code=415, detail="The file is not a PDF.")

    file_name = pdf.filename or "document.pdf"
    document_name = (document or "").strip() or service.default_document_name(
        file_name
    )

    if parser == "llm":
        reused = service.find_reusable_run(data, report_name, str(user.id))

        if reused is not None:
            status = service.run_status(reused, str(user.id))
            return {
                "run_id": reused,
                "document_id": reused,
                "status": status["status"],
                "reused": True,
                "artifacts": service.artifact_list(service.run_directory(reused)),
            }

        manifest = service.create_run(
            data=data,
            file_name=file_name,
            document_name=document_name,
            report_name=report_name,
            uploader_record=service.uploader(user),
            source="upload",
        )
        run_id = str(manifest["documentId"])

        try:
            jobs.submit(
                run_id,
                service.process_run,
                run_id,
                report_name=report_name,
                revision=revision,
                parser="llm",
                check_store=check_store,
                user_id=str(user.id),
            )
        except jobs.QueueFull as exc:
            service.mark_failed(run_id, str(exc))
            raise HTTPException(status_code=429, detail=str(exc)) from exc

        return {
            "run_id": run_id,
            "document_id": run_id,
            "status": "PENDING",
            "reused": False,
            "artifacts": [],
        }

    try:
        pages = pages_from_pdf(BytesIO(data))
    except Exception as exc:  # noqa: BLE001 - a malformed upload
        raise HTTPException(
            status_code=422,
            detail=f"The PDF could not be read: {type(exc).__name__}",
        ) from exc

    return _sync_ingest(
        pages=pages,
        document_name=document_name,
        revision=revision,
        report_name=report_name,
        check_store=check_store,
        user=user,
        parser=parser,
        source_pdf=data,
        file_name=file_name,
    )


@router.post(
    "/ingest/pages",
    response_model=IngestResponse,
    summary="Ingest pre-extracted page text (JSON)",
    description=(
        "Same pipeline as /ingest, starting from page text instead of a PDF. "
        "Use it to test the parser from Swagger without uploading a file."
    ),
)
@alias_router.post(
    "/ingest/pages",
    response_model=IngestResponse,
    summary="Ingest pre-extracted page text (alias)",
)
def ingest_pages_json(
    body: PagesIngestRequest,
    user: User = Depends(current_user),
):
    try:
        pages = list(body.pages)
    except Exception as exc:  # noqa: BLE001 - validate the page shape
        raise HTTPException(status_code=422, detail=f"Invalid page: {exc}") from exc

    return _sync_ingest(
        pages=pages,
        document_name=body.document,
        revision=body.revision,
        report_name=body.report_name,
        check_store=body.check_store,
        user=user,
        parser="sql",
    )


@router.get(
    "/runs",
    response_model=list[RunSummary],
    summary="List the signed-in user's runs for a report, newest first",
)
@alias_router.get(
    "/runs",
    response_model=list[RunSummary],
    summary="List runs (alias)",
)
def list_runs(
    report_name: str | None = None,
    user: User = Depends(current_user),
):
    return [
        RunSummary(**row)
        for row in service.list_runs(report_name, str(user.id))
    ]


@router.get(
    "/runs/{run_id}",
    summary="Validation and store comparison for one run (legacy)",
)
@alias_router.get(
    "/runs/{run_id}",
    summary="Validation and store comparison for one run (alias)",
)
def run_summary(run_id: str, user: User = Depends(current_user)):
    folder, _ = _load(run_id, user)

    return {
        "run_id": run_id,
        "document_id": run_id,
        "validation": meta.read_json(folder / "validation.json", default=None),
        "store_diff": meta.read_json(folder / "store_diff.json", default=None),
        "artifacts": service.artifact_list(folder),
    }


@router.get(
    "/runs/{run_id}/status",
    response_model=RunStatusResponse,
    summary="Poll one run's processing status",
)
@alias_router.get(
    "/runs/{run_id}/status",
    response_model=RunStatusResponse,
    summary="Poll one run's processing status (alias)",
)
def run_status(run_id: str, user: User = Depends(current_user)):
    try:
        return service.run_status(run_id, str(user.id))
    except (ValueError, FileNotFoundError, PermissionError) as exc:
        raise _not_found() from exc


@router.get(
    "/runs/{run_id}/view",
    summary="Regulatory Check page data for one run",
    description=(
        "Rules with status against the system metadata in Neo4j, reviewer "
        "decisions, and page previews. Additive fields: comparisonStatus, "
        "reasonCode, candidates, artifacts."
    ),
)
@alias_router.get(
    "/runs/{run_id}/view",
    summary="Regulatory Check page data for one run (alias)",
)
def run_page_view(
    run_id: str,
    report_name: str | None = None,
    user: User = Depends(current_user),
):
    try:
        return run_view.run_view(
            run_id,
            report_name,
            user_id=str(user.id),
        )
    except (ValueError, FileNotFoundError, PermissionError) as exc:
        raise _not_found() from exc


@router.post(
    "/runs/{run_id}/validate",
    summary="Re-run matching against the selected report",
)
@alias_router.post(
    "/runs/{run_id}/validate",
    summary="Re-run matching against the selected report (alias)",
)
def validate_run(
    run_id: str,
    report_name: str | None = None,
    user: User = Depends(current_user),
):
    try:
        folder, comparison = service.validate_run(
            run_id,
            report_name,
            str(user.id),
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=409,
            detail=f"This run cannot be validated yet: {exc}",
        ) from exc
    except (FileNotFoundError, PermissionError) as exc:
        raise _not_found() from exc

    return {
        "run_id": run_id,
        "document_id": run_id,
        "last_checked_at": comparison.get("validatedAt"),
        "rules": run_view.build_rules(folder, report_name, comparison=comparison),
    }


@router.post(
    "/runs/{run_id}/rules/{rule_id}/review",
    summary="Store one reviewer decision for a rule",
)
@alias_router.post(
    "/runs/{run_id}/rules/{rule_id}/review",
    summary="Store one reviewer decision for a rule (alias)",
)
def review_rule(
    run_id: str,
    rule_id: str,
    body: RuleReviewRequest,
    user: User = Depends(current_user),
):
    folder, _ = _load(run_id, user)
    known = {rule["id"] for rule in run_view.build_rules(folder)}

    if rule_id not in known:
        raise HTTPException(status_code=404, detail="Unknown rule.")

    decision = {
        "approve": "approved",
        "reject": "rejected",
        "request_review": "review_required",
    }[body.action]

    try:
        reviews.append(
            folder,
            rule_id=rule_id,
            decision=decision,
            comment=body.comment,
            user=service.reviewer(user),
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    try:
        rule = run_view.one_rule(
            run_id,
            rule_id,
            user_id=str(user.id),
        )
    except (ValueError, FileNotFoundError, PermissionError, KeyError) as exc:
        raise _not_found() from exc

    return {"rule": rule}


@router.get(
    "/capabilities",
    summary="Parser capabilities",
)
@alias_router.get(
    "/capabilities",
    summary="Parser capabilities (alias)",
)
def capabilities():
    try:
        import pymupdf

        version = getattr(pymupdf, "version", None)
        version = version[0] if isinstance(version, tuple) else str(version)
    except Exception:
        version = None

    return {
        "parser": "pymupdf",
        "pymupdf": version,
        "supports": {
            "textExtraction": True,
            "wordBoxes": True,
            "lineBoxes": True,
            "pageImage": True,
            "ocr": False,
        },
    }


@router.get(
    "/runs/{run_id}/content",
    summary="Parsed page content with coordinates (for highlighting)",
)
@alias_router.get(
    "/runs/{run_id}/content",
    summary="Parsed page content with coordinates (alias)",
)
def run_content(run_id: str, user: User = Depends(current_user)):
    folder, _ = _load(run_id, user)
    content = meta.read_json(folder / "content.json", default=None)
    if content is None:
        pages = service.read_pages(folder / "pages.json")
        content = service._content_document(pages)
    return content


@router.get(
    "/runs/{run_id}/pages/{page}/image",
    summary="Render a PDF page as PNG (for highlight overlay)",
)
@alias_router.get(
    "/runs/{run_id}/pages/{page}/image",
    summary="Render a PDF page as PNG (alias)",
)
def run_page_image(
    run_id: str,
    page: int,
    dpi: int = Query(144, ge=72, le=300),
    user: User = Depends(current_user),
):
    folder, _ = _load(run_id, user)
    source = folder / "source.pdf"
    if not source.is_file():
        raise HTTPException(status_code=404, detail="This run has no source PDF.")
    try:
        png = service.render_page_png(source, page, dpi=dpi)
    except IndexError as exc:
        raise HTTPException(status_code=404, detail="Unknown page.") from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return Response(content=png, media_type="image/png")


@router.get(
    "/runs/{run_id}/artifacts/{artifact}",
    summary="Download one artifact of a run",
    description=(
        "Artifacts: regulatory.jsonld, canonical.json, lineage.nt, "
        "lineage.jsonld, validation.json, comparison.json, store_diff.json, "
        "pages.json, content.json, parsing.json, source.pdf."
    ),
)
@alias_router.get(
    "/runs/{run_id}/artifacts/{artifact}",
    summary="Download one artifact (alias)",
)
def download_artifact(
    run_id: str,
    artifact: str,
    user: User = Depends(current_user),
):
    folder, _ = _load(run_id, user)

    if artifact not in service.ARTIFACTS:
        raise HTTPException(status_code=404, detail="Unknown artifact.")

    path = folder / artifact

    if not path.is_file():
        raise HTTPException(
            status_code=404,
            detail="That artifact was not produced for this run.",
        )

    return FileResponse(
        path,
        media_type=service.ARTIFACTS[artifact],
        filename=artifact,
    )


__all__ = ["PARSERS", "alias_router", "router"]
