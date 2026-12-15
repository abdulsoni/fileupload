"use client";

import { useState } from "react";
import {
  AlertTriangle,
  Check,
  ChevronDown,
  Loader2,
  MessageSquare,
  Plus,
  Wrench,
  X,
} from "lucide-react";

import { cn } from "@/shared/utils/cn";
import type { RuleReviewAction, TransformationRule } from "../../types/regulatoryCheck";
import { StatusPill } from "./StatusPill";

export function RuleDetailsPanel({
  rule,
  onReview,
}: {
  rule: TransformationRule | null;
  onReview: (ruleId: string, action: RuleReviewAction) => Promise<void>;
}) {
  const [open, setOpen] = useState(true);
  const [pendingAction, setPendingAction] = useState<RuleReviewAction | null>(null);

  const canApprove = !!rule && rule.status !== "exact" && rule.status !== "unchecked";
  const canReview = !!rule && rule.status !== "unchecked";
  const busy = pendingAction !== null;

  async function handleReview(action: RuleReviewAction) {
    if (!rule || busy) return;
    setPendingAction(action);
    try {
      await onReview(rule.id, action);
    } finally {
      setPendingAction(null);
    }
  }

  return (
    <section className="panel flex h-full flex-col p-4 sm:p-5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-sm font-semibold text-ink">
          Transformation Details &amp; Discrepancies
        </h2>

        <button
          type="button"
          aria-expanded={open}
          onClick={() => setOpen((current) => !current)}
          className="inline-flex h-8 items-center gap-1 rounded-lg border border-slate-200 bg-white px-2.5 text-[11px] font-semibold text-slate-600 transition hover:bg-slate-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue/40"
        >
          {open ? "Hide" : "Show"} details
          <ChevronDown
            size={14}
            aria-hidden="true"
            className={cn("transition", open ? "rotate-180" : "")}
          />
        </button>
      </div>

      {open && (
        <div className="mt-4 flex flex-1 flex-col">
          {!rule ? (
            <div className="flex flex-1 items-center justify-center rounded-xl border border-dashed border-slate-200 bg-slate-50 px-4 py-10 text-center text-xs text-slate-500">
              Select a rule in the table to inspect its transformation details.
            </div>
          ) : (
            <>
              <div className="flex flex-wrap items-center gap-2">
                <StatusPill status={rule.status} />
                <span className="font-mono text-xs font-bold text-ink">{rule.id}</span>
                <span className="text-[10px] text-slate-500">Section {rule.section}</span>
              </div>

              <p className="mt-2 text-xs leading-5 text-slate-600">{rule.requirement}</p>

              <div className="mt-4 grid gap-3 sm:grid-cols-2">
                <FormulaCard
                  label="System Formula"
                  formula={rule.systemFormula}
                  emptyLabel="Not registered in ATLAS"
                />
                <FormulaCard label="Document Formula" formula={rule.documentFormula} />
              </div>

              <div className="mt-3 rounded-xl border border-line bg-slate-50 p-3">
                <p className="text-[10px] font-semibold uppercase tracking-wide text-slate-400">
                  Evidence text
                </p>
                <p className="mt-1 text-[11px] italic leading-5 text-slate-600">
                  {rule.sourceQuote || "No evidence text available."}
                </p>
                {rule.quoteUnverified && (
                  <div className="mt-2 flex items-start gap-2 rounded-lg border border-amber-200 bg-amber-50 px-2.5 py-2 text-[11px] text-amber-800">
                    <AlertTriangle size={14} className="mt-0.5 shrink-0" aria-hidden="true" />
                    <span>Quote not found in the document, verify manually.</span>
                  </div>
                )}
              </div>

              <div className="mt-3 rounded-xl border border-line bg-white p-3">
                <p className="text-[10px] font-semibold uppercase tracking-wide text-slate-400">
                  Explanation
                </p>
                <p className="mt-1 text-[11px] leading-5 text-slate-700">
                  {rule.explanation || "No explanation provided."}
                </p>
                {typeof rule.confidence === "number" && (
                  <p className="mt-2 text-[10px] text-slate-500">
                    Confidence:{" "}
                    <span className="font-semibold text-slate-700">
                      {Math.round(rule.confidence * 100)}%
                    </span>
                  </p>
                )}
              </div>

              <div className="mt-4">
                <p className="text-[10px] font-semibold uppercase tracking-wide text-slate-400">
                  Audit history
                </p>
                {rule.audit.length === 0 ? (
                  <p className="mt-2 text-[11px] text-slate-500">No audit history yet.</p>
                ) : (
                  <ol className="mt-2 space-y-2">
                    {rule.audit.map((entry, index) => (
                      <li key={`${entry.at}-${index}`} className="flex gap-2 text-[11px] leading-4">
                        <span
                          aria-hidden="true"
                          className="mt-1 h-1.5 w-1.5 shrink-0 rounded-full bg-slate-300"
                        />
                        <span className="text-slate-600">
                          <span className="font-semibold text-ink">{entry.action}</span>{" "}
                          <span className="text-slate-500">
                            — {entry.by}
                            {entry.at ? `, ${entry.at}` : ""}
                          </span>
                        </span>
                      </li>
                    ))}
                  </ol>
                )}
              </div>

              <div className="mt-auto flex flex-wrap gap-2 pt-5">
                {canApprove && (
                  <button
                    type="button"
                    onClick={() => void handleReview("approve")}
                    disabled={busy}
                    className="inline-flex h-11 items-center gap-1.5 rounded-lg bg-[#80B330] px-3 text-[11px] font-semibold text-white transition hover:bg-[#72A12A] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#80B330]/50 disabled:cursor-not-allowed disabled:opacity-50 sm:h-9"
                  >
                    {pendingAction === "approve" ? (
                      <Loader2 size={14} className="animate-spin" aria-hidden="true" />
                    ) : (
                      <Check size={14} aria-hidden="true" />
                    )}
                    Approve
                  </button>
                )}

                <button
                  type="button"
                  onClick={() => void handleReview("reject")}
                  disabled={!canReview || busy}
                  className="inline-flex h-11 items-center gap-1.5 rounded-lg border border-rose-200 bg-white px-3 text-[11px] font-semibold text-rose-700 transition hover:bg-rose-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-rose-300 disabled:cursor-not-allowed disabled:opacity-50 sm:h-9"
                >
                  {pendingAction === "reject" ? (
                    <Loader2 size={14} className="animate-spin" aria-hidden="true" />
                  ) : (
                    <X size={14} aria-hidden="true" />
                  )}
                  Reject
                </button>

                <button
                  type="button"
                  onClick={() => void handleReview("request_review")}
                  disabled={!canReview || busy}
                  className="inline-flex h-11 items-center gap-1.5 rounded-lg border border-violet-200 bg-white px-3 text-[11px] font-semibold text-violet-700 transition hover:bg-violet-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-violet-300 disabled:cursor-not-allowed disabled:opacity-50 sm:h-9"
                >
                  {pendingAction === "request_review" ? (
                    <Loader2 size={14} className="animate-spin" aria-hidden="true" />
                  ) : (
                    <MessageSquare size={14} aria-hidden="true" />
                  )}
                  Request review
                </button>

                <button
                  type="button"
                  disabled
                  title="Not available yet"
                  className="inline-flex h-11 items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 text-[11px] font-semibold text-ink opacity-50 disabled:cursor-not-allowed sm:h-9"
                >
                  <Wrench size={14} aria-hidden="true" />
                  Fix configuration (Not available yet)
                </button>

                <button
                  type="button"
                  disabled
                  title="Not available yet"
                  className="inline-flex h-11 items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 text-[11px] font-semibold text-slate-700 opacity-50 disabled:cursor-not-allowed sm:h-9"
                >
                  <Plus size={14} aria-hidden="true" />
                  Create missing rule (Not available yet)
                </button>
              </div>
            </>
          )}
        </div>
      )}
    </section>
  );
}

function FormulaCard({
  label,
  formula,
  emptyLabel = "—",
}: {
  label: string;
  formula: string | null;
  emptyLabel?: string;
}) {
  return (
    <div className="rounded-xl border border-line bg-white p-3">
      <p className="text-[10px] font-semibold uppercase tracking-wide text-slate-400">
        {label}
      </p>
      {formula ? (
        <code className="mt-1.5 block break-words font-mono text-[11px] leading-5 text-ink">
          {formula}
        </code>
      ) : (
        <p className="mt-1.5 text-[11px] italic text-slate-400">{emptyLabel}</p>
      )}
    </div>
  );
}
