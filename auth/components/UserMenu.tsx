"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import { useAuth } from "../context/AuthProvider";

/**
 * Round avatar with a name/email/Log out popover. Works on the dark app
 * headers and the lighter landing header.
 */
export function UserMenu() {
  const { status, user, logout } = useAuth();
  const [open, setOpen] = useState(false);
  const [signingOut, setSigningOut] = useState(false);
  const containerRef = useRef<HTMLDivElement | null>(null);
  const buttonRef = useRef<HTMLButtonElement | null>(null);
  const logoutRef = useRef<HTMLButtonElement | null>(null);

  const close = useCallback(() => {
    setOpen(false);
    buttonRef.current?.focus();
  }, []);

  /* Outside click and Escape close the popover. */
  useEffect(() => {
    if (!open) return;

    function handlePointerDown(event: PointerEvent) {
      if (containerRef.current?.contains(event.target as Node)) return;
      setOpen(false);
    }

    function handleKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape") {
        event.preventDefault();
        close();
      }
    }

    document.addEventListener("pointerdown", handlePointerDown);
    document.addEventListener("keydown", handleKeyDown);

    return () => {
      document.removeEventListener("pointerdown", handlePointerDown);
      document.removeEventListener("keydown", handleKeyDown);
    };
  }, [close, open]);

  /* Move focus into the menu when it opens. */
  useEffect(() => {
    if (open) logoutRef.current?.focus();
  }, [open]);

  if (status !== "signed-in" || !user) return null;

  async function handleLogout() {
    setSigningOut(true);

    try {
      /* `logout` clears local data and navigates to /logged-out itself. */
      await logout();
    } finally {
      setSigningOut(false);
    }
  }

  const label = user.name ?? user.email ?? "Signed in";

  return (
    <div ref={containerRef} className="relative shrink-0">
      <button
        ref={buttonRef}
        type="button"
        aria-haspopup="menu"
        aria-expanded={open}
        aria-label={`Account menu for ${label}`}
        onClick={() => setOpen((current) => !current)}
        className="flex h-8 w-8 items-center justify-center rounded-full bg-[#2f7a5b] text-[11px] font-bold text-white ring-2 ring-white/20 transition hover:bg-[#36906a] focus:outline-none focus:ring-2 focus:ring-white/70"
      >
        {user.initials}
      </button>

      {open && (
        <div
          role="menu"
          aria-label="Account menu"
          className="absolute right-0 top-full z-50 mt-2 w-64 overflow-hidden rounded-xl border border-slate-200 bg-white text-left shadow-xl"
        >
          <div className="border-b border-slate-100 px-3 py-2.5">
            <p className="truncate text-xs font-semibold text-slate-900">
              {user.name ?? user.email ?? "Signed in"}
            </p>
            {user.email && (
              <p className="mt-0.5 truncate text-[11px] text-slate-500">
                {user.email}
              </p>
            )}
          </div>

          <div className="p-1.5">
            <button
              ref={logoutRef}
              type="button"
              role="menuitem"
              onClick={handleLogout}
              disabled={signingOut}
              className="flex w-full items-center justify-center rounded-lg px-3 py-2 text-xs font-semibold text-rose-600 transition hover:bg-rose-50 disabled:cursor-not-allowed disabled:opacity-60"
            >
              {signingOut ? "Signing out…" : "Log out"}
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
