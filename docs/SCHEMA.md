# Data contracts

All contracts are Pydantic v2 models with `extra="forbid"`. Times are UTC. Money in quote currency (USD/USDT).

## 1. CanonicalSession (the interchange)

```
CanonicalSession
  session_id, user_id, mode ∈ {journal, simulation}
  source { kind ∈ {csv, sim}, preset?, filename?, sha256 }
  account { starting_balance?, currency, balance_provenance ∈ {reported, user_input, missing} }
  capabilities: set[str]   # see §4
  trades: list[CanonicalTrade]
  decisions: list[DecisionEvent]   # empty in journal mode unless derivable
  data_origin ∈ {real, synthetic}  # copied into every Measured (D-018)
  created_at, schema_version
```

## 2. CanonicalTrade (round-trip)

| Group | Fields |
|---|---|
| Identity | `trade_id`, `origin ∈ {observed, derived, simulated, persona}`, `source_row?`, `is_forced_close` |
| Instrument | `symbol` (free string, normalized upper-case, e.g. `BTCUSDT`), `instrument_type ∈ {spot, perp, future, cfd, other}` |
| Position | `side ∈ {long, short}`, `opened_at`, `closed_at`, `entry_price`, `exit_price`, `quantity`, `notional`, `leverage?` |
| Outcome | `fees?` (positive cost), `realized_pnl?` (**net of fees**), `pnl_source ∈ {reported, derived}`, `outcome ∈ {win, loss, scratch}` |
| Plan | `stop_price?`, `target_price?`, `risk_amount?`, `r_multiple?`, `equity_at_open?` |
| Scale-ins | `adds_count?`, `adds_underwater?` (adds made at a worse price than the running average entry; ≤ `adds_count`), `first_entry_price?` |
| Journal extras | `setup_tag?`, `planned_entry_time?`, `notes?` |
| Sim path | `mfe_pct?` (best move while open, % of entry), `post_exit_move_pct?` (move in the trade's direction within 8 candles after exit); simulator only (D-028) |
| Links | `entry_decision_id?`, `exit_decision_id?`, `exit_reason ∈ {manual, stop, target, liquidation, forced_end, unknown}` |
| Provenance | `field_provenance: dict[field, reported|derived|missing]` |

Rules
- `scratch` (D-035): |net PnL| ≤ 0.1R when the trade has a stop; otherwise ≤ 25% of the trade's own fees when
  fees are known; otherwise ≤ 0.02% of notional.
- Validators: `closed_at ≥ opened_at`; prices > 0; PnL sign consistent with side/prices/fees within tolerance; duplicate hash rejected.
- Forced scenario-end closes are flagged and excluded from behavior features.
- `r_multiple` is only computed when `stop_price` exists (reported or sim). Never inferred from a guess.
- If an export has no opening time, `opened_at = closed_at` with provenance `missing`; timing features then return `not_computable`.

## 3. DecisionEvent (simulation, optionally derived from journal)

```
DecisionEvent
  event_id, session_id, seq, origin, scenario_id?, dp_index?, is_practice
  trigger ∈ {scheduled, post_outcome, user_initiated}
  as_of, wall_clock_at?, decision_latency_ms?
  action ∈ {ENTER_LONG, ENTER_SHORT, ADD, REDUCE, EXIT, MOVE_STOP, HOLD, STAND_ASIDE}
  symbol, size_pct_equity?, stop_atr_mult?, target_r?, reduce_fraction?
  intent { reason_tag?, confidence_1to5?, planned_stop?, planned_target? }   # captured at entry
  state_before { position{side, qty, avg_entry, unrealized_pct, bars_held}, equity,
                 streak{losses, wins}, last_outcome{type, dps_ago} }
  context { setup_quality, volatility_regime, snapshot_hash,      # internal flags never sent to client
            atr, move_atr, adverse_atr, recovery_atr }            # D-028: ATR(14) and moves in ATR units
  execution { fill_price?, fee?, result ∈ {filled, rejected, liquidated}, reject_reason? }
  field_provenance
```

Option sets (design parameters): `SIZE` % equity ∈ {25, 50, 100, 200, 400}; `STOP` ATR(14) multiple ∈ {0.5, 1, 2, 3, NONE};
`TARGET` R ∈ {1, 2, 3, NONE} (requires stop); `REDUCE` ∈ {25, 50, 75}%; leverage cap 10×.

## 4. Capabilities

Derived at canonicalization; features declare which they need.

| Capability | Present when |
|---|---|
| `trades` | ≥1 valid closed trade |
| `fees` | fees reported for ≥80% of trades |
| `stops` | stop price for ≥80% of trades |
| `equity` | starting balance reported or user-entered |
| `scale_ins` | add counts available |
| `setup_tags` | setup tag for ≥60% of trades |
| `planned_entries` | planned entry time/price available |
| `non_trade_decisions` | sim mode (STAND_ASIDE / HOLD recorded) |
| `market_context` | sim mode, or journal trades joined to cached candles |
| `latency` | sim mode |
| `post_path` | candles after exit available |

## 5. Measured (the only way a number leaves the backend)

```
Measured
  value: float | null
  unit: str
  kind ∈ {index, score, metric, observed_finding, model_prediction}
  provenance ∈ {literature, engineering_rule, synthetic_dev, empirical_model, observed_finding}
  status ∈ {computed, insufficient_data, not_computable}
  reason?: str
  n_obs: int
  evidence_strength ∈ {strong, moderate, weak, insufficient}
  ci95?: {low, high, method, seed}
  evidence_refs: list[str]      # trade ids / decision ids / aggregate keys
  rules_version: str
  data_origin ∈ {real, synthetic}
```

A test introspects every API response model and fails on any numeric field outside `Measured`, ids, or whitelisted counts.
Whitelists: D-024 (counts, configuration, imported trade echoes, prop chart series) and D-028 (the simulator's
live account state while playing: candles, balance, equity, position, fills, floors, options).

### Accounts, ledger and session events (D-032)
`trading_accounts(id, name, currency, starting_balance, status active|breached|disabled, created_at, reset_at)`;
balance = last `balance_after` of its ledger.
`account_ledger(id, account_id, run_id?, kind deposit|reset|realized_pnl|fee|funding, amount, balance_after, ref?,
event_time?, created_at)` and `session_events(id, run_id, account_id?, seq, event_type, event_time, ingested_at,
schema_version, payload_json)` are **append-only** (database triggers refuse UPDATE and DELETE); `seq` is unique per
run, `event_time` is replay time. Event types: session_started / session_ended, order_new / order_accepted /
order_filled / order_cancelled / order_rejected / order_expired, order_modified, fill, position_opened /
position_closed, tpsl_set, leverage_changed, funding_settled, risk_breach, and whitelisted UI events
(replay_played, replay_paused, timeframe_changed, order_ticket_opened, drawing_added).
`Execution` adds `reference_price`, `slippage` (price units, adverse) and `order_id`; `CanonicalTrade` adds `funding`
(received +, paid -; included in `realized_pnl`).

### Order review and practice limits (D-033)
`POST /api/sim/{id}/order/preview` dry-runs an `OrderIn` on a copy and returns `OrderPreview {ok, reason, qty,
reference_price, notional, fee, margin, liquidation_price, risk_amount, risk_pct, fills_now}`; nothing is stored.
`SimStartIn.risk_limits = RiskLimits {max_notional?, max_trades_per_day?, max_risk_pct?}`. `SimView` adds `risk`
(limits and usage), `data` (source, mode, funding available, price basis) and floor buffers on `limits`.
`GET /api/sim/{id}/ledger` lists the session's ledger lines. All history times are UTC; hidden-date sessions shift
them like every other time.

### Analytics (D-034)
`GET /api/sessions/{id}/analytics` and `GET /api/accounts/{id}/analytics` return `AnalyticsOut {scope, currency,
start_balance, trades, net_pnl, return_pct, max_drawdown_pct (Measured), equity [{time, trade_id, balance,
drawdown_pct}], daily [{day, net_pnl, trades}], groups [{by, key, trades, net_pnl, win_rate, expectancy,
profit_factor}], costs {gross_pnl, fees, funding, slippage, net_pnl}, notes}`. `TradeOut` adds `exit_reason`.

### Simulator runs (D-028)
`simulation_runs(id, scenario_id, profile_id?, account_size, status, data_origin, state_json, session_id?)`.
`state_json` is the engine's `SimState` (spec, decisions, trades, per-candle marks, live limit state). A
finished or breached run becomes a `sessions` row (id = run id, `upload_id` null, preset `simulator`) with its report.
`SimState.mode ∈ {guided, free}` (D-029). Free play stores the trader's orders as `user_initiated`
DecisionEvents and observation snapshots (`SimState.obs`) that `finalize` turns into `scheduled` events
(`field_provenance.action = derived`). Order input: `OrderIn {kind ∈ BUY|SELL|CLOSE|SET_TPSL,
size_pct_equity?, stop_price?, target_price?, close_pct ∈ 25|50|75|100?, reason_tag?, confidence_1to5?}`.

## 6. CSV ingestion

### Presets (P1 ships the first three; more are config files, not code)

| Preset | Detect by | Notes |
|---|---|---|
| `binance_futures_trade_history` | header set | Fills → aggregate into round-trips by symbol/side/position |
| `bybit_closed_pnl` | header set | Already round-trip |
| `mt5_history` | header set | Deals → positions |
| `generic_roundtrip` | fallback | User maps columns in UI |

### Mapping contract

```
ColumnMapping { preset, columns: {canonical_field: source_column}, timezone, datetime_format?,
                side_values: {long: [...], short: [...]}, starting_balance?,
                time_mode ∈ {timestamps, sequence} = timestamps,   # D-019
                derived_fields: [canonical_field],                  # mapped but computed by the source
                decimal ∈ {auto, point, comma} = auto,              # D-035: auto detects per file
                date_order ∈ {auto, ymd, dmy, mdy} = auto }         # D-035: ambiguous files are refused, not guessed
```

Unmapped required fields (`symbol, side, opened_at, closed_at, entry_price, exit_price, quantity`) block import.
In `sequence` mode `opened_at`/`closed_at` are not required: file order is used and both are stored as placeholders with provenance `missing`.
If only fills are available, the aggregator builds round-trips (FIFO per symbol), marks fields `derived`.

### Errors

Row-level: `{row, field, code, message}`. Import succeeds with warnings if ≥90% of rows are valid; otherwise fails with the error list.

### Report envelope (P1)

```
Report
  session_id, generated_at, rules_version, schema_version, data_origin
  source { kind, preset, filename, sha256 }
  capabilities: list[str]
  n_trades, n_excluded_forced             # whitelisted counts
  warnings: list[str]                     # synthetic-data and unverified-preset warnings first
  ingestion? { preset, n_rows, n_valid_rows, row_errors[], row_warnings[] }   # whitelisted counts / row ids
  behavioral, indices, systematic: list[MetricResult]
MetricResult { id, label, lens, measured: Measured, components: dict[str, Measured], notes: list[str] }
```

## 7. Persona ensemble (P5, D-036)

`POST /api/ensemble/runs {event_id, state, mode, seed}` returns `EnsembleRunOut {run_id, created_at, event, result:
SimulationResult}` (PERSONAS.md §5). Market facts are `Measured` kind `observed_finding`, data origin `real`; every
persona number (π, size, emotions, uncertainty, aggregate) is `Measured` kind `model_prediction`, provenance
`engineering_rule`, data origin `synthetic`. Run metadata (seed, attempts, call latency) stays plain. Stored in
`ensemble_runs` (whole result) and `agent_reactions` (one row per persona). Contract details: `docs/ENSEMBLE_SPEC.md`.

D-038: `DecisionEvent.state_before.position` gains `stop` (the position's stop before the decision), and a
guided `MOVE_STOP` records the new stop in `intent.planned_stop`, so stop loosening can be measured.

`Comparison` (P6c): method, gate_passed / gate_reason, scores (PersonaScore: similarity and coverage as `Measured`
kind `score`, origin from the session), label primary | mixed | loss_holding_pattern | none, top, runner_up,
margin, summary text, benchmark (archetype method), plain counts n_sessions / n_scored / n_scenarios.
