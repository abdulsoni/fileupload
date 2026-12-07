/**
 * Token storage for the browser session.
 *
 * "Remember me" maps directly to storage: ticked keeps the token in
 * localStorage, unticked keeps it in sessionStorage so closing the tab signs
 * the user out. Both are cleared on logout.
 */

const TOKEN_KEY = "atlas_auth_token";
const REMEMBER_KEY = "atlas_auth_remember";
const EMAIL_KEY = "atlas_auth_email";

export type StoredToken = {
  token: string;
  remember: boolean;
};

function readStorage(storage: Storage, key: string): string | null {
  try {
    return storage.getItem(key);
  } catch {
    return null;
  }
}

function writeStorage(storage: Storage, key: string, value: string): void {
  try {
    storage.setItem(key, value);
  } catch {
    /* Storage can be unavailable in private modes; callers still work. */
  }
}

function removeStorage(storage: Storage, key: string): void {
  try {
    storage.removeItem(key);
  } catch {
    /* Ignore unavailable storage. */
  }
}

/** Read the token from whichever storage currently holds it. */
export function getStoredToken(): StoredToken | null {
  if (typeof window === "undefined") return null;

  const remembered = readStorage(window.localStorage, TOKEN_KEY);

  if (remembered) {
    return {
      token: remembered,
      remember: readStorage(window.localStorage, REMEMBER_KEY) === "1",
    };
  }

  const session = readStorage(window.sessionStorage, TOKEN_KEY);
  return session ? { token: session, remember: false } : null;
}

/** Store one token and clear the other storage so only one copy exists. */
export function setStoredToken(
  token: string,
  remember: boolean,
  email?: string
): void {
  if (typeof window === "undefined") return;

  clearStoredToken();

  const storage = remember ? window.localStorage : window.sessionStorage;

  writeStorage(storage, TOKEN_KEY, token);

  if (remember) {
    writeStorage(window.localStorage, REMEMBER_KEY, "1");
  }

  if (email?.trim()) {
    writeStorage(storage, EMAIL_KEY, email.trim());
  }
}

/** Display-only email captured at login, used when the token has no email. */
export function getStoredEmail(): string | null {
  if (typeof window === "undefined") return null;

  return (
    readStorage(window.localStorage, EMAIL_KEY) ??
    readStorage(window.sessionStorage, EMAIL_KEY)
  );
}

export function clearStoredToken(): void {
  if (typeof window === "undefined") return;

  removeStorage(window.localStorage, TOKEN_KEY);
  removeStorage(window.localStorage, REMEMBER_KEY);
  removeStorage(window.localStorage, EMAIL_KEY);
  removeStorage(window.sessionStorage, TOKEN_KEY);
  removeStorage(window.sessionStorage, EMAIL_KEY);
}

/** The current bearer token, or null when signed out. */
export function getAuthToken(): string | null {
  return getStoredToken()?.token ?? null;
}
