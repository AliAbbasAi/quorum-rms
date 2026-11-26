/**
 * Plain-language descriptions of what each result measures. Behaviour only: never an emotion,
 * diagnosis or clinical term (CLAUDE.md research integrity).
 */
import type { MetricResult } from "../api/client";

export const INDEX_TEXT: Record<string, string> = {
  revenge_tendency: "How much faster, larger or same-direction your entries are right after a loss, compared with after a win.",
  loss_holding: "How much longer losing trades are held, how often losses run past the stop, and how often losers are added to.",
  early_exit: "How much smaller and shorter your winning trades are than your losing ones.",
  overtrading: "Bursts of trading activity and how much of your profit goes to fees.",
  risk_escalation: "How much position size grows during losing streaks.",
  chasing: "How often entries follow a large move in the same direction.",
  hesitation: "How often valid setups are skipped or entered late.",
  patience: "How selective your entries are.",
  sizing_instability: "How much your position size varies from trade to trade.",
  stop_discipline_deficit: "How often losses close beyond the planned stop.",
  post_drawdown_caution: "How your position size changes while you are in a drawdown.",
};

export const LENS_LABEL: Record<MetricResult["lens"], string> = {
  behavioral: "Behavior",
  index: "Patterns",
  systematic: "Edge & risk",
};

/** Computed indices, strongest first. */
export function rankedIndices(indices: MetricResult[]): MetricResult[] {
  return indices
    .filter((r) => r.measured.status === "computed" && r.measured.value !== null && r.measured.value !== undefined)
    .sort((a, b) => (b.measured.value ?? 0) - (a.measured.value ?? 0));
}

/** All trade ids behind a result: its own refs plus those of its components (indices). */
export function refsOf(r: MetricResult): string[] {
  const all = [r.measured.evidence_refs, ...Object.values(r.components).map((c) => c.evidence_refs)].flat();
  return [...new Set(all.filter((x) => !x.includes(":")))];
}

/** Backend notes arrive in lowercase sentence fragments; start them with a capital. */
export function sentence(s: string): string {
  return s ? s[0]!.toUpperCase() + s.slice(1) : s;
}

export const isComputed = (r: MetricResult) =>
  r.measured.status === "computed" && r.measured.value !== null && r.measured.value !== undefined;
