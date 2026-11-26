# CSV / journal import audit (2026-11-27)

Branch `phase/csv-hardening`. Two inputs: (1) Ali's real 72-trade workbook run through upload → mapping →
ingest → report → analytics → prop check on a throwaway database; (2) 19 synthetic edge-case files in formats
real exports use.

**Status (2026-11-27): problems 1-9 fixed under D-035; problem 10 waits for real exports.** After the fix the
workbook still imports 72/72 (win rate 0.606, 1 breakeven) and 18 of 19 edge cases import correctly; the 19th
(P&L sign contradicting side and prices) is refused on purpose. While fixing, the first number-style detector
read three-decimal values (`0.077`, `81.596`) as thousand groups and refused the workbook as "mixed"; one
separator followed by exactly three digits is now no evidence either way, and a file with only such values is
refused with "choose the number format" instead of guessed.
Known gap: the two choices appear on the mapping step only. A file matched to a preset (Binance, Bybit, MT5)
that needs one has no screen to set it yet; that belongs with problem 10.

## What works

- The workbook imports 72/72 rows, no errors; report, analytics and prop check all run.
- Thousands separators, negatives in parentheses, unicode minus, LONG/SHORT/Buy/Sell, tab-separated, UTF-8 BOM,
  Windows-1252, ISO with Z, epoch milliseconds, `BTC/USDT` symbols.
- Excel: title rows above the header and trades on a second sheet are found.
- A PnL whose sign contradicts side and prices is refused with a clear reason (intended).

## Problems found (severity first)

| # | Problem | Effect | Proposed fix |
|---|---|---|---|
| 1 | **Decimal comma read as thousands separator** (`;` file, `1,0`) | `1,0` became **10.0**: silent wrong numbers | Detect the file's number style (semicolon delimiter or `\d,\d{1,2}` with no dots → decimal comma); add a mapping option to override; test both |
| 2 | **Percent accepted as money** (`1.5%` in a PnL / price column) | 1.5% became **$1.50** silently | Refuse `%` values in money and price fields with "looks like a percentage" |
| 3 | **Breakeven rule (U-09)**: within 0.1% of notional | Ali's history: 23 of 72 trades "breakeven" (fees are ~0.08% of notional), win rate 57.1% instead of ~60% | Breakeven = within 25% of the trade's own fees when fees are known; 0.02% of notional when they are not; 0.1R when there is a stop (unchanged). On Ali's data: 1 breakeven, 43 wins, 28 losses |
| 4 | **Day-first dates refused** (`13/03/2024`) | Common outside the US; whole file fails | Infer day/month order per file (a value > 12 decides); mapping option `date_order` when ambiguous; never guess silently |
| 5 | **CSV title lines above the header** | Header taken from the title line (split on spaces); file fails | Find the header row (first row with ≥ 3 non-empty cells that most later rows match), like Excel already does |
| 6 | **Blank rows and summary rows count as invalid** | 1 trade + 1 blank row → 50% valid → whole file refused | Skip fully blank rows silently; skip `Total` / `Sum` rows with a warning, not an error |
| 7 | **Currency symbols refused** (`$100`) | Whole file fails | Strip `$ € £` and a trailing `USDT` / `USD` in numeric fields |
| 8 | **UTF-16 files** (Excel "Unicode text") unreadable | Whole file fails | Detect UTF-16 BOM |
| 9 | **Indices from one input look as strong as full ones** | Overtrading shows 1.0 from fee drag alone (1 of 3 inputs); coverage is only in a tooltip | Show "from 1 of 3 inputs" next to every partial index in the report |
| 10 | **Presets never checked on real exports (U-08)** | Binance / Bybit / MT5 imports may mis-map | Needs Ali's real export files; then one test per preset |

## Not problems

- No timestamps in the workbook: timing, daily and session metrics correctly say "not computable" (D-019).
- F04 = 1.0 follows its definition; it changes once breakeven is fixed (breakevens split losing streaks).

## Decision needed

**U-09 breakeven rule** (problem 3). Recommendation above. Default if not chosen: keep the current rule. **Chosen: the new rule (D-035).**
