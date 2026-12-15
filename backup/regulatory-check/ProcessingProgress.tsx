"use client";

import { AlertCircle, CheckCircle2, Loader2 } from "lucide-react";

import { cn } from "@/shared/utils/cn";
import type { RunStatusResponse } from "../../types/regulatoryCheck";

const STEP_ORDER = ["PARSING", "EXTRACTING", "GENERATING", "MATCHING"] as const;

const STEP_LABELS: Record<string, string> = {
  PENDING: "Queued",
  PARSING: "Parsing document",
  EXTRACTING: "Extracting rules",
  GENERATING: "Generating structure",
  MATCHING: "Matching against system",
  COMPLETED: "Completed",
  FAILED: "Failed",
};

function labelFor(step: string): string {
  return STEP_LABELS[step] ?? step.replace(/_/g, " ").toLowerCase().replace(/^\w/, (c) => c.toUpperCase());
}

function stepState(
  step: string,
  status: RunStatusResponse
): "pending" | "active" | "completed" | "failed" {
  if (status.status === "FAILED") {
    if (status.failedStep === step || status.step === step) return "failed";
    const failedIndex = STEP_ORDER.indexOf((status.failedStep || status.step || "") as (typeof STEP_ORDER)[number]);
    const stepIndex = STEP_ORDER.indexOf(step as (typeof STEP_ORDER)[number]);
    if (failedIndex >= 0 && stepIndex >= 0 && stepIndex < failedIndex) return "completed";
    return "pending";
  }

  if (status.status === "COMPLETED") return "completed";

  const current = status.step || status.status;
  const currentIndex = STEP_ORDER.indexOf(current as (typeof STEP_ORDER)[number]);
  const stepIndex = STEP_ORDER.indexOf(step as (typeof STEP_ORDER)[number]);

  if (currentIndex < 0) {
    // PENDING or unknown: first step pending, rest pending.
    return "pending";
  }
  if (stepIndex < currentIndex) return "completed";
  if (stepIndex === currentIndex) return "active";
  return "pending";
}

export function ProcessingProgress({
  status,
  fileName,
}: {
  status: RunStatusResponse;
  fileName?: string;
}) {
  const failed = status.status === "FAILED";

  return (
    <section className="panel p-4 sm:p-5" aria-live="polite">
      <div className="flex items-start justify-between gap-3">
        <div>
          <h2 className="text-sm font-semibold text-ink">
            {failed ? "Document processing failed" : "Processing regulatory document"}
          </h2>
          <p className="mt-1 text-[11px] text-slate-600">
            {fileName ? <span className="font-medium text-slate-700">{fileName}</span> : "Uploaded document"}
            {failed
              ? " could not be processed."
              : " is being processed. This page will update automatically."}
          </p>
        </div>
        {!failed && (
          <span className="inline-flex items-center gap-1.5 rounded-full border border-blue/20 bg-blue/5 px-2.5 py-1 text-[10px] font-semibold text-blue">
            <Loader2 size={12} className="animate-spin" aria-hidden="true" />
            In progress
          </span>
        )}
      </div>

      <ol className="mt-4 grid gap-2 sm:grid-cols-2 lg:grid-cols-4">
        {STEP_ORDER.map((step) => {
          const state = stepState(step, status);
          return (
            <li
              key={step}
              className={cn(
                "flex items-center gap-2 rounded-lg border px-3 py-2 text-[11px] font-medium",
                state === "completed" && "border-emerald-200 bg-emerald-50 text-emerald-800",
                state === "active" && "border-blue/20 bg-blue/5 text-blue",
                state === "failed" && "border-rose-200 bg-rose-50 text-rose-800",
                state === "pending" && "border-line bg-slate-50 text-slate-500"
              )}
            >
              {state === "completed" ? (
                <CheckCircle2 size={14} className="shrink-0 text-emerald-600" aria-hidden="true" />
              ) : state === "active" ? (
                <Loader2 size={14} className="shrink-0 animate-spin" aria-hidden="true" />
              ) : state === "failed" ? (
                <AlertCircle size={14} className="shrink-0 text-rose-600" aria-hidden="true" />
              ) : (
                <span className="h-3.5 w-3.5 shrink-0 rounded-full border border-slate-300" aria-hidden="true" />
              )}
              <span>{labelFor(step)}</span>
            </li>
          );
        })}
      </ol>

      {failed && (
        <div className="mt-4 rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-[11px] text-rose-800">
          <p className="font-semibold">
            Failed at: {labelFor(status.failedStep || status.step || "unknown step")}
          </p>
          {status.reason && <p className="mt-1 text-rose-700">{status.reason}</p>}
        </div>
      )}
    </section>
  );
}