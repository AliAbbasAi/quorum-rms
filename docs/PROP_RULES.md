# Prop rule evaluator

## 1. Purpose

Replay a trader's history (or a sim session) against prop-style evaluation rules and answer:
*Would this have passed? If not, when, which rule, and what behavior preceded the breach?*

Profiles are data, never code. A profile may model a named firm's product (D-022): the name is a
provenance label, shown with "Independent practice simulation. Not affiliated with or endorsed by
<firm>." and the profile's verification status. No logos or trade dress; no funded/payout claims.
Generic and user-defined custom profiles remain supported.
Exact values in presets below are starting defaults to be checked by Ali against current public rule pages before the demo.

## 2. Rule set schema (YAML)

```yaml
id: two_step_standard
display_name: "2-Step Evaluation (standard)"
version: 1
account_size: 10000          # overridable at run time
phases:
  - name: phase_1
    profit_target_pct: 8
    min_trading_days: 0
    max_days: null            # null = unlimited
  - name: phase_2
    profit_target_pct: 5
    min_trading_days: 0
limits:
  daily_loss_pct: 5
  daily_loss_basis: start_of_day_balance     # start_of_day_balance | start_of_day_equity | initial_balance
  max_loss_pct: 10
  max_loss_type: static                      # static | trailing_eod | trailing_intraday
  max_loss_lock_at_initial: false            # trailing stops trailing once it reaches initial balance
  consistency_max_day_share_pct: null        # e.g. 40 = no single day may exceed 40% of total profit
  max_leverage: null
  max_risk_per_trade_pct: null
  weekend_holding: allowed
day_boundary_tz: "UTC"                       # some evaluations reset on a non-UTC clock; configurable
```

### Starter presets

| id | Shape |
|---|---|
| `two_step_standard` | P1 8%, P2 5%, daily 5%, max 10% static |
| `one_step_trailing` | Target 10%, daily 4%, max 6% trailing EOD, locks at initial |
| `instant_funding_strict` | No target (funded sim), daily 3%, max 6% trailing intraday, consistency 40% |
| `custom` | User-defined via UI |

## 3. Algorithm

1. Build a timeline of closed-trade PnL events (journal) or mark-to-market equity per bar (sim).
2. Iterate events in time order; maintain balance, day-start reference, high-water mark, phase progress.
3. On each event check, in order: max loss → daily loss → per-trade risk/leverage → target reached → consistency (at phase end).
4. First violation ends the run: `status = failed`, `breach {rule, at, trade_id, value, limit}`.
5. Target reached with min days satisfied → advance phase or `status = passed`.
6. End of data without resolution → `status = incomplete` with progress.

### Observability limits (always shown)

- **Journal mode sees only closed-trade PnL.** Intraday unrealized drawdown is invisible, so the evaluator is
  **optimistic**: a real account could have breached intraday. Report as "lower bound on breaches".
- If candles are joined (capability `market_context`), mark-to-market per bar is used and the limit is removed.
- Sim mode is exact (equity known per bar): `engine/prop/live.py` checks every candle at its worst intrabar
  price while playing; `engine/prop/sim_eval.py` replays the stored per-candle marks for any profile
  afterwards (D-028). `max_open_risk` (combined floating loss) and weekend holding are evaluated only here.

## 4. Breach attribution (links prop → behavior)

For a breach at time t, examine the window [t − 24h, t] (configurable) and report:
- Trades in window, PnL contribution of each
- Behavioral events in window: post-loss re-entries (F01), size step-ups (F02), escalation streaks (F04), stop violations (F10)
- Share of breach-day loss coming from trades flagged by those features

Output kind: `observed_finding` — "On day 11, 72% of the loss came from 3 trades opened within 15 min of a loss, sized 1.8× your baseline."

## 5. Pass probability (Monte Carlo)

Bootstrap the trader's trade sequence (10k paths, seeded, block bootstrap by day to keep intraday clustering)
and replay each against the preset. Report P(pass), P(fail by rule), median days to resolution.
Kind `model_prediction`, provenance `engineering_rule`, with the i.i.d.-by-day assumption stated.

## 6a. Implementation (P2)

- Code: `backend/src/quorum/engine/prop/` (core replay shared by the exact run and Monte Carlo), presets in `presets/*.yaml`, CLI `python -m quorum.prop`.
- Conventions and gap-filling decisions: DECISIONS D-020, rule schema v2: D-023.
- Firm-modelled profiles (D-022): `ftmo_2step`, `ftmo_1step`, `ftmo_instant`, `breakout_classic`, `breakout_pro`, `breakout_turbo`, `fundingpips_2step_standard_5pct`, `fundingpips_2step_standard_3pct`, `fundingpips_1step_flex_3pct`, `fundingpips_1step_flex_2pct`, `fundingpips_zero`. Values and sources: `docs/research/PROP_PROFILES_STAGE0.md`; re-verify before any public release.
- Output: `PropResult` (`backend/src/quorum/schemas/prop.py`): status, per-phase progress, breach (value as `Measured`), attribution with a deterministic finding sentence, rules not evaluable on this data (with reasons), pass probability, notes (journal optimism, sizing, unverified presets).

## 6. Tests (minimum)

- Hand-built trade sequences for each rule type: exactly-at-limit, one-cent-over, trailing lock-in, day-boundary edge, consistency failure
- Determinism: same seed → same Monte Carlo output
- Timezone: day boundary respects `day_boundary_tz`
