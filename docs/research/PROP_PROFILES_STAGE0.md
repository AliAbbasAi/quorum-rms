# Prop profiles: Stage 0 verification (for approval)

Date verified: **2026-11-26**. Verified by: Claude Code (built-in browser, official pages only).
Input: `Quorum_Prop_Firm_Rules_Benchmark.md` (Ali's benchmark). Decision context: D-022 (firm names as provenance labels).

**Status of this document:** **approved by Ali on 2026-11-26** (profiles §3, test cases §6, A1-A7 handled as proposed). Implemented in D-023.
Rule text below is paraphrased; exact wording was read on the cited page on the date above. Firms change rules: every profile carries
`verified_on` and must be re-checked before any public release.

Evidence status values (from the benchmark §13): `verified_official`, `verified_official_but_ambiguous`, `secondary_source_only`,
`unverified_benchmark`, `superseded`.

---

## 1. Source register

| # | Firm | Source (official) | What it covers | Accessed |
|---|---|---|---|---|
| S1 | FTMO | https://ftmo.com/en/trading-objectives/ | All rules for Instant, 1-Step, 2-Step with worked examples | 2026-11-26 |
| S2 | Breakout | https://www.breakoutprop.com/pricing/ | Plans, targets, daily %, drawdown %, leverage, no min days | 2026-11-26 |
| S3 | Breakout | https://www.breakoutprop.com/article/mastering-drawdown-a-guide-to-equity-limits-at-breakout/ | Equity limits, daily recalculation, breach semantics | 2026-11-26 |
| S4 | Breakout | https://intercom.help/breakoutprop/en/articles/11644082 (trading fees) | Fees per side, daily swap and its timing | 2026-11-26 |
| S5 | Breakout | https://intercom.help/breakoutprop/en/articles/11644066 (max daily loss) | Daily limit formula + example | 2026-11-26 |
| S6 | Breakout | https://intercom.help/breakoutprop/en/articles/11644085 (breach) | Breach = reaching or exceeding a limit | 2026-11-26 |
| S7 | Breakout | https://intercom.help/breakoutprop/en/articles/11644093 (weekend) | Weekend holding allowed | 2026-11-26 |
| S8 | FundingPips | https://fundingpips.com/trading-objectives | Per-model targets, limits, min days, leverage, guidelines | 2026-11-26 |
| S9 | FundingPips | https://help.fundingpips.com/hc/en-us/articles/34501809112081 (2 Step Standard, updated 2026-11-02) | Min days rule, static max loss, daily baseline formula | 2026-11-26 |
| S10 | FundingPips | https://help.fundingpips.com/hc/en-us/articles/34501697434385 (1 Step Flex, updated 2026-11-11) | Max loss, daily baseline, reset time | 2026-11-26 |
| S11 | FundingPips | https://help.fundingpips.com/hc/en-us/articles/34502157694865 (Zero, updated 2026-11-24) | Trailing + lock, open risk, profitable days, weekend/news, consistency | 2026-11-26 |
| S12 | FundingPips | https://help.fundingpips.com/hc/en-us/articles/44559256768529 (Trading Mechanics) | Balance/equity definitions, daily reset at platform time | 2026-11-26 |

Not captured (follow-up): FTMO and FundingPips commission/swap schedules per instrument; Breakout per-symbol position-size limits
(breakoutprop.com/symbols). These feed the simulator's cost schedule (P4), not the rule profiles.

---

## 2. What changed versus the benchmark

| Item | Benchmark said | Official source says | Impact on engine |
|---|---|---|---|
| FTMO 1-Step consistency | 50% best-day (formula unknown) | Best day ≤ 50% of **total** net closed profit; **not a breach**, you keep trading until it holds (S1). Applies to orders from 12 Oct 2026; older accounts use a legacy "Best Day" formula on positive days only | P2 treats consistency as a failure: must become a **pass condition** |
| FTMO 1-Step max loss | EOD trailing | Floor = max(initial, highest 00:00 CE(S)T balance of any preceding day) − 10% of initial; only rises; **no lock** (S1) | Trailing basis = midnight *balance*; reset hour/tz configurable |
| FTMO Instant | intraday trailing, 30% consistency | Trailing on highest **closed-trade balance**, updates when a trade closes at a new high, never decreases, no lock, does not reset on reward; consistency 30% is a **reward condition**, not a breach (S1) | Trailing basis must be selectable (closed balance vs equity) |
| FTMO daily loss | 5% / 3% | Amount = % of **initial** capital; floor = balance at 00:00 CE(S)T − that amount; day 1 uses initial capital (S1) | Existing `initial_balance` basis; needs reset at 00:00 Europe/Prague |
| FTMO min trading days | 4 per phase | 4 per phase; a trading day = a CE(S)T day on which **a position is opened** (S1) | P2 counts days with a *closed* trade: change |
| FTMO breach boundary | unknown | Equity **drops below** the limit (strict) (S1) | `<` |
| Breakout daily loss | reference unconfirmed | Floor = balance at **00:30 UTC** − 3% of that balance; recalculated daily (S3, S5) | Reset 00:30 UTC; amount relative to day balance |
| Breakout breach boundary | unknown | **Reaches or falls below** an equity limit (S3, S6) | `<=` |
| Breakout swap | 0.033%/day | 0.033% per open position held at 00:00 UTC, booked at **00:25 UTC** (before the 00:30 recalculation) (S4) | Event ordering matters (P4) |
| Breakout fees | 0.04% per side | 0.04% crypto, 0.02% non-crypto, per side (S4) | Cost schedule by instrument class |
| FundingPips 2-Step min days | 3 per phase | 3 per phase **with the 5% daily option**; **0** with the 3% daily add-on (S9) | Two distinct profiles |
| FundingPips daily loss | reference unconfirmed | Baseline = **higher of** opening balance and opening equity at 00:00 platform time (UTC+3 summer / UTC+2 winter); equity may not fall by more than p% of the baseline (S9–S12) | New basis `max_open_balance_equity`; DST-aware reset |
| FundingPips static max loss | static | Static; equity or balance "cannot touch" the level (S9, S10) | `<=` |
| FundingPips Zero trailing | 5% trailing, lock at 5% profit | Trails highest **equity**, stays 5% of initial below it, never moves down; once equity reaches +5% the floor locks at the initial balance; no reset on reward (S11) | Lock trigger = profit level; trailing basis equity |
| FundingPips Zero open risk | 1%, definition unknown | **Combined floating loss** across all open positions touching −1% of starting size = breach (S11) | New aggregate open-risk rule (P4: needs live floating P&L) |
| FundingPips Zero profitable days | 7 per 30 | 7 days per **rolling** 30-day window; a day counts if net **closed** profit ≥ 0.25% of starting size; window starts at first trade, resets at cycle end or after a reward (S11) | New rule |
| FundingPips Zero consistency | not listed | 15% best-day score; soft breach (blocks rewards only) (S11) | Reward-eligibility condition, not breach |

---

## 3. Reconciled profiles (proposed)

Units: % of initial account size unless stated. `breach_op` = comparison that triggers a breach. All limits are on **equity** (balance
+ floating P&L − costs) unless stated; journal replay can only approximate equity with closed balance (see §5).

### FTMO (S1). Notice shown: "Independent practice simulation. Not affiliated with or endorsed by FTMO."

| Field | FTMO 2-Step | FTMO 1-Step | FTMO Instant |
|---|---|---|---|
| Phases / targets | Challenge 10%, Verification 5%; then account (no target) | Challenge 10%; then account | none (direct account) |
| Target condition | balance ≥ initial × (1 + t) with all positions closed | same | — |
| Daily loss | 5% of initial; floor = 00:00 balance − amount | 3% of initial; same formula | 3% of initial; same formula |
| Daily reset | 00:00 Europe/Prague (CE(S)T) | same | same |
| Max loss | 10% static | 10% EOD trailing on midnight balance high, no lock | 10% trailing on closed-balance high, no lock |
| Min trading days | 4 per phase (day with a position opened) | none | none |
| Consistency | none | best day ≤ 50% of total net closed profit: **pass condition** | best day ≤ 30%: **reward condition** |
| breach_op | `<` | `<` | `<` |
| Status | verified_official | verified_official | verified_official |

### Breakout (S2–S7). Notice shown: "… Not affiliated with or endorsed by Breakout."

| Field | Classic | Pro | Turbo |
|---|---|---|---|
| Target | 10% | 12% | 9% |
| Daily loss | 3% of balance at 00:30 UTC | same | same |
| Max loss | 6% static | 5% static | 3% static |
| Min days / time limit | none / none | none / none | none / none |
| Consistency, risk-per-trade | none | none | none |
| Leverage | up to 10x, by instrument | same | same |
| Costs | 0.04% crypto / 0.02% non-crypto per side; swap 0.033% per open position per day at 00:25 UTC | same | same |
| Weekend | allowed | allowed | allowed |
| breach_op | `<=` | `<=` | `<=` |
| Status | verified_official | verified_official | verified_official |

### FundingPips (S8–S12). Notice shown: "… Not affiliated with or endorsed by FundingPips."

| Field | 2-Step Std (5% daily) | 2-Step Std (3% daily) | 1-Step Flex (3%) | 1-Step Flex (2%) | Zero |
|---|---|---|---|---|---|
| Targets | 8% then 5% | 8% then 5% | 12% | 12% | none |
| Daily loss | 5% of max(open bal, open eq) | 3% of same | 3% of same | 2% of same | 3% of same |
| Daily reset | 00:00 platform time (UTC+3 summer / UTC+2 winter) | same | same | same | same |
| Max loss | 10% static | 10% static | 12% static | 12% static | 5% trailing on equity high, locks at initial at +5% |
| Min trading days | 3 per phase | 0 | 0 | 0 | — |
| Open risk | — | — | — | — | combined floating loss ≤ −1% → breach |
| Profitable days | — | — | — | — | 7 per rolling 30 days, ≥ 0.25% net closed |
| Inactivity | 30 days | 30 days | 30 days | 30 days | 30 days |
| Weekend | allowed (eval) | allowed (eval) | allowed (eval) | allowed (eval) | **conflict, see §4** |
| Consistency | none in eval | none in eval | none | none | 15% reward condition |
| breach_op | `<=` | `<=` | `<=` | `<=` | `<=` |
| Status | verified_official | verified_official | verified_official | verified_official | verified_official_but_ambiguous |

---

## 4. Ambiguities that need Ali's call (not silently resolved)

| # | Issue | Evidence | Proposed handling |
|---|---|---|---|
| A1 | FundingPips "platform time" DST schedule: UTC+3 summer / UTC+2 winter, but switch dates not stated (EU or US schedule) | S10, S11 | Use the EU schedule (`Europe/Athens`-style offsets) and mark as interpretation |
| A2 | FundingPips Zero weekend: objectives page says Master needs a Swing add-on; help article says any weekend hold is an immediate breach | S8 vs S11 (help updated 2026-11-24) | Follow the more recent help article (hard breach) and flag |
| A3 | FundingPips Zero "Min Profitable Days" is listed under hard breaches, but the text says it keeps the account active and unlocks rewards | S11 | Treat as hard breach at the end of each rolling 30-day window; flag |
| A4 | FTMO target wording "exceeds … by the required Profit Target" vs example "balance required = $110,000" | S1 | Pass at ≥ (matches the example) |
| A5 | News restrictions (FundingPips Master/Zero) need an economic calendar | S8, S11 | Not evaluated in P4; shown as "not simulated" on the profile |
| A6 | Consistency for FTMO 1-Step accounts bought before 12 Oct 2026 uses a legacy formula | S1 | Model current rule only; legacy profile can be added as a separate version |
| A7 | Inactivity (30 days) applies to journal replay too? | S8–S11 | Evaluate only in simulator sessions (P4) |

---

## 5. Engine gap (P2 → what these profiles need)

| Needed | P2 today | Where it lands |
|---|---|---|
| `breach_op` `<` or `<=` per profile | fixed `<` (D-020) | Engine upgrade (now) |
| Daily reset hour + IANA timezone with DST | midnight in a timezone | Engine upgrade (now) |
| Daily basis: % of initial / % of day balance / % of max(balance, equity) | first two exist | Engine upgrade (now); equity part in P4 |
| Trailing basis: midnight balance / closed balance / equity; lock trigger as a profit level | intraday/EOD on closed balance; lock at initial only | Engine upgrade (now); equity part in P4 |
| Consistency as `breach` / `pass_condition` / `reward_condition` with formula (total profit vs positive days) | breach only | Engine upgrade (now) |
| Min trading days counted by **open** day or **close** day | close day only | Engine upgrade (now) |
| Profitable days (rolling window, threshold) | none | Engine upgrade (now) |
| Open-risk aggregate on floating P&L | none | P4 (needs live floating P&L) |
| Costs: per-side fees by instrument class, daily swap at a set time | none | P4 cost schedule |
| Inactivity, weekend, news windows | weekend only | P4 |
| Profile metadata: firm, product, notice, sources, `verified_on`, status, per-rule status | none | Engine upgrade (now) |
| Outcome levels: warning / soft (reward-blocking) / hard breach | hard only | Engine upgrade (now) |

On uploaded journals, equity-based limits can only be checked against closed balance; reports keep the existing "optimistic, lower
bound on breaches" note. The simulator (P4) checks equity per bar and is the place where these profiles behave exactly.

---

## 6. Proposed test cases (golden tests from the firms' own examples)

Each test asserts the resulting state **and** the calculation explanation (benchmark §10). Account sizes as in the source examples.

| # | Profile | Case (source example) | Expected |
|---|---|---|---|
| T1 | FTMO 2-Step | Day 1 initial 100,000 → daily floor 95,000; day 2 midnight balance 102,000 → 97,000; day 3 101,000 → 96,000 (S1) | floors exactly as listed |
| T2 | FTMO 2-Step | equity exactly 90,000 on a 100k account | **no breach** (`<`); 89,999.99 → breach |
| T3 | FTMO 1-Step | midnight balances 104,000 then 103,000 → max-loss floor 90,000, 94,000, 94,000 (S1) | floor never decreases, no lock |
| T4 | FTMO Instant | closed balances 50,600 then 50,300 on 50k → floor 45,000, 45,600, 45,600 (S1) | updates only on closed-balance high |
| T5 | FTMO 1-Step | daily P&L +6,000, −2,000, +4,000, +2,000 → best day 60% of 10,000 (S1) | target met but **not passed**; needs total ≥ 12,000; no breach |
| T6 | FTMO 2-Step | positions opened on 3 distinct CE(S)T days, one closed on a 4th day (S1) | min days **not** met (3) |
| T7 | Breakout Classic | balance 105,000 at 00:30 UTC → daily floor 101,850 (S5) | exact |
| T8 | Breakout Classic | 100k account → static floor 94,000; equity exactly 94,000 | **breach** (`<=`) |
| T9 | Breakout | position held at 00:00 UTC, swap booked 00:25 UTC, daily floor recalculated 00:30 UTC on post-swap balance | ordering deterministic (P4) |
| T10 | FundingPips | open balance 105,000 / open equity 107,000, 3% → floor 103,790; open balance 100,000 / equity 99,000 → 97,000 (S10, S11) | exact; reaching floor = breach |
| T11 | FundingPips Zero | peak equity 102,000 on 100k → floor 97,000; peak 105,000 → floor locks at 100,000 and stays there at 110,000 (S11) | exact |
| T12 | FundingPips Zero | floating −400, −350, −250 on three positions (100k) → −1,000 = breach (S11) | breach (P4) |
| T13 | FundingPips Zero | consistency example: best day 520 of 3,500 total = 14.86% (S11) | reward condition met, no breach |
| T14 | FundingPips Zero | 6 qualifying days (≥ 250 net closed on 100k) in a rolling 30-day window | profitable-days rule failed (per A3 handling) |
| T15 | FundingPips 2-Step (5%) | target reached after 2 trading days | not passed until day 3 |
| T16 | All | daily reset across a DST change (Prague, platform time) | reset at the local boundary on both sides of the change |
| T17 | All | the same history replayed twice → identical result; profile version recorded in the result | deterministic |
| T18 | All | a firm-named profile result always carries the non-affiliation notice and `verified_on` | present |

Benchmark §10 items not covered here (unrealized-profit trailing, commissions moving equity, swap crossing a threshold, price gaps,
simultaneous reset/fill, order blocking after breach, duplicate-breach suppression) need the simulator and are deferred to P4's test plan.

---

## 7. What approval unlocks

1. Engine upgrade on `phase/p2-prop`: profile schema v2 (metadata + per-rule settings in §5 marked "now"), the 11 profiles above as YAML,
   tests T1–T8, T10–T11, T13–T18; then merge P2.
2. P4 picks up equity, open risk, costs, swap timing, inactivity, weekend/news (T9, T12 and the deferred §10 items).
