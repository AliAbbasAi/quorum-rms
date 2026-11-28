# Build plan

Each phase: its own branch `phase/pN-name`, merged to `main` only when DoD passes. Claude Code does not start the next phase unprompted.
Status legend: ☐ not started · ◐ in progress · ☑ done

| Phase | Name | Status |
|---|---|---|
| P0 | Constitution (these docs) + repo reset | ☑ |
| P1 | Foundation + ingestion + behavioral/systematic engine | ☑ |
| P2 | Prop rule evaluator | ☑ |
| P3 | API + web: upload → reveal → report (working prototype UI, D-027) | ☑ |
| P4 | Market data + replay simulator (BTC/ETH), laid out as a trading terminal | ☑ |
| P5 | Persona ensemble VS-1 (3 personas + scenario + meta) | ☑ (live LLM run deferred, D-040) |
| P6 | Full ensemble (8 personas), persona audit, historical event scenarios | ☑ |
| PD | Design phase: terminal look, information architecture, merge/remove features (D-027) | ◐ |
| P7 | PDF report + validation package (provenance table, replay results, face-validity study) | ☐ (first: live LLM run, D-040) |
| P8 | Startup track: prop challenge mode, auth, payments, hosting | ☐ (gated) |

---

## P0 — Constitution + repo reset
- Old planning docs removed from `main` (they remain in git history; record the last commit hash in DECISIONS.md)
- This doc set committed; README explains the project in one screen
- DoD: `main` contains only CLAUDE.md, README.md, .gitignore, docs/*

## P1 — Foundation + engine
Scope: backend skeleton (uv, ruff, mypy, pytest, Makefile), `schemas/`, `ingestion/` (3 presets + generic mapping), `engine/behavioral` (F01–F12, F15, F18 — the journal-computable set), `engine/systematic` (S01–S14), `engine/evidence.py` (Wilson, bootstrap, tiers), synthetic generator script.
Data: Ali's own real export as the first real fixture (anonymized, committed only if he agrees) + seeded synthetic sessions with known injected patterns.
Tests: every feature has (a) a hand-computed tiny fixture test, (b) an injected-pattern synthetic test (inject revenge → F01 high; inject none → F01 ≈ 0), (c) insufficient-data test.
DoD: `make test` green; CLI `python -m quorum.report path/to.csv` prints a JSON report of Measured objects for a real CSV; Measured-only test passes.
Result (2026-11-25): DoD met. `make test` 142 passed; `make lint` clean; engine coverage 96%.
Real-data smoke test run locally on Ali's 72-trade history (kept in `data/private/`, not committed):
exit 0, 72/72 rows valid. That history was transcribed from an app screen and has no timestamps, so it
ran in sequence-only mode (D-019) and timing/day/session metrics were correctly `not_computable`.
Expectancy, profit factor and max drawdown reconcile exactly with an independent spreadsheet of the same
trades. Open: verify presets on real platform exports (U-08), scratch threshold (U-09).
Addendum (2026-11-27, D-035): import hardening from `docs/research/CSV_AUDIT.md` problems 1-9 (number and date
styles per file with mapping overrides, `%` refused, currency symbols, title lines, blank and total rows,
UTF-16, partial-index labels) and the new breakeven rule (U-09 resolved). U-08 still open.

## P2 — Prop evaluator
Scope: rule YAML schema + 3 presets, timeline replay, breach attribution, Monte Carlo pass probability.
Tests: edge cases listed in PROP_RULES.md §6.
DoD: CLI `python -m quorum.prop path/to.csv --preset two_step_standard --size 10000` outputs pass/fail + attribution on a real CSV.
Result (2026-11-25): DoD met. `make test` 169 passed; `make lint` clean. Run locally on Ali's 72-trade history
(sequence-only, D-019): all three presets exit 0 with `incomplete` (no breach; daily rules `not_evaluable`
without timestamps). Attribution exercised on the same real data with a stricter custom 3% rule set
(breach on the last trade; flagged share hand-verified). Pass probability uses single-trade resampling here.
Update (2026-11-26): rule schema v2 + 11 verified firm profiles (D-022, D-023); golden tests from the firms' own
examples; `make test` 198 passed. Real history run through 8 firm profiles at 5k: Breakout Turbo (3% static)
fails on the last trade, all others incomplete; equity-based, open-risk and timing rules await P4 or a
timestamped export.

## P3 — API + web (first UI at final quality)
Scope: FastAPI routes (`/uploads`, `/sessions/{id}/report`, `/sessions/{id}/prop`), SQLite persistence, web app with screens 1–5 from DESIGN.md, component set from DESIGN.md §7.
Tests: API integration tests; frontend component tests; one Playwright e2e (upload sample → reveal completes).
DoD: Ali uploads his own CSV in the browser and gets the reveal + report + prop check without errors; Lighthouse accessibility ≥ 90.
Note (2026-11-26, D-027): P3's UI is a working prototype, not final quality. A design pass (D-026) fixed two wrong numbers and replaced the card grid; final design waits for phase PD.
Result (2026-11-26): DoD met. Backend `make test` 204 passed, web 23 passed, `make lint` clean (ruff, mypy --strict, tsc, eslint). Playwright e2e 4 passed with zero axe (WCAG 2.1 AA) violations on every screen. Lighthouse accessibility 100 on all six screens. Ali's own workbook (.xlsx, no dates) driven through the real UI: upload, mapping, preview 72/72, reveal, report and prop check with no browser errors (private screenshots in `data/private/screens/`). Decisions: D-024, D-025.

## P4 — Replay simulator
Scope: `market/` Binance klines fetch + parquet cache + as-of snapshot; scenario manifests; sim session engine (decision points, fills, fees, liquidation); intent capture; sim sessions flow into the same engine.
Tests: as-of no-leakage test; fill/fee/liquidation math; deterministic replay from seed.
DoD: a full sim session on a historical BTC window produces a CanonicalSession and a report including sim-only features (F13, F14, F16, F19–F21).
Result (2026-11-26): DoD met. `scripts/sim_done_check.py --seed 12` played all 51 decision points (40 scheduled + 11 after a trade closed) on 288 real Binance BTCUSDT 15m candles from Sept 2024 with a seeded scripted policy (`data_origin = synthetic`: behavior is scripted, only prices are real), finalized a CanonicalSession (13 trades) and built a report containing every simulator feature as `Measured`: F13 0.23 (n=13), F16 median 19.8 s (n=51), F22 0.92 (n=12) computed; F14, F15, F17, F19, F20, F21 `insufficient_data` with the count still needed. The same run under Breakout Turbo 5k stayed within limits. The flow also runs in the browser (terminal, report, prop check). Backend `make test` 244 passed; web 30 passed; Playwright e2e 5 passed with zero axe violations (incl. the terminal); `make lint` clean. Tests cover no leakage of future candles, fills/fees/gaps/stop-first/liquidation by hand, leverage cap, deterministic replay and live breaches per firm boundary. Decision: D-028. Open: U-11 (one session rarely has enough events for most sim features).
Addendum (2026-11-26, D-029, Ali's request): free-play replay mode added and made the default; guided mode kept. Chart plays at 1x/2x/5x/10x, market Buy/Sell, TP/SL as prices (editable), close 25-100%, live limits per candle, exit markers at the fill price. Checked by hand in the browser on a real BTC window: market buy filled at the visible close, the stop triggered at exactly its price while playing (net -25.41 = move -21.42 and fees 2.00 + 1.99). `sim_done_check.py --mode free` (seeds 11-13, scripted, synthetic): F13 and F22 measurable every time, F14/F17/F19/F21 in some windows. Backend 250 passed, web 33 passed, e2e 6 passed with zero axe violations (guided and replay). `scripts/dev.py` fixed so a backend reload no longer stops the web server on Windows.
Addendum 2 (2026-11-26, D-030): trading parity with Binance USD-M one-way mode per `docs/SIM_SPEC.md`: Sell
reduces / closes / flips, Market / Limit / Stop-Market, reduce-only, cancel and modify, position and attached
TP/SL (attached ones from the next candle), draggable SL / TP / order lines with side checks, leverage 1-20x,
maker 0.02% / taker 0.05% (unverified, conservative), tier-1 maintenance margin, liquidation price shown.
Acceptance cases S01-S20 pass; one bug found and fixed while testing (margin for resting orders was valued at
the order price instead of the current price). Backend 266 passed, web 33, e2e 6 with zero axe violations.
Addendum 3 (2026-11-26, D-031): backtesting mode per `docs/SIM_SPEC_V2.md`. Replay on a 1-minute clock from a chosen
date (or random) with two years of chart history (checked live: 730 daily candles back to 2022-09-03 for a 2024-09-02
start), timeframes 1m-1D with the forming candle, speeds 1x-60x, jump to next day / Asia / London / New York open
with every skipped minute checked, dates shown or hidden, EMA 20/50/200, volume, horizontal line / trend line /
rectangle. Hidden context on 15m mapped per minute; equity marks stored per 15 minutes and shown to reproduce the
per-minute breach exactly. Real fixture: 7,200 Binance 1m candles. Bugs found by hand and fixed: chart jumped
after a timeframe switch; one click counted twice collapsed a trend line. Backend 276 passed, web 36, e2e 6 with
zero axe violations. Click-on-chart start picker added after (checked live: a click set 2023-01-21, the replay
opened there with 730 days of history). The Binance downloader now retries DNS / connection errors and 429 / 5xx
(a DNS blip had failed a session start). Backend 278 passed, web 36, e2e 7.
STE-1 (2026-11-27, D-032, `docs/research/STE_RECONCILIATION.md`): persistent trading accounts, append-only
account ledger and session events (database triggers), order lifecycle with reasons, idempotent `client_order_id`,
0.01% slippage on market and stop fills, Binance funding history settled on open positions, instrument rounding.
Checked live on 2024-09-02 BTC: entry 57,273.83 = 57,268.10 x 1.0001; a repeated order key placed one order; two
funding settlements matched Binance's rates for that day; ledger summed exactly to the account balance, equal to the
session's final balance. Backend 292 passed, web 36, e2e 7 with zero axe violations.
STE-2 (2026-11-27, D-033): server-computed order review for both sides (size, fee, margin, liquidation after the
fill, risk to the stop, refusal reason), practice risk limits (max position value, trades per day, risk per trade
with a required stop) enforced at acceptance and at trigger, buffers to the daily and max-loss floors (shown from
the first screen), data status badge, history tabs (orders with reasons, fills with reference / fill / slippage,
ledger, event timeline). Checked live on 2024-09-02 BTC with FTMO rules and a 1% risk limit: without a stop both
sides were refused with the reason; with SL 57,000 the buy review showed 0.017 BTC, fee $0.49, margin $97.37, risk
$4.66 (0.05%), all equal to the hand calculation, and the sell side was refused. Bugs found and fixed while testing:
floors were empty before the first candle; history times lost their UTC zone through SQLite and showed in local
time; hidden-date sessions leaked the real date through event times and the scenario id. Backend 300 passed,
web 36, e2e 7 with zero axe violations.
STE-3 (2026-11-27, D-034): analytics for a session (`/s/{id}/analytics`) and an account since its last reset
(`/accounts/{id}`): net P&L, return and max drawdown as `Measured`, equity with drawdown by trade number, daily
P&L, a calendar, breakdowns by side / market / exit reason reusing S01, S03, S05, costs (gross, fees, funding,
slippage, net) and a filterable trade list. Checked live on a 9-trade practice account: the account curve equals
the ledger balance after every session and ends at it; gross 197.73 - fees 140.07 + funding 1.22 = net 58.89.
Bugs found and fixed while testing: the account curve interleaved two sessions that replayed the same day (now in
session order, by trade number); USDT values showed without a currency; a calendar cell failed contrast.
Backend 306 passed, web 38, e2e 7 with zero axe violations.

## P5 — Ensemble VS-1
Scope: persona YAML schema, policy engine, 3 personas (revenge_trader, stable_professional, hopium_holder), scenario layer, LangGraph graph, LLM guards, meta aggregate + narration, fake LLM for tests.
Tests: schema validation, malformed LLM output → fallback, timeout → partial run, numeric guard.
DoD: one historical event → 3 persona reactions + meta synthesis rendered in the web app; `policy_only` and `policy_bounded_llm` both run.
Result (2026-11-27, D-036, `docs/ENSEMBLE_SPEC.md`): built; DoD met except one item. FTX collapse (BTCUSDT 15m, as_of
2022-11-08 20:00 UTC) run on 972 real Binance candles in all 5 persona states and in the browser (`/ensemble`): chart up
to as_of only, 3 persona tiles, meta panel, provenance. Facts at as_of: 18,238 USDT, -12.47% over 24h, 12.65% below the
24h high, volatility high, trend down. `policy_only` runs for real; `policy_bounded_llm` runs only against the fake
client so far (guards, retry, fallback, timeout -> partial all tested): **a live LLM run needs Ali's
ANTHROPIC_API_KEY in `.env`** — that is the open DoD item. **Deferred by D-040** to a checkpoint before P7. Backend 383 passed (56 new), web 38, e2e 8 with zero axe
violations, `make lint` clean. Bugs found while testing: the chart's label nested focusable canvas elements (axe
nested-interactive; now a figure with caption); a fake LLM shared between parallel nodes would race (node name now
passed per call, each node keeps its own call log).

## P6 — Full ensemble + audit
Scope: remaining 5 personas; FTX Nov 2022, spot ETF Jan 2024, one CPI print as scenarios; persona audit suite (PERSONAS.md §7); comparator (user vs personas).
DoD: audit report generated from code; all 8 personas pass their direction tests (or failures documented honestly).
P6a (2026-11-27, D-037, `docs/ENSEMBLE_SPEC_P6.md`): the 5 remaining personas with rules, a `flat_in_drawdown` state,
events spot ETF (2024-01-11 16:00 UTC) and CPI (2022-11-10 14:00 UTC), 8 tiles on `/ensemble`. All 3 events run on 972
real Binance candles each with all 8 personas in every state (CPI as_of: +5.9% over the last hour, consistent with a
13:30 UTC release; both dates still to verify against primary sources). Backend 456 passed, web 38, e2e 8 with zero axe
violations, lint clean. Next: P6b audit, P6c comparator.
P6b (2026-11-27): persona audit built (`ensemble/audit.py`, `scripts/persona_audit.py`) and run once on 23 real windows
x 5 seeds x 8 personas = 920 simulator sessions, profiled by the same report engine as uploads; report generated to
`docs/research/PERSONA_AUDIT.md`, interpretation in `PERSONA_AUDIT_NOTES.md`. Results as observed: identifiability
pass (85.1%), distinctness fails on the one pair PERSONAS.md predicted (Hopium vs Narrative, 0.025 nats), direction
12 pass / 7 fail / 6 not testable. Most failures trace to measurement: the F10 simulator variant and the overtrading
input `sim.action_rate_gap` are specified but not implemented (conflicts C1, C2, waiting for a decision), and two
indices saturate. Bug found by the audit and fixed: a short position fell through to the benchmark's flat rules.
D-038 (2026-11-27, Ali: fix first): the F10 and F06 simulator variants implemented (`rules-2026.11.2`); audit re-run
unchanged otherwise: direction 15 pass / 6 fail / 4 not testable (overtrading and stop discipline now pass); run 1
kept as `PERSONA_AUDIT_run1_rules-2026.11.1.md`. Remaining failures are index saturation and F19's definition.
P6c (2026-11-27, D-039): comparator built (archetype similarity per METRICS.md §5 with the benchmark reported
apart; simulator policy fit by likelihood) with a "You vs personas" section on the report. All 8 personas recovered
from their own simulator sessions; synthetic histories map to their generating pattern. Backend 484 passed, web 38,
e2e 8 with zero axe violations, lint clean. **P6 DoD met**: audit generated from code, failures documented. Still to
verify by hand: the ETF and CPI event times against primary sources.

## PD — Design phase (after P6, before P7; D-027)
Scope: one information architecture for the whole product with the trading terminal (simulator) as the main screen and analysis / prop check / personas as its panels; final visual design; merge or remove features that do not earn their place; update DESIGN.md first, then implement.
Tests: e2e and axe on every screen; Lighthouse accessibility ≥ 90; existing behaviour unchanged unless a feature is deliberately removed (logged in DECISIONS).
DoD: Ali signs off the design from screenshots and a live walkthrough before the face-validity study starts.

PD-1 to PD-6 (2026-11-27 to 2026-11-28, D-041 to D-044): landing, Binance-style terminal and drawing engine, Door A
flow, progress layer, profile and history, expressive persona characters, study mode, phone polish. Backend 493 passed,
web unit 60, e2e 17 with axe, Lighthouse accessibility 100 on all 13 screens, lint clean. **Remaining for PD DoD:**
Ali's sign-off from `docs/design/SIGNOFF.md` and a live walkthrough.

## P7 — Report + validation
Scope: WeasyPrint PDF; `research/PROVENANCE.md` (archetype → bias → source → rule); historical replay comparison write-up (facts vs model output vs interpretation, separated); face-validity study protocol, consent form, survey, results analysis script.
DoD: PDF exports for a real session; study run with real participants; results reported as observed, including null results.

## P8 — Startup track (only after P7 or explicit decision)
Prop challenge mode on live Binance streams, accounts, payments (provider that supports Pakistan), hosting, Discord. Separate DECISIONS entry required before starting.
