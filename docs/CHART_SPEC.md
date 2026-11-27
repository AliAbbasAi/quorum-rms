# CHART_SPEC — charting, position display and risk sizing (PD-2b)

Status: **Approved 2026-11-28 (D-041): one-way mode only (no hedge mode); both a size slider and a positions bar.** From Ali's review of PD-2: drawings do not work
like a real charting platform, open positions need a proper box, positions need a clear panel, and sizing should be
possible by risk. Reference behaviour: TradingView-style chart tools and the Binance USD-M terminal. Nothing here
changes a metric; only where noted (§5) does the simulator engine change.

## 0. What is broken today (reproduced in the browser, 2026-11-28)

| # | Problem | Cause |
|---|---|---|
| 1 | Dragging to draw pans the chart instead | the chart's pan gesture stays on in drawing mode |
| 2 | Nothing shows between the first and second click | only finished shapes are drawn; no preview |
| 3 | A point right of the last candle is dropped (no trend line into the future) | points are placed by candle time; there is no candle there |
| 4 | A shape cannot be selected, moved, resized or deleted on its own | not built (only "Clear drawings") |
| 5 | No magnet to snap to wicks / opens / closes | not built |

## 1. Drawing engine (rebuilt)

- **Placement anywhere:** points are stored as (time, price) but placed through the chart's logical index, so they
  work in the empty space right of the last candle and on bars not loaded yet. Drawings keep their place across
  timeframes (as today).
- **Two ways to draw:** press-drag-release, or click-click; a live preview follows the cursor after the first point.
- **Tools:** trend line, ray, extended line, horizontal line, horizontal ray, vertical line, rectangle, Fibonacci
  retracement (0, 0.236, 0.382, 0.5, 0.618, 0.786, 1), price range measure, **long position** and **short position**
  (risk-reward tools, §3).
- **After a drawing** the cursor returns (TradingView default); a **lock** toggle keeps the tool active.
- **Edit:** click a shape to select it (handles appear); drag the body to move, drag a handle to resize; **Delete** /
  **Backspace** removes it; Esc deselects or cancels a drawing in progress. Toolbar: hide all, delete all.
- **Magnet:** hold **Ctrl** (Cmd on Mac) while placing or moving a point to snap to the nearest open / high / low /
  close of the candle under the cursor; a **Magnet** toggle makes snapping always on.
- Drawings stay saved per session in the browser (as today) and never reach the engine or any metric.

## 2. Open position on the chart (the "position box")

- **Entry line** at the average entry with a tag: `LONG 0.558 ETH · uPnL +12.40 (+0.62R)`, green or red with P&L.
- **Position box:** from the entry candle to the current candle, green zone entry→take profit, red zone entry→stop.
  Without a TP or SL, only the side that exists is drawn.
- **SL / TP lines** stay draggable (as today); their tags show distance in price, % and $ at the current size.
- **Fills on the chart:** entry, add (`+0.2`), partial close (`−0.3`), exit, each at its price and candle.

## 3. Risk-reward tools and sizing by risk

- **Long / short position tool** (TradingView-style): drag entry, stop and target; the box shows R:R, stop distance
  in %, and the size that risks your chosen % of the wallet. **"Use these levels"** copies entry (as a limit or market
  order), SL and TP into the order ticket.
- **Ticket, "Size by risk":** choose risk as **% of wallet** (e.g. 1%) or **$**, set a stop → the ticket computes the
  quantity (risk ÷ stop distance) and shows R:R once a TP is set. The existing order review already shows risk to the
  stop; practice limits (STE-2) still refuse what breaks them.
- **Size slider:** a 0–100% bar under Size (Binance style) for the share of available buying power.

## 4. Positions panel (bottom tab)

Binance-like rows: symbol, side, size, entry, mark, liquidation, margin, uPnL (ROE %), TP/SL, and actions — close at
market, close 25 / 50 / 75 / 100 %, edit TP/SL. **Expand a row** to see its history: open, each add, each partial
close (quantity, price, time, realized P&L), so you can see how much you added and how much you cut.

## 5. Hedge mode (needs a decision)

Binance offers **one-way mode** (one position per symbol; the opposite side reduces or flips — what Quorum does,
D-030) and **hedge mode** (a long and a short open at the same time; orders say Open/Close Long/Short).
Hedge mode is an **engine change**: positions per side, margin and liquidation across both, TP/SL per side, the order
ticket's open/close tabs, overlapping trades in the report, new parity tests, and a DECISIONS entry. It also matters
for the research: holding a losing long while opening a short is itself a way of not taking a loss, which Quorum
should measure rather than hide.

## 6. Decisions (Ali, 2026-11-28)

A → **keep one-way only** (§5 not built). B → **both** the size slider and a slim positions bar above the chart.

### Questions as asked

A. **Hedge mode:** build it as an account setting (one-way by default), after §1–§4 — or keep one-way only?
B. **"A toggle bar for how much position we are executing":** the Binance size slider (§3), a collapsible positions
   bar always visible above the chart, or both?

## 6b. Progress

- **PD-2b.1 ☑ (2026-11-28):** drawing engine rebuilt. All five reproduced problems fixed and checked live on real ETH
  candles and in an e2e test: drag or click-click with preview, points right of the last candle, select / move /
  resize / Delete, Ctrl magnet (snapped exactly to a candle high), lock, hide, delete all; new tools ray, extended
  line, horizontal ray, vertical line, Fibonacci, price range, long / short risk-reward (2R default, size label from
  1% of equity until the ticket's risk setting lands in PD-2b.3). Tool rail on the chart's left edge.

- **PD-2b.2 ☑ (2026-11-28):** position box on the chart (TP/SL zones from the opening candle to a few bars ahead,
  entry tag with size, uPnL and R, every add / cut marked with its quantity) and a Binance-style positions panel
  (size, entry, mark, liquidation, margin, PnL with ROE, TP/SL, close 25-100%, "added / cut / realized so far",
  expandable fill history). The engine now keeps each position's fills (`Position.fills`; API `PositionOut.fills`,
  `opened_time`, `realized`); checked live: cut 0.837 ETH at 1798.21 from 1791.81 = 4.60 realized after the fee.

- **PD-2b.3 ☑ (2026-11-28):** size by risk (% of wallet or USDT; the quantity that loses that amount at the stop;
  warns when above buying power), reward : risk in the ticket, a 0-100% size slider with ticks, a collapsible positions
  bar above the chart (side, size, entry, uPnL / ROE, TP / SL, open orders, close all), and "Use these levels" on a
  selected long/short tool (entry as market / limit / stop as appropriate, SL, TP, risk sizing). The chart's risk-tool
  size label follows the ticket's risk. Checked live: 1% of 10,008.31 = 100.08 at an 8.49 stop -> 11.79 ETH, which the
  server's order review confirmed (risk to stop $100.08 · 1.00%). The charting and position work from Ali's review is
  complete.

## 7. Order and tests

PD-2b.1 drawing engine (§1) · PD-2b.2 position box and positions panel (§2, §4) · PD-2b.3 risk tools and sizing
(§3) · PD-2b.4 not built (one-way kept). Tests: unit tests for coordinate mapping, magnet snapping, hit-testing and
risk sizing; e2e: draw / move / delete each tool, draw into the future, Ctrl-magnet snaps to a wick, size by 1% risk
gives the hand-computed quantity, position box and expanded history after an add and a partial close; axe on all.
