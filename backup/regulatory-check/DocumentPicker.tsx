"use client";

import { FileText } from "lucide-react";

import { cn } from "@/shared/utils/cn";
import type { RegulatoryRunSummary } from "../../types/regulatoryCheck";

function statusLabel(status: RegulatoryRunSummary["status"]): string {
  switch (status) {
    case "COMPLETED":
      return "Completed";
    case "FAILED":
      return "Failed";
    case "PENDING":
      return "Queued";
    default:
      return "Processing";
  }
}

function statusClass(status: RegulatoryRunSummary["status"]): string {
  switch (status) {
    case "COMPLETED":
      return "border-emerald-200 bg-emerald-50 text-emerald-700";
    case "FAILED":
      return "border-rose-200 bg-rose-50 text-rose-700";
    case "PENDING":
      return "border-slate-200 bg-slate-50 text-slate-600";
    default:
      return "border-blue/20 bg-blue/5 text-blue";
  }
}

function formatDate(value: string): string {
  if (!value) return "";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleString("en-GB", {
    day: "2-digit",
    month: "short",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export function DocumentPicker({
  documents,
  selectedRunId,
  onSelect,
  disabled,
}: {
  documents: RegulatoryRunSummary[];
  selectedRunId: string | null;
  onSelect: (runId: string) => void;
  disabled?: boolean;
}) {
  if (documents.length === 0) return null;

  return (
    <section className="panel p-4">
      <div className="flex items-center justify-between gap-2">
        <div>
          <h2 className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">
            Documents for this report
          </h2>
          <p className="mt-0.5 text-[11px] text-slate-500">
            Select a document to view its extracted rules and validation status.
          </p>
        </div>
        <span className="text-[10px] font-semibold text-slate-500">{documents.length}</span>
      </div>

      <div className="mt-3 grid gap-2 md:grid-cols-2 xl:grid-cols-3">
        {documents.map((doc) => {
          const selected = doc.runId === selectedRunId;
          return (
            <button
              key={doc.runId}
              type="button"
              disabled={disabled}
              onClick={() => onSelect(doc.runId)}
              className={cn(
                "flex items-start gap-3 rounded-lg border p-3 text-left transition focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue/40 disabled:cursor-not-allowed disabled:opacity-60",
                selected ? "border-blue/30 bg-blue/5" : "border-line bg-white hover:bg-slate-50"
              )}
            >
              <FileText size={16} className="mt-0.5 shrink-0 text-slate-400" aria-hidden="true" />
              <div className="min-w-0 flex-1">
                <div className="flex items-start justify-between gap-2">
                  <p className="truncate text-xs font-semibold text-ink">{doc.fileName}</p>
                  {doc.isLatest && (
                    <span className="shrink-0 rounded-full bg-slate-100 px-1.5 py-0.5 text-[9px] font-semibold text-slate-600">
                      Latest
                    </span>
                  )}
                </div>
                <div className="mt-1 flex flex-wrap items-center gap-2">
                  <span
                    className={cn(
                      "inline-flex rounded-full border px-1.5 py-0.5 text-[9px] font-semibold",
                      statusClass(doc.status)
                    )}
                  >
                    {statusLabel(doc.status)}
                  </span>
                  {doc.uploadedAt && (
                    <span className="text-[10px] text-slate-500">{formatDate(doc.uploadedAt)}</span>
                  )}
                </div>
              </div>
            </button>
          );
        })}
      </div>
    </section>
  );
}