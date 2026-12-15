"use client";

import { useMemo, useState } from "react";
import { Search } from "lucide-react";

import { cn } from "@/shared/utils/cn";
import type { RuleStatus, TransformationRule } from "../../types/regulatoryCheck";
import { RULE_STATUS_META, StatusPill } from "./StatusPill";

const COLUMNS = [
  "Status",
  "Regulatory Requirement",
  "Doc Location",
  "Registered System Transformation",
  "System citation",
] as const;

const STATUS_FILTERS: Array<{ value: "all" | RuleStatus; label: string }> = [
  { value: "all", label: "All statuses" },
  { value: "exact", label: RULE_STATUS_META.exact.label },
  { value: "equivalent", label: RULE_STATUS_META.equivalent.label },
  { value: "partial", label: RULE_STATUS_META.partial.label },
  { value: "conflict", label: RULE_STATUS_META.conflict.label },
  { value: "missing", label: RULE_STATUS_META.missing.label },
  { value: "needs_review", label: RULE_STATUS_META.needs_review.label },
  { value: "unchecked", label: RULE_STATUS_META.unchecked.label },
];

function formatLocation(rule: TransformationRule): { primary: string; secondary: string | null } {
  const start = rule.lineStart ?? rule.line ?? null;
  const end = rule.lineEnd ?? null;
  if (start == null) return { primary: `Page ${rule.page}`, secondary: null };
  if (end != null && end !== start) {
    return { primary: `Page ${rule.page}`, secondary: `Lines ${start}–${end}` };
  }
  return { primary: `Page ${rule.page}`, secondary: `Line ${start}` };
}

function citationText(rule: TransformationRule): { attribute: string | null; sources: string | null } {
  const citation = rule.systemCitation ?? (rule.target ? { attribute: rule.target } : null);
  if (!citation?.attribute) return { attribute: null, sources: null };
  const sources = citation.sourceColumns?.filter(Boolean).join(", ") || null;
  return { attribute: citation.attribute, sources };
}

export function RulesTable({
  rules,
  selectedId,
  onSelect,
}: {
  rules: TransformationRule[];
  selectedId: string;
  onSelect: (ruleId: string) => void;
}) {
  const [query, setQuery] = useState("");
  const [statusFilter, setStatusFilter] = useState<"all" | RuleStatus>("all");

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    return rules.filter((rule) => {
      if (statusFilter !== "all" && rule.status !== statusFilter) return false;
      if (!q) return true;
      const citation = rule.systemCitation?.attribute ?? rule.target ?? "";
      const haystack = [
        rule.id,
        rule.section,
        rule.requirement,
        rule.sourceQuote,
        rule.documentFormula,
        rule.systemFormula ?? "",
        citation,
        ...(rule.systemCitation?.sourceColumns ?? []),
      ]
        .join(" ")
        .toLowerCase();
      return haystack.includes(q);
    });
  }, [query, rules, statusFilter]);

  return (
    <section className="panel overflow-hidden">
      <div className="flex flex-col gap-3 border-b border-line px-4 py-3 lg:flex-row lg:items-end lg:justify-between">
        <div>
          <h2 className="text-sm font-semibold text-ink">
            Extracted Transformation Rules vs System Configuration
          </h2>
          <p className="mt-0.5 text-[11px] text-slate-500">
            Select a rule to inspect the document text, formulas and audit
            trail.
          </p>
        </div>

        <div className="flex flex-col gap-2 sm:flex-row sm:items-center">
          <label className="relative block">
            <span className="sr-only">Search rules</span>
            <Search
              size={14}
              className="pointer-events-none absolute left-2.5 top-1/2 -translate-y-1/2 text-slate-400"
              aria-hidden="true"
            />
            <input
              type="search"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Search rules"
              className="h-9 w-full rounded-lg border border-slate-200 bg-white pl-8 pr-3 text-[11px] text-ink placeholder:text-slate-400 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue/40 sm:w-[220px]"
            />
          </label>

          <label className="block">
            <span className="sr-only">Filter by status</span>
            <select
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value as "all" | RuleStatus)}
              className="h-9 w-full rounded-lg border border-slate-200 bg-white px-3 text-[11px] text-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue/40 sm:w-[180px]"
            >
              {STATUS_FILTERS.map((option) => (
                <option key={option.value} value={option.value}>
                  {option.label}
                </option>
              ))}
            </select>
          </label>

          <span className="rounded-full border border-line bg-slate-50 px-2.5 py-1 text-[10px] font-semibold text-slate-600">
            {filtered.length} of {rules.length} rules
          </span>
        </div>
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
            {filtered.length === 0 ? (
              <tr>
                <td colSpan={COLUMNS.length} className="px-4 py-10 text-center text-xs text-slate-500">
                  No rules match the current filter.
                </td>
              </tr>
            ) : (
              filtered.map((rule) => {
                const selected = rule.id === selectedId;
                const location = formatLocation(rule);
                const citation = citationText(rule);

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
                      <span className="block font-semibold text-ink">{location.primary}</span>
                      {location.secondary && <span>{location.secondary}</span>}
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
                      {citation.attribute ? (
                        <>
                          <span className="block break-words font-mono text-[10px] text-ink">
                            {citation.attribute}
                          </span>
                          {citation.sources && (
                            <span className="mt-1 block text-[10px] text-slate-500">
                              Sources: {citation.sources}
                            </span>
                          )}
                        </>
                      ) : (
                        <span className="italic text-slate-400">No system citation</span>
                      )}
                    </td>
                  </tr>
                );
              })
            )}
          </tbody>
        </table>
      </div>
    </section>
  );
}
