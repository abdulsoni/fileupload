import { AUTH_API_BASE_URL } from "../lib/config";

type LoginResponse = {
  access_token?: unknown;
  token_type?: unknown;
};

async function errorMessage(
  response: Response,
  fallback: string
): Promise<string> {
  try {
    const body = (await response.json()) as {
      detail?: unknown;
      message?: unknown;
    };

    if (typeof body.detail === "string" && body.detail.trim()) {
      return body.detail.trim();
    }
    if (typeof body.message === "string" && body.message.trim()) {
      return body.message.trim();
    }
  } catch {
    /* The response may be empty or plain text. */
  }

  return fallback;
}

/** Exchange corporate credentials for an access token. */
export async function loginRequest(
  email: string,
  password: string
): Promise<string> {
  const response = await fetch(`${AUTH_API_BASE_URL}/auth/login`, {
    method: "POST",
    headers: {
      Accept: "application/json",
      "Content-Type": "application/json",
    },
    body: JSON.stringify({ email, password }),
    cache: "no-store",
  });

  if (!response.ok) {
    throw new Error(
      await errorMessage(
        response,
        response.status === 401
          ? "The email or password is incorrect."
          : `Sign in failed (${response.status}).`
      )
    );
  }

  const body = (await response.json()) as LoginResponse;

  if (typeof body.access_token !== "string" || !body.access_token.trim()) {
    throw new Error("The sign-in response did not include an access token.");
  }

  return body.access_token.trim();
}

/** Best-effort server-side logout. Local cleanup must happen regardless. */
export async function logoutRequest(): Promise<void> {
  /*
   * The logout endpoint is called without the bearer token: the token is
   * cleared locally, and the server call must never trigger the 401
   * session-ended redirect that protected requests use.
   */
  try {
    await fetch(`${AUTH_API_BASE_URL}/auth/logout`, {
      method: "POST",
      headers: { Accept: "*/*" },
      cache: "no-store",
      signal: AbortSignal.timeout(8000),
    });
  } catch {
    /* Offline or already-invalid tokens must not block local sign-out. */
  }
}
