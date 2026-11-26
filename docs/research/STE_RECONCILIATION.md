# STE spec — Architecture & Scope Reconciliation Report

Input: `Quorum_Simulated_Trading_Environment_Specification.md` (Ali, 2026-11-27), compared against the repo on
branch `phase/p4-sim` (D-028 to D-031, SIM_SPEC.md, SIM_SPEC_V2.md). No code written for it yet.

## 1. What already exists (facts)

| STE area | Status in the repo |
|---|---|
| Instruments | BTCUSDT, ETHUSDT USD-M perpetuals (Binance) |
| Market data | Binance public 1m-1d candles, monthly parquet cache with SHA manifest, retries, download command |
| Chart | Candles, 1m-1d, crosshair, zoom/pan, volume, EMA 20/50/200, horizontal line, trend line, rectangle |
| Orders | Market, limit, stop-market; long/short; one-way netting (reduce, close, flip); reduce-only; cancel; modify price |
| Position | Avg entry, unrealized/realized PnL, SL/TP (set, edit, drag), liquidation price, margin, close 25-100% |
| Execution | Deterministic candle model, maker/taker fees, gap rules, SL-wins on same-candle conflict (disclosed) |
| Risk / prop | Generic rule engine as data (11 firm-modelled + 3 generic profiles); daily loss, max loss static/trailing, open risk, weekend, leverage cap; live per-minute equity checks; breach stops session |
| Replay | Chosen start (date or chart click), 2 years history, play/pause/step/speed/jump, no candle after replay time sent (tested), dates shown or hidden, deterministic from seed |
| History | Closed trades, decision events (user orders + hourly observation points), per-15-minute equity marks |
| Analytics | Full report: S01-S14 systematic metrics (win rate, expectancy, profit factor, drawdown, R...) and behavioral features, all `Measured` with evidence |
| Session review | Report + prop check (exact, per candle) after each session |
| AI boundary | No LLM in the numbers (CLAUDE.md); personas/narration planned for P5 |

## 2. What is missing (by the STE priority you gave)

P0 gaps:
1. **Persistent trading account** across sessions (today an account lives inside one session); create/reset with audit.
2. **Append-only `session_events` table** with sequence numbers and schema version (today: events inside the
   session state JSON; ordered and immutable in practice, but not a separate append-only table).
3. **Order lifecycle states** (NEW, ACCEPTED, FILLED, CANCELLED, REJECTED, EXPIRED) with timestamped transitions,
   and **idempotency keys** on order submission.
4. **Configurable slippage** (today: none besides gaps) with reference price / fill price / slippage stored apart.
5. **Order ticket estimates**: fee, liquidation price, risk amount and % when SL given; order review step.
6. **Risk rules**: max open positions, max aggregate exposure, max trades per day, allowed hours; rule buffer
   ("remaining to breach") shown live.
7. **History views**: orders list (all states), fills list, account ledger, event timeline in the UI.
8. **Analytics views**: equity curve, daily PnL, drawdown chart, long vs short, by instrument, calendar heatmap,
   fees breakdown (the numbers exist; the views mostly do not).
9. **Data status**: source, freshness and "replay / cached" badge; "Unavailable" for missing fields.
10. **Admin**: simulation parameters and data health page.

P1 gaps: SMA, RSI, MACD, Bollinger, VWAP, text annotation; watchlist and search; market info panel (24h change,
funding, mark price); trade notes, setup tags, post-trade review; CSV export; saved layouts; alerts.

P2 (defer, per your own spec): order book, DOM, footprint, CVD, tick replay, social, real brokers.

## 3. Conflicts with current decisions (need your call)

| # | STE says | Repo decision | Recommendation |
|---|---|---|---|
| C1 | "Architecture Lock-In v2" is authoritative | No such document in the repo; authority is CLAUDE.md + docs/DECISIONS.md | Treat DECISIONS.md as the lock-in; record STE choices as D-032+ |
| C2 | Bybit as reference venue | Binance USD-M (D-007, D-030), already cached and tested | Keep Binance; switching venue costs data, specs and tests for no research gain |
| C3 | Decimal-safe money arithmetic | float64 everywhere, tested to cents | Keep floats in the engine, round to instrument tick/step at the API, add a reconciliation test (balance = start + sum of fills and fees, to 1e-8) |
| C4 | Append-only `session_events` table | Events inside session state JSON | Adopt: add the table (it is what research needs) |
| C5 | Practice mode on live data | Replay only (D-031) | Defer live practice: needs a streaming source; replay covers the FYP |
| C6 | Accounts persist across sessions | One account per session | Adopt a light `trading_accounts` table; sessions attach to it |
| C7 | Funding modeled | Listed known gap (D-030 C) | Adopt in the same phase as the ledger: Binance funding history is public |
| C8 | Market order fills at next eligible price + slippage | Fills at the visible close (D-029) | Keep close fill, add configurable slippage (default 0.01%) |

## 4. Proposed phases (one at a time, each with tests and your go)

Status: answers approved 2026-11-27 (D-032). **STE-1, STE-2 and STE-3 done** (see BUILD_PLAN P4 addenda).

- **STE-1 Account and ledger core:** `trading_accounts`, `account_ledger`, append-only `session_events`, order
  lifecycle states, idempotency keys, slippage, funding settlements. Tests: ledger reconciles to the cent, fees
  once, funding only at 00/08/16 UTC, duplicate submit makes one order, events never mutate.
- **STE-2 Terminal completeness:** order review with fee / margin / liquidation / risk estimates, history tabs
  (orders, fills, ledger, events), data status badge, extra risk rules with live buffers.
- **STE-3 Analytics views:** equity, drawdown, daily PnL, long/short, calendar, fees and funding, from existing metrics.
- **STE-4 Chart P1:** SMA, RSI, MACD, Bollinger, VWAP (per-session), text notes, trade notes and setup tags.
- **STE-5 (optional):** watchlist and market info panel, CSV export.

Order rationale: correctness and audit first (your USP), then what the user sees.

## 5. Questions that block STE-1

1. Venue: keep Binance (C2)?
2. Money arithmetic: floats + rounding + reconciliation test (C3), or full Decimal?
3. Persistent accounts (C6) and append-only events table (C4): adopt?
4. Slippage default 0.01% and funding modeled (C7, C8): adopt?
5. Timing: STE-1 to STE-3 add roughly one P4-sized phase before P5 (personas). Go ahead, or start P5 first?
