/**
 * The eight personas as characters (DESIGN.md §4, PD-5). Keys match the backend persona files
 * (backend/src/quorum/ensemble/personas/*.yaml). Each persona is drawn as its own expressive
 * character with its own colour (components/characters/, D-043); the movement is the habit itself.
 */
import type { MetricResult } from "../api/client";

export type PersonaKey =
  | "revenge_trader"
  | "hopium_holder"
  | "hyper_scalper"
  | "momentum_chaser"
  | "hesitant_perfectionist"
  | "post_drawdown_cautious"
  | "narrative_maxi"
  | "stable_professional";

export interface PersonaMeta {
  key: PersonaKey;
  name: string;
  line: string; // one line: what the pattern does
  motion: string; // what the character does, for its text alternative
  signals: string[]; // the measured indices this pattern shows up in (docs/PERSONAS.md §2)
  refs: string; // literature behind the hypothesis (docs/PERSONAS.md §2)
}

export const PERSONAS: PersonaMeta[] = [
  {
    key: "revenge_trader",
    name: "Revenge Trader",
    line: "Re-enters fast, bigger and the same way after a loss",
    motion: "leans forward, bounces impatiently, eyes darting; when selected it jumps with a fist pump",
    signals: ["revenge_tendency", "risk_escalation", "stop_discipline_deficit"],
    refs: "Thaler & Johnson 1990; Kahneman & Tversky 1979",
  },
  {
    key: "hopium_holder",
    name: "Hopium Holder",
    line: "Holds and averages down losers, cuts winners early",
    motion: "floats on its cloud, eyes turned up; when selected it drifts higher and its halo turns",
    signals: ["loss_holding", "stop_discipline_deficit"],
    refs: "Shefrin & Statman 1985; Odean 1998; Arkes & Blumer 1985",
  },
  {
    key: "hyper_scalper",
    name: "Hyper Scalper",
    line: "Trades constantly; the fees eat the edge",
    motion: "sprints in place with quick bounces and flicking eyes; when selected it zips forward and back",
    signals: ["overtrading"],
    refs: "Barber & Odean 2000; Grinblatt & Keloharju 2009",
  },
  {
    key: "momentum_chaser",
    name: "Momentum Chaser",
    line: "Jumps in after the big move has already happened",
    motion: "leans toward a rising arrow that stays ahead; when selected it leaps after it",
    signals: ["chasing"],
    refs: "Greenwood & Shleifer 2014; Barber & Odean 2008",
  },
  {
    key: "hesitant_perfectionist",
    name: "Hesitant Perfectionist",
    line: "Waits for the perfect setup and still skips it",
    motion: "tilts its head and pauses, glancing aside; when selected it steps forward, stops and steps back",
    signals: ["hesitation", "patience"],
    refs: "Schwartz et al. 2002; Loomes & Sugden 1982",
  },
  {
    key: "post_drawdown_cautious",
    name: "Post-Drawdown Cautious",
    line: "Shrinks and exits early after a losing run",
    motion: "stays small behind its shield, stepping back now and then; when selected it raises the shield",
    signals: ["post_drawdown_caution", "early_exit"],
    refs: "Thaler & Johnson 1990; Malmendier & Nagel 2011",
  },
  {
    key: "narrative_maxi",
    name: "Narrative Maxi",
    line: "Holds against the price because the story says so",
    motion: "talks, wags a finger, its idea flickers; when selected it jumps as the bulb lights up",
    signals: ["loss_holding"],
    refs: "Nickerson 1998 (not separable from Hopium without thesis data)",
  },
  {
    key: "stable_professional",
    name: "Stable Professional",
    line: "The benchmark: fixed risk, stops always, selective",
    motion: "floats and breathes inside a slow ring, eyes closed; when selected it nods twice",
    signals: ["patience"],
    refs: "Reference policy (normative control)",
  },
];

export const PERSONA_BY_KEY: Record<string, PersonaMeta> = Object.fromEntries(PERSONAS.map((p) => [p.key, p]));

/**
 * How strongly a persona's own pattern shows in a report: its first measured signal index (0-1),
 * or null when none is measured. Drives the character's expression only (D-043); never shown as an
 * emotion and never a new number: it is the report's own Measured value.
 */
export function characterStrength(persona: string, indices: MetricResult[]): number | null {
  const meta = PERSONA_BY_KEY[persona];
  if (!meta) return null;
  for (const sig of meta.signals) {
    const m = indices.find((r) => r.id === sig)?.measured;
    if (m && m.status === "computed" && m.value != null) return Math.max(0, Math.min(1, m.value));
  }
  return null;
}
