# Decisions log

Format: ID · date · decision · why. Locked unless a later entry supersedes it.

## Locked

| ID | Date | Decision | Why |
|---|---|---|---|
| D-001 | 2026-11-25 | Restart the build in `quorum-rms`; old planning docs removed from `main`, kept in git history (last pre-restart commit: `f5c5dfef51d97570b40fa24ec5a084c8a1e29c3e`) | Previous attempt produced 215 KB of plans and no code across too many tools |
| D-002 | 2026-11-25 | Claude Code is the only builder; planning happens in docs committed to the repo | Inconsistency came from relaying code across tools |
| D-003 | 2026-11-25 | Three lenses over one canonical schema: behavioral, systematic, prop check | Unifies the "neuroscience" and "systematic" ideas and the prop idea |
| D-004 | 2026-11-25 | 10-node ensemble (scenario + 8 personas + meta) and validation study are mandatory | Jury approved them |
| D-005 | 2026-11-25 | Personas are the explanation layer on top of deterministic metrics, built after the engine | Metrics must exist before anything can explain them |
| D-006 | 2026-11-25 | CSV from any platform via presets + generic column mapping | Users come from many venues |
| D-007 | 2026-11-25 | Simulator market data from Binance public endpoints (no key), cached; BTC/ETH for FYP | Free, deep history, matches crypto-perp focus |
| D-008 | 2026-11-25 | Journal symbols are free strings; sim restricted to BTCUSDT/ETHUSDT | Generic import, bounded sim |
| D-009 | 2026-11-25 | `Measured` wrapper for every user-facing number; LLMs never originate numbers | Traceability, jury defensibility |
| D-010 | 2026-11-25 | Name: "behavioral persona ensemble", not swarm, until round-2 interaction exists | Accuracy of claims |
| D-011 | 2026-11-25 | Engine first, then one UI flow at final quality; design system defined in P0 | Avoid bolted-on UI; avoid building ten 60% screens |
| D-012 | 2026-11-25 | Gamification rewards rule adherence, never activity | Rewarding activity would reinforce overtrading |
| D-013 | 2026-11-25 | Prop presets are generic; no firm names or branding; no cash prizes. **Naming clause superseded by D-022** | Trademark and contest/prize legal exposure |
| D-014 | 2026-11-25 | SQLite dev, Postgres deploy; Docker only at deploy | Proportional infrastructure |
| D-015 | 2026-11-25 | ML ladder T0→T3; no supervised psychology classifier without valid labels | Research integrity |
| D-016 | 2026-11-25 | P1 engineering assumptions filling gaps in METRICS.md, all in `backend/src/quorum/rules.py` under `rules-2026.11.0`: F18 drawdown X = 10%; S09 ruin = equity −50% within next 100 trades (10k seeded paths, returns as fraction of equity at open); S13 sessions UTC Asia 00–08, London 07–16, NY 13–22; `stop_discipline_deficit` uses F10 beyond-stop share (0.1→0.5); F10 "beyond stop" = loss distance > 1.10 × stop distance; F05 signed streak = +k after k wins / −k after k losses (scratches skipped); tau personalised only with ≥5 post-win re-entries; strength for two-group contrasts uses the smaller group's n; strength for unbounded ratios uses CI width ÷ |value|; observed facts (drawdown, streaks) use zero-width CI so strength depends on n only; headline values where METRICS lists several outputs: S10 = slope of rolling expectancy, S11 = setup concentration, S13 = best − worst session expectancy, S14 = largest symbol share of absolute PnL | Docs left these open; one versioned place makes them reviewable and changeable |
| D-017 | 2026-11-25 | Tooling on Windows: `uv` installed via pip, GNU make via winget (`ezwinports.make`); repo line endings LF via `.gitattributes` | Keeps the `make` commands in CLAUDE.md unchanged across platforms |
| D-018 | 2026-11-25 | Contract additions in P1: `CanonicalTrade.adds_underwater` (needed for F12 from journals; derived from fills), `CanonicalSession.data_origin` (carries synthetic flag into every Measured), `Report.ingestion` (row counts + row errors as whitelisted non-metric numbers); `realized_pnl` is net of fees | SCHEMA.md updated to match; no existing contract removed |
| D-019 | 2026-11-25 | Sequence-only imports: `ColumnMapping.time_mode = "sequence"` accepts exports with no timestamps. Trades keep file order; `opened_at`/`closed_at` become placeholders with provenance `missing` and are never displayed. Timing (F01, F03, F08, F15), per-day (F06), session (S13) and overlap (S12) metrics return `not_computable`. `ColumnMapping.derived_fields` marks mapped columns the source computed (e.g. implied fees) as `derived` | Ali's first real history is a transcription of an app screen with no dates; refusing it would block the smoke test, inventing times would fabricate data |
| D-020 | 2026-11-25 | P2 prop evaluator conventions (`engine/prop/core.py`): limits breach only when EXCEEDED (exactly at the limit is allowed; targets pass when reached); sizing `return_scaled` by default when a starting balance exists (each trade's % of the trader's equity applied to the evaluation account's current balance), else `raw_dollars`; each new phase starts at the account size; daily floor = start-of-day balance − p × reference (start-of-day balance, or phase start for `initial_balance`); trading day = a day with a closed trade in `day_boundary_tz`; consistency breach = best day > cap × phase profit, checked when the target is reached (end of data for no-target phases) and treated as a failure; without timestamps: daily loss, consistency, min/max days are `not_evaluable`, trailing EOD is approximated per trade (flagged), attribution window = last 10 trades instead of 24 h, Monte Carlo resamples single trades; Monte Carlo horizon = the history's own length (days or trades); rule-set limits, targets, account size and phase counts are whitelisted configuration numbers, not `Measured` | PROP_RULES.md left these open; one place, tested edge by edge |
| D-021 | 2026-11-25 | `pyyaml` added (safe_load only) for rule-set files | PROP_RULES.md specifies user-editable YAML presets |
| D-022 | 2026-11-26 | **Supersedes the naming clause of D-013 (Ali's decision).** Rule profiles may carry the name of the real firm and product they model (e.g. FTMO Two-Step, Breakout Classic, FundingPips Zero) so traders can practise the account they intend to buy. Guardrails: firm name = provenance label only, never drives code; every named profile shows "Independent practice simulation. Not affiliated with or endorsed by <firm>."; no logos, colours or trade dress; each profile shows its verification status and verified-on date, and unverified values are labelled as such; never describe a Quorum account as funded, never promise payouts; no cash prizes (unchanged from D-013) | Product goal: low-cost / free practice of the same account mechanics traders pay $20–30 for elsewhere. Residual trademark risk accepted by Ali; supervisor to be informed (U-10) |

## Open — need Ali's decision

| ID | Question | Default if undecided |
|---|---|---|
| U-01 | **Jury-approved plan says "trained classifier" for the Diagnosis Engine.** No labeled data exists. Reframe as: deterministic indices (T0) + synthetic parameter recovery (T1) + clustering if enough participants (T2)? Must be raised with the supervisor before mid-defense | Reframe; Ali confirms with supervisor |
| U-02 | Display font beyond DM Sans/DM Mono for headline moments? | DM Sans/DM Mono only |
| U-03 | Commit Ali's real CSV (anonymized) as a fixture? | No — keep locally under `data/private/` (gitignored) |
| U-04 | Face-validity study: ethics/consent requirements at FAST-NUCES | Use a written consent form + anonymized storage |
| U-05 | Teammates' roles (who owns validation study, who owns frontend QA) | Ali owns all until assigned |
| U-06 | Exact prop preset values verified against current public rule pages | Starter values in PROP_RULES.md, marked unverified |
| U-07 | **METRICS.md conflict:** `patience` index anchors (0.5→0.9) fit the sim F15 variant (a share), but journal F15 is an interval in minutes. Define a journal anchor, or keep patience sim-only? | Patience reported `not_computable` for journals (P1 behavior) |
| U-08 | CSV presets (Binance futures fills, Bybit closed P&L, MT5 positions) are built from known layouts, not from real exports. Verify each against a real file before the demo | Presets emit an "unverified" warning in every report |
| U-09 | Scratch rule without stops (|net| ≤ 0.1% of notional) labelled 32% of the first real history as breakeven, because round-trip fees are ~0.075% of notional. Keep 0.1%, or define scratch relative to fees (e.g. |net| ≤ fees) when R is unknown? | Keep SCHEMA.md rule; report states how many trades are scratches |
| U-10 | Inform the supervisor that D-022 changes jury-era D-013 (firm names now shown on practice profiles), and whether FAST-NUCES has any objection for the FYP demo | Proceed with guardrails; Ali informs supervisor |
