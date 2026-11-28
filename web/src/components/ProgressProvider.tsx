/**
 * The progress layer switch (DESIGN.md §3, D-042): XP, levels, streaks and celebrations can be
 * turned off. On by default here; study mode turns it off (PD-6). Remembered locally.
 */
import { createContext, useCallback, useContext, useMemo, useState, type ReactNode } from "react";

import { STUDY_MODE } from "../lib/study";

const KEY = "quorum.progress";
const SEEN = "quorum.levelups";

interface ProgressCtx {
  enabled: boolean;
  setEnabled: (on: boolean) => void;
}

const Ctx = createContext<ProgressCtx>({ enabled: true, setEnabled: () => {} });

export function ProgressProvider({ children }: { children: ReactNode }) {
  // study mode (D-044): the progress layer stays off so it cannot bias participants' ratings
  const [enabled, setState] = useState(() => !STUDY_MODE && localStorage.getItem(KEY) !== "off");
  const setEnabled = useCallback((on: boolean) => {
    localStorage.setItem(KEY, on ? "on" : "off");
    setState(on);
  }, []);
  const value = useMemo(() => ({ enabled, setEnabled }), [enabled, setEnabled]);
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useProgress(): ProgressCtx {
  return useContext(Ctx);
}

/** A level-up is celebrated once per session, not again on every reload. */
export function levelUpSeen(runId: string): boolean {
  try {
    return (JSON.parse(localStorage.getItem(SEEN) ?? "[]") as string[]).includes(runId);
  } catch {
    return false;
  }
}

export function markLevelUpSeen(runId: string): void {
  let seen: string[] = [];
  try {
    seen = JSON.parse(localStorage.getItem(SEEN) ?? "[]") as string[];
  } catch {
    /* start over */
  }
  localStorage.setItem(SEEN, JSON.stringify([...seen.filter((r) => r !== runId), runId].slice(-200)));
}
