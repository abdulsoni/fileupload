"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
} from "react";

import { LINEAGE_TYPE_STORAGE_KEY } from "@/modules/lineage/lib/lineageType";
import { clearReports } from "@/modules/lineage/services/reportStorage";

import { AUTH_EXPIRED_EVENT } from "../lib/authFetch";
import { initialsFrom, readTokenClaims } from "../lib/jwt";
import {
  clearStoredToken,
  getStoredEmail,
  getStoredToken,
  setStoredToken,
} from "../lib/tokenStore";
import { loginRequest, logoutRequest } from "../services/authApi";

export type AuthStatus = "loading" | "signed-in" | "signed-out";

export type AuthUser = {
  name: string | null;
  email: string | null;
  initials: string;
};

type AuthContextValue = {
  status: AuthStatus;
  user: AuthUser | null;
  submitting: boolean;
  login: (email: string, password: string, remember: boolean) => Promise<void>;
  logout: () => Promise<void>;
};

const AuthContext = createContext<AuthContextValue | undefined>(undefined);

function userFromToken(token: string): AuthUser {
  const claims = readTokenClaims(token);
  const email = claims.email ?? getStoredEmail();

  return {
    name: claims.name,
    email,
    initials: initialsFrom(claims.name, email),
  };
}

/** Clear browser data that belongs to the previous signed-in user. */
function clearPreviousUserData(): void {
  if (typeof window === "undefined") return;

  clearReports();

  try {
    window.sessionStorage.removeItem(LINEAGE_TYPE_STORAGE_KEY);
  } catch {
    /* Storage may be unavailable. */
  }
}

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [status, setStatus] = useState<AuthStatus>("loading");
  const [user, setUser] = useState<AuthUser | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const syncFromStorage = useCallback(() => {
    const stored = getStoredToken();

    if (!stored) {
      setUser(null);
      setStatus("signed-out");
      return;
    }

    setUser(userFromToken(stored.token));
    setStatus("signed-in");
  }, []);

  /* Read the token once on mount; no protected content renders before this. */
  useEffect(() => {
    queueMicrotask(syncFromStorage);
  }, [syncFromStorage]);

  /* Keep other tabs in step and react to a 401 in this tab. */
  useEffect(() => {
    function handleStorage() {
      syncFromStorage();
    }

    function handleExpired() {
      setUser(null);
      setStatus("signed-out");
    }

    window.addEventListener("storage", handleStorage);
    window.addEventListener(AUTH_EXPIRED_EVENT, handleExpired);

    return () => {
      window.removeEventListener("storage", handleStorage);
      window.removeEventListener(AUTH_EXPIRED_EVENT, handleExpired);
    };
  }, [syncFromStorage]);

  const login = useCallback(
    async (email: string, password: string, remember: boolean) => {
      setSubmitting(true);

      try {
        const token = await loginRequest(email.trim(), password);
        setStoredToken(token, remember, email.trim());
        setUser(userFromToken(token));
        setStatus("signed-in");
      } finally {
        setSubmitting(false);
      }
    },
    []
  );

  /*
   * Local sign-out always succeeds, even when the server call fails.
   *
   * Browser data is cleared first, then the app does a full navigation to
   * `/logged-out`. A full reload discards every in-memory cache and prevents
   * the protected-route guard from racing this navigation with a redirect to
   * `/login`.
   */
  const logout = useCallback(async () => {
    await logoutRequest();
    clearStoredToken();
    clearPreviousUserData();

    if (typeof window !== "undefined") {
      window.location.replace("/logged-out");
    }
  }, []);

  const value = useMemo<AuthContextValue>(
    () => ({ status, user, submitting, login, logout }),
    [login, logout, status, submitting, user]
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const context = useContext(AuthContext);

  if (!context) {
    throw new Error("useAuth must be used inside AuthProvider");
  }

  return context;
}
