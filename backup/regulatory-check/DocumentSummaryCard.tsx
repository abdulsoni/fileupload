import { AlertCircle, FileText, Loader2, ShieldCheck } from "lucide-react";

import { cn } from "@/shared/utils/cn";
import type { RegulatoryDocument } from "../../types/regulatoryCheck";
import type { RuleCounts } from "../../hooks/useRegulatoryDocument";

function statusMeta(status: RegulatoryDocument["status"]) {
  switch (status) {
    case "COMPLETED":
    case "verified":
      return {
        label: "Verified & Processed",
        className: "border-emerald-200 bg-emerald-50 text-emerald-700",
        Icon: ShieldCheck,
        spin: false,
      };
    case "FAILED":
      return {
        label: "Processing failed",
        className: "border-rose-200 bg-rose-50 text-rose-700",
        Icon: AlertCircle,
        spin: false,
      };
    default:
      return {
        label: "Processing",
        className: "border-blue/20 bg-blue/5 text-blue",
        Icon: Loader2,
        spin: true,
      };
  }
}

export function DocumentSummaryCard({
  document,
  counts,
}: {
  document: RegulatoryDocument;
  counts: RuleCounts;
}) {
  const status = statusMeta(document.status);

  return (
    <div className="grid gap-4 xl:grid-cols-[minmax(0,1fr)_minmax(0,1.2fr)]">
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
              {document.fileSize ? `${document.fileSize} — ` : ""}
              {counts.total} transformation rules extracted
            </p>
          </div>
        </div>

        <span
          className={cn(
            "inline-flex shrink-0 items-center gap-1.5 self-start rounded-full border px-2.5 py-1 text-[10px] font-semibold sm:self-auto",
            status.className
          )}
        >
          <status.Icon
            size={12}
            aria-hidden="true"
            className={status.spin ? "animate-spin" : undefined}
          />
          {status.label}
        </span>
      </section>

      <section className="panel p-4">
        <h2 className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">
          Document summary
        </h2>

        <dl className="mt-3 grid grid-cols-2 gap-x-4 gap-y-3 text-xs sm:grid-cols-4">
          <div>
            <dt className="text-[10px] font-semibold uppercase tracking-wide text-slate-400">Total</dt>
            <dd className="mt-0.5 font-semibold text-ink">{counts.total}</dd>
          </div>
          <div>
            <dt className="text-[10px] font-semibold uppercase tracking-wide text-slate-400">Exact</dt>
            <dd className="mt-0.5 font-medium text-emerald-700">{counts.exact}</dd>
          </div>
          <div>
            <dt className="text-[10px] font-semibold uppercase tracking-wide text-slate-400">Equivalent</dt>
            <dd className="mt-0.5 font-medium text-teal-700">{counts.equivalent}</dd>
          </div>
          <div>
            <dt className="text-[10px] font-semibold uppercase tracking-wide text-slate-400">Partial</dt>
            <dd className="mt-0.5 font-medium text-amber-700">{counts.partial}</dd>
          </div>
          <div>
            <dt className="text-[10px] font-semibold uppercase tracking-wide text-slate-400">Conflict</dt>
            <dd className="mt-0.5 font-medium text-rose-700">{counts.conflict}</dd>
          </div>
          <div>
            <dt className="text-[10px] font-semibold uppercase tracking-wide text-slate-400">Missing</dt>
            <dd className="mt-0.5 font-medium text-slate-700">{counts.missing}</dd>
          </div>
          <div>
            <dt className="text-[10px] font-semibold uppercase tracking-wide text-slate-400">Needs review</dt>
            <dd className="mt-0.5 font-medium text-violet-700">{counts.needs_review}</dd>
          </div>
          <div>
            <dt className="text-[10px] font-semibold uppercase tracking-wide text-slate-400">Pages</dt>
            <dd className="mt-0.5 font-medium text-ink">{document.pageCount || "—"}</dd>
          </div>
        </dl>
      </section>
    </div>
  );
}
