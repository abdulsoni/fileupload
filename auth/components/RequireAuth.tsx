"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";

import { useAuth } from "../context/AuthProvider";
import { isSessionEnding } from "../lib/authFetch";
import { currentPathWithSearch, safeNextPath } from "../lib/redirect";

/**
 * Gate for the signed-in app. Renders nothing until the stored token has been
 * read, then redirects signed-out visitors to `/login?next=…`.
 */
export function RequireAuth({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const { status } = useAuth();

  useEffect(() => {
    if (status !== "signed-out") return;
    if (isSessionEnding()) return;

    const next = safeNextPath(currentPathWithSearch()) ?? "/lineage";
    router.replace(`/login?next=${encodeURIComponent(next)}`);
  }, [router, status]);

  if (status !== "signed-in") return null;

  return <>{children}</>;
}
