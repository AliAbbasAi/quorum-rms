# PD sign-off walkthrough

> **Status: signed off by Ali on 2026-11-28** (BUILD_PLAN PD DoD: Ali signs off the design from screenshots and a live
> walkthrough before the face-validity study starts). Screens, decisions and checks as of PD-6, 2026-11-28.

All screenshots in `signoff/` come from `web/e2e/signoff.spec.ts` on an isolated database with the **synthetic** sample
file (`data/synthetic/fixtures/revenge_n60_s7.csv`) and the offline BTC candle fixture. No private data appears in any
of them. To regenerate:

```
cd web
SIGNOFF=1 npx playwright test e2e/signoff.spec.ts
```

## 1. Walk it live

`make dev`, then open <http://localhost:5173> and follow the two doors. Study mode: open any page with `?study=1`
(turn it off with `?study=0`).

## 2. Screens

| # | Screen | Screenshot | What to look at |
|---|---|---|---|
| 1 | Landing: brain | `01-landing-brain.jpg` | Hero copy, the particle brain, nothing else competing |
| 2 | Landing: two doors | `02-landing-doors.jpg` | The brain bursts into the doors on scroll |
| 3 | Landing: the cast | `03-landing-cast-selected.jpg` | Eight characters (D-043); a selected one reacts and opens its detail panel with the indices Quorum measures and the literature |
| 4 | Door A: drop | `04-upload.jpg` | Drop zone swarm, the three levels promised |
| 5 | Scan | `05-scan.jpg` | Real counts from the report; skippable |
| 6 | Reveal, level by level | `06-reveal-level.jpg` | One pattern per level with its evidence one tap away |
| 7 | Profile | `07-profile.jpg` | Summary strip (strongest pattern, edge, closest persona), then patterns |
| 8 | You vs personas | `08-profile-personas.jpg` | "Not enough data yet" states honest; characters follow your measured indices |
| 9 | Prop check | `09-prop-check.jpg` | Calm verdict, breach explained with evidence, no red flash |
| 10 | Analytics | `10-analytics.jpg` | Equity, drawdown, daily P&L, calendar |
| 11 | Door B: simulator start | `11-sim-start.jpg` | Progress card beside the form |
| 12 | Guided terminal | `12-guided-terminal.jpg` | Decision panel |
| 13 | Session finished | `13-session-finished.jpg` | What the session earned (discipline only) |
| 14 | Backtest terminal | `14-backtest-terminal.jpg` | Binance-style layout, drawing rail, order ticket |
| 15 | Persona ensemble | `15-ensemble.jpg` | Characters on the tiles; persona model states labelled "not a reading of you" |
| 16 | History | `16-history.jpg` | Every session, newest first |
| 17 | Characters sheet | `17-characters.jpg` | All eight, their motions, strength slider (sample values) |
| 18 | Study mode | `18-study-mode.jpg` | Progress and sound switches gone, "Study mode" shown |
| 20 | Phone: doors | `20-phone-doors.jpg` | 375 px |
| 21 | Phone: cast | `21-phone-cast.jpg` | Characters at about 104 px |
| 22 | Phone: profile | `22-phone-profile.jpg` | Summary tiles stack |
| 23 | Phone: terminal | `23-phone-terminal-tools.jpg` | Drawing tools folded into one menu button |

## 3. DoD checks (BUILD_PLAN PD)

| Check | Result |
|---|---|
| e2e on every screen | 17 tests pass (`make e2e`), incl. study mode and the phone tool menu |
| axe on every screen | zero WCAG 2.1 AA violations on every screen the e2e visits |
| Lighthouse accessibility ≥ 90 | 100 on all 13 screens (§4) |
| Existing behaviour unchanged | backend 493 tests pass; no metric, rule, score, schema or API contract changed by PD except the additions logged below |
| Features removed | none; PD-5 particle avatars replaced by the characters (D-043) |

Decisions made during PD: D-041 (chart engine), D-042 (progress rules), D-043 (expressive characters), D-044 (study
mode). Additions to the API: `GET /api/progress`, `GET /api/progress/runs/{id}`, `GET /api/sessions` (read-only; counts
and game state whitelisted, no new metrics).

## 4. Lighthouse accessibility

Lighthouse 12, accessibility category only, on Playwright's Chromium against the built app with an isolated database
(synthetic sample session, offline candles), 2026-11-28. Bar: ≥ 90.

| Screen | Route | Score | Failed audits |
|---|---|---|---|
| Landing | `/` | 100 | none |
| Upload | `/upload` | 100 | none |
| Preview | `/s/:id/preview` | 100 | none |
| Reveal | `/s/:id/reveal` | 100 | none |
| Profile | `/s/:id/report` | 100 | none |
| Prop check | `/s/:id/prop` | 100 | none |
| Analytics | `/s/:id/analytics` | 100 | none |
| History | `/sessions` | 100 | none |
| Simulator start | `/sim` | 100 | none |
| Terminal | `/sim/:id` | 100 | none |
| Ensemble | `/ensemble` | 100 | none |
| Components | `/dev/components` | 100 | none |
| Not found | `/nope` | 100 | none |

Fixed on the way: the profile's summary tiles, pattern bars and metric rows had accessible names that did not start
with their visible text (`label-content-name-mismatch`, WCAG 2.5.3); the visible text is now the name.

## 5. Not verified, or open

- **Animation smoothness.** Frame timings could not be measured reliably because the in-app browser pane was hidden
  during the checks (the browser throttles hidden pages). Idle loops pause off screen and under reduced motion. Worth a
  look on the study laptop during the live walkthrough.
- **Persona model states** on the ensemble tiles use emotion words (fear, greed, ...) for the persona model, labelled
  "not a reading of you" (P5). They never describe the user.
- Outside design: the ETF and CPI event times still need checking against primary sources; the live LLM run is
  first in P7 (D-040).

## 6. Sign-off

- [x] Ali approves the design from these screenshots (date: 2026-11-28). A live walkthrough on the study laptop is still
  worth doing before the study, to watch animation smoothness (§5).
