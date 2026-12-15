"use client";

import { useRef } from "react";
import { Loader2, Play, ShieldCheck, Upload } from "lucide-react";

function formatCheckedAt(value: string | null | undefined): string | null {
  if (!value) return null;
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

export function RegulatoryPageHeader({
  onUpload,
  onRunValidation,
  uploading,
  validating,
  canValidate,
  canUpload,
  lastCheckedAt,
}: {
  onUpload: (file: File | null) => void;
  onRunValidation: () => void;
  uploading: boolean;
  validating: boolean;
  canValidate: boolean;
  canUpload: boolean;
  lastCheckedAt?: string | null;
}) {
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const checkedLabel = formatCheckedAt(lastCheckedAt);

  return (
    <div className="flex flex-col gap-4 lg:flex-row lg:items-start lg:justify-between">
      <div className="flex items-start gap-3">
        <span className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-navy/10 text-navy">
          <ShieldCheck size={22} aria-hidden="true" />
        </span>

        <div>
          <h1 className="text-xl font-bold tracking-tight text-ink sm:text-2xl">
            Regulatory Transformation Validation
          </h1>
          <p className="mt-1 max-w-2xl text-xs leading-5 text-slate-600">
            Compare transformation rules extracted from the uploaded regulatory
            document with the configurations registered in ATLAS.
          </p>
          {checkedLabel && (
            <p className="mt-1 text-[11px] text-slate-500">
              Last checked: <span className="font-medium text-slate-700">{checkedLabel}</span>
            </p>
          )}
        </div>
      </div>

      <div className="flex flex-wrap items-center gap-2">
        <input
          ref={fileInputRef}
          type="file"
          accept="application/pdf"
          className="sr-only"
          onChange={(event) => {
            onUpload(event.target.files?.[0] ?? null);
            /* Reset so choosing the same file again still fires onChange. */
            event.target.value = "";
          }}
        />

        <button
          type="button"
          onClick={() => fileInputRef.current?.click()}
          disabled={!canUpload || uploading}
          className="inline-flex h-11 items-center gap-2 rounded-lg border border-slate-300 bg-white px-4 text-xs font-semibold text-ink transition hover:bg-slate-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue/40 disabled:cursor-not-allowed disabled:opacity-60 sm:h-10"
        >
          {uploading ? (
            <Loader2 size={15} className="animate-spin" aria-hidden="true" />
          ) : (
            <Upload size={15} aria-hidden="true" />
          )}
          {uploading ? "Uploading..." : "Upload New Document"}
        </button>

        <button
          type="button"
          onClick={onRunValidation}
          disabled={!canValidate || validating || uploading}
          aria-busy={validating}
          className="inline-flex h-11 items-center gap-2 rounded-lg bg-[#80B330] px-4 text-xs font-semibold text-white transition hover:bg-[#72A12A] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#80B330]/50 disabled:cursor-not-allowed disabled:opacity-60 sm:h-10"
        >
          {validating ? (
            <Loader2 size={15} className="animate-spin" aria-hidden="true" />
          ) : (
            <Play size={15} aria-hidden="true" />
          )}
          {validating ? "Running validation..." : "Run Validation"}
        </button>
      </div>
    </div>
  );
}
