"use client";

import {
  ChevronLeft,
  ChevronRight,
  Download,
  FileText,
  GitBranch,
} from "lucide-react";

import { cn } from "@/shared/utils/cn";
import type {
  DocumentPreviewPage,
  RegulatoryDocument,
  TransformationRule,
} from "../../types/regulatoryCheck";
import { ruleStatusLabel } from "./StatusPill";

export function DocumentPreviewPanel({
  document,
  previews,
  selectedRule,
  page,
  onPageChange,
  onAction,
}: {
  document: RegulatoryDocument;
  previews: DocumentPreviewPage[];
  selectedRule: TransformationRule | null;
  page: number;
  onPageChange: (page: number) => void;
  onAction: (message: string) => void;
}) {
  const preview = previews.find((candidate) => candidate.page === page);
  const canGoBack = page > 1;
  const canGoForward = page < document.pageCount;

  return (
    <section className="panel flex h-full flex-col p-4 sm:p-5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-sm font-semibold text-ink">
          Document Preview{" "}
          <span className="font-normal text-slate-500">
            (Page {page} of {document.pageCount})
          </span>
        </h2>

        <div className="flex items-center gap-1">
          <button
            type="button"
            aria-label="Previous page"
            onClick={() => onPageChange(page - 1)}
            disabled={!canGoBack}
            className="inline-flex h-8 w-8 items-center justify-center rounded-lg border border-slate-200 bg-white text-slate-600 transition hover:bg-slate-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue/40 disabled:cursor-not-allowed disabled:opacity-40"
          >
            <ChevronLeft size={15} aria-hidden="true" />
          </button>
          <span className="min-w-[52px] text-center text-[11px] font-semibold text-slate-600">
            {page} / {document.pageCount}
          </span>
          <button
            type="button"
            aria-label="Next page"
            onClick={() => onPageChange(page + 1)}
            disabled={!canGoForward}
            className="inline-flex h-8 w-8 items-center justify-center rounded-lg border border-slate-200 bg-white text-slate-600 transition hover:bg-slate-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue/40 disabled:cursor-not-allowed disabled:opacity-40"
          >
            <ChevronRight size={15} aria-hidden="true" />
          </button>
        </div>
      </div>

      <div className="mt-3 flex-1 rounded-xl border border-line bg-white p-3">
        {preview ? (
          <>
            <div className="flex items-center justify-between gap-2">
              <h3 className="text-xs font-bold text-ink">{preview.heading}</h3>
              <span className="text-[10px] text-slate-400">
                Page {preview.page}
              </span>
            </div>

            <div className="mt-3 space-y-2">
              {preview.rows.map((row) => {
                const highlighted =
                  Boolean(selectedRule) &&
                  (row.ruleId
                    ? row.ruleId === selectedRule?.id
                    : row.section === selectedRule?.section);

                return (
                  <div
                    key={`${row.section}-${row.line}`}
                    className={cn(
                      "rounded-lg border px-3 py-2 transition",
                      highlighted
                        ? "border-blue/30 bg-blue/5"
                        : "border-line bg-white"
                    )}
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="text-[10px] font-semibold text-slate-500">
                        {row.section}
                      </span>

                      {highlighted && selectedRule && (
                        <span className="rounded-full border border-blue/20 bg-white px-2 py-0.5 text-[9px] font-semibold text-blue">
                          Page {selectedRule.page}, Line {selectedRule.line} —{" "}
                          {ruleStatusLabel(selectedRule.status)}
                        </span>
                      )}
                    </div>

                    <p className="mt-1 text-[11px] leading-5 text-ink">
                      {row.text}
                    </p>
                  </div>
                );
              })}
            </div>
          </>
        ) : (
          <div className="flex h-full min-h-[200px] flex-col items-center justify-center gap-2 text-center text-xs text-slate-500">
            <FileText size={22} className="text-slate-300" aria-hidden="true" />
            No extracted text for page {page} in the demo data.
          </div>
        )}
      </div>

      <div className="mt-3 grid gap-2 sm:grid-cols-2">
        <button
          type="button"
          onClick={() => onAction("Demo only — export is not connected.")}
          className="inline-flex h-11 items-center justify-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 text-[11px] font-semibold text-ink transition hover:bg-slate-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue/40 sm:h-9"
        >
          <Download size={14} aria-hidden="true" />
          Export Validation Report (PDF/Excel)
        </button>

        <button
          type="button"
          onClick={() => onAction("Demo only — sync is not connected.")}
          className="inline-flex h-11 items-center justify-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 text-[11px] font-semibold text-ink transition hover:bg-slate-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue/40 sm:h-9"
        >
          <GitBranch size={14} aria-hidden="true" />
          Sync to Lineage Graph
        </button>
      </div>
    </section>
  );
}
