import AtlasBrand from "@/modules/lineage/components/AtlasBrand";

/** Dark, full-screen frame shared by the login and logged-out screens. */
export function AuthShell({ children }: { children: React.ReactNode }) {
  return (
    <div className="relative flex min-h-screen flex-col overflow-hidden bg-[#070d0b] text-slate-100">
      {/* Soft green glows behind the card. */}
      <div
        aria-hidden="true"
        className="pointer-events-none absolute inset-0"
        style={{
          background:
            "radial-gradient(60% 55% at 15% 0%, rgba(47,122,91,0.28), transparent 60%), radial-gradient(50% 45% at 90% 100%, rgba(38,120,86,0.2), transparent 65%)",
        }}
      />

      <header className="relative z-10 border-b border-white/10">
        <div className="mx-auto flex h-16 w-full max-w-[1200px] items-center justify-between px-6">
          <div className="flex items-center gap-3">
            <AtlasBrand subtitle="Lineage Tracer" />
          </div>

          <button
            type="button"
            aria-label="Help"
            title="Contact your platform administrator for access."
            className="flex h-8 w-8 items-center justify-center rounded-full border border-white/20 text-sm font-semibold text-white/70 transition hover:border-white/40 hover:text-white"
          >
            ?
          </button>
        </div>
      </header>

      <main className="relative z-10 flex flex-1 items-center justify-center px-6 py-12">
        {children}
      </main>

      <footer className="relative z-10 border-t border-white/10">
        <div className="mx-auto flex w-full max-w-[1200px] flex-wrap items-center justify-between gap-2 px-6 py-4 text-[11px] text-white/40">
          <span>ATLAS – Lineage Tracer</span>
          <span>Regulatory reporting data lineage</span>
        </div>
      </footer>
    </div>
  );
}
