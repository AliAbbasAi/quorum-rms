import type { ReactNode } from "react";

import { Link, usePath } from "../lib/router";
import { useSound } from "./SoundProvider";

const TABS: [string, string][] = [
  ["preview", "Preview"],
  ["reveal", "Reveal"],
  ["report", "Report"],
  ["prop", "Prop check"],
  ["analytics", "Analytics"],
];

export function Shell({ children }: { children: ReactNode }) {
  const path = usePath();
  const { enabled, setEnabled } = useSound();
  const sessionId = path.match(/^\/s\/([^/]+)/)?.[1];

  return (
    <div className="flex min-h-screen flex-col">
      <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:left-4 focus:top-4 focus:z-50 focus:rounded-md focus:bg-surface-2 focus:px-3 focus:py-2">
        Skip to content
      </a>
      <header className="border-b border-line">
        <div className="mx-auto flex max-w-6xl items-center justify-between gap-6 px-6 py-4">
          <Link href="/" className="flex items-center gap-2 text-lg font-medium" aria-label="Quorum home">
            <svg width="22" height="22" viewBox="0 0 32 32" aria-hidden="true">
              <circle cx="16" cy="16" r="8" fill="none" stroke="var(--color-cyan)" strokeWidth="3" />
              <path d="M20 20l5 5" stroke="var(--color-cyan)" strokeWidth="3" strokeLinecap="round" />
            </svg>
            Quorum
          </Link>
          {sessionId && (
            <nav aria-label="Session" className="hidden gap-1 sm:flex">
              {TABS.map(([slug, label]) => {
                const href = `/s/${sessionId}/${slug}`;
                const active = path === href;
                return (
                  <Link
                    key={slug}
                    href={href}
                    aria-current={active ? "page" : undefined}
                    className={`rounded-md px-3 py-2 text-sm ${active ? "bg-surface-2 text-ink" : "text-ink-dim hover:text-ink"}`}
                  >
                    {label}
                  </Link>
                );
              })}
            </nav>
          )}
          <button
            type="button"
            role="switch"
            aria-checked={enabled}
            onClick={() => setEnabled(!enabled)}
            className="flex min-h-11 items-center gap-2 rounded-md px-2 text-sm text-ink-dim hover:text-ink"
          >
            <span className={`relative h-5 w-9 rounded-full ${enabled ? "bg-cyan" : "bg-line"}`} aria-hidden="true">
              <span className={`absolute top-0.5 h-4 w-4 rounded-full bg-ink transition-[left] ${enabled ? "left-4.5" : "left-0.5"}`} />
            </span>
            Sound
          </button>
        </div>
      </header>
      <main id="main" className="mx-auto w-full max-w-6xl flex-1 px-6 py-10">
        {children}
      </main>
      <footer className="border-t border-line">
        <p className="mx-auto max-w-6xl px-6 py-4 text-xs text-ink-dim">
          Not a clinical or psychological assessment. Every number is traceable to the trades that produced it.
        </p>
      </footer>
    </div>
  );
}

export function Loading({ what }: { what: string }) {
  return (
    <p role="status" className="text-ink-dim">
      Loading {what}…
    </p>
  );
}

export function ErrorNote({ error }: { error: Error }) {
  return (
    <div role="alert" className="rounded-md border border-red bg-surface-1 p-4 text-sm">
      {error.message}
    </div>
  );
}
