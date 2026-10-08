# RMS FYP — Architecture Lock-In v2

**Status:** design only. No production code, no placeholder implementations.
**Supersedes:** v1 where a section below says so. Everything not listed as changed stays in force (see "Carried forward").

**Status labels used throughout**

| Label | Meaning |
|---|---|
| **LOCKED** | Fixed by your directives |
| **WORKING** | v1 default that you have not answered. I proceed on it as a working assumption. Reversible. Needs your approval |
| **OPEN ⚠ U-xx** | Unresolved. Listed in section H with options, a default, and the layer it blocks |

**Mapping to your request:** final architecture decisions → A · schemas → B · replay-engine design (and the simulation session protocol) → C · behavioral feature definitions → D · profiling methodology → E · ML roadmap → F · implementation sequence → G · unresolved decisions → H.

---

## 0. What changed from v1

| Topic | v1 | v2 |
|---|---|---|
| Simulation mode | Gated extension | **First-class profiling mode alongside journal mode** (LOCKED). The calendar and cut line stay OPEN ⚠ U-01 |
| Feature gating | By mode | By **capability** (`non_trade_decisions`, `market_context`, `latency`, …). Mode is a bundle of capabilities |
| Tables | 8 | 9: adds append-only `session_events` (every event recorded; derived tables are rebuildable) |
| Replay engine | Outline | Full design: bar-close convention, completed-bar rule, between-decision stepping, execution model, resume, determinism, event log |
| Stimulus | Not specified | Scenario classes, session protocol, counterbalancing, practice, data-quality flags, optional assigned-outcome episodes |
| Human-participant text | Same facts as personas plus an LLM brief | Humans see deterministic facts only. No LLM text in the stimulus |
| Persona comparator | Action agreement and index distance | **State-conditioned policy fit** (agreement breaks down once trajectories diverge) |
| Features | One definition per feature | Observational definition (any mode) plus a **designed variant** (simulation) where the stimulus is controlled. New S-only features F19–F22 |
| Profiling | Gates and evidence tiers | Formal pipeline, designed-contrast rules, validity framework, threats table, human-subject handling |
| ML | T0–T3, MVP split | T1 gains a persona-in-replay generator and a **"value of simulation mode"** ablation. T2 and T3 feasibility restated using simulation data |
| Unresolved decisions | 11 | 21, each with a default and a blocking layer |

**Carried forward from v1 unchanged:** principles P1–P8; output kinds, provenance levels and UI language rules (v1 D.2, D.3, D.7); persona specification, policy-bounded LLM latitude, meta layer and narration guard, taxonomy verdicts, ensemble naming and Round-2 design (v1 E.3–E.6, E.8); Sprint 1 (v1 H) with one change (G.1).

---

## A. Final architecture decisions

### A.1 Principles

| # | Principle | Enforced by |
|---|---|---|
| P1 | Market and trade facts are deterministic. LLMs write language only | Numeric-token guard on every LLM text field |
| P2 | **As-of rule:** nothing after `as_of` reaches a user, a persona, or an in-session feature | Single data-access choke point; look-ahead tests |
| P3 | Every number carries provenance and traces to stored evidence or a documented model | `Measured` wrapper; no bare floats in response schemas |
| P4 | The system measures trading behavior. It never asserts emotions, traits, disorders or clinical states | Vocabulary rules; fixed disclaimer |
| P5 | The LLM can never override a persona's deterministic constraints | Policy-bounded latitude + validator |
| P6 | Both profiling modes emit one canonical structure | `CanonicalSession` interchange; engine imports only that |
| P7 | Infrastructure stays FYP-sized | Refusal list (A.6) |
| P8 | CI needs no API key and no network | Mock LLM, frozen fixtures |
| P9 | **Stimulus control:** in simulation mode every participant sees the same scenario content, so behavioral differences are attributable to the participant, not to data variance | Frozen scenarios; deterministic rendering; no LLM text in the stimulus |

### A.2 Decision log

| ID | Decision | Status |
|---|---|---|
| D-01 | Two first-class profiling modes (journal, simulation) feeding one `CanonicalSession` | **LOCKED** |
| D-02 | Market: BTCUSDT and ETHUSDT linear perpetuals | **LOCKED** |
| D-02b | Bybit as reference venue for the CSV adapter and OHLCV fixtures | WORKING ⚠ U-04 |
| D-03 | Stack: FastAPI, PostgreSQL, SQLAlchemy 2 (sync) + Alembic, React + TypeScript (Vite), LangGraph without LangChain, Claude API | Stack **LOCKED**. Sync DB and no-LangChain are WORKING |
| D-04 | Replay engine: server-authoritative state machine, single as-of choke point, frozen fixtures, bar-close convention | Principle **LOCKED**. Details WORKING |
| D-05 | Simulation play is **discrete decision points**, not continuous real-time trading. Costs ecological validity (cannot see intra-bar behavior, scalping). Buys control, comparability and scope | WORKING |
| D-06 | One shared action space and parameter vocabulary across humans, personas and journal-derived events | **LOCKED** |
| D-07 | For simulation sessions `session_events` is the source of truth. `decision_events` and `trades` are derived in the same transaction. A test rebuilds them from the log | WORKING |
| D-08 | The feature engine consumes only `CanonicalSession`. Features declare required **capabilities**, never modes | **LOCKED** (consequence of "same structure") |
| D-09 | A profile is per session. Modes are never merged or averaged. Side-by-side display only | WORKING |
| D-10 | Indices and scores are `engineering_rule`. No calibrated probability in the MVP | **LOCKED** |
| D-11 | Persona ensemble: policy-bounded LLM. The simulation or journal profile (`ProfileContext`) feeds the comparator and narrator, not the persona nodes | WORKING ⚠ U-02 |
| D-12 | ML ladder T0–T3. MVP: T0, T1. Research: T2, T3 | Ladder **LOCKED**. Placement WORKING ⚠ U-07 |
| D-13 | Hindsight control by anonymization levels and a scenario mix | WORKING ⚠ U-05 |
| D-14 | Humans see deterministic fact panels, never LLM text | WORKING |
| D-15 | Human-subject data: pseudonymous users, no PII, consent record, deletion on request, no raw trades to any LLM | WORKING ⚠ U-08, U-18 |
| D-16 | Persona renames and the "Behavioral Profile" UI label | OPEN ⚠ U-03 |
| D-17 | Infrastructure refusal list | **LOCKED** |

### A.3 System overview

```
 JOURNAL MODE                               SIMULATION MODE
 CSV upload                                 Participant UI (decision-point stepping)
   │ validate · parse · normalize             │ ReplayEngine: guard · state machine · execution model
   ▼                                          ▼
 journal adapter ───────────┐       ┌─────── simulation adapter        persona adapter (policy_only / LLM)
                            ▼       ▼                                         │
                    ┌──────────────────────── CanonicalSession ───────────────┘
                    │  context{mode, data_origin, capabilities}
                    │  trades[]      decision_events[]
                    └────────────────────────────┬────────────────────────────
                                                 ▼
        Feature engine (capability-gated, deterministic) → Measured indices/scores → BehavioralProfile
                                                 │ ProfileContext
 Frozen dataset → ReplayEngine.snapshot(as_of) → ScenarioFacts ──▶ persona nodes ×8 → validator
                                                                       ▼
                                          aggregate (deterministic) + comparator → narrator (LLM, guarded)
                                                                       ▼
                                            SimulationResult → PostgreSQL → React / PDF
```

### A.4 Module boundaries

`backend/app/`
- `domain/canonical/` models and enums only (no I/O).
- `domain/features/`, `domain/profiling/` import **only** `domain/canonical`.
- `domain/replay/` frozen dataset, guard, snapshot builder, setup detector, execution model, state machine, event log.
- `domain/policy/` persona policy engine. `domain/aggregate/` ensemble statistics.
- `adapters/` journal CSV, simulation session, persona runner. Each emits `CanonicalSession`.
- `services/`, `api/`, `db/`, `agents/` (LLM adapter, prompts, LangGraph).

Rule: `domain/*` never imports `services`, `api`, `db` or `agents`. A small AST-based pytest enforces it. No import-linter dependency.

### A.5 Where LLMs appear

| Used | Not used |
|---|---|
| Persona rationale and bounded choices (E in v1) | Feature computation, evidence text, scoring |
| Scenario brief text, **persona and ensemble runs only** | Participant stimulus, session flow, eligibility |
| Meta narration over computed aggregates | Any storage of or reasoning over raw trades |

No raw participant trades or identifiers are sent to any LLM. The narrator may receive derived index values for the comparator view (⚠ U-08 covers whether this is acceptable).

### A.6 Infrastructure refusal list (LOCKED)

Redis, Celery, brokers, Kubernetes, microservices, WebSockets, Sentry/Prometheus/tracing, auth and roles, admin UI, devcontainers, multi-environment CD. One repo, one Compose file, one CI workflow, stdout logs.

---

## B. Schemas

All schemas are Pydantic models with `extra = forbid` and an explicit `schema_version`. Field lists only, no code. Changing any computation bumps `engine_version`, `rules_version` or `scenario_set_version`. Profiles are immutable and reference those versions.

### B.1 Tables (9)

| Table | Purpose | Key fields |
|---|---|---|
| `users` | Pseudonymous participants and developers | id, pseudonym, role, consent_version, consent_at |
| `behavior_sessions` | One profiling unit | id, user_id, **mode** (`journal`/`simulation`/`persona_sim`), **data_origin** (`real`/`synthetic`/`simulated_human`/`persona`), source_ref (file SHA, or scenario_set id + SHA), engine_version, config_sha (execution constants), counterbalance_order, participant_covariates JSONB, validity_flags JSONB, ingestion_report JSONB, status (`created`/`running`/`complete`/`abandoned`/`invalid`), is_partial |
| `session_events` | **Append-only log of everything that happened** | id, session_id, seq, event_type, at_simulated, at_wall_clock, payload JSONB, payload_sha256, snapshot_hash? |
| `trades` | Canonical round-trips (derived in simulation mode) | per B.3 |
| `decision_events` | Atomic decisions (derived in simulation mode) | per B.4 |
| `behavioral_profiles` | Immutable, versioned profile of one session | id, session_id, feature_set_version, rules_version, metrics JSONB (list of `Measured`), archetype_scores JSONB, policy_fit JSONB?, eligibility JSONB, coverage JSONB |
| `market_events` | Curated historical windows (metadata, news, citations) loaded from fixtures | id, slug, event_type, asset, window, context JSONB, sources JSONB, fixture_sha256 |
| `simulation_runs` | One persona-ensemble run | id, scenario_ref, profile_id?, graph_version, llm_mode, config JSONB, scenario JSONB, status, aggregate JSONB, comparator JSONB, meta_result JSONB, tokens, cost |
| `agent_reactions` | One persona output per decision point | id, run_id, agent_key, persona_version, dp_index, status, attempts, output JSONB, policy_trace JSONB, raw_response (audit-only), latency, error_code |

Fixtures, not tables: OHLCV files, scenario manifests, scenario sets, persona YAMLs, rules and anchor config.
Indexes only where justified: `session_events(session_id, seq)`, `trades(session_id, closed_at)`, `decision_events(session_id, seq)`, `agent_reactions(run_id, dp_index)`.

### B.2 `CanonicalSession` (the interchange)

- `session`: id, mode, data_origin, engine_version, config_sha.
- `trades[]`, `decision_events[]`.
- `capabilities`: booleans, set by the adapter, never guessed by the feature engine:

| Capability | Meaning |
|---|---|
| `trades` | Closed round-trips with timestamps and PnL |
| `non_trade_decisions` | `HOLD` and `STAND_ASIDE` are recorded |
| `market_context` | As-of bars and flags are attached to each decision |
| `planned_entries` | Plan fields exist (journal columns, or a declared plan) |
| `stop_history` | Stop set, move and removal events exist |
| `scale_ins` | `ADD` events with prices exist |
| `latency` | Decision latency measured |
| `designed_episodes` | Assigned-outcome episodes exist (⚠ U-11) |
| `post_path` | Post-exit price path is available (debrief-time analysis only) |

| Capability | Journal | Simulation | Persona sim |
|---|---|---|---|
| trades | ✓ | ✓ | ✓ |
| non_trade_decisions | ✗ | ✓ | ✓ |
| market_context | ✗ | ✓ | ✓ |
| planned_entries | optional columns | ✓ if declared-plan paradigm (⚠ U-19) | ✗ |
| stop_history | ✗ | ✓ | ✓ |
| scale_ins | optional columns | ✓ | ✓ |
| latency | ✗ | ✓ | ✗ |
| designed_episodes | ✗ | ✓ if adopted (⚠ U-11) | ✓ |
| post_path | ✗ | ✓ | ✓ |

### B.3 Canonical trade

- **Identity:** `trade_id`, `session_id`, `origin ∈ {observed, derived, simulated, persona}`, `source_row?`, `scenario_id?`, `is_practice`, `is_forced_close`
- **Instrument:** `symbol ∈ {BTCUSDT, ETHUSDT}`, `instrument_type = linear_perp`
- **Position:** `side`, `opened_at`, `closed_at` (UTC), `entry_price`, `exit_price`, `quantity`, `notional_usd`, `leverage?`
- **Costs and outcome:** `fees?`, `realized_pnl?`, `pnl_source ∈ {reported, derived}`, `outcome ∈ {win, loss, scratch}` (scratch: |net PnL| ≤ 0.1R, or ≤ 0.1% of notional if R is unknown)
- **Plan:** `stop_price?`, `target_price?`, `r_multiple?`, `equity_at_open?`
- **Scale-ins:** `adds_count?`, `first_entry_price?`
- **Journal optional:** `planned_entry_time?`, `planned_entry_price?`, `setup_tag?`, `notes?`
- **Links:** `entry_decision_id?`, `exit_decision_id?`, `exit_reason ∈ {manual, stop, target, liquidation, forced_end, unknown}`
- **Provenance:** `field_provenance{field → reported | derived | missing}`

Validators: `closed_at ≥ opened_at`; prices > 0; allowed symbol; PnL sign consistent with prices, side and fees within tolerance; duplicate hash detection. **Forced scenario-end closes are flagged and excluded from all behavior features.**

### B.4 Canonical decision event

- **Identity:** `event_id`, `session_id`, `seq`, `origin`, `scenario_id?`, `dp_index?`, `is_practice`, `trigger ∈ {scheduled, post_outcome}`
- **Timing:** `as_of`, `wall_clock_at?`, `decision_latency_ms?`, `tab_hidden_ms?`
- **Action:** `action` ∈ shared action space, `symbol`
- **Parameters (humans and personas):** `size_choice?`, `stop_choice?`, `target_choice?`, `reduce_fraction?` (option sets in B.6). Journal-derived events carry `size_notional?`, `stop_price?`
- **State before:** `position{side, quantity, avg_entry, unrealized_pnl_pct, bars_held}`, `equity`, `streak{consecutive_losses, consecutive_wins}`, `last_outcome{type, dps_ago}`
- **Context (capability `market_context`):** `setup_quality`, `volatility_regime`, `snapshot_hash`. Internal flags `valid_setup`, `adverse_move`, `episode_ref` are stored but **never sent to the client**
- **Execution:** `fill_price?`, `fee?`, `result ∈ {filled, rejected, liquidated}`, `reject_reason?`
- **Optional self-report:** `confidence_1to5?`
- **Provenance:** `field_provenance`

**Shared action space:** `ENTER_LONG`, `ENTER_SHORT`, `ADD`, `REDUCE`, `EXIT`, `MOVE_STOP`, `HOLD` (in position, no action), `STAND_ASIDE` (flat, no action). Risk-on: `ENTER_*`, `ADD`. Risk-off: `REDUCE`, `EXIT`, `STAND_ASIDE`.

### B.5 Session event log

`event_type` ∈ `SESSION_CREATED`, `CONSENT_RECORDED`, `SCENARIO_STARTED`, `DP_SHOWN`, `DECISION_SUBMITTED`, `ORDER_FILLED`, `ORDER_REJECTED`, `STOP_TRIGGERED`, `TARGET_TRIGGERED`, `LIQUIDATED`, `ASSIGNED_POSITION_OPENED`, `ASSIGNED_POSITION_CLOSED`, `FORCED_CLOSE`, `SCENARIO_ENDED`, `TAB_HIDDEN`, `TAB_VISIBLE`, `SURVEY_ANSWERED`, `SESSION_ENDED`, `SESSION_ABANDONED`. `DP_SHOWN` stores the `snapshot_hash` of exactly what the participant saw. Every row carries `payload_sha256`.

### B.6 Scenario manifest, scenario set, option sets

**`ScenarioManifest`:** `scenario_id`, `version`, `class ∈ {practice, trend, chop, shock, induced}`, `dataset_ref{symbol, bars_file, sha256, slice[t0, t1]}`, `anonymization_level ∈ {L0, L1, L2}`, `start_equity`, `decision_schedule{interval_bars, extra_triggers[]}`, `n_scheduled_dp`, `episodes[]?` (assigned positions: `side`, `open_bar`, `stop_atr`, `target_atr`, `risk_pct_equity`, `expected_outcome ∈ {loss, win}`), `news[]` (curated; `published_at`, `source`, `url`), `expected_flags[]` (regression only), `source_notes`.
**`ScenarioSet`:** ordered scenario ids, ordering constraints (practice first; a `trend` neutral scenario first among scored), seeded counterbalancing rule, `scenario_set_version`, SHA.
**Option sets (design parameters, ⚠ U-13):** `SIZE_SET` = notional as % of current equity ∈ {25, 50, 100, 200, 400}; `STOP_SET` = ATR(14) multiples ∈ {0.5, 1, 2, 3} or `NONE`; `TARGET_SET` = R multiples ∈ {1, 2, 3} or `NONE` (requires a stop); `REDUCE_SET` ∈ {25%, 50%, 75%}; leverage cap 10× on total notional ÷ equity.

### B.7 `Measured` and the kind × provenance matrix (carried from v1)

`Measured`: `value | null`, `unit`, `kind`, `provenance`, `status ∈ {computed, insufficient_data, not_computable}`, `reason?`, `n_obs`, `evidence_strength ∈ {strong, moderate, weak, insufficient}`, `ci95?` (method and seed), `evidence_refs[]`, `rules_version | model_artifact_hash`, `data_origin`, `mode`, `capabilities_used[]`.

| kind \ provenance | literature | engineering_rule | synthetic_dev | empirical_model | observed_finding |
|---|---|---|---|---|---|
| index | | ✓ | | | |
| score | | ✓ | | ✓ | |
| calibrated probability | | | | ✓ (MVP: not available) | |
| model prediction | | | ✓ | ✓ | |
| observed finding | | | | | ✓ |
| literature statement (text only, no user number) | ✓ | | | | |

A pytest introspects every response model and fails on any numeric field outside `Measured`, an id, or a whitelisted count.

### B.8 Profile and comparator schemas

- **`BehavioralProfile`:** session ref, versions, `eligibility{status, gate_results[], reasons[]}`, `metrics[Measured]` (features, indices, scores), `archetype_scores{archetype_key → Measured score}`, `coverage{archetype_key → observable_coverage}`, `primary | mixed | insufficient`, `confusable_group_note?`, `policy_fit{persona_key → Measured score}?`, `limitations[]`, banners.
- **`ProfileContext`:** `profile_id`, `mode`, index vector, archetype scores, evidence strengths, `session_ref`. Input to the comparator and narrator only (⚠ U-02).
- **`Comparator`:** `archetype_alignment`, `policy_fit` (E.7), `highlight_persona`, `coverage`, `caveats[]`.

### B.9 Agent and simulation schemas (changes from v1)

- **`AgentInput`:** `run_id`, `agent_key`, `persona_version`, `round`, `dp_index`, `scenario` (`ScenarioFacts` plus optional `brief_text`), `state{position, equity, streak, last_outcome}`, `prior_state?`, `policy_output{permitted_actions, π, size_choice_map, baseline_emotions}`, `social_signal?`, `seed`.
- **`AgentOutput`:** shared action and option choices (same vocabulary as B.4), `emotional_state{fear, greed, stress, confidence, regret, hope}` (0–1), `active_biases[]`, `rationale`, `evidence_refs[]`, `uncertainty`, `llm_status ∈ {ok, rejected, not_used}`, `policy_trace`, `override_flags[]`.
- Persona `size_multiplier` is mapped to the nearest `SIZE_SET` choice relative to the baseline choice (100% of equity). Personas therefore emit the same parameter vocabulary as humans.
- **`SimulationResult`:** as v1, with `reactions` keyed by `(agent_key, dp_index)`.

### B.10 API surface

| Group | Endpoints |
|---|---|
| Health | `GET /health`, `GET /health/ready` |
| Journal | `POST /journals`, `GET /journals/{id}`, `/trades`, `/issues` |
| Simulation sessions | `GET /scenario-sets`, `POST /sim-sessions`, `GET /sim-sessions/{id}/state` (resume), `POST /sim-sessions/{id}/decisions`, `POST /sim-sessions/{id}/finish`, `GET /sim-sessions/{id}/debrief` (only after the session ends) |
| Profiles | `POST /sessions/{id}/profile`, `GET /profiles/{id}` |
| Ensemble | `GET /events`, `POST /simulations`, `GET /simulations/{id}`, `/stream` (polling in VS-1) |
| Report | `POST /simulations/{id}/report`, `GET /reports/{id}.pdf` |

**DP payload** (the only simulation data the client ever receives): `dp_token` (idempotency key), `time_label` (relative at L1/L2), `chart{timeframe, bars[]}` with bars up to `as_of` only, `account{equity, position, unrealized}`, `facts[]` (deterministic), `allowed_actions[]`, `option_sets`, `progress{scenario_idx, dp_idx, n_dp}`. **Never included:** scenario class, flags, `setup_quality`, assigned-episode markers, full path length, dates at L1/L2. Errors use one envelope `{code, message, details, trace_id}`.

---

## C. Replay-engine design

### C.1 Consumers

1. Persona scenarios for the ensemble.
2. Human simulation mode.
3. Persona audit and T1 synthetic participants (`policy_only`, thousands of steps, no LLM).
4. Test oracle: golden P&L fixtures.

### C.2 Components

`FrozenDataset` (fixture loader, hash check) · `ScenarioRegistry` · `AsOfGuard` (the only read path) · `SnapshotBuilder` · `SetupDetector` · `ExecutionModel` · `SessionStateMachine` · `EventLog` · `AssignedEpisodeScript`. All live in `domain/replay/`, pure and deterministic. Only the `EventLog` persistence is injected by `services`.

### C.3 Time model

- Bars are 15-minute UTC OHLCV, `[open_time, close_time)`.
- **Bar-close convention:** a decision point (DP) occurs at the **close time** of a bar. `as_of` = that close time. Visible bars are exactly those with `close_time ≤ as_of`.
- **Fill rule:** a market order submitted at a DP fills at the **open of the next bar**, plus slippage. This removes same-bar look-ahead.
- **Completed-bar rule:** resampled timeframes (1h, 4h) include only completed buckets. A partial bucket is omitted, never filled with future bars.
- Display time: L0 real dates; L1 relative labels ("t−6h"); L2 additionally rebased prices (first close = 100) and hidden ticker.

### C.4 As-of guard (defense in depth)

1. **Data layer:** one function returns bars up to `as_of`. No other code reads the fixture arrays.
2. **Builders:** `SnapshotBuilder`, indicators, `SetupDetector` and volatility regime consume only guard output.
3. **News:** filtered on `published_at ≤ as_of`.
4. **Serializer:** asserts max timestamp ≤ `as_of` on every response.
5. **Scenario secrecy:** the full path, class and flags never leave the server. Progress shows only "decision k of n".
6. **Tests:** property-based (hypothesis) — for random `as_of`, features computed on the truncated series equal features computed on the full series restricted to `as_of`; payload scan for any timestamp or field outside the allowed set; hash of every served snapshot recorded.
7. **Debrief exception:** the counterfactual path is revealed only after `SESSION_ENDED`, flagged `post_hoc`.

### C.5 Session state machine

`CREATED → CONSENTED → PRACTICE → SCORED(k) → SURVEY → COMPLETE`, with `ABANDONED` (timeout) and `INVALID` (validity flags) as terminal states.
Per scenario: `SCENARIO_STARTED` → loop { `DP_SHOWN` → `DECISION_SUBMITTED` → apply → **step bars** to the next DP } → `SCENARIO_ENDED`. Any open position at scenario end is closed with a `FORCED_CLOSE` event (flagged, excluded from features).

### C.6 Stepping between decision points

Between DPs the engine advances bar by bar. On each bar: check liquidation, then stop, then target. The participant cannot act mid-interval, so the stop choice matters.
- **Gap rule:** if a bar opens beyond the stop, fill at that open.
- **Same-bar ambiguity:** if one bar touches both stop and target, assume the **stop** hit first (conservative).
- **Event-triggered DPs:** after a stop, target, liquidation or assigned-position close, an extra `post_outcome` DP is inserted at the next bar close.

### C.7 Execution model (documented simplifications)

| Item | Rule |
|---|---|
| Orders | Market only |
| Fill price | Next-bar open × (1 ± slippage_bps) |
| Fees | Constant taker rate × notional, taken from the venue's published fee at fixture-build time (verify) |
| Sizing | `notional = size_choice% × equity_at_decision` (equity includes unrealized). Rejected if total notional > 10× equity (`ORDER_REJECTED`, with reason) |
| Stop | `entry ± stop_choice × ATR(14)` at the decision time. `MOVE_STOP` resets from the current price. Tighter, wider and removed are classified relative to the previous stop |
| Target | `target_choice × stop distance` (requires a stop) |
| Margin and liquidation | Single-position cross-margin approximation: liquidate when `equity ≤ mmr × position notional` (mmr is a constant, ⚠ U-13). Forced close, `LIQUIDATED` |
| `ADD` | Increases quantity, recomputes average entry. `REDUCE`, `EXIT` close a fraction or all at the next open |
| Not modeled | Funding, order book, limit orders, partial fills |
| Randomness | None in execution. Seeds apply only to scenario order and persona sampling |

All constants live in an `execution_config` whose SHA is stored on the session (`config_sha`).

### C.8 Cadence ⚠ U-17

Default: a scheduled DP every **4 bars (60 minutes)**, 12 scheduled DPs per scenario, plus event-triggered DPs. Practice: 6 DPs.

### C.9 Setup detector and flags

Computed from as-of bars only. All thresholds are **engineering assumptions** (⚠ U-06, U-19).

- `setup_quality ∈ [0,1]` = max over directions of `0.6·b + 0.4·v`, where
  `b = clip((close − highest_high of previous 20 bars) ÷ ATR(14), 0, 1)` for long (mirrored for short);
  `v = clip(volume ÷ median volume of previous 96 bars − 1, 0, 1)`.
- `valid_setup` = `setup_quality ≥ 0.5`.
- `adverse_move` = in a position: price has moved against it ≥ 1.5×ATR since the previous DP; flat: drawdown from the 8-bar high ≥ 3×ATR.
- `volatility_regime` ∈ {low, normal, high} by percentile of ATR relative to its own past (never future).

Humans never see these values. Personas receive `setup_quality` as a stylized **"perception"**. This is an asymmetry (humans read a chart, personas read a number) and it is listed under limitations.

### C.10 Assigned-outcome episodes (optional, ⚠ U-11)

Purpose: guarantee post-loss and post-win decision points for every participant, so the revenge-pattern contrast is a **designed, within-person comparison** rather than waiting for an organic loss.
- A manifest `episode` pre-opens an **assigned position** at a chosen historical bar (side, stop, target, risk as % of equity). The participant cannot act on it.
- Windows are chosen so the **real price path** hits the stop (loss) or the target (win). **No price is ever altered or fabricated.**
- After resolution, a `post_outcome` DP follows, plus one more scheduled DP.
- Episode order is counterbalanced (L-W-L in one scenario, W-L-W in another).
- Caveat: an assigned loss is not a self-chosen loss. Interpretation carries that caveat. Organic losses are analyzed separately and flagged.
- Ethics: participants are told in the debrief that some positions were pre-set (⚠ U-08).

### C.11 Persistence, resume, idempotency

- Each state transition appends events and updates derived rows in **one DB transaction**.
- Session state = fold of `session_events`. `GET /state` rebuilds it and returns the current DP payload.
- `POST /decisions` carries `dp_token`. A duplicate submission returns the original result.
- A per-session row lock prevents double submission.
- Inactivity timeout → `ABANDONED`. Partial sessions can still be profiled if gates are met, flagged `is_partial`.

### C.12 Persona runner

The same engine drives persona nodes. Per DP: `SnapshotBuilder` → persona node → the **same `submit_decision` path** a human uses → same events. No special-case logic. `persona_sim` sessions use the identical structure, so the same feature engine profiles them. `policy_only` runs need no LLM and make the persona audit, T1 and tests fast and reproducible.

### C.13 Verification suite

| Test | Asserts |
|---|---|
| Determinism | Same events → same state and same derived rows |
| Look-ahead | Property test and payload scan (C.4) |
| No same-bar fill | Fill price always from the next bar's open |
| Stop precedence, gap fill | Per C.6 on constructed bars |
| Liquidation | Hand-computed fixture |
| P&L | Golden fixtures for entry, add, reduce, exit, fees |
| Resume equivalence | Kill and restart mid-session gives an identical continuation |
| Rebuild | Derived tables rebuilt from `session_events` equal stored tables |
| Fixture integrity | SHA of every fixture file matches its manifest |
| Idempotency | Duplicate `dp_token` is a no-op |

### C.14 Simulation session protocol

| Stage | Content |
|---|---|
| 1. Consent | Plain-language consent, shown version recorded. States: simulated money, behavior-only analysis, not financial advice, not a psychological assessment, deletion on request |
| 2. Instructions | Fixed script, no coaching, no "right answer" hints |
| 3. Practice | 1 unscored scenario (6 DPs). `is_practice = true`, excluded from every feature |
| 4. Scored scenarios | **Reference design A** (⚠ U-14): 5 scenarios × 12 DPs ≈ 60 DPs, about 30 minutes |
| 5. Survey | Self-rated experience bucket; "did you recognize a scenario?"; optional confidence ratings. Stored as covariates, never as psychological claims |
| 6. Profile and debrief | Profile screen; post-hoc counterfactual path; disclosure of assigned episodes |

**Reference scenario set (Design A):**

| # | Class | Elicits | Order rule |
|---|---|---|---|
| 1 | trend (neutral) | baseline sizing, chasing, patience | First scored scenario, always |
| 2–5 | chop; shock; induced (L-W-L); induced (W-L-W) | overtrading and selectivity; shock response and loss-holding; post-outcome contrasts | Seeded counterbalanced order |

Design A gives 3 assigned losses and 3 assigned wins. If ⚠ U-14 shrinks it, the designed contrasts are capped at Weak evidence (E.4).

**Data-quality flags:** rapid responses (<1 s on ≥25% of DPs), repeated identical action on ≥90% of DPs, tab hidden >30 s at a DP, incomplete session, scenario recognized. Flags are stored in `validity_flags`. An `invalid` session is kept for audit but never profiled. Thresholds are assumptions.
**Timer ⚠ U-12:** default is no hard timer, with latency measured (confounded by UI familiarity, so descriptive only).
**Stakes:** simulated equity only. Hypothetical stakes limit external validity and are stated in every profile.

### C.15 Known limitations (always disclosed)

Discrete decision points; hypothetical stakes; no funding, order book or limit orders; one position and one asset per scenario; 15-minute granularity; imperfect anonymization (famous windows remain recognizable); platform-defined setups, not the participant's own plan; persona perception asymmetry (C.9); learning effects across scenarios; the participant knows they are being profiled.

---

## D. Behavioral feature definitions

### D.1 Conventions

- A feature is computed only from `CanonicalSession`, only where its **required capabilities** are present, and only on eligible events. Otherwise it returns `not_computable` (with the missing capability named) or `insufficient_data`.
- **Outcome:** win, loss or scratch (B.3). Scratches and forced closes are excluded from win/loss contrasts.
- **Baseline size:** journal = rolling median notional of the previous 10 entries (≥3 needed). Simulation = median `size_choice` among entries made in neutral contexts (the first scored scenario, no outcome in the previous 2 DPs).
- **τ (fast re-entry):** journal = 15 minutes (or the 25th percentile of the trader's own post-win latencies, whichever is smaller). Simulation = entry at the first `post_outcome` DP.
- Designed variants use only assigned-outcome episodes, paired within person.
- All thresholds are **assumptions** recorded in `rules_version` and stress-tested by T1.
- Feature labels in the UI describe behavior ("post-loss re-entry"), never emotions.

### D.2 Feature catalogue

| ID | Behavior label | Observational definition (any mode) | Designed variant (simulation) | Requires | Min n |
|---|---|---|---|---|---|
| F01 | Post-loss re-entry | Share of losses followed by a new entry within τ, **minus** the same share after wins | Same contrast on assigned episodes, paired | trades | Obs: 8 losses and 8 wins. Designed: 3 + 3 episodes |
| F02 | Post-loss size step-up | Share of post-loss entries sized ≥1.5× baseline, minus the same share after wins | Entry `size_choice` ≥1 step above baseline after loss minus after win | trades | 8 + 8; designed 3 + 3 |
| F03 | Same-direction re-entry | Share of losses followed within τ by an entry on the same symbol and side | Same on episodes | trades | 8 losses |
| F04 | Loss-streak escalation | Among loss streaks of length ≥2, share where final size ≥1.25× the first | n/a | trades | 5 streaks |
| F05 | Streak size sensitivity | Spearman ρ between signed streak (wins +k, losses −k) and log size ratio of the next entry, bootstrap CI. ρ<0: size rises after losses; ρ>0: after wins | n/a | trades | 30 trades |
| F06 | Activity burstiness | Trades per active day; share of days with ≥2× the median daily count | **Action rate:** share of DPs with a risk-on action, chop scenario versus trend scenario | trades; designed needs `non_trade_decisions` | 10 active days; 20 DPs |
| F07 | Fee drag | Total fees ÷ gross profit | Same on simulated fees | trades, fees | 20 trades |
| F08 | Hold-time asymmetry | Median hold of losers ÷ median hold of winners | Median DPs held | trades | 10 + 10 |
| F09 | Payoff asymmetry | Mean win ÷ mean absolute loss (R if stops exist, else % of notional) | Same | trades | 10 + 10 |
| F10 | Stop discipline | Stop usage rate; share of losses beyond planned stop (only if stops are in the data) | Share of entries with `NONE`; widen and remove events per 10 positions | stops (journal) or `stop_history` | 15 positions with stops; 15 entries |
| F11 | Sizing instability | Coefficient of variation of notional (and of risk fraction if stops exist) | CV of `size_choice` index | trades | 20 trades |
| F12 | Averaging down | Share of adds made while underwater | Same | `scale_ins` | 8 adds |
| F13 | Chase entries | **Not computable in journal mode** | Share of entries after price moved ≥2×ATR in the entry direction over the previous 8 bars | `market_context` | 10 entries |
| F14 | Setup skip and delay | Journal: delay = `opened_at − planned_entry_time` where plan columns exist | Share of valid-setup DPs answered `STAND_ASIDE`, plus DPs between the first valid setup and a same-direction entry | `non_trade_decisions` + `market_context`, or `planned_entries` | 8 setup DPs |
| F15 | Selectivity | Median inter-trade interval and its dispersion | Share of no-setup DPs answered `STAND_ASIDE` | trades; designed needs `non_trade_decisions` | 10 DPs |
| F16 | Decision latency | n/a | Median ms from DP shown to submit | `latency` | 20 decisions |
| F17 | Post-exit continuation | n/a | Share of winning exits where price continued favorably by ≥ the realized gain within N bars | `post_path` | 8 exits |
| F18 | Post-drawdown size reduction | Size ratio versus baseline while drawdown from peak exceeds X% (cumulative-PnL proxy in journal mode) | Same with real equity | trades (+ equity) | 8 trades in drawdown |
| **F19** | **Shock response** | n/a | Distribution of actions at the first DP after `adverse_move`, and `adverse_hold_rate` = share of in-position adverse DPs answered `HOLD`, `ADD` or wider `MOVE_STOP` | `market_context` + `non_trade_decisions` | 4 adverse DPs |
| **F20** | **Panic exits** | n/a | Share of exits made at an `adverse_move` DP after which price recovered ≥1×ATR within N bars | `post_path` | 6 exits |
| **F21** | **Capture ratio** | n/a | Realized gain ÷ maximum favorable excursion during the hold, for winners | `market_context` | 8 winners |
| **F22** | **Plan adherence** | n/a | Share of declared-plan conditions acted on when met (⚠ U-19; only under the declared-plan paradigm) | `planned_entries` | 8 declared plans |

### D.3 Indices and scores (all `engineering_rule`)

Each index maps its input statistic to [0,1] by a piecewise-linear map between an anchor `a → 0` and `b → 1`, with `a`, `b` stored in `rules_version`. Initial anchors are **assumptions to be tested by T1** (⚠ U-06). Indices are not norm-referenced: an index of 0.8 does not mean the 80th percentile.

| Index or score | Inputs (anchors a → b) | Modes |
|---|---|---|
| `revenge_tendency_score` | mean of F01 (0 → 0.5), F02 (0 → 0.5), F03 (0.2 → 0.7) | J, S |
| `loss_holding_index` | mean of F08 (1.0 → 3.0), F10 loss-beyond-stop share (0.1 → 0.5), F12 (0.1 → 0.5), F19 `adverse_hold_rate` (0.3 → 0.8) | J partial, S |
| `early_exit_index` | mean of F08 inverse (1.0 → 0.4), F09 (1.0 → 0.4), F21 (0.6 → 0.2) | J partial, S |
| `overtrading_index` | mean of F06 burst-day share (0.1 → 0.4), F07 (0.1 → 0.5), S action-rate gap (0.3 → 0.8) | J, S |
| `risk_escalation_index` | mean of F04 (0.2 → 0.7), negative side of F05 (0 → 0.5) | J, S |
| `chasing_index` | F13 (0.2 → 0.7) | S |
| `hesitation_index` | F14 skip rate (0.1 → 0.6) and entry delay (0 → 4 DPs) | S (J with plan columns) |
| `patience_index` | F15 selectivity (0.5 → 0.9) | S (J partial) |
| `sizing_instability_index` | F11 (0.3 → 1.0) | J, S |
| `stop_discipline_deficit` | F10 | J partial, S |
| `post_drawdown_caution_index` | F18 (1.0 → 0.4) | J, S |

"FOMO" is not a metric. The observable is chase entries. The emotion is not observed.

### D.4 What the data can and cannot support

| Construct | We measure | We do not claim |
|---|---|---|
| Revenge | Post-loss re-entry and size step-up | Anger, intent, "tilt" as a mental state |
| Fear or hesitation | Skipped or delayed entries at platform-flagged setups; early exits | Fear, anxiety, or why a setup was skipped |
| FOMO | Entries after extended moves | The feeling of missing out |
| Overconfidence | Size growth after win streaks (F05 sign) | A trait |
| Analysis paralysis | Skip and delay rate | A cognitive state |
| Conviction (narrative) | Holding or adding against price | The reasons or the thesis (needs notes) |
| Real-stakes behavior | Not measured in simulation | Any inference about live money behavior |
| Disorders | Never | Any clinical statement |

---

## E. Profiling methodology

### E.1 Pipeline

1. **Intake and validity:** schema validation (journal), validity flags (simulation).
2. **Canonicalization:** adapter emits `CanonicalSession` and its capabilities.
3. **Eligibility gates:** session and feature level (E.3).
4. **Feature computation:** deterministic, capability-gated.
5. **Uncertainty:** E.4.
6. **Index mapping and composites:** anchors, then archetype similarity (E.6).
7. **Evidence strength and coverage.**
8. **Policy fit (simulation only):** E.7.
9. **Persist:** immutable profile with versions.
10. **Render:** every number through `<Measured/>`, with the banners and disclaimer.

### E.2 Unit and combination rules

The unit is the **session**. A user with a journal session and a simulation session gets two profiles, shown side by side, never averaged. Repeated simulation sessions are separate profiles. Test-retest reliability is a research-extension analysis (F).

### E.3 Eligibility gates

| Mode | Session gate | Below gate |
|---|---|---|
| Journal | ≥30 closed trades, ≥10 distinct trading days, ≥8 losers and ≥8 winners | `insufficient_session_evidence`. No archetype scores. Individual features may show if their own min n is met |
| Simulation | ≥30 answered scored DPs across ≥3 scored scenarios, including the neutral baseline scenario; validity flags pass; practice excluded | Same |
| Designed contrasts | ≥3 assigned losses and ≥3 assigned wins completed | Fall back to the observational variant, labeled |

### E.4 Estimation and evidence strength

- Proportions: Wilson 95% interval. Contrasts and ratios: seeded bootstrap (B = 2000), seed recorded. Spearman ρ: bootstrap.
- **Strength tiers** (n = eligible events; width = 95% interval width): **Strong** n ≥ 40 and width ≤ 0.30; **Moderate** n ≥ 20 and width ≤ 0.45; **Weak** n ≥ feature min n with a wider interval; **Insufficient** n < min n. Approximate Wilson widths at p = 0.5: 0.30 at n = 40, 0.40 at n = 20, 0.55 at n = 8–10.
- **Designed contrasts alone are capped at Weak** (a handful of paired episodes per person). They still add value: the stimulus is identical across participants, which is what makes cohort-level analysis (T2) interpretable.
- **Insufficient** means `value = null`, a stated reason, no contribution to any score. The UI states what is missing ("needs ≥4 more adverse-move decisions").

### E.5 Index scale and cohort reference

Indices are anchored, not norm-referenced. A **cohort-relative view** is allowed only in the research extension once ≥30 participants completed the same scenario set, shown as an `observed_finding`: "relative to N participants in this study".

### E.6 Archetype similarity (rule-based, deterministic)

Defining index sets (equal weights, assumptions):

| Persona | Defining indices |
|---|---|
| `revenge_trader` | `revenge_tendency_score`, `risk_escalation_index`, `stop_discipline_deficit` |
| `hopium_holder` | `loss_holding_index`, F12, `stop_discipline_deficit`, F19 `adverse_hold_rate` |
| `stable_professional` (benchmark) | low `revenge_tendency_score`, `risk_escalation_index`, `overtrading_index`, `loss_holding_index`, `sizing_instability_index`; high `patience_index`; low `stop_discipline_deficit` |
| `hyper_scalper` | `overtrading_index`, F07, S action-rate gap |
| `momentum_chaser` | `chasing_index`, F20 |
| `hesitant_perfectionist` | `hesitation_index`, `patience_index` |
| `post_drawdown_cautious` | `post_drawdown_caution_index`, `early_exit_index` |
| `narrative_maxi` | `loss_holding_index`, F12 (indistinguishable from `hopium_holder` without thesis data) |

Rules: shown only if the session gate passed, `observable_coverage ≥ 0.6`, and ≥2 defining indices are at Moderate or Strong. `primary` only if the margin over the runner-up is ≥ 0.15, else `mixed`. A top-two result of `hopium_holder` and `narrative_maxi` is reported as the group "loss-holding pattern", not as either persona. Journal mode yields `insufficient` for `momentum_chaser` and `hesitant_perfectionist` (coverage 0). That is expected, stated, and is the argument for simulation mode.

### E.7 State-conditioned policy fit (replaces v1's action agreement)

Trajectories diverge after the first different decision, so comparing a human's actions with a persona's rollout is invalid. Instead, **evaluate each persona's policy on the states the human actually visited**.

1. For each scored decision of the human, take the recorded state `s_t` (position, equity, streak, last outcome, setup quality, regime).
2. Compute the persona's action probabilities `π_p(a | s_t)` (full support with smoothing ε = 0.02).
3. `policy_fit_p` = mean log-likelihood of the human's actions under persona `p`.
4. Report persona ranking with a bootstrap CI over decisions.

Provenance `engineering_rule`, kind `score`. It is **not** a posterior probability (the policies are uncalibrated assumptions). Simulation mode only (needs `market_context` and `non_trade_decisions`). Action type only in the MVP; size is covered separately by F02.
Self-test: on `persona_sim` sessions the true generating persona should rank first at a rate well above chance (T1).

### E.8 Validity framework

| Validity evidence | Method | Tier |
|---|---|---|
| Rule provenance (content) | Archetype → construct → rule → citation table | MVP |
| Construct direction | Persona audit: each persona's indices move as predicted | MVP |
| Known-groups recovery | Synthetic participants with planted parameters (T1) | MVP |
| Value of simulation mode | Recovery with journal-observable features versus all features | MVP |
| Face validity | Participants rate **evidence statements** ("you increased size after 4 of 6 losses") against a **blind control profile**. Descriptive only at small n | MVP (small) |
| Convergent validity | Journal versus simulation indices for the same participants | Research (⚠ U-16) |
| Reliability | Split-half across scenarios; test-retest on parallel forms | Research |
| Criterion validity | Not attempted: no outcome criterion exists | Not planned |

### E.9 Threats to validity

| Threat | Mitigation |
|---|---|
| Hypothetical stakes | Disclosed on every profile; no claims about live behavior |
| Discrete DPs miss intra-bar behavior | Disclosed; D-05 |
| Scenario recognition | Anonymization, scenario mix, survey flag as covariate |
| Order and learning effects | Practice scenario, fixed neutral first, seeded counterbalancing |
| Demand characteristics | Neutral script, no "right answer" cues |
| UI familiarity (latency) | F16 descriptive only |
| Platform-defined setups | Disclosed; declared-plan paradigm as an option (⚠ U-19) |
| Small n per person | Evidence tiers; Weak cap for designed-only |
| Barnum effect | Blind control profile; evidence-level ratings |
| Selection bias in participants | Report sample description |
| LLM hindsight (personas) | `policy_only` audit does not depend on the LLM; ablation reported |
| Persona perception asymmetry | Listed limitation (C.9) |

### E.10 Reporting rules

The profile page shows, in order: banner (`PROVISIONAL · RULE-BASED` until the feature set is complete; `SYNTHETIC DATA` when applicable) → fixed disclaimer → session gate result → indices with strength and evidence drawers → archetype similarity or an "insufficient evidence" notice → mode caveats → literature statements (separate, numberless). Persona names are never presented as the user's identity.

### E.11 Human-subject handling ⚠ U-08, U-18

Pseudonymous IDs, consent version recorded, no PII, no real financial data in simulation mode, deletion on request. Journal sessions contain real trades and stay in the local database. No raw trades go to any LLM. Retention and storage location are OPEN.

---

## F. ML roadmap

### F.1 Ladder

| Tier | What | Provenance | Placement |
|---|---|---|---|
| **T0** | Deterministic behavioral metrics (D) | `engineering_rule` | **MVP-Core** |
| **T1** | Synthetic parameter-recovery experiment | `synthetic_dev` | **MVP-Core**, after VS-1 |
| **T2** | Unsupervised analysis on real multi-person data | `empirical_model` / `observed_finding` | **Research**, gated |
| **T3** | Supervised prediction of observed future behavior, or of human-coded labels | `empirical_model` | **Research**, gated |

**Not in the ladder at any tier:** an 8-class psychological classifier; LLM-as-classifier; deep learning; the AI Trader Twin.

### F.2 T1 — two synthetic generators

1. **Trade-sequence generator (journal mode).** Random-walk edge model with planted behavior parameters (post-loss size multiplier, re-entry urgency, loss-holding, activity). Output: synthetic `CanonicalSession`s with `data_origin = synthetic`.
2. **Persona-in-replay generator (simulation mode).** Perturb each persona's parameter vector (noise around the v1 priors), run `policy_only` through the scenario set. Each run is a **synthetic participant with known parameters**, producing the same structure as a human session.

Experiments:
- **Recovery:** Spearman ρ and R² between planted parameters and their indices.
- **Persona recovery:** classical classifiers (logistic regression, random forest, gradient boosting) predicting the generating persona from index vectors, stratified CV grouped by parameter draw; confusion matrix (expected: `hopium_holder` versus `narrative_maxi`).
- **Policy-fit recovery:** does E.7 rank the generating persona first?
- **Learning curves:** index stability versus number of trades or DPs → **justifies or revises the min-n, strength tiers and anchors** (⚠ U-06).
- **Value of simulation mode:** repeat recovery restricted to journal-observable features versus the full set. The difference quantifies what simulation adds (hesitation, chasing and shock response are unrecoverable from journal features).
- **Pre-registered criteria** fixed before running (for example, ρ ≥ 0.7 at the stated sample size).

Everything is `synthetic_dev` and never described as accuracy on people.

### F.3 T2 gate and analysis

- **Gate:** ≥30 participants complete the same scenario set; sessions valid.
- Clustering (k-means, Gaussian mixture, hierarchical) on index vectors; stability by bootstrap; silhouette; adjusted Rand index against the rule-based top archetype; PCA to test whether fewer dimensions than 8 patterns suffice.
- Report negative results as findings. Cohort-relative display (E.5) becomes possible.
- Convergent validity (journal versus simulation for the same people) if ≥15 participants contribute both (⚠ U-16).

### F.4 T3 gates and design

- **(a) Observed-behavior forecasting.** Target example: "risk-on action at the next DP", or "next entry size ≥1 step above baseline". Features use only information available at that DP (as-of rule). Pooled across participants, **participant-grouped CV** and leave-one-scenario-out, baselines (majority class, rule score), AUROC and PR-AUC, Brier score, reliability diagram, bootstrap CIs.
  Gate: ≥30 participants × ≥40 scored DPs (≥1,200 decisions) and ≥150 positive events.
- **(b) Human-coded labels.** Needs ≥2 independent coders and Cohen's κ ≥ 0.6 before labels are used. Labels must not be derived from the rule features (circularity).
- **Calibrated probability** is allowed only if the evaluation criteria in D.2 of v1 are met: stated observable event and horizon, grouped held-out evaluation, Brier and reliability thresholds pre-registered, stored calibration artifact.
- If a gate fails, T3 is recorded as **"not performed: insufficient valid labels"**. That is an acceptable, documented outcome.

### F.5 Governance

`ml/` holds generators, experiment configs, evaluation records and artifacts. Every model artifact has a hash, dataset hash and evaluation id. The diagnosis layer loads a model only if its evaluation record exists and passed its pre-registered criteria. All runs are seeded and reproducible.

### F.6 What the MVP claims

| Tier | Jury-facing claim |
|---|---|
| T0 | Deterministic, explainable behavioral metrics with evidence trails and stated limits |
| T1 | The pipeline recovers planted behaviors, and simulation mode makes behaviors recoverable that journal data cannot. **Not** accuracy on people |
| T2, T3 | A gated research protocol with data-collection plumbing in place. Run only if gates pass |

If the FYP rubric requires a model trained on real data (⚠ U-07), T3(a) moves into the MVP using simulation-mode data, and T1 becomes supporting.

---

## G. Implementation sequence

Size: S ≤ 2 days, M ≤ 1 week, L > 1 week at part-time pace (estimates). Status tags: **[Core]**, **[Core, order-gated]** for the work after the VS-1 checkpoint, **[Research]**.

### G.1 Sprint 1 (v1 H, one change)

Unchanged: repo skeleton, FastAPI health, Postgres and Alembic baseline, React health page, Compose and Makefile, tooling and tests, one CI workflow, README and AGENTS.md, tag `v0.1-foundation`.
Change: `docs/adr/0001-architecture-lock-in-v2.md` replaces v1 as the consolidated decision record. AGENTS.md adds the capability rule (features never branch on mode) and the stimulus-secrecy rule (no flags or future data in client payloads).

### G.2 VS-1: journal + ensemble (steps 2–12, from v1 G)

Unchanged in order and acceptance. Changes only:

| Step | Change |
|---|---|
| 2 Contracts | Add `CanonicalSession`, capabilities, `session_events`, scenario manifest, option sets, `Measured` additions |
| 3 DB core | 9 tables |
| 4 Journal adapter | Emits `CanonicalSession` with the journal capability set |
| 5 Feature engine | Registry keyed by **required capabilities** and min n |
| 7 Replay core | Dataset loader, guard, snapshot builder, setup detector, one event fixture, look-ahead tests |
| 8–11 Personas, bounded LLM, meta, orchestration | As v1. Persona nodes already emit shared option-set choices |

**Checkpoint CP1 = VS-1 complete, tag `v0.2-vs1`.** The go/no-go decision for simulation scope is taken here (⚠ U-01).

### G.3 VS-2: simulation mode (steps 13–18)

13. **Replay state machine, execution model and event log** (M–L). *Objective:* a complete engine. *Dependency:* step 7. *Deliverable:* state machine (C.5), stepping (C.6), execution model (C.7), `EventLog`, resume, idempotency. *Tests:* the full verification suite (C.13). *DoD:* a scripted action sequence reproduces golden equity, and resume equivalence passes.
14. **Scenario fixtures and builder** (M). *Objective:* the frozen stimulus. *Dependency:* 13. *Deliverable:* `scripts/build_fixtures` (ccxt, offline-only), BTC/ETH 15-minute files, manifests with SHA, scenario set Design A (⚠ U-14), curated cited news, practice scenario, assigned-episode windows verified against real paths. *Tests:* hash checks, episode outcomes verified (loss windows actually hit the stop), flag regression. *DoD:* CI verifies every fixture hash offline.
15. **Simulation session service and API** (M). *Objective:* server-authoritative sessions. *Dependency:* 13, 14, contracts. *Deliverable:* endpoints (B.10), DP payload builder, derived-table materialization, validity flags, abandonment. *Tests:* payload scan, rebuild-from-log, idempotency, resume. *DoD:* no payload contains future data or hidden flags.
16. **Simulation UI** (M–L). *Objective:* the participant experience. *Dependency:* 15. *Deliverable:* consent, instructions, practice, chart (as-of only), decision panel with option sets, account state, progress, survey, profile, debrief. Chart implementation is a low-stakes choice (⚠ U-20). *Tests:* component tests, one E2E session with a scripted participant. *DoD:* a participant completes practice and 2 scored scenarios end to end.
17. **Simulation-mode features and gates** (M). *Objective:* F06S, F13–F16, F19–F21 and designed variants, gates, evidence rules. *Dependency:* 15, feature engine. *Tests:* hand-computed fixtures on constructed sessions, capability gating. *DoD:* every S-only feature declares required capabilities; journal sessions return `not_computable` with the missing capability named.
18. **Persona multi-step runs, audit and comparator** (M–L). *Objective:* personas on the same scenarios; E.7. *Dependency:* 13, 14, personas. *Deliverable:* `persona_sim` sessions, differentiation test, policy-fit comparator, LLM-mode ablation. *Tests:* pre-registered thresholds, policy-fit self-test. *DoD:* passes, or persona rules and claims are revised.

**Checkpoint CP2 = VS-2 complete, tag `v0.3-vs2`.**

**VS-2 acceptance:**
1. A participant completes practice and ≥2 scored scenarios and receives a profile.
2. Every decision and event is in `session_events` with hashes; derived tables rebuild identically.
3. No client payload contains a timestamp after `as_of`, a flag, a scenario class or a future bar.
4. Killing the server mid-session and restarting resumes with an identical continuation.
5. S-only features appear in simulation profiles and show `not_computable` (capability named) in journal profiles.
6. The three VS-1 personas run on the same scenarios in `policy_only` mode; the audit shows predicted index directions.
7. Policy-fit ranks the generating persona first on `persona_sim` sessions above the pre-registered rate.
8. Everything passes in CI with no API key.

### G.4 Complete the Core

19. **Journal features, full archetype similarity, remaining 5 personas** [Core] (M–L). Dependency: VS-1, 17.
20. **T1 generators and experiments** [Core] (M). Dependency: 17, 18 (trade-sequence generator can start earlier). Output: recovery results, learning curves, thresholds revised in `rules_version`.
21. **PDF report** (S–M). Dependency: 19, 11. Generated from persisted records with no LLM call.
22. **Validation A, B, C** (M–L). A provenance table; B historical replay versus aggregate retail proxies only (net flows, liquidations, funding, volume); C face-validity with the blind control, using simulation participants. Dependency: 18, 21.
23. **Hardening** (S). Recorded-run mode, cost cap, secrets, one-command run.
24. **Defense package** (M). Thesis docs, deck, Q&A prep, claims register reconciled.

### G.5 Research extension

R1 T2 analysis (gate F.3) · R2 T3 (gates F.4) · R3 Round-2 interaction experiment (v1 E.8) · R4 convergent validity, journal versus simulation (⚠ U-16) · R5 declared-plan paradigm (⚠ U-19).

### G.6 Cut line if time collapses (in order)

1. Research extension items.
2. Validation C scale-up (keep a minimal pilot).
3. PDF polish.
4. Scenario count (Design A → 3 scored scenarios; designed contrasts capped Weak or dropped, ⚠ U-11).
5. LLM-bounded demo mode (fall back to `policy_only` plus recorded runs).
6. Never cut: as-of guard, `Measured` provenance, the vocabulary and disclaimer rules, the persona audit.

### G.7 Parallel streams

(A) steps 4→5→19. (B) steps 7→13→14. (C) persona research and YAMLs → 8. (D) frontend against a mock API. (E) **long-lead, non-code:** ethics and consent route, participant recruitment (⚠ U-15), scenario-window curation (⚠ U-21), literature mapping, related-work scan, a real journal sample.

---

## H. Unresolved decision register

None of these is answered yet. "Default" is what I proceed on if you do not decide. "Needed by" is the layer that first blocks.

| ID | Decision | Options | Default | Needed by |
|---|---|---|---|---|
| **U-01** | Simulation scope and calendar: CP1 and CP2 dates; cut-line trigger | Fixed dates; effort-based triggers | Decide at CP1 with the G.6 cut order | CP1 |
| **U-02** | `ProfileContext` routing | (a) comparator and narrator only; (b) also into personas | (a). (b) breaks persona independence and approaches the Twin | Step 10 |
| **U-03** | Persona renames and "Behavioral Profile" UI label | Approve all, some, or none | Approve: `hesitant_perfectionist`, `post_drawdown_cautious`, `momentum_chaser`; Stable Professional redefined as a disciplined benchmark | Step 2 (slugs in schemas) |
| **U-04** | Reference venue and export | Bybit linear perps; other | Bybit. Needs a sample export from you | Step 4 |
| **U-05** | Anonymization defaults | L0/L1/L2; famous versus ordinary windows | Personas L1; humans L1 with a mix of famous and ordinary windows; L2 optional | Step 14 |
| **U-06** | Evidence thresholds, index anchors, detector thresholds | Approve as provisional | Provisional; T1 may revise | Step 5 |
| **U-07** | ML rubric interpretation | Real-data model required, or not | Not required. T3(a) moves into the MVP only if the rubric demands it | Step 20 |
| **U-08** | Ethics and consent route; whether derived profile values may be sent to the narrator LLM | Advisor review; local-only narration | Advisor review. Narrator receives index names and values only, no trades or identifiers | Before any participant data |
| **U-09** | LLM mode, model choice and per-run cost cap | `policy_only` vs `policy_bounded_llm`; model tier | `policy_bounded_llm` with recorded-run fallback. Model chosen by the persona-audit ablation | Step 9 |
| **U-10** | Master Plan, rubric, FYP-II deadline, team roles | Provide | None. Still unseen | Step 2 |
| **U-11** | Assigned-outcome episodes | Use; skip (organic-only) | Use, with debrief disclosure. Skipping caps designed contrasts and leaves post-loss decisions to chance | Step 14 |
| **U-12** | Decision timer | None; soft visible clock; hard limit | None. Latency recorded, descriptive only | Step 16 |
| **U-13** | Option-set values and leverage and margin constants | The B.6 defaults or changes | B.6 defaults | Step 13 |
| **U-14** | Scenario set size and session length | Design A (5 scored, ~30 min); lean (3 scored); extended | Design A | Step 14 |
| **U-15** | Participant recruitment target, population and incentive | Classmates; active traders; both | Target ≥30 completed sessions, no monetary incentive | Step 22 |
| **U-16** | Cross-mode concordance study | Include; exclude | Research extension only | R4 |
| **U-17** | Decision cadence | 4 bars plus event-triggered; other | 4 bars plus event-triggered | Step 13 |
| **U-18** | Data retention, deletion and storage location | Local only; hosted | Local only; delete on request | Before any participant data |
| **U-19** | Declared-plan paradigm versus platform-defined setups | Platform-defined; participant declares an entry rule per scenario | Platform-defined. Declared-plan as research extension (F22) | Step 17 |
| **U-20** | Chart implementation | Library; custom canvas | Decide at step 16 (low stakes) | Step 16 |
| **U-21** | Scenario-window curation ownership and verification time | Who curates and verifies the windows and news | You. Budget time in step 14 | Step 14 |
