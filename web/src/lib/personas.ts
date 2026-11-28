/**
 * The eight personas as characters (DESIGN.md §4, PD-5). Keys match the backend persona files
 * (backend/src/quorum/ensemble/personas/*.yaml). Colour carries one meaning: amber for the seven
 * habit patterns, cyan for the disciplined benchmark. Each character is told apart by how it moves,
 * and the movement is the habit itself.
 */
import type { Tone } from "../landing/particles";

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
  tone: Tone;
  signals: string[]; // the measured indices this pattern shows up in (docs/PERSONAS.md §2)
  refs: string; // literature behind the hypothesis (docs/PERSONAS.md §2)
}

export const PERSONAS: PersonaMeta[] = [
  {
    key: "revenge_trader",
    name: "Revenge Trader",
    line: "Re-enters fast, bigger and the same way after a loss",
    motion: "leans forward, bounces impatiently, eyes darting; when selected it jumps with a fist pump",
    tone: "amber",
    signals: ["revenge_tendency", "risk_escalation", "stop_discipline_deficit"],
    refs: "Thaler & Johnson 1990; Kahneman & Tversky 1979",
  },
  {
    key: "hopium_holder",
    name: "Hopium Holder",
    line: "Holds and averages down losers, cuts winners early",
    motion: "floats up hopefully while pieces of it drip away",
    tone: "amber",
    signals: ["loss_holding", "stop_discipline_deficit"],
    refs: "Shefrin & Statman 1985; Odean 1998; Arkes & Blumer 1985",
  },
  {
    key: "hyper_scalper",
    name: "Hyper Scalper",
    line: "Trades constantly; the fees eat the edge",
    motion: "buzzes and twitches without rest",
    tone: "amber",
    signals: ["overtrading"],
    refs: "Barber & Odean 2000; Grinblatt & Keloharju 2009",
  },
  {
    key: "momentum_chaser",
    name: "Momentum Chaser",
    line: "Jumps in after the big move has already happened",
    motion: "chases a spark that is always a step ahead",
    tone: "amber",
    signals: ["chasing"],
    refs: "Greenwood & Shleifer 2014; Barber & Odean 2008",
  },
  {
    key: "hesitant_perfectionist",
    name: "Hesitant Perfectionist",
    line: "Waits for the perfect setup and still skips it",
    motion: "edges toward a line and backs away before touching it",
    tone: "amber",
    signals: ["hesitation", "patience"],
    refs: "Schwartz et al. 2002; Loomes & Sugden 1982",
  },
  {
    key: "post_drawdown_cautious",
    name: "Post-Drawdown Cautious",
    line: "Shrinks and exits early after a losing run",
    motion: "stays small and low, shrinking now and then",
    tone: "amber",
    signals: ["post_drawdown_caution", "early_exit"],
    refs: "Thaler & Johnson 1990; Malmendier & Nagel 2011",
  },
  {
    key: "narrative_maxi",
    name: "Narrative Maxi",
    line: "Holds against the price because the story says so",
    motion: "sits still inside its own orbiting story",
    tone: "amber",
    signals: ["loss_holding"],
    refs: "Nickerson 1998 (not separable from Hopium without thesis data)",
  },
  {
    key: "stable_professional",
    name: "Stable Professional",
    line: "The benchmark: fixed risk, stops always, selective",
    motion: "breathes evenly in neat rings",
    tone: "cyan",
    signals: ["patience"],
    refs: "Reference policy (normative control)",
  },
];

export const PERSONA_BY_KEY: Record<string, PersonaMeta> = Object.fromEntries(PERSONAS.map((p) => [p.key, p]));
