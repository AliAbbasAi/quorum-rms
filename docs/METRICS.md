# Metric dictionary

All thresholds and anchors are **engineering assumptions** stored in `rules_version` (start: `rules-2026.11.0`).
Gaps this document leaves open are filled in `backend/src/quorum/rules.py` and listed in DECISIONS D-016.
UI labels describe behavior, never emotions. "FOMO" is not a metric; "chase entries" is.

## 1. Conventions

- Outcomes: win / loss / scratch. Scratches and forced closes excluded from win/loss contrasts.
- **Baseline size**: journal = rolling median notional of previous 10 entries (≥3 needed). Sim = median size choice in neutral contexts.
- **τ (fast re-entry window)**: journal = min(15 min, 25th pct of trader's own post-win re-entry latency). Sim = entry at first `post_outcome` decision point.
- Proportions: Wilson 95% CI. Ratios/contrasts: seeded bootstrap, B = 2000. Spearman ρ: bootstrap.
- **Evidence strength** (n = eligible events, w = CI width): Strong n≥40 & w≤0.30 · Moderate n≥20 & w≤0.45 · Weak n ≥ min n · Insufficient n < min n → `value = null` with reason ("needs 3 more losses").
- **Session gate** for archetype similarity: journal ≥30 closed trades, ≥10 trading days, ≥8 wins and ≥8 losses. Sim ≥30 scored decisions over ≥3 scenarios.

## 2. Behavioral features (F)

| ID | Label | Journal definition | Sim variant | Requires | Min n |
|---|---|---|---|---|---|
| F01 | Post-loss re-entry | Share of losses followed by entry within τ **minus** same share after wins | Same on post-outcome DPs | trades | 8 L + 8 W |
| F02 | Post-loss size step-up | Share of post-loss entries ≥1.5× baseline minus same after wins | Size ≥1 step above baseline | trades | 8 + 8 |
| F03 | Same-direction re-entry | Share of losses followed within τ by same symbol + side | Same | trades | 8 L |
| F04 | Loss-streak escalation | Among loss streaks ≥2, share where last size ≥1.25× first | — | trades | 5 streaks |
| F05 | Streak size sensitivity | Spearman ρ (signed streak, log next-size ratio) | — | trades | 30 |
| F06 | Activity burstiness | Share of days with ≥2× median daily trade count | Entry rate at no-setup DPs minus at trend DPs; component action_rate_gap = entry rate minus valid-setup share (D-038) | trades | 10 days |
| F07 | Fee drag | Fees ÷ gross profit | Same | fees | 20 |
| F08 | Hold-time asymmetry | Median loser hold ÷ median winner hold | Median DPs held | trades | 10 + 10 |
| F09 | Payoff asymmetry | Mean win ÷ mean |loss| (R if stops, else % notional) | Same | trades | 10 + 10 |
| F10 | Stop discipline | Stop usage rate; share of losses beyond planned stop | Share of entries without a stop (headline); stop loosening per 10 positions; beyond-stop share (D-038) | stops | 15 |
| F11 | Sizing instability | CV of notional (and of risk % if stops) | CV of size choice | trades | 20 |
| F12 | Averaging down | Share of adds made while underwater | Same | scale_ins | 8 adds |
| F13 | Chase entries | Entry after ≥2×ATR move in entry direction over prior 8 bars | Same | market_context | 10 |
| F14 | Setup skip / delay | Delay vs planned entry (if plan columns) | Share of valid-setup DPs answered STAND_ASIDE | non_trade_decisions or planned_entries | 8 |
| F15 | Selectivity | Inter-trade interval median + dispersion | Share of no-setup DPs answered STAND_ASIDE | trades | 10 |
| F16 | Decision latency | — | Median ms DP shown → submit | latency | 20 |
| F17 | Post-exit continuation | Share of winning exits where price continued ≥ realized gain within N bars | Same | post_path | 8 |
| F18 | Post-drawdown size change | Size ratio vs baseline while drawdown from peak > X% | Same | trades (+equity) | 8 |
| F19 | Shock response | — | Action distribution at first DP after adverse move; adverse hold rate | market_context + non_trade_decisions | 4 |
| F20 | Panic exits | — | Exits at adverse-move DP followed by ≥1×ATR recovery | post_path | 6 |
| F21 | Capture ratio | Realized gain ÷ MFE for winners (if candles joined) | Same | market_context | 8 |
| F22 | Plan adherence | — | Share of declared plan conditions acted on | planned_entries | 8 |

Journal-only data cannot observe F13, F14, F16, F19–F22 unless candles are joined or plan columns exist. The UI says so; this is the argument for sim mode.

Simulator thresholds and interpretations (P4) are in `rules.py` (`SIM_*`) and D-028: sharp adverse move =
at least 2×ATR against the position over 4 bars; recovery and continuation windows = 8 bars; F19 uses every
in-position DP after a sharp move; F22 = share of planned trades (stop or target set) closed at the stop or
target. One 40-DP session often has too few events for F14, F17 and F19–F21 (U-11).

Free-play replay (D-029): F14, F15 (sim), F19 and F20 are computed on observation points (every 4 candles,
action = what the trader did in the next 4 candles); F13, F17, F21 and F22 on the trader's own orders and
trades; F16 is not computed because decision time depends on the replay speed.

## 3. Indices (kind = index, provenance = engineering_rule)

Piecewise-linear map from input statistic: anchor a → 0, b → 1, clipped. Not percentiles.

| Index | Inputs (a → b) |
|---|---|
| `revenge_tendency` | mean F01 (0→0.5), F02 (0→0.5), F03 (0.2→0.7) |
| `loss_holding` | mean F08 (1.0→3.0), F10 beyond-stop (0.1→0.5), F12 (0.1→0.5), F19 hold rate (0.3→0.8) |
| `early_exit` | mean F08 inverse (1.0→0.4), F09 (1.0→0.4), F21 (0.6→0.2) |
| `overtrading` | mean F06 (0.1→0.4), F07 (0.1→0.5), F06 action_rate_gap (0.3→0.8, simulator) |
| `risk_escalation` | mean F04 (0.2→0.7), negative side of F05 (0→0.5) |
| `chasing` | F13 (0.2→0.7) |
| `hesitation` | F14 skip (0.1→0.6), delay (0→4 DPs) |
| `patience` | F15 (0.5→0.9) |
| `sizing_instability` | F11 (0.3→1.0) |
| `stop_discipline_deficit` | mean F10 beyond-stop (0.1→0.5), no-stop share (0.1→0.6), loosening per 10 positions (0→3, simulator) — D-038 |
| `post_drawdown_caution` | F18 (1.0→0.4) |

An index is computed only from inputs that are `computed` and ≥ Weak; it reports `coverage` = used inputs ÷ defined inputs.

## 4. Systematic metrics (S)

| ID | Metric | Definition | Requires | Notes |
|---|---|---|---|---|
| S01 | Win rate | wins ÷ (wins + losses) | trades | Wilson CI |
| S02 | Payoff ratio | = F09 | trades | |
| S03 | Expectancy | Mean net PnL per trade; in R if stops | trades | Bootstrap CI |
| S04 | Edge confidence | Share of bootstrap expectancy samples > 0; CI excludes 0? | trades | "Is the edge distinguishable from zero?" — n ≥ 30 |
| S05 | Profit factor | Gross profit ÷ gross loss | trades | |
| S06 | Max drawdown | Peak-to-trough on closed-trade equity curve (abs and % if equity) | trades | Closed-trade only: intraday drawdown is not observable from CSV |
| S07 | Longest losing streak | Observed max + expected max under shuffled order | trades | Shuffle seeded |
| S08 | Risk per trade | Distribution of risk_amount ÷ equity_at_open | stops + equity | |
| S09 | Risk of ruin | Monte Carlo (10k paths, seeded) resampling trade R/PnL; P(equity hits −X%) over next N trades | trades + equity | kind = model_prediction; i.i.d. assumption stated |
| S10 | Expectancy stability | Rolling 20-trade expectancy; sign flips; slope | trades ≥ 40 | |
| S11 | Model consistency | Share of trades with setup tag; per-setup expectancy; concentration (1 − normalized entropy) | setup_tags | Without tags → `not_computable`, UI explains "no repeatable model is visible in the data" |
| S12 | Exposure profile | Leverage distribution; max concurrent notional ÷ equity | trades (+equity) | |
| S13 | Time segmentation | Expectancy by session (Asia/London/NY), weekday, hold-time bucket | trades | Multiple-comparison warning |
| S14 | Symbol concentration | Share of PnL by symbol; expectancy per symbol | trades | |

## 5. Archetype similarity (deterministic)

Equal-weight mean of defining indices (see `PERSONAS.md`). Shown only if session gate passed, coverage ≥ 0.6,
and ≥2 defining indices are ≥ Moderate. `primary` if margin over runner-up ≥ 0.15, else `mixed`.
Hopium Holder vs Narrative Maxi top-two → reported as "loss-holding pattern".

## 6. ML ladder

T0 deterministic metrics (MVP) → T1 synthetic parameter recovery (persona sims recover their generating persona) →
T2 unsupervised clustering if ≥30 real multi-trader sessions → T3 supervised only on observed future behavior
or human-coded labels with an evaluation protocol. No step skipped; each labeled in the UI by provenance.
