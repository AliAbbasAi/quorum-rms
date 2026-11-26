# SIM_SPEC v2 — Backtesting mode (history, timeframes, chosen start)

Status: **Approved 2026-11-26 with the proposed answers (D-031) and built.**

Built and tested: B01-B07, B09, B10, B15 in `backend/tests/integration/test_sim_api.py`; B02, B14 (1m
aggregated to 15m equals Binance's 15m candles) and the context no-look-ahead check in
`backend/tests/unit/sim/test_backtest.py`; B08 by SIM_SPEC S10/S11 on any interval; B11 EMA in
`web/src/lib/lib.test.ts`; B12 drawings and B13 checked by hand / by design (prop resets run on real times).
Start point by clicking a candle: built (daily or 4h picker on the start screen, `/api/sim/preview`; API test
and e2e). Drawings are kept in the browser (survive reload and timeframe switches, not shared across browsers).

 It extends `SIM_SPEC.md` (D-030): all
trading rules there (one-way mode, order types, TP/SL, fees, liquidation, cases S01-S22) stay as they are.

Why: a trader backtests by studying a long history first, on several timeframes, then replaying from a point
they choose. Today's replay starts with one day of 15-minute candles and one timeframe, which is not how
backtesting software works (FX Replay, TradingView bar replay, cTrader / Quantower market replay).

## 1. The flow

1. **Set up:** pick the market (BTCUSDT / ETHUSDT perpetual), the account (size, optional prop rules),
   and the **start point**: a date, a click on the chart, or random. Choose dates shown or hidden (§5).
2. **Study:** the chart opens at the start point with **up to 2 years of history before it**. Scroll, zoom,
   switch timeframes, draw, add indicators. The clock does not move.
3. **Replay:** Play / Pause / Next candle / speed. Time moves forward **one minute per step**; the candle of
   the timeframe you are viewing grows as its minutes pass. Trade any time (SIM_SPEC rules).
4. **End:** whenever you choose, or at the end of the replay window (default 30 days after the start, max 90).
   Report and prop check as today.

## 2. Data

- Binance USD-M **1-minute** candles (public API, no key), cached locally as monthly parquet files with a
  SHA-256 manifest (same cache as today, one more interval). Higher timeframes are **built from 1-minute
  candles** (open = first open, high = max, low = min, close = last close, volume = sum), so every timeframe
  agrees with every other.
- History available: BTCUSDT / ETHUSDT perpetuals from late 2019. Start points allowed from 2021-01-01 so two
  years of history can exist where the data does.
- Size: about 525,000 one-minute candles per symbol per year (roughly 15-25 MB parquet). First download of
  two years takes a few minutes (paged requests); after that it is local. A setup command pre-downloads.
- The browser only receives what is on screen: the visible range of the chosen timeframe, loaded in pages
  as you scroll back. **Nothing after the current replay minute is ever sent** (tested, §8).

## 3. Timeframes

- **1m, 5m, 15m, 1h, 4h, 1D.** Switching keeps the replay time and the position.
- The **current candle** of a timeframe is partial: it contains only the minutes already replayed
  (e.g. at 10:37 the 1h candle is 10:00-10:37). This is how TradingView replay behaves.
- Day boundary for 1D and 4h candles: 00:00 UTC (Binance's convention).

## 4. Replay controls

- Play / Pause (Space), Next candle (steps one candle **of the viewed timeframe**: 1m view steps 1 minute,
  1h view steps 60 minutes), speed **1x, 2x, 5x, 10x, 30x, 60x candles of the viewed timeframe per second**
  (capped so the server reveals at most 60 one-minute steps per request).
- **Jump forward** to the next day open or the next session (Asia 00:00, London 07:00, New York 13:00 UTC),
  with open TP/SL/orders checked over every minute skipped (no skipping past a stop).
- Fills, TP/SL, liquidation and prop limits are checked on **every 1-minute candle** (more accurate than
  today's 15-minute check; the D-030 intrabar rules apply inside each minute).

## 5. Dates shown or hidden

- **Shown (default for practice):** real dates, like any backtester.
- **Hidden (for the study):** all timestamps shifted by whole weeks, so weekday and time of day are kept
  (sessions, daily resets and weekend rules still work) but the year and month are not visible. Prices stay
  real. The report says which setting was used.

## 6. Chart tools (v2 scope)

- **Drawing:** horizontal line, trend line, rectangle. Saved with the session, shown on every timeframe.
  Fibonacci and others later.
- **Indicators:** EMA (period chosen, up to 3 lines) and volume. RSI and VWAP later. All indicators are
  computed only from data up to the replay minute.
- Crosshair with price and time; price-scale and time-scale zoom; "go to now" button.

## 7. Research measures (what changes)

- Observation points every **60 replay minutes** (instead of every 4 candles of 15m), same rules as D-029.
- New logged context: timeframe in view when an order is placed, replay speed, time spent studying before
  the first Play. Used later for new signals; no new features in this spec.
- Hidden setup quality and ATR move to the 15m timeframe built from 1m data (same thresholds as now).

## 8. Acceptance cases (each an automated test)

| ID | Situation | Expected |
|---|---|---|
| B01 | Start at a chosen date | First visible candle is up to 2 years earlier; last visible candle ends at the start |
| B02 | 1h candle at replay time 10:37 | O/H/L/C built from 10:00-10:36 one-minute candles only |
| B03 | Switch 1m → 4h → 1m | Same replay time, same position, same open orders |
| B04 | Any request during replay | No candle (any timeframe) contains data after the replay minute |
| B05 | Scroll back 18 months | Older candles load in pages; no gaps against the cache |
| B06 | Next candle on the 1h view | Replay moves exactly 60 minutes; every minute checked for TP/SL |
| B07 | Jump to next day with SL inside the skipped range | Stopped at the SL in the right minute, not at the jump target |
| B08 | Stop hit within a minute (1m low below SL) | Exit at SL (or the minute's open on a gap), as SIM_SPEC S10/S11 |
| B09 | Hidden dates | No real year/month in any response; weekday and time of day preserved |
| B10 | Shown dates | Real timestamps; report notes dates were visible |
| B11 | EMA(50) on 1h at replay time | Equals EMA computed from completed 1h candles + the partial one, nothing later |
| B12 | Drawings | Survive timeframe switches and a page reload |
| B13 | Daily prop reset | Happens at the profile's reset time in replay time (with hidden dates too) |
| B14 | 1D candle | Built from 00:00 UTC; matches Binance's own 1D candle for completed days |
| B15 | Start too early (less than 2 years of data) | Allowed, shows what exists and says so |

## 9. Cost and order of work

- Engine: 1-minute base clock, timeframe builder, jump, paging (largest part).
- Chart: timeframe switcher, partial candles, drawings, EMA/volume, start-point picker.
- Data: 1m download + cache + setup command.
- About the size of P4 itself. The guided mode stays as it is (D-028).

## Open questions for Ali — answered (proposed answers approved)

- **A.** Dates [both: shown by default for practice, hidden for the study].
- **B.** Drawing tools in v2 [horizontal line, trend line, rectangle; Fibonacci later].
- **C.** Indicators in v2 [EMA and volume; RSI and VWAP later].
- **D.** Replay window after the start [30 days default, up to 90].
- **E.** Markets [BTCUSDT and ETHUSDT only for the FYP; more symbols later are just data].
- **F.** If you have screenshots of the backtesting tool you use, send them: layout and controls will follow it
  in the design phase (PD).
