import { FileText, ShieldCheck } from "lucide-react";

import type { RegulatoryDocument } from "../../types/regulatoryCheck";

export function DocumentSummaryCard({
  document,
  ruleCount,
}: {
  document: RegulatoryDocument;
  ruleCount: number;
}) {
  return (
    <div className="grid gap-4 lg:grid-cols-2">
      <section className="panel flex flex-col gap-4 p-4 sm:flex-row sm:items-center sm:justify-between">
        <div className="flex min-w-0 items-center gap-3">
          <span className="flex h-12 w-12 shrink-0 items-center justify-center rounded-xl bg-rose-50 text-rose-600">
            <FileText size={22} aria-hidden="true" />
          </span>

          <div className="min-w-0">
            <p className="truncate text-sm font-semibold text-ink">
              {document.fileName}
            </p>
            <p className="mt-0.5 text-[11px] text-slate-500">
              {document.fileSize} — {ruleCount} transformation rules extracted
            </p>
          </div>
        </div>

        <span className="inline-flex shrink-0 items-center gap-1.5 self-start rounded-full border border-emerald-200 bg-emerald-50 px-2.5 py-1 text-[10px] font-semibold text-emerald-700 sm:self-auto">
          <ShieldCheck size={12} aria-hidden="true" />
          Verified &amp; Processed
        </span>
      </section>

      <section className="panel p-4">
        <h2 className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">
          Document Metadata
        </h2>

        <dl className="mt-3 grid grid-cols-2 gap-x-4 gap-y-3 text-xs sm:grid-cols-4">
          <div className="min-w-0">
            <dt className="text-[10px] font-semibold uppercase tracking-wide text-slate-400">
              Source
            </dt>
            <dd className="mt-0.5 font-medium text-ink">{document.source}</dd>
          </div>

          <div className="min-w-0">
            <dt className="text-[10px] font-semibold uppercase tracking-wide text-slate-400">
              Document Type
            </dt>
            <dd className="mt-0.5 font-medium text-ink">
              {document.documentType}
            </dd>
          </div>

          <div>
            <dt className="text-[10px] font-semibold uppercase tracking-wide text-slate-400">
              Page Count
            </dt>
            <dd className="mt-0.5 font-medium text-ink">
              {document.pageCount}
            </dd>
          </div>

          <div>
            <dt className="text-[10px] font-semibold uppercase tracking-wide text-slate-400">
              Extracted Rules
            </dt>
            <dd className="mt-0.5 font-medium text-ink">{ruleCount}</dd>
          </div>
        </dl>
      </section>
    </div>
  );
}
