"use client";

import { useState } from "react";
import { Check, ChevronDown, Plus, Wrench } from "lucide-react";

import { cn } from "@/shared/utils/cn";
import type { TransformationRule } from "../../types/regulatoryCheck";
import { StatusPill } from "./StatusPill";

export function RuleDetailsPanel({
  rule,
  onApprove,
  onAction,
}: {
  rule: TransformationRule | null;
  onApprove: (ruleId: string) => void;
  onAction: (message: string) => void;
}) {
  const [open, setOpen] = useState(true);

  const canApprove =
    rule?.status === "partial" || rule?.status === "conflict";
  const canFix = rule?.status === "partial" || rule?.status === "conflict";
  const canCreate = rule?.status === "missing";

  function handleApprove() {
    if (!rule) return;
    onApprove(rule.id);
    onAction("Demo only — rule marked as an exact match locally.");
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
                <span className="font-mono text-xs font-bold text-ink">
                  {rule.id}
                </span>
                <span className="text-[10px] text-slate-500">
                  Section {rule.section}
                </span>
              </div>

              <p className="mt-2 text-xs leading-5 text-slate-600">
                {rule.requirement}
              </p>

              <div className="mt-4 grid gap-3 sm:grid-cols-2">
                <FormulaCard
                  label="System Formula"
                  formula={rule.systemFormula}
                  emptyLabel="Not registered in ATLAS"
                />
                <FormulaCard
                  label="Document Formula"
                  formula={rule.documentFormula}
                />
              </div>

              <div className="mt-3 rounded-xl border border-line bg-slate-50 p-3">
                <p className="text-[10px] font-semibold uppercase tracking-wide text-slate-400">
                  Source text
                </p>
                <p className="mt-1 text-[11px] italic leading-5 text-slate-600">
                  {rule.sourceQuote}
                </p>
              </div>

              <div className="mt-4">
                <p className="text-[10px] font-semibold uppercase tracking-wide text-slate-400">
                  Audit history
                </p>
                <ol className="mt-2 space-y-2">
                  {rule.audit.map((entry, index) => (
                    <li
                      key={`${entry.at}-${index}`}
                      className="flex gap-2 text-[11px] leading-4"
                    >
                      <span
                        aria-hidden="true"
                        className="mt-1 h-1.5 w-1.5 shrink-0 rounded-full bg-slate-300"
                      />
                      <span className="text-slate-600">
                        <span className="font-semibold text-ink">
                          {entry.action}
                        </span>{" "}
                        <span className="text-slate-500">
                          — {entry.by}, {entry.at}
                        </span>
                      </span>
                    </li>
                  ))}
                </ol>
              </div>

              <div className="mt-auto flex flex-wrap gap-2 pt-5">
                <button
                  type="button"
                  onClick={handleApprove}
                  disabled={!canApprove}
                  className="inline-flex h-11 items-center gap-1.5 rounded-lg bg-[#80B330] px-3 text-[11px] font-semibold text-white transition hover:bg-[#72A12A] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#80B330]/50 disabled:cursor-not-allowed disabled:opacity-40 sm:h-9"
                >
                  <Check size={14} aria-hidden="true" />
                  Approve Rule Match
                </button>

                <button
                  type="button"
                  onClick={() => onAction("Demo only — no changes saved.")}
                  disabled={!canFix}
                  className="inline-flex h-11 items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 text-[11px] font-semibold text-ink transition hover:bg-slate-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue/40 disabled:cursor-not-allowed disabled:opacity-40 sm:h-9"
                >
                  <Wrench size={14} aria-hidden="true" />
                  Fix Configuration
                </button>

                <button
                  type="button"
                  onClick={() => onAction("Demo only — no changes saved.")}
                  disabled={!canCreate}
                  className="inline-flex h-11 items-center gap-1.5 rounded-lg border border-rose-200 bg-white px-3 text-[11px] font-semibold text-rose-700 transition hover:bg-rose-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-rose-300 disabled:cursor-not-allowed disabled:opacity-40 sm:h-9"
                >
                  <Plus size={14} aria-hidden="true" />
                  Create Missing Rule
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
