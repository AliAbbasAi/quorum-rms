/** Haptics via navigator.vibrate behind feature detection (DESIGN §4). No-op on iOS/desktop. */
import { createContext, useCallback, useContext, useMemo, type ReactNode } from "react";

export type HapticName = "tap" | "confirm" | "breach";
const PATTERNS: Record<HapticName, number | number[]> = { tap: 10, confirm: 20, breach: [30, 40, 30] };

const Ctx = createContext<{ buzz: (name: HapticName) => void }>({ buzz: () => {} });

export function HapticProvider({ children }: { children: ReactNode }) {
  const buzz = useCallback((name: HapticName) => {
    if (typeof navigator !== "undefined" && "vibrate" in navigator) {
      navigator.vibrate(PATTERNS[name]);
    }
  }, []);
  const value = useMemo(() => ({ buzz }), [buzz]);
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export const useHaptics = () => useContext(Ctx);
