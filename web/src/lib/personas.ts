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
}

export const PERSONAS: PersonaMeta[] = [
  {
    key: "revenge_trader",
    name: "Revenge Trader",
    line: "Re-enters fast, bigger and the same way after a loss",
    motion: "flinches, then lunges forward bigger",
    tone: "amber",
  },
  {
    key: "hopium_holder",
    name: "Hopium Holder",
    line: "Holds and averages down losers, cuts winners early",
    motion: "floats up hopefully while pieces of it drip away",
    tone: "amber",
  },
  {
    key: "hyper_scalper",
    name: "Hyper Scalper",
    line: "Trades constantly; the fees eat the edge",
    motion: "buzzes and twitches without rest",
    tone: "amber",
  },
  {
    key: "momentum_chaser",
    name: "Momentum Chaser",
    line: "Jumps in after the big move has already happened",
    motion: "chases a spark that is always a step ahead",
    tone: "amber",
  },
  {
    key: "hesitant_perfectionist",
    name: "Hesitant Perfectionist",
    line: "Waits for the perfect setup and still skips it",
    motion: "edges toward a line and backs away before touching it",
    tone: "amber",
  },
  {
    key: "post_drawdown_cautious",
    name: "Post-Drawdown Cautious",
    line: "Shrinks and exits early after a losing run",
    motion: "stays small and low, shrinking now and then",
    tone: "amber",
  },
  {
    key: "narrative_maxi",
    name: "Narrative Maxi",
    line: "Holds against the price because the story says so",
    motion: "sits still inside its own orbiting story",
    tone: "amber",
  },
  {
    key: "stable_professional",
    name: "Stable Professional",
    line: "The benchmark: fixed risk, stops always, selective",
    motion: "breathes evenly in neat rings",
    tone: "cyan",
  },
];

export const PERSONA_BY_KEY: Record<string, PersonaMeta> = Object.fromEntries(PERSONAS.map((p) => [p.key, p]));
