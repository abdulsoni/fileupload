"use client";

import { useEffect } from "react";
import { AlertCircle, CheckCircle2 } from "lucide-react";

import { cn } from "@/shared/utils/cn";

export type DemoToastState = {
  message: string;
  tone?: "success" | "error";
  nonce: number;
};

/** Small transient confirmation shared by page actions. */
export function DemoToast({
  toast,
  onDismiss,
}: {
  toast: DemoToastState | null;
  onDismiss: () => void;
}) {
  useEffect(() => {
    if (!toast) return;

    const timer = window.setTimeout(onDismiss, 3200);
    return () => window.clearTimeout(timer);
  }, [toast, onDismiss]);

  if (!toast) return null;

  const isError = toast.tone === "error";

  return (
    <div
      role={isError ? "alert" : "status"}
      aria-live={isError ? "assertive" : "polite"}
      className={cn(
        "fixed bottom-6 left-1/2 z-50 flex max-w-[calc(100vw-2rem)] -translate-x-1/2 items-center gap-2 rounded-full border bg-white px-4 py-2.5 text-xs font-semibold shadow-lg",
        isError
          ? "border-rose-200 text-rose-800"
          : "border-emerald-200 text-emerald-800"
      )}
    >
      {isError ? (
        <AlertCircle size={15} className="shrink-0 text-rose-600" />
      ) : (
        <CheckCircle2 size={15} className="shrink-0 text-emerald-600" />
      )}
      <span className="truncate">{toast.message}</span>
    </div>
  );
}
