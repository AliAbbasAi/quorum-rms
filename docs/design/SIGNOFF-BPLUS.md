# B+ redesign sign-off walkthrough

> **Status: signed off by Ali on 2026-12-05.** The B+ direction was approved on 2026-12-04 (D-045) and built in R-1 to R-5
> on `phase/pd2-redesign`. The PD sign-off (`SIGNOFF.md`, 2026-11-28) records the design it replaces.

Screenshots in `signoff-bplus/` come from `web/e2e/signoff.spec.ts` on an isolated database with the **synthetic**
sample file and the offline BTC candle fixture; no private data appears. Regenerate with
`cd web` then `SIGNOFF=1 npx playwright test e2e/signoff.spec.ts`. Walk it live with `make dev`.

## Screens

| # | Screen | What changed in B+ |
|---|---|---|
| 01 | Landing | "Your challenge didn't fail on *edge*." with the challenge replay breaking the daily-loss floor; the two hero links are the doors |
| 02 | How it works | Replay your challenge, see the habit that broke it, practise until it holds |
| 03 | Persona collection | One featured persona (moving emblem, what Quorum measures, literature) beside eight rows |
| 04 | Upload | "Replay your *challenge*." and the trade-tick drop zone |
| 05 | Scan | Your trades read tick by tick with the report's own counts |
| 06 | Reveal | Levels without particle bursts |
| 07–08 | Profile | "What your trades *say*": strongest pattern with a serif value and an evidence strip that fills, edge and closest persona; persona rows |
| 09 | Prop check | Calm verdict in serif, breach with the trade strip |
| 10 | Analytics | Balance line in off-white, B+ type |
| 11 | Simulator start | Progress card with a serif level number |
| 12–14 | Terminal | Guided panel, "Session *complete*.", the backtest terminal (EMA and order lines in teal, lime only for actions) |
| 15 | Ensemble | Still emblems, each decision in serif |
| 16 | History | Unchanged structure, B+ type |
| 17 | Emblems sheet | All eight emblems |
| 18 | Study mode | Progress and sound off |
| 20–23 | Phone | Landing, cast, profile, terminal tool menu at 375 px |

## Checks

| Check | Result |
|---|---|
| e2e on every screen | 17 pass (`make e2e`) |
| axe on every screen | zero WCAG 2.1 AA violations |
| Lighthouse accessibility ≥ 90 | 100 on all 13 screens, no failed audits (Lighthouse 12, isolated server, synthetic sample, 2026-12-05) |
| Engine unchanged | backend tests unchanged; no metric, rule, schema or API contract touched by B+ |
| Removed | particle brain, swarm and bursts; Quo; the D-043 characters (replaced by emblems, D-045) |

## Not verified

Animation smoothness on the study laptop (the in-app browser pane was hidden or throttled during checks).

## Sign-off

- [x] Ali approves the B+ design (date: 2026-12-05). A live look at animation smoothness on the study laptop is still
  worth doing before the study.
