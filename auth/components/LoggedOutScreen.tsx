import Link from "next/link";

import { AuthShell } from "./AuthShell";

export function LoggedOutScreen() {
  return (
    <AuthShell>
      <div className="w-full max-w-[420px] rounded-2xl border border-white/10 bg-white/[0.045] p-8 text-center shadow-2xl backdrop-blur">
        <div className="mx-auto mb-4 flex h-12 w-12 items-center justify-center rounded-full border border-[#35c48d]/30 bg-[#35c48d]/10 text-xl text-[#7fe3bb]">
          ✓
        </div>

        <h1 className="text-xl font-semibold tracking-tight text-white">
          You have been signed out
        </h1>
        <p className="mt-2 text-sm leading-relaxed text-white/50">
          Your session has ended and the reports stored on this browser have
          been cleared.
        </p>

        <Link
          href="/login"
          className="mt-6 inline-flex h-11 w-full items-center justify-center rounded-lg bg-[#35c48d] text-sm font-bold text-[#06110c] transition hover:bg-[#43d99f]"
        >
          Sign In Again
        </Link>
      </div>
    </AuthShell>
  );
}
