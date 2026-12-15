import { cn } from "@/shared/utils/cn";
import type { RuleStatus } from "../../types/regulatoryCheck";

export const RULE_STATUS_META: Record<
  RuleStatus,
  { label: string; badge: string; dot: string }
> = {
  exact: {
    label: "Exact Match",
    badge: "border-emerald-200 bg-emerald-50 text-emerald-700",
    dot: "bg-emerald-500",
  },
  equivalent: {
    label: "Equivalent",
    badge: "border-teal-200 bg-teal-50 text-teal-700",
    dot: "bg-teal-500",
  },
  partial: {
    label: "Partial Match",
    badge: "border-amber-200 bg-amber-50 text-amber-700",
    dot: "bg-amber-500",
  },
  conflict: {
    label: "Conflicting Rule",
    badge: "border-rose-200 bg-rose-50 text-rose-700",
    dot: "bg-rose-500",
  },
  missing: {
    label: "Missing",
    badge: "border-slate-200 bg-slate-100 text-slate-600",
    dot: "bg-slate-400",
  },
  needs_review: {
    label: "Needs Review",
    badge: "border-violet-200 bg-violet-50 text-violet-700",
    dot: "bg-violet-500",
  },
  unchecked: {
    label: "Unchecked",
    badge: "border-slate-200 bg-slate-50 text-slate-500",
    dot: "bg-slate-300",
  },
};

export function ruleStatusLabel(status: RuleStatus): string {
  return RULE_STATUS_META[status].label;
}

/** Rule status pill. Colour is always paired with a text label. */
export function StatusPill({
  status,
  className,
}: {
  status: RuleStatus;
  className?: string;
}) {
  const meta = RULE_STATUS_META[status];

  return (
    <span
      className={cn(
        "inline-flex items-center gap-1.5 whitespace-nowrap rounded-full border px-2 py-1 text-[10px] font-semibold",
        meta.badge,
        className
      )}
    >
      <span
        aria-hidden="true"
        className={cn("h-1.5 w-1.5 rounded-full", meta.dot)}
      />
      {meta.label}
    </span>
  );
}
