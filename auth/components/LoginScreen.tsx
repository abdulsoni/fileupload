"use client";

import { useEffect, useState, type FormEvent } from "react";
import { useRouter } from "next/navigation";

import { useAuth } from "../context/AuthProvider";
import { safeNextPath } from "../lib/redirect";
import { AuthShell } from "./AuthShell";

export function LoginScreen({
  nextPath,
  reason,
}: {
  nextPath?: string;
  reason?: string;
}) {
  const router = useRouter();
  const { status, submitting, login } = useAuth();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [remember, setRemember] = useState(true);
  const [error, setError] = useState("");

  const destination = safeNextPath(nextPath) ?? "/lineage";

  /* Already signed in: leave the login screen. */
  useEffect(() => {
    if (status === "signed-in") router.replace(destination);
  }, [destination, router, status]);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();

    if (submitting) return;

    if (!email.trim() || !password) {
      setError("Enter your corporate email and password.");
      return;
    }

    setError("");

    try {
      await login(email, password, remember);
      router.replace(destination);
    } catch (caught) {
      setError(
        caught instanceof Error && caught.message
          ? caught.message
          : "Sign in failed. Please try again."
      );
    }
  }

  return (
    <AuthShell>
      <div className="w-full max-w-[420px]">
        <div className="mb-6 text-center">
          <h1 className="text-2xl font-semibold tracking-tight text-white">
            Sign in
          </h1>
          <p className="mt-2 text-sm text-white/50">
            Use your corporate account to access the lineage workspace.
          </p>
        </div>

        {reason === "session-ended" && (
          <div
            role="status"
            className="mb-4 rounded-lg border border-amber-300/30 bg-amber-300/10 px-3 py-2.5 text-xs text-amber-100"
          >
            You were signed out because your account signed in elsewhere.
          </div>
        )}

        <form
          onSubmit={handleSubmit}
          noValidate
          className="rounded-2xl border border-white/10 bg-white/[0.045] p-6 shadow-2xl backdrop-blur"
        >
          <label
            htmlFor="login-email"
            className="mb-1.5 block text-[11px] font-semibold uppercase tracking-[0.12em] text-white/50"
          >
            Corporate email
          </label>
          <input
            id="login-email"
            name="email"
            type="email"
            autoComplete="username"
            autoFocus
            value={email}
            onChange={(event) => setEmail(event.target.value)}
            placeholder="name@company.com"
            className="mb-4 h-11 w-full rounded-lg border border-white/15 bg-[#0b1411] px-3 text-sm text-white placeholder:text-white/25 outline-none transition focus:border-[#35c48d] focus:ring-2 focus:ring-[#35c48d]/20"
          />

          <label
            htmlFor="login-password"
            className="mb-1.5 block text-[11px] font-semibold uppercase tracking-[0.12em] text-white/50"
          >
            Password
          </label>
          <input
            id="login-password"
            name="password"
            type="password"
            autoComplete="current-password"
            value={password}
            onChange={(event) => setPassword(event.target.value)}
            placeholder="Enter your password"
            className="h-11 w-full rounded-lg border border-white/15 bg-[#0b1411] px-3 text-sm text-white placeholder:text-white/25 outline-none transition focus:border-[#35c48d] focus:ring-2 focus:ring-[#35c48d]/20"
          />

          <label className="mt-4 flex cursor-pointer items-center gap-2 text-xs text-white/60">
            <input
              type="checkbox"
              checked={remember}
              onChange={(event) => setRemember(event.target.checked)}
              className="h-4 w-4 rounded border-white/20 bg-transparent accent-[#35c48d]"
            />
            Remember me
          </label>

          {error && (
            <p
              role="alert"
              className="mt-4 rounded-lg border border-rose-400/30 bg-rose-400/10 px-3 py-2 text-xs text-rose-100"
            >
              {error}
            </p>
          )}

          <button
            type="submit"
            disabled={submitting}
            className="mt-5 flex h-11 w-full items-center justify-center gap-2 rounded-lg bg-[#35c48d] text-sm font-bold text-[#06110c] transition hover:bg-[#43d99f] disabled:cursor-not-allowed disabled:opacity-70"
          >
            {submitting && (
              <span
                aria-hidden="true"
                className="h-4 w-4 animate-spin rounded-full border-2 border-[#06110c]/30 border-t-[#06110c]"
              />
            )}
            {submitting ? "Signing in…" : "Sign In"}
          </button>

        </form>

        <p className="mt-6 text-center text-[11px] leading-relaxed text-white/35">
          Need access? Contact your platform administrator.
        </p>
      </div>
    </AuthShell>
  );
}
