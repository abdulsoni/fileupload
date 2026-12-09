"use client";

import { useRef } from "react";
import { Loader2, Play, ShieldCheck, Upload } from "lucide-react";

export function RegulatoryPageHeader({
  onUpload,
  onRunValidation,
  running,
}: {
  onUpload: (file: File | null) => void;
  onRunValidation: () => void;
  running: boolean;
}) {
  const fileInputRef = useRef<HTMLInputElement | null>(null);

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
          className="inline-flex h-11 items-center gap-2 rounded-lg border border-slate-300 bg-white px-4 text-xs font-semibold text-ink transition hover:bg-slate-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue/40 sm:h-10"
        >
          <Upload size={15} aria-hidden="true" />
          Upload New Document
        </button>

        <button
          type="button"
          onClick={onRunValidation}
          disabled={running}
          aria-busy={running}
          className="inline-flex h-11 items-center gap-2 rounded-lg bg-[#80B330] px-4 text-xs font-semibold text-white transition hover:bg-[#72A12A] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#80B330]/50 disabled:cursor-not-allowed disabled:opacity-60 sm:h-10"
        >
          {running ? (
            <Loader2 size={15} className="animate-spin" aria-hidden="true" />
          ) : (
            <Play size={15} aria-hidden="true" />
          )}
          {running ? "Running validation..." : "Run Validation"}
        </button>
      </div>
    </div>
  );
}
