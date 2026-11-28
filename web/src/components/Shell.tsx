import type { ReactNode } from "react";

import { Link, usePath } from "../lib/router";
import { Mark } from "./Mark";
import { STUDY_MODE } from "../lib/study";
import { useProgress } from "./ProgressProvider";
import { useSound } from "./SoundProvider";

const MAIN: [string, string][] = [
  ["/sim", "Simulator"],
  ["/upload", "Upload"],
  ["/ensemble", "Personas"],
  ["/sessions", "History"],
];

const TABS: [string, string][] = [
  ["preview", "Preview"],
  ["reveal", "Reveal"],
  ["report", "Profile"],
  ["prop", "Prop check"],
  ["analytics", "Analytics"],
];

export function Shell({ children }: { children: ReactNode }) {
  const path = usePath();
  const { enabled, setEnabled } = useSound();
  const progress = useProgress();
  const sessionId = path.match(/^\/s\/([^/]+)/)?.[1];
  // the simulator terminal uses the whole width, like a trading platform (DESIGN.md §2.2)
  const terminal = /^\/sim\/[^/]+/.test(path);
  const frame = terminal ? "w-full px-3" : "mx-auto max-w-6xl px-6";

  return (
    <div className="flex min-h-screen flex-col">
      <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:left-4 focus:top-4 focus:z-50 focus:rounded-md focus:bg-surface-2 focus:px-3 focus:py-2">
        Skip to content
      </a>
      <header className="border-b border-line">
        <div className={`${frame} flex items-center justify-between gap-6 ${terminal ? "py-2" : "py-4"}`}>
          <span className="flex items-center gap-6">
            <Link href="/" className="flex items-center gap-2 font-display text-lg font-black" aria-label="Quorum home">
              <Mark /> Quorum
            </Link>
            {!sessionId && (
              <nav aria-label="Main" className="hidden gap-1 sm:flex">
                {MAIN.map(([href, label]) => {
                  const active = path === href || path.startsWith(`${href}/`);
                  return (
                    <Link
                      key={href}
                      href={href}
                      aria-current={active ? "page" : undefined}
                      className={`rounded-md px-3 py-2 text-sm ${active ? "text-ink" : "text-ink-dim hover:text-ink"}`}
                    >
                      {label}
                    </Link>
                  );
                })}
              </nav>
            )}
          </span>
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
          {STUDY_MODE ? (
            <span className="rounded-full border border-line px-3 py-1 text-xs text-ink-dim" title="Progress and sounds are off for the study">
              Study mode
            </span>
          ) : (
            <span className="flex items-center gap-1">
              <Switch on={progress.enabled} set={progress.setEnabled} label="Progress" />
              <Switch on={enabled} set={setEnabled} label="Sound" />
            </span>
          )}
        </div>
      </header>
      <main id="main" className={`${frame} w-full flex-1 ${terminal ? "py-3" : "py-10"}`}>
        {children}
      </main>
      <footer className="border-t border-line">
        <p className={`${frame} py-4 text-xs text-ink-dim`}>
          Patterns in your data, not a diagnosis. Not financial advice. Every number is traceable to the trades that produced it.
        </p>
      </footer>
    </div>
  );
}

function Switch({ on, set, label }: { on: boolean; set: (on: boolean) => void; label: string }) {
  return (
    <button
      type="button"
      role="switch"
      aria-checked={on}
      onClick={() => set(!on)}
      className="flex min-h-11 min-w-11 items-center justify-center gap-2 rounded-md px-2 text-sm text-ink-dim hover:text-ink"
      title={label}
    >
      <span className={`relative h-5 w-9 rounded-full ${on ? "bg-cyan" : "bg-line"}`} aria-hidden="true">
        <span className={`absolute top-0.5 h-4 w-4 rounded-full bg-ink transition-[left] ${on ? "left-4.5" : "left-0.5"}`} />
      </span>
      <span className="sr-only sm:not-sr-only">{label}</span>
    </button>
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
