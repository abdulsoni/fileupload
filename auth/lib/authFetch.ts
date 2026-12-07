import { currentPathWithSearch, safeNextPath } from "./redirect";
import { clearStoredToken, getAuthToken } from "./tokenStore";

/** Internal event so mounted auth state notices a 401 without a reload. */
export const AUTH_EXPIRED_EVENT = "atlas:auth-expired";

export type AuthFetchOptions = RequestInit & {
  /** Let the caller handle a 401 instead of the global session-ended redirect. */
  skipAuthRedirect?: boolean;
};

function requestUrl(input: RequestInfo | URL): string {
  if (typeof input === "string") return input;
  if (input instanceof URL) return input.toString();
  return input.url;
}

function isAuthEndpoint(url: string): boolean {
  try {
    const path = new URL(url, "http://localhost").pathname;
    return path === "/auth/login" || path === "/auth/logout";
  } catch {
    return false;
  }
}

function isAuthScreen(): boolean {
  if (typeof window === "undefined") return false;

  return (
    window.location.pathname.startsWith("/login") ||
    window.location.pathname.startsWith("/logged-out")
  );
}

/*
 * Set while a 401 is redirecting to the login screen. Guards such as
 * RequireAuth read this so their own signed-out redirect cannot race the
 * `reason=session-ended` navigation and drop the banner.
 */
let sessionEnding = false;

export function isSessionEnding(): boolean {
  return sessionEnding;
}

function endSession(): void {
  clearStoredToken();
  sessionEnding = true;

  if (typeof window === "undefined") return;

  window.dispatchEvent(new Event(AUTH_EXPIRED_EVENT));

  if (isAuthScreen()) return;

  const next = safeNextPath(currentPathWithSearch()) ?? "/lineage";
  const query = new URLSearchParams({
    reason: "session-ended",
    next,
  });

  window.location.replace(`/login?${query.toString()}`);
}

/**
 * `fetch` with the current bearer token attached.
 *
 * A 401 on an authenticated request means the session is no longer valid
 * (for example the account signed in elsewhere). The wrapper clears the token
 * and sends the user to the login screen with a `session-ended` reason.
 */
export async function authFetch(
  input: RequestInfo | URL,
  init?: AuthFetchOptions
): Promise<Response> {
  const { skipAuthRedirect = false, ...requestInit } = init ?? {};
  const token = getAuthToken();
  const headers = new Headers(requestInit.headers);

  if (token && !headers.has("Authorization")) {
    headers.set("Authorization", `Bearer ${token}`);
  }

  const response = await fetch(input, { ...requestInit, headers });

  if (
    response.status === 401 &&
    token &&
    !skipAuthRedirect &&
    !isAuthEndpoint(requestUrl(input))
  ) {
    endSession();
  }

  return response;
}
