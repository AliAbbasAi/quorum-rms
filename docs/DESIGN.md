# Design system & interaction model — B+ (redesign)

> **Status: direction approved 2026-12-04 (D-045); built R-1 to R-5 and signed off by Ali 2026-12-05 (`docs/design/SIGNOFF-BPLUS.md`).** Replaces the
> PD system (signed off 2026-11-28, kept in git history and `docs/design/SIGNOFF.md`). The engine (ingestion, metrics,
> prop check, simulator, personas, progress rules) is unchanged; B+ changes presentation only. Reference mockups:
> `docs/design/explorations/quorum-directions.html` (tab "B+"). Product context: `PRODUCT.md`.

## 1. Direction

- **Product.** Shows prop-challenge traders why their challenges fail (the habits in their own trades) and lets them
  practise until they pass.
- **Character.** Credible, exact, quietly confident. A research-grade trading tool that is a pleasure to use.
- **World.** A trading desk at night: matte near-black, serif headlines like a financial weekly, numbers in mono.
- **Rule of one.** Every screen has **one authored moving moment** and everything around it stays still:
  1. landing: the challenge replay (the equity line draws, breaks the daily-loss floor, the breach window lights);
  2. persona collection: the featured persona's emblem;
  3. analytics: the evidence strip filling trade by trade;
  4. simulator: none beyond the live chart (an operating tool stays calm);
  5. session complete: the underline sweep and the level bar filling.
- **Signature.** The breach line: a dashed amber floor that the equity line crosses, marked with a lime ring.

What stays from before: reward discipline never activity; honest "not enough data yet" states; every number is a
`Measured` with its evidence one tap away; "pattern", never "diagnosis"; study mode turns the progress layer off.

## 2. Tokens

| Token | Value | Use |
|---|---|---|
| `bg` | `#090B0A` obsidian | App background |
| `surface-1` / `-2` / `-3` | `#111412` / `#151A17` charcoal / `#1B211D` | Panels / raised / hover |
| `line` | `#252D28` | Hairlines |
| `ink` / `ink-dim` / `ink-faint` | `#F3F5F2` / `#A3AAA5` / `#707A72` | Text roles (`ink-faint` only for large or non-essential text: 4.0:1) |
| `lime` (`cyan` alias in code) | `#B7FF39` | Primary action, progress, selection, the breach ring. Never decoration |
| `teal` | `#6CC3B4` | Context: the benchmark, secondary lines, max-loss room |
| `amber` | `#C9A24F` | Limits, warnings, the daily-loss floor |
| `buy` / `sell` | `#3FB27F` / `#E0584D` | Order side and P&L only |
| Fonts | **Instrument Serif** display (400, italic for the one emphasised word) · **Instrument Sans** UI · **JetBrains Mono** every number | self-hosted (`@fontsource`) |
| Radius | controls 8 · panels 10–12 · pills only for chips | |
| Depth | surface steps + hairlines; neutral shadows with offset and blur (`0 30px 80px -40px rgba(0,0,0,.9)`); **no coloured glows** | |

Display type: serif at 400 with tracking −0.02em; one italic lime word per headline at most. UI in Instrument Sans
400/500. Numbers in JetBrains Mono with tabular figures.

## 3. Persona emblems (replace the D-043 characters)

Each persona is a refined animated emblem in its own colour inside a thin ring; the motion is the habit:

| Persona | Colour | Emblem and motion |
|---|---|---|
| Revenge Trader | `#E0584D` | a line that drops and climbs back, drawn again and again |
| Hopium Holder | `#A594F9` | a dot floating up a rising line while a drop falls away |
| Hyper Scalper | `#E8C547` | seven ticks that never stop moving |
| Momentum Chaser | `#4FBF7A` | a dot chasing up an arrow that stays ahead |
| Hesitant Perfectionist | `#C9CED8` | a ring that approaches a dashed line and backs off |
| Post-Drawdown Cautious | `#7F8AA3` | a shield that contracts and relaxes |
| Narrative Maxi | `#D9A16B` | a core with a story orbiting it |
| Stable Professional (benchmark) | `#6CC3B4` | an even wave drawn steadily |

Colour lives inside the emblem and its selected panel tint only. Reduced motion shows the finished still. The emblem is
presentation: it never shows an emotion and never invents a number.

## 4. Progress layer (unchanged rules, D-042)

XP for kept stops, calm after a loss, standing aside without a setup and finishing inside prop limits; never for wins,
P&L, trade count, size or leverage. Levels, two streaks, four badges. Level-up: a short underline sweep and the level bar
filling (no confetti, no coloured glow). Losses and breaches are stated calmly with the evidence. Off in study mode
(D-044).

## 5. Motion

Exponential ease-out (`cubic-bezier(.16,1,.3,1)`) from an already-visible state; exits faster than entries; one moment
per screen (§1). Reduced motion: still frames, no loops.

## 6. Accessibility (unchanged bar)

WCAG 2.1 AA; axe clean and Lighthouse accessibility ≥ 90 on every screen; keyboard paths everywhere; accessible names
start with the visible text; colour is never the only signal; 44 px targets.

## 7. Build order (each step: screenshots for Ali before the next)

| Step | Delivers |
|---|---|
| **R-1** ☑ | Fonts (Instrument Serif / Sans, JetBrains Mono) and tokens; landing with the challenge replay, the two hero doors and the emblem strip; persona emblems everywhere the characters were (characters removed); landing JS 80.6 KB gzip |
| **R-2** ☑ | Persona collection: featured persona (its emblem is the one moving thing, tinted spotlight, what Quorum measures, literature) beside eight selectable rows with the benchmark marked; you vs personas as hairline rows with lime for the closest and teal for the benchmark; ensemble tiles with still emblems and each decision in serif; the old character wrapper removed |
| **R-3** ☑ | Door A without particles: the drop zone and the scan use the trade-tick motif (one tick per trade, read left to right, with the report's real counts); reveal levels without bursts; profile opens "What your trades *say*" with the strongest pattern (serif value, evidence strip that fills trade by trade, the screen's one moment) beside edge and the closest persona; upload headline "Replay your *challenge*." |
| **R-4** ☑ | Progress card (serif level number, thin lime bar, hairline streak rows, drawn check badges); finished banner "Session *complete*." with discipline XP rows, the total and the level bar filling; level-up as a serif "Level *n*" with the underline sweep and the bar (no mascot, no particles); Quo removed; the terminal takes B+ through the tokens |
| **R-5** ☑ | Dead particle, brain and character code removed; sans wordmark; toasts without the side bar; chart lines in B+ roles (EMA and order lines teal, balance off-white, lime only for selection); phone layouts fit at 375 px; Lighthouse accessibility 100 on all 13 screens; sign-off walkthrough `docs/design/SIGNOFF-BPLUS.md` with 22 screenshots |
