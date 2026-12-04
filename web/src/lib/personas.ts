/**
 * The eight personas as characters (DESIGN.md §4, PD-5). Keys match the backend persona files
 * (backend/src/quorum/ensemble/personas/*.yaml). Each persona is drawn as its own expressive
 * character with its own colour (components/characters/, D-043); the movement is the habit itself.
 */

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
  signals: string[]; // the measured indices this pattern shows up in (docs/PERSONAS.md §2)
  refs: string; // literature behind the hypothesis (docs/PERSONAS.md §2)
}

export const PERSONAS: PersonaMeta[] = [
  {
    key: "revenge_trader",
    name: "Revenge Trader",
    line: "Re-enters fast, bigger and the same way after a loss",
    signals: ["revenge_tendency", "risk_escalation", "stop_discipline_deficit"],
    refs: "Thaler & Johnson 1990; Kahneman & Tversky 1979",
  },
  {
    key: "hopium_holder",
    name: "Hopium Holder",
    line: "Holds and averages down losers, cuts winners early",
    signals: ["loss_holding", "stop_discipline_deficit"],
    refs: "Shefrin & Statman 1985; Odean 1998; Arkes & Blumer 1985",
  },
  {
    key: "hyper_scalper",
    name: "Hyper Scalper",
    line: "Trades constantly; the fees eat the edge",
    signals: ["overtrading"],
    refs: "Barber & Odean 2000; Grinblatt & Keloharju 2009",
  },
  {
    key: "momentum_chaser",
    name: "Momentum Chaser",
    line: "Jumps in after the big move has already happened",
    signals: ["chasing"],
    refs: "Greenwood & Shleifer 2014; Barber & Odean 2008",
  },
  {
    key: "hesitant_perfectionist",
    name: "Hesitant Perfectionist",
    line: "Waits for the perfect setup and still skips it",
    signals: ["hesitation", "patience"],
    refs: "Schwartz et al. 2002; Loomes & Sugden 1982",
  },
  {
    key: "post_drawdown_cautious",
    name: "Post-Drawdown Cautious",
    line: "Shrinks and exits early after a losing run",
    signals: ["post_drawdown_caution", "early_exit"],
    refs: "Thaler & Johnson 1990; Malmendier & Nagel 2011",
  },
  {
    key: "narrative_maxi",
    name: "Narrative Maxi",
    line: "Holds against the price because the story says so",
    signals: ["loss_holding"],
    refs: "Nickerson 1998 (not separable from Hopium without thesis data)",
  },
  {
    key: "stable_professional",
    name: "Stable Professional",
    line: "The benchmark: fixed risk, stops always, selective",
    signals: ["patience"],
    refs: "Reference policy (normative control)",
  },
];

export const PERSONA_BY_KEY: Record<string, PersonaMeta> = Object.fromEntries(PERSONAS.map((p) => [p.key, p]));

