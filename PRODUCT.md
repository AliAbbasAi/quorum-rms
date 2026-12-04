# Product

Quorum (academic name RMS) is a behavioral trading and market-simulation research system: it shows traders the
execution habits that cost them money, from their own trade history or from a practice simulator, and checks whether
that history would survive a prop-firm evaluation. A FAST-NUCES Business Analytics final-year project, built to be
launched as a real product afterwards.

## Platform

web

## Stack

Vite + React 19 + TypeScript, Tailwind v4 with project tokens, Motion, lightweight-charts v5; FastAPI + Pydantic v2
backend, SQLite in dev. See `CLAUDE.md` and `docs/ARCHITECTURE.md`.

## Users

**Primary: prop-challenge aspirants.** Traders preparing for funded-account evaluations (FTMO / Breakout / FundingPips
style), mostly Gen Z and early-career, crypto and futures, who keep failing challenges on daily-loss and max-loss rules
rather than on lack of edge. They want to know why they fail and to practise passing.
Secondary: the FYP jury and the face-validity study participants, who judge the product's credibility.

## Product Purpose

Turn trading discipline into something people can see, practise and level up. Three capabilities:
1. Behavioral analytics: measurable execution leaks (post-loss re-entry, size escalation, overtrading, early exits,
   loss holding, stop violations, chasing, hesitation), edge and risk, and a prop-rule replay with the breach and the
   behavior that caused it.
2. Trading simulation: a Binance-style replay terminal on real historical candles with practice money.
3. Learning and coaching: eight trader personas as a character system, discipline-only progression, challenges and
   feedback.

## Positioning

"A game that happens to teach people how to become better traders." Duolingo's engagement philosophy (characters,
progression, celebrations, streaks, micro-interactions) without its visual identity, inside a product credible enough
for a behavioral-finance research jury. Not another trading dashboard, not a banking app, not a cartoon game.

## Operating Context

Desktop first for the terminal and analysis (traders at a desk, often at night); phone for the reveal, progress and
personas. The face-validity study runs on a lab laptop in study mode (progress layer off).

## Capabilities and Constraints

- Every number shown is a deterministic `Measured` value with its evidence one tap away; LLMs only narrate.
- Gamification rewards discipline only: kept stops, calm after a loss, standing aside without a setup, finishing
  inside prop limits. Never wins, P&L, trade count, size or leverage.
- User-facing language says "pattern", "index", "in your data"; never "diagnosis", "disorder", "clinical", and never
  names an emotion as measured about the user.
- Synthetic data is always labelled. Practice prop models are independent, not affiliated with any firm.
- Study mode turns the excitement layer off (D-044).

## Brand Commitments

- Name: Quorum. Mascot: Quo, a particle creature (original, no likeness to any existing mascot).
- Eight personas: Revenge Trader, Hopium Holder, Hyper Scalper, Momentum Chaser, Hesitant Perfectionist,
  Post-Drawdown Cautious, Narrative Maxi, Stable Professional (the benchmark). Hopium is never an owl or bird.
- Ali's exploration brief (2026-11-28) proposes "Institutional Futurism × Playful Gamification": obsidian #090B0A,
  charcoal #151A17, off-white #F3F5F2, electric lime #B7FF39 used sparingly, muted grey #707A72, borders #252D28,
  restrained semantic green / red / amber, muted teal secondary; a contemporary sans plus a refined mono for numbers.
  Under exploration, not yet adopted (the shipped system is in `docs/DESIGN.md`).

## Evidence on Hand

Current app and its signed-off design (`docs/DESIGN.md`, `docs/design/SIGNOFF.md`, 22 screenshots in
`docs/design/signoff/`, `docs/design/Quorum-walkthrough.pdf`). Persona definitions and literature in `docs/PERSONAS.md`.
No real-user research yet; the face-validity study is in P7.

## Product Principles

1. Discipline is the score. Nothing rewards trading more or risking more.
2. Honest by construction: "not enough data yet" is a designed state, not an error.
3. Characters explain; numbers prove. Personas carry feeling, measurements carry evidence.
4. Credible first moment: a prop-challenge trader should trust it within five seconds.
5. Celebrate small wins; state losses and breaches calmly, never with shame or red flashes.

## Accessibility & Inclusion

WCAG 2.1 AA; axe clean and Lighthouse accessibility ≥ 90 on every screen (currently 100). Keyboard paths for both
doors, the order panel and every celebration; reduced motion gives still poses; colour is never the only signal;
44 px targets.
