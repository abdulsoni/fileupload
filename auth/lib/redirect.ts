/** Only allow internal app paths as post-login destinations. */
export function safeNextPath(next: string | null | undefined): string | null {
  if (!next) return null;
  if (!next.startsWith("/") || next.startsWith("//")) return null;
  if (next.startsWith("/login") || next.startsWith("/logged-out")) return null;

  return next;
}

/** The current browser path plus query string, used as the `next` value. */
export function currentPathWithSearch(): string {
  if (typeof window === "undefined") return "/lineage";

  return `${window.location.pathname}${window.location.search}`;
}
