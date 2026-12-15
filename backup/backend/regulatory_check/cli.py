"""Command line: PDF (or pre-extracted pages) → canonical JSON → .nt and JSON-LD.

This phase never writes to a database. ``--check-store`` only reads the
regulatory store (``MATCH`` queries) to report what would be added or changed.
The work is done by :mod:`modules.regulatory_check.service`, which the HTTP API
also uses.

Examples::

    python -m modules.regulatory_check.cli --pdf path/to/report.pdf --revision 2026-12
    python -m modules.regulatory_check.cli --pages-json pages.json --check-store
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .extract import pages_from_json, pages_from_pdf, parse_pages
from .plain_guide import parse_plain_guide
from .service import default_document_name, ingest_pages, new_run_id, RUNS_DIR

READERS = {
    "rules": parse_pages,
    "plain": parse_plain_guide,
}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--pdf", type=Path, help="PDF to extract with pdfplumber")
    source.add_argument("--pages-json", type=Path, help="pre-extracted page text")
    parser.add_argument(
        "--reader",
        choices=sorted(READERS),
        default="rules",
        help=(
            "rules: the SQL Transformation Knowledge Document (default); "
            "plain: the complete plain-language guide"
        ),
    )
    parser.add_argument("--document", help="document name (default: file name)")
    parser.add_argument("--revision", help="revision label; adds a Version node")
    parser.add_argument(
        "--out",
        type=Path,
        help="output directory (default: a new folder under data/pdf_lineage_ingest/runs)",
    )
    parser.add_argument(
        "--check-store",
        action="store_true",
        help="read the regulatory store and report differences (read-only)",
    )
    args = parser.parse_args(argv)

    origin = args.pdf or args.pages_json
    pages = pages_from_pdf(origin) if args.pdf else pages_from_json(origin)

    run_dir = args.out or (RUNS_DIR / new_run_id())

    result = ingest_pages(
        pages,
        document=args.document or default_document_name(origin.name),
        revision=args.revision,
        run_dir=run_dir,
        check_store=args.check_store,
        source_pdf=origin.read_bytes() if args.pdf else None,
        parser=READERS[args.reader],
    )
    result["output"] = str(run_dir)

    print(json.dumps(result, indent=2))

    valid = result["validation"]["valid"]
    store_ok = result["store_diff"] is None or result["store_diff"]["ok"]
    return 0 if valid and store_ok and result["store_error"] is None else 1


if __name__ == "__main__":
    sys.exit(main())
