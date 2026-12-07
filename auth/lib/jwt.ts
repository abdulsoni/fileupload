/**
 * Minimal JWT payload reader for display-only fields.
 *
 * The login response returns only `access_token`, so the header menu reads
 * name/email from the token when present and falls back to the typed email.
 * Nothing here is used for authorization decisions.
 */

export type TokenClaims = {
  name: string | null;
  email: string | null;
};

function base64UrlDecode(segment: string): string | null {
  try {
    const base64 = segment.replace(/-/g, "+").replace(/_/g, "/");
    const padded = base64.padEnd(
      base64.length + ((4 - (base64.length % 4)) % 4),
      "="
    );

    /* atob is available in the browser; decode UTF-8 safely. */
    const binary = atob(padded);
    const bytes = Uint8Array.from(binary, (char) => char.charCodeAt(0));
    return new TextDecoder().decode(bytes);
  } catch {
    return null;
  }
}

function readString(value: unknown): string | null {
  return typeof value === "string" && value.trim() ? value.trim() : null;
}

/** Read the display name/email from a JWT payload, tolerating opaque tokens. */
export function readTokenClaims(token: string | null): TokenClaims {
  if (!token) return { name: null, email: null };

  const parts = token.split(".");
  if (parts.length < 2) return { name: null, email: null };

  const payload = base64UrlDecode(parts[1]);
  if (!payload) return { name: null, email: null };

  try {
    const claims = JSON.parse(payload) as Record<string, unknown>;

    return {
      name:
        readString(claims.name) ??
        readString(claims.full_name) ??
        readString(claims.display_name),
      email:
        readString(claims.email) ??
        readString(claims.preferred_username) ??
        readString(claims.upn),
    };
  } catch {
    return { name: null, email: null };
  }
}

/** Initials for the avatar, e.g. "Abdul Tipu" -> "AT". */
export function initialsFrom(name: string | null, email: string | null): string {
  const source = name?.trim() || email?.trim() || "";

  if (!source) return "?";

  if (name?.trim()) {
    const parts = name.trim().split(/\s+/).filter(Boolean);
    if (parts.length >= 2) {
      return `${parts[0][0]}${parts[parts.length - 1][0]}`.toUpperCase();
    }
    return parts[0].slice(0, 2).toUpperCase();
  }

  return source.slice(0, 2).toUpperCase();
}
