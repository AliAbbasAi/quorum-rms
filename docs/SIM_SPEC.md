# SIM_SPEC — Replay trading must behave like a real futures platform

Status: **Approved 2026-11-26 (D-030) and built.** Cases S01-S20 are automated tests in
`backend/tests/unit/sim/test_free.py` (all pass); S21 (state persisted between requests) and S22 (no candle
after the current one is sent) are covered by `tests/integration/test_sim_api.py`; flip, refused wrong-side
stop, limit place/cancel run end to end in `web/e2e/flow.spec.ts`; dragging SL checked by hand in the browser
(moved, and refused + snapped back on the wrong side). Build target: every case in §9 is an automated test, and "parity" means all of them pass.

Reference platform: **Binance USD-M perpetual futures, one-way position mode**, standard (VIP 0)
account. Values marked **[verify]** are from memory of Binance's public rules and must be checked
against the official pages before build (same process as the prop-rules Stage 0).

## 1. What we can and cannot copy (honest limits)

We replay **15-minute candles**, not the live order book. So:
- We know each candle's open, high, low, close, but **not the order prices were visited inside it**.
- No order book depth, no queue position, no partial fills, no slippage model beyond gaps.
- Mark price is not in the candle data: **all triggers and liquidation use the last price** (candle prices).

Everything below is designed so these limits never favour the trader (conservative rules in §6).

## 2. Account and position mode

- **One-way mode:** at most one position per symbol, long *or* short. Buy adds to a long or reduces a
  short; Sell adds to a short or reduces a long. Selling more than the long's size **closes it and opens
  a short** for the remainder (flip). *This replaces today's "close first" rule, which blocked Sell.*
- **Margin:** cross margin on the whole account (one balance). Isolated margin: not in scope.
- **Leverage:** chosen per symbol before or during the session, 1x to 20x (default 10x). Changing it
  with a position open is allowed only if margin still suffices. **[open question A: cap at 20x, or the
  prop profile's own cap when playing under prop rules?]**
- **Order size:** entered as USDT notional *or* coin quantity, with % of available balance shortcuts
  (25 / 50 / 75 / 100). Margin used = notional / leverage. An order needing more margin than available
  is rejected ("insufficient margin").

## 3. Order types

| Type | Behaviour |
|---|---|
| **Market** | Fills immediately at the current price (last visible close). Taker fee. |
| **Limit** (GTC) | Rests until price reaches it, then fills at the limit price (or better on a gap). Maker fee. Can be cancelled or its price/size modified. |
| **Stop-Market** | Rests until the trigger price is touched, then fills as a market order. Taker fee. Used for breakout entries and stop losses. |
| **Take-profit / Stop-loss on the position** | Attached to the open position; closes the **whole** position when triggered (market). Editable and draggable. Removed automatically when the position closes. |
| **TP / SL attached to an entry order** | Set on a Limit or Stop-Market entry; activated only once that entry fills. |
| **Reduce-only** flag | Order may only reduce the position, never open or flip it. TP/SL are always reduce-only. |

Limit orders that would fill immediately (buy limit above the price, sell limit below) fill at once as
taker, like Binance (no post-only in v1). Stop-Limit: **not in v1** (open question B).

## 4. Validation (rejected with a clear message, nothing changes)

- Long TP must be **above** the current price, long SL **below**; short reversed. Same when dragging.
- Stop-Market buy trigger must be above the price, sell trigger below (otherwise it would fire at once).
- Size > 0; margin sufficient; reduce-only order cannot exceed the position size.
- When the session has ended or a prop limit is breached: no new orders.

## 5. Fees and funding

- Taker **0.05%**, maker **0.02%** of notional per fill (unverified: Binance's fee page needs a login;
  sources say 0.04% or 0.05% taker, so the higher value is used). (Today the
  simulator charges a flat 0.04%: this changes.)
- Funding: Binance charges funding every 8 h. Historical funding rates are public. **[open question C:
  include funding in v1 (more realistic, small effect on 5-day sessions) or show as a known gap?]**

## 6. Fills inside a candle (the rules that keep replay honest)

1. Orders placed while paused or playing are evaluated **from the next candle on** (a market order fills
   at the close you are looking at).
2. **Limit buy** fills if the candle's low ≤ limit price: at the limit price, or at the **open if the
   candle opens below it** (gap = better price). Limit sell mirrored with the high. **[open question D:
   touch = fill (simple), or require price to trade *through* the limit by one tick (more conservative)?]**
3. **Stop / SL / Stop-Market** triggers if the candle touches the trigger; fills at the trigger price, or at
   the **open if the candle gaps past it** (worse price, like real slippage).
4. **TP** triggers if touched; fills at the TP price (or the open on a favourable gap).
5. **Same candle hits both SL and TP:** the **SL wins** (we cannot know which came first; assume the worse).
6. **Liquidation** before SL if both are inside the same candle and liquidation is nearer the open.
7. An order that fills in a candle cannot also have its TP/SL fill in that same candle **unless** the
   candle's range clearly covers both in order: v1 rule = attached TP/SL start checking on the **next**
   candle (conservative, avoids impossible round trips).

## 7. Liquidation and limits

- Liquidation when account equity ≤ maintenance margin of the open position. Maintenance rate =
  Binance tier 1 for the symbol (BTCUSDT 0.4%, verified on Binance's support page; ETHUSDT 0.5%, unverified), last price instead of mark
  price. Liquidation closes the whole position at the liquidation price (or the open on a gap).
- Prop rules (when chosen) keep working exactly as now: equity checked every candle at its worst price.

## 8. Chart and screen

- **Drag to set:** entry/limit/stop lines, TP and SL lines are draggable on the chart; a long's TP can
  only go up from the price and SL only down (short reversed); dropping sends a modify order; an invalid
  drop snaps back with the reason. Clicking "+TP"/"+SL" on the position line creates them.
- Panels: order ticket (Buy/Long, Sell/Short, type tabs Market / Limit / Stop), open position (size,
  entry, liquidation price, unrealised P&L, margin, TP/SL), **open orders** (cancel, edit), order history,
  trade history. Keyboard: Space play/pause, B buy, S sell, Esc cancel drag.
- Shown at all times: last price, equity, available margin, unrealised P&L. Dates hidden (as now).

## 9. Acceptance cases (each becomes an automated test, hand-worked numbers)

| ID | Situation | Expected |
|---|---|---|
| S01 | Flat, market Buy 1,000 USDT at 100 | Long 10, fee 0.50 (taker) |
| S02 | Long 10, market Sell 4 | Long 6, realised P&L on 4, fee on 4 |
| S03 | Long 10, market Sell 15 | Long closed, **short 5** opened at the same price |
| S04 | Long 10, reduce-only Sell 15 | Rejected (exceeds position) or capped to 10 (choose: **reject**) |
| S05 | Buy limit 98, next candle low 97.5 | Filled at 98, maker fee |
| S06 | Buy limit 98, next candle opens 96 | Filled at 96 (gap, better) |
| S07 | Buy limit 98, candle low 98.01 | Not filled, still open |
| S08 | Buy stop-market 102, candle high 102.5 | Filled at 102, taker fee |
| S09 | Buy stop-market 102, candle opens 104 | Filled at 104 (gap, worse) |
| S10 | Long, SL 95, TP 110, candle low 94 high 111 | SL wins, exit 95 |
| S11 | Long, SL 95, candle opens 93 | Exit 93 (gap through stop) |
| S12 | Long, drag TP below price | Refused, TP unchanged, message shown |
| S13 | Short, set SL below price | Refused |
| S14 | Limit order cancelled before touch | Nothing fills, no fee |
| S15 | Modify limit 98 → 99, candle low 98.5 | Filled at 99 |
| S16 | Entry limit with TP/SL attached, entry fills | TP/SL become active from the next candle |
| S17 | Position closed by SL | Its TP and any reduce-only orders are cancelled |
| S18 | 10x long, price falls to liquidation | Closed at liquidation price; equity ≈ maintenance margin left |
| S19 | Order needing more margin than available | Rejected "insufficient margin" |
| S20 | Prop rules on, intrabar dip breaks the floor | Session stops, everything closed (as today) |
| S21 | Replay reload in the middle | Same state, same open orders (persisted) |
| S22 | Network tab during play | No candle after the current one is ever sent |

## 10. Effect on research measures

Every order, modify, cancel and drag is logged as a decision event, so the behaviour features keep
working and gain new signals (moving SL further away = loss holding; cancelling a TP early). Feature
definitions stay as in D-029; new signals get their own decision entry later.

## Open questions for Ali — answered (defaults approved)

A: 20x, or the prop profile's cap when lower. B: Stop-Limit later. C: funding is a listed known gap.
D: limit fills on touch. E: none given.

<details><summary>Original questions</summary>


- **A.** Leverage cap: 20x, or the prop profile's cap when playing under prop rules?
- **B.** Stop-Limit orders in v1, or later?
- **C.** Funding fees in v1, or listed as a known gap?
- **D.** Limit fill on touch, or only when price trades through?
- **E.** Anything your platform does that is missing here (send a screenshot of the order panel you use).

</details>
