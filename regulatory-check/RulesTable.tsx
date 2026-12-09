"use client";

import { cn } from "@/shared/utils/cn";
import type { TransformationRule } from "../../types/regulatoryCheck";
import { StatusPill } from "./StatusPill";

const COLUMNS = [
  "Status",
  "Regulatory Requirement",
  "Doc Location",
  "Matching Target",
  "Registered System Transformation",
  "Verification Notes",
] as const;

export function RulesTable({
  rules,
  selectedId,
  onSelect,
}: {
  rules: TransformationRule[];
  selectedId: string;
  onSelect: (ruleId: string) => void;
}) {
  return (
    <section className="panel overflow-hidden">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-line px-4 py-3">
        <div>
          <h2 className="text-sm font-semibold text-ink">
            Extracted Transformation Rules vs System Configuration
          </h2>
          <p className="mt-0.5 text-[11px] text-slate-500">
            Select a rule to inspect the document text, formulas and audit
            trail.
          </p>
        </div>

        <span className="rounded-full border border-line bg-slate-50 px-2.5 py-1 text-[10px] font-semibold text-slate-600">
          {rules.length} rules
        </span>
      </div>

      <div className="overflow-x-auto">
        <table className="w-full min-w-[1120px] border-collapse text-left">
          <caption className="sr-only">
            Extracted transformation rules compared with the ATLAS system
            configuration
          </caption>

          <thead>
            <tr className="border-b border-line bg-slate-50 text-[10px] font-semibold uppercase tracking-wide text-slate-500">
              {COLUMNS.map((column) => (
                <th key={column} scope="col" className="px-4 py-2.5">
                  {column}
                </th>
              ))}
            </tr>
          </thead>

          <tbody>
            {rules.map((rule) => {
              const selected = rule.id === selectedId;

              return (
                <tr
                  key={rule.id}
                  tabIndex={0}
                  aria-current={selected ? "true" : undefined}
                  onClick={() => onSelect(rule.id)}
                  onKeyDown={(event) => {
                    if (event.key === "Enter" || event.key === " ") {
                      event.preventDefault();
                      onSelect(rule.id);
                    }
                  }}
                  className={cn(
                    "cursor-pointer border-b border-line align-top text-xs transition last:border-b-0 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-blue/40",
                    selected ? "bg-blue/5" : "hover:bg-slate-50"
                  )}
                >
                  <td className="px-4 py-3">
                    <StatusPill status={rule.status} />
                  </td>

                  <td className="max-w-[320px] px-4 py-3">
                    <div className="flex flex-wrap items-baseline gap-1.5">
                      <span className="font-mono text-[11px] font-bold text-ink">
                        {rule.id}
                      </span>
                      <span className="text-[10px] text-slate-500">
                        §{rule.section}
                      </span>
                    </div>
                    <p className="mt-1 leading-5 text-slate-600">
                      {rule.requirement}
                    </p>
                    <p className="mt-1 border-l-2 border-slate-200 pl-2 text-[10px] italic leading-4 text-slate-500">
                      {rule.sourceQuote}
                    </p>
                  </td>

                  <td className="whitespace-nowrap px-4 py-3 text-[11px] text-slate-600">
                    <span className="block font-semibold text-ink">
                      Page {rule.page}
                    </span>
                    <span>Line {rule.line}</span>
                  </td>

                  <td className="max-w-[220px] px-4 py-3">
                    {rule.target ? (
                      <span className="break-words font-mono text-[11px] text-ink">
                        {rule.target}
                      </span>
                    ) : (
                      <span className="inline-flex items-center rounded-full border border-rose-200 bg-rose-50 px-2 py-1 text-[10px] font-semibold text-rose-700">
                        None — Missing in ATLAS
                      </span>
                    )}
                  </td>

                  <td className="max-w-[260px] px-4 py-3">
                    {rule.systemFormula ? (
                      <code className="inline-block break-words rounded bg-slate-100 px-1.5 py-0.5 font-mono text-[10px] leading-4 text-slate-700">
                        {rule.systemFormula}
                      </code>
                    ) : (
                      <span className="text-[11px] italic text-slate-400">
                        Not registered
                      </span>
                    )}
                  </td>

                  <td className="max-w-[260px] px-4 py-3 text-[11px] leading-5 text-slate-600">
                    {rule.note}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </section>
  );
}
