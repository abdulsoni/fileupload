"use client";

import { useEffect } from "react";
import { CheckCircle2 } from "lucide-react";

export type DemoToastState = {
  message: string;
  nonce: number;
};

/** Small transient confirmation shared by every demo action. */
export function DemoToast({
  toast,
  onDismiss,
}: {
  toast: DemoToastState | null;
  onDismiss: () => void;
}) {
  useEffect(() => {
    if (!toast) return;

    const timer = window.setTimeout(onDismiss, 2500);
    return () => window.clearTimeout(timer);
  }, [toast, onDismiss]);

  if (!toast) return null;

  return (
    <div
      role="status"
      aria-live="polite"
      className="fixed bottom-6 left-1/2 z-50 flex max-w-[calc(100vw-2rem)] -translate-x-1/2 items-center gap-2 rounded-full border border-emerald-200 bg-white px-4 py-2.5 text-xs font-semibold text-emerald-800 shadow-lg"
    >
      <CheckCircle2 size={15} className="shrink-0 text-emerald-600" />
      <span className="truncate">{toast.message}</span>
    </div>
  );
}
