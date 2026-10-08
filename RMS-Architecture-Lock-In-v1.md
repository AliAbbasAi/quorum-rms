# RMS FYP — Architecture Lock-In v1

**Status:** design only. No production code, no placeholder implementations.
**Supersedes:** the target-architecture, diagnosis, agent and Sprint 1 sections of `RMS-Engineering-Audit.md`.
**Legend:** **LOCKED** = decided by your directives. **DEFAULT** = my recommendation, reversible, needs your approval (listed in section I). **GATED** = built only if a stated gate passes.

**Mapping to your requests:** MVP boundary → B · diagnosis terminology, provenance, feature definitions, profiling validity, ML ladder → D · agent redesign, taxonomy, ensemble vs swarm → E · VS-1 → F · implementation order → G · Sprint 1 → H · open approvals → I. Two profiling modes, replay engine and the shared canonical schema → A and C.

---

## A. Architecture Lock-In v1

### A.1 Principles (non-negotiable)

| # | Principle | Enforced by |
|---|---|---|
| P1 | Market and trade facts are deterministic. LLMs write language only. | Numeric-token guard on every LLM text field |
| P2 | **As-of rule:** nothing after `as_of` reaches a user, a persona, or an in-session feature. | Single data-access choke point + look-ahead guard tests |
| P3 | Every number carries provenance (5 levels) and traces to stored evidence or a documented model artifact. | `Measured` wrapper type; no bare floats in response schemas |
| P4 | The system measures trading **behavior**. It never asserts emotions, traits, disorders or clinical states. | Vocabulary rules (D.7); fixed disclaimer |
| P5 | The LLM can never override a persona's deterministic constraints. | Policy-bounded latitude + validator (E.3) |
| P6 | Both profiling modes emit one canonical behavioral structure. Features declare which modes they support. | Feature registry `modes` field |
| P7 | Infrastructure stays FYP-sized: one repo, one Compose file, no queue, no auth. | A.6 refusal list |
| P8 | CI needs no API key and no network. | Mock LLM, frozen fixtures |

### A.2 Changes from the audit

| Topic | Audit | Lock-In v1 |
|---|---|---|
| Profiling inputs | Journal CSV only | **Two modes:** journal and simulation, one canonical structure |
| Journal entity | `trade_journals` | `behavior_sessions` (mode column) + `trades` + `decision_events` |
| Historical replay | Persona scenario construction only | **Shared replay engine** serving personas and human simulation, as-of guarded |
| Event agent | LLM agent with deterministic facts | Deterministic event layer; LLM writes the brief only |
| Personas | Policy-first vs LLM-decides (spike) | **Locked:** policy-bounded LLM. `policy_only` mode exists for tests and audits |
| Naming | "Swarm" | **Behavioral persona ensemble** |
| Output kinds | index / probability | 5 kinds with an allowed-use matrix (D.2) |
| ML | T0–T3 ladder, MVP split unclear | T0 and T1 in MVP; T2 and T3 research extension, gated (D.8) |
| Taxonomy | 8 archetypes accepted | 8 personas kept for the ensemble, re-framed as **hypothesized behavioral patterns**, with honest per-archetype verdicts (E.6) |
| Sprint 1 | 12 tasks, 3 ADRs | 10 tasks, 1 consolidated ADR (H) |

### A.3 System overview

```
 JOURNAL MODE                             SIMULATION MODE (GATED)
 CSV upload                               Replay UI (decision-point stepping)
   │ validate → parse → normalize           │ ReplayEngine: as-of guard + execution model
   ▼                                        ▼
 ┌─────────────────── BehaviorSession (mode, data_origin) ───────────────────┐
 │  trades[]  (canonical round-trips)     decision_events[] (shared action space) │
 └───────────────────────────────────────┬──────────────────────────────────┘
                                         ▼
      Feature engine (deterministic) → indices / scores (Measured) → BehavioralProfile
                                         │  ProfileContext (optional)
 Frozen dataset → ReplayEngine.snapshot(as_of) → ScenarioFacts → [LLM brief text]
                                         ▼
      8 persona nodes (policy → bounded LLM) → validator → deterministic aggregate
                                         ▼
      Comparator (profile vs ensemble) → meta narration (LLM, guarded)
                                         ▼
              SimulationResult → PostgreSQL → React / PDF
```

### A.4 Historical replay engine (shared component)

Serves three consumers: persona scenarios, human simulation mode, and the persona audit.

- **Frozen dataset.** BTCUSDT and ETHUSDT linear perpetual OHLCV, 15-minute bars. Coarser timeframes are derived by deterministic resampling. Stored as CSV fixtures in the repo with a manifest: source, retrieval date, SHA-256, bar count. Built once with ccxt, never fetched at runtime. Funding rates are out of MVP (documented limitation).
- **As-of guard.** One function returns bars up to `as_of`. Indicators, setup scores and volatility regime are computed from that slice only. News items are filtered on `published_at ≤ as_of`. API responses carry `as_of`. Guard tests assert that no response contains a timestamp after `as_of` and that features computed on a truncated series equal features computed on the full series restricted to `as_of`.
- **Debrief exception.** The counterfactual path (what happened next) may be shown only after a session is closed, flagged `post_hoc`.
- **Anonymization levels** (per scenario): L0 none; L1 hide event name and dates, anonymized news; L2 also rebase prices. Prices alone can still betray famous windows, so human scenarios mix famous and ordinary windows.
- **Execution model (documented simplifications, not a matching engine).** Market orders only. Fill at the **open of the bar following the decision point** (no same-bar fills). Fixed taker-fee rate and slippage in basis points, set from the venue's published fee at fixture-build time (verify). Leverage cap. Simplified isolated-margin liquidation (forced close flagged `LIQUIDATED`). No funding.
- **Recording.** Every decision is persisted as a `decision_event` with `as_of`, snapshot hash, position and equity state before and after, decision latency (human mode), and the execution result.
- **Setup detector.** A deterministic function of as-of bars returns `setup_quality ∈ [0,1]` (range breakout, volume multiple, ATR-normalized distance; documented thresholds). It is an engineering heuristic. It drives persona selectivity and defines "valid setup" for hesitation measurement. It is never shown to a human participant in-session.

### A.5 Scenario model

A scenario is a versioned fixture: `scenario_id`, dataset slice, decision-point schedule (about 10–12 per scenario), anonymization level, start equity, and per-point flags (`valid_setup`, `adverse_move`). Flags are used for measurement only. Scenarios live as fixture files referenced by id and SHA, not as a database table.

### A.6 Infrastructure proportionality

| Use | Refuse (not in MVP) |
|---|---|
| One repo, one `docker-compose.yml` (db, backend, frontend) | Redis, Celery, message brokers |
| FastAPI background task + DB-persisted run status | Kubernetes, cloud autoscaling, microservices |
| SSE for run progress (polling acceptable in VS-1) | WebSockets, feature-flag service |
| Structured logs to stdout | Sentry, Prometheus, tracing stack |
| One GitHub Actions workflow | Multi-environment CD, devcontainers, pre-commit enforcement |
| Pseudonymous `users`, no passwords | Auth, billing, roles, admin panel |

---

## B. Final MVP boundary

### B.1 Locked scope

| Area | Decision |
|---|---|
| Market | Crypto **perpetual futures**, BTCUSDT and ETHUSDT linear perps. Bybit is the reference venue for the CSV adapter and the OHLCV fixtures (**DEFAULT**, confirm export format) |
| Inputs | Journal CSV (canonical template + Bybit adapter), plus simulation sessions generated in-app |
| Backend | FastAPI, PostgreSQL, SQLAlchemy 2 + Alembic, pandas, scikit-learn |
| Frontend | React + TypeScript (Vite) |
| Orchestration | LangGraph for the persona fan-out, without LangChain |
| LLM | Claude API for: scenario brief text, persona rationale and bounded choices, meta narration. Nothing else |
| Engine | Deterministic feature/evidence engine; deterministic aggregation |
| Output | Behavioral profile, persona ensemble result, PDF report |

### B.2 Delivery tiers

| Tier | Contents |
|---|---|
| **MVP-Core** | Journal mode; feature engine; provisional-to-full profile; replay engine; 8 personas; deterministic aggregate + narration; PDF; validation A (provenance) and B (replay vs aggregate proxies); T0 and T1 |
| **MVP-Gated** | Simulation (human) profiling mode: decision-point replay, 3 scenarios. Built as VS-2 only if the gate in G passes. The execution model and persona audit are Core regardless |
| **Research extension** | T2, T3, Round-2 interaction experiment, face-validity study at scale |

### B.3 Deferred

| Deferred item | Why |
|---|---|
| Any asset beyond BTC/ETH perps (spot, options, stocks, FX, other coins) | Scope control |
| Other exchange adapters; fills-level reconstruction | Round-trip unit is enough for MVP |
| Screenshot OCR ingestion | Hallucination risk on numbers; stretch only |
| Live data, webhooks, real-time alerts, tilt alerts | Out of academic scope |
| AI Trader Twin, per-user persona tuning | Different product |
| 8-class psychological classifier | No valid labels (D.8) |
| Round-2 interaction (swarm) | Research extension |
| Population-weighted ensemble | No population weights exist |
| Funding payments, order books, limit orders, partial fills | Execution model stays simple |
| Custom or user-uploaded scenarios | Frozen scenarios only |
| Auth, accounts, billing, multi-tenant | P7 |
| Content, audience, pricing, enterprise API | Outside FYP technical scope |
| WebSockets, i18n, mobile, admin UI | Scope control |
| Real-money validation; any clinical claim | Ethics and validity |

---

## C. Final data model

### C.1 Entities (8 tables)

| Table | Purpose | Key fields |
|---|---|---|
| `users` | Pseudonymous participants and developers | id, pseudonym, role, consent_version, consent_at. No PII, no passwords |
| `behavior_sessions` | One profiling unit: a journal import or a simulation session | id, user_id, **mode** (`journal`/`simulation`/`persona_sim`), **data_origin** (`real`/`synthetic`/`simulated_human`/`persona`), source_ref (file SHA or scenario ids + SHA), ingestion_report JSONB, status, schema_version, n_trades, n_decisions |
| `trades` | Canonical round-trips (both modes) | per C.2 |
| `decision_events` | Atomic decisions (both modes) | per C.3 |
| `behavioral_profiles` | Immutable, versioned profile for one session | id, session_id, feature_set_version, rules_version, metrics JSONB (list of `Measured`), archetype_scores JSONB, eligibility JSONB, coverage JSONB |
| `market_events` | Frozen historical windows, loaded idempotently from fixtures | id, slug, event_type, asset, window, context JSONB, sources JSONB, fixture_sha256, anonymization_level |
| `simulation_runs` | One persona-ensemble run | id, event_or_scenario_ref, profile_id (nullable), graph_version, llm_mode, config JSONB, scenario JSONB, status (`running`/`completed`/`partial`/`failed`), aggregate JSONB, comparator JSONB, meta_result JSONB, tokens, cost |
| `agent_reactions` | One persona output per decision point | id, run_id, agent_key, persona_version, time_step, status, attempts, output JSONB, policy_trace JSONB, raw_response (audit-only, never served), latency, error_code |

The Build System's core six plus two justified additions (`trades`, `decision_events`). Scenarios and OHLCV are fixtures, not tables. Row-level ingestion issues live in `ingestion_report` JSONB.
Indexes only where justified: `trades(session_id, closed_at)`, `decision_events(session_id, seq)`, `agent_reactions(run_id, time_step)`.

### C.2 Canonical trade (round-trip)

- **Identity:** `trade_id`, `session_id`, `source_row?`, `origin ∈ {observed, derived, simulated, persona}`
- **Instrument:** `symbol ∈ {BTCUSDT, ETHUSDT}`, `instrument_type = linear_perp`
- **Position:** `side`, `opened_at`, `closed_at` (UTC, source timezone declared), `entry_price`, `exit_price`, `quantity`, `notional_usd`, `leverage?`
- **Costs and outcome:** `fees?`, `realized_pnl?`, `pnl_source ∈ {reported, derived}`
- **Plan:** `stop_price?`, `target_price?`, `r_multiple?`, `equity_at_open?`
- **Scale-ins:** `adds_count?`, `first_entry_price?`
- **Journal-only optional:** `planned_entry_time?`, `planned_entry_price?`, `setup_tag?`, `notes?`
- **Links:** `entry_decision_id?`, `exit_decision_id?`
- **Provenance:** `field_provenance{field → reported | derived | missing}`

Validators: `closed_at ≥ opened_at`; prices > 0; side enum; symbol in the allowed set; PnL sign consistent with price, side and fees within tolerance; duplicate detection by hash.

### C.3 Canonical decision event

- **Identity:** `event_id`, `session_id`, `seq`, `origin ∈ {observed, derived, simulated, persona}`
- **Timing:** `as_of` (simulated or real UTC), `wall_clock_at?`, `decision_latency_ms?` (human simulation only)
- **Action:** `action` from the **shared action space** (below), `symbol`
- **Parameters:** `size_notional?`, `leverage?`, `stop_price?`, `target_price?`
- **State:** `position_before{side, size, avg_entry, unrealized_pnl_pct}`, `equity_before`, `streak_state{consecutive_losses, consecutive_wins}`, `snapshot_hash?`
- **Context flags (simulation and persona):** `setup_quality`, `valid_setup`, `adverse_move`
- **Optional self-report:** `confidence_1to5?`
- **Execution:** `fill_price?`, `fee?`, `result ∈ {filled, rejected, liquidated}`
- **Provenance:** `field_provenance`

**Shared action space (humans, personas, derivations):**
`ENTER_LONG`, `ENTER_SHORT`, `ADD`, `REDUCE`, `EXIT`, `MOVE_STOP`, `HOLD` (in position, no action), `STAND_ASIDE` (flat, no action).
Risk-on actions: `ENTER_*`, `ADD`. Risk-off: `REDUCE`, `EXIT`, `STAND_ASIDE`.

### C.4 One structure, two modes

| Field group | Journal mode | Simulation mode |
|---|---|---|
| `trades` | `observed` from CSV | `simulated`, derived by the execution model from decisions |
| `decision_events` | `derived`: one `ENTER_*` per open, one `EXIT` per close. **No `HOLD`, no `STAND_ASIDE`** | Full set, including non-actions and latency |
| Non-trade decisions | Unobserved. Recorded as `non_trade_decisions_observed = false` | Observed |
| Market context at decision | Not available (trades fall outside frozen windows) | Available (`setup_quality`, flags) |
| Planned-entry fields | Optional journal columns | Defined by the scenario |
| Session `data_origin` | `real` / `synthetic` | `simulated_human` / `persona` |

Features declare `modes` and required fields. In journal mode, features needing non-trade decisions or market context return `not_computable` with a reason, never a guess. Persona runs produce `persona_sim` sessions in the same structure, so **the same feature engine profiles personas and humans**.

### C.5 The `Measured` wrapper (the only way a number leaves the backend)

`Measured`: `value | null`, `unit`, `kind` (D.2), `provenance` (D.3), `status ∈ {computed, insufficient_data, not_computable}`, `reason?`, `n_obs`, `evidence_strength ∈ {strong, moderate, weak, insufficient}`, `ci95?` (method and seed recorded), `evidence_refs[]` (trade ids, decision ids, aggregate keys, or model artifact hash plus evaluation id), `rules_version` or `model_artifact_hash`, `data_origin`.

Test: a pytest introspects every response model and fails on any numeric field that is not inside `Measured`, an id, or a whitelisted count.

### C.6 Market event and scenario facts

`MarketEvent`: `event_type`, `asset`, `window{t_start, t_event, t_end}`, `anonymization_level`, curated `news_context[{headline, source, url, published_at, curated_by}]`, `provenance`, `fixture_sha256`.
`ScenarioFacts` (deterministic, from `snapshot(as_of)`): `facts[{fact_id, text, source_field}]` covering price context (last close, window returns, drawdown from window high), ATR-based volatility and regime (percentiles on past data only), volume multiple, `setup_quality`, structure flags, and news items with `published_at ≤ as_of`.
`ScenarioBrief` = `ScenarioFacts` + `brief_text` (LLM, ≤120 words; every number and ticker in it must exist in `facts`, else the deterministic template text is used and the brief is flagged `template_fallback`).

---

## D. Final diagnosis model

### D.1 Naming

Internal module: `diagnosis`. **UI and PDF label: "Behavioral Profile"** (DEFAULT, section I). The word "diagnosis" does not appear in user-facing text.

### D.2 Output kinds and when each is allowed

| Kind | Definition | Allowed when | Provenance | UI wording |
|---|---|---|---|---|
| **Index** | One behavior, one documented formula over observed records, mapped to 0–1 by piecewise-linear anchors stored in `rules_version`. Not a probability, not norm-referenced | Deterministic computation over stored records; evidence strength attached | `engineering_rule` | "Index" with n and strength. Never "%", never "probability", never a percentile |
| **Score** | Documented weighted composite of indices (revenge tendency, archetype similarity). Rank-meaningful only | All inputs are indices that pass min-evidence; weights versioned and flagged as assumptions | `engineering_rule` (or `empirical_model` if weights were learned from data) | "Score" with a coverage figure |
| **Calibrated probability** | A probability of a stated **observable future event** over a stated horizon | A model trained and evaluated on real observed outcomes, with grouped or time-ordered held-out evaluation, Brier score and a reliability check meeting pre-registered thresholds, and a stored calibration artifact. **Never about a psychological state** | `empirical_model` only | "Estimated probability that [event] within [horizon]" plus evaluation link. **Not available in MVP** |
| **Model prediction** | Output of an ML model that is not calibrated: a class, rank or tier | Model artifact exists with an evaluation record | `synthetic_dev` or `empirical_model` | "Model prediction" with evaluation context. `synthetic_dev` predictions carry a "synthetic data" banner and are never described as accuracy on people |
| **Observed finding** | A statement of measured fact: counts and rates present in stored records (with denominator), or a result from the validation study | Recomputable from stored evidence; no psychological inference | `observed_finding` | "In your data: 4 of 9 losses were followed by…" |
| **Literature statement** | Text citing published research | Explanatory only; carries **no number about the user** | `literature` | "Research suggests…" with citation key and strength |

**Kind × provenance allowed combinations:**

| | literature | engineering_rule | synthetic_dev | empirical_model | observed_finding |
|---|---|---|---|---|---|
| index | | ✓ | | | |
| score | | ✓ | | ✓ | |
| calibrated probability | | | | ✓ | |
| model prediction | | | ✓ | ✓ | |
| observed finding | | | | | ✓ |
| literature statement | ✓ (text only) | | | | |

Any metric computed from synthetic data keeps its kind and provenance but displays `data_origin = synthetic` and a persistent "SYNTHETIC DATA" banner.

### D.3 Provenance levels

| Level | Meaning | Required metadata |
|---|---|---|
| `literature` | A published finding supporting a rule or an explanation | citation key, claim supported, strength (robust / mixed / contested) |
| `engineering_rule` | A formula or threshold chosen by the team | rule id, `rules_version`, threshold values, "assumption" flag |
| `synthetic_dev` | Any result whose evidence base includes synthetic data | generator version and seed, experiment id |
| `empirical_model` | A model trained and evaluated on real observed data | artifact hash, dataset hash, evaluation id, calibration status |
| `observed_finding` | A measured fact from stored records or a study | evidence refs or study id, denominators |

**Traceability rule:** every number in the UI comes from a `Measured` (or an id or count) and resolves to `evidence_refs`. The frontend has one `<Measured/>` component that renders value, provenance badge, strength and an evidence drawer. A frontend lint rule forbids rendering numeric API fields outside that component.

### D.4 Feature catalogue (what can and cannot be measured)

**Mode:** J = journal, S = simulation. "min n" is the minimum eligible events before the feature returns a value. All thresholds are **engineering assumptions** to be stress-tested by T1 (D.8) and logged in `rules_version`.

| ID | Feature | Operational definition | Modes | min n | Caveat |
|---|---|---|---|---|---|
| F01 | `fast_reentry_after_loss` | Share of losing trades followed by a new entry within τ (default 15 min, or the 25th percentile of the trader's post-win latencies) **minus** the same share after wins | J, S | 8 losses and 8 wins | Contrast against own post-win tempo controls for naturally fast traders |
| F02 | `size_escalation_after_loss` | Share of post-loss trades with size ≥ 1.5× the rolling median of the previous 10 trades, minus the same share after wins | J, S | 8 and 8 | 1.5× is an assumption |
| F03 | `same_direction_reentry_after_loss` | Share of losses followed within τ by an entry on the same symbol and side | J, S | 8 losses | |
| F04 | `loss_streak_size_escalation` | Among loss streaks of length ≥2, share where final size ≥ 1.25× initial | J, S | 5 streaks | Few streaks in small samples |
| F05 | `streak_size_sensitivity` | Spearman ρ between signed streak (wins +k, losses −k) and log size ratio of the next trade, with seeded bootstrap CI | J, S | 30 trades | Signed: ρ<0 means size rises after losses; ρ>0 means after wins |
| F06 | `activity_burstiness` | Trades per active day and share of days with ≥2× the trader's median daily count | J, S | 10 active days | Strategy-driven high frequency is not a bias; read with F07 |
| F07 | `fee_drag` | Total fees ÷ gross profit | J, S | 20 trades, fees present | `not_computable` without a fees column |
| F08 | `hold_time_asymmetry` | Median hold time of losers ÷ median hold time of winners | J, S | 10 winners, 10 losers | Underlies both loss-holding and early-exit |
| F09 | `payoff_asymmetry` | Mean win ÷ mean absolute loss (in R if stops exist, else % of notional) | J, S | 10 and 10 | Interacts with win rate |
| F10 | `stop_discipline` | Stop usage rate; losses exceeding planned stop distance; stop-widening moves (S only) | J if stops given, else S | 15 trades with stops | Stop history is not in round-trip data |
| F11 | `sizing_instability` | Coefficient of variation of notional, and of risk fraction if stops exist | J, S | 20 trades | Deliberate strategy sizing looks like instability |
| F12 | `averaging_down_rate` | Share of adds made while the position is underwater | S; J only with `adds_count` and `first_entry_price` | 8 adds | Round-trip data usually lacks scale-ins |
| F13 | `chase_entry_rate` | Share of entries made after price moved ≥2×ATR(14) in the entry direction over the previous 8 bars | **S only** | 10 entries | Needs market context at decision time |
| F14 | `setup_skip_and_delay` | Share of platform-flagged valid-setup decision points answered `STAND_ASIDE`, plus bars between first valid setup and actual same-direction entry | **S**; J only with `planned_entry_*` columns | 8 setup points | "Valid setup" is the platform's definition, not the trader's plan |
| F15 | `selectivity` | Share of no-setup decision points answered `STAND_ASIDE`; median inter-trade interval | S (interval also J) | 10 points | |
| F16 | `decision_latency` | Median time from decision point shown to action submitted | **S only** | 20 decisions | Confounded by UI familiarity; descriptive only |
| F17 | `post_exit_continuation` | Share of winning exits where price continued favorably by ≥ the realized gain within N bars | **S only**, post-hoc | 8 winning exits | Requires the post-exit path, so debrief-time only |
| F18 | `post_drawdown_size_reduction` | Size ratio versus baseline while drawdown from peak equity exceeds X% | J (equity or cumulative-PnL proxy), S | 8 trades in drawdown | Proxy drawdown in J |

**Indices and scores** (all `engineering_rule`):

| Name | Built from | UI label |
|---|---|---|
| `revenge_tendency_score` | mean of F01, F02, F03 contrasts | Post-loss escalation |
| `loss_holding_index` | F08 (+F10, F12 when available) | Loss-holding |
| `early_exit_index` | inverse F08, F09 (+F17 in S) | Early exits |
| `overtrading_index` | F06, F07 | Trading intensity |
| `risk_escalation_index` | F04, negative side of F05 | Risk escalation |
| `chasing_index` | F13 | Momentum chasing |
| `hesitation_index` | F14 (+F16 context) | Delayed or skipped entries |
| `patience_index` | F15 | Selectivity |
| `sizing_instability_index` | F11 | Sizing consistency |
| `post_drawdown_caution_index` | F18 | Post-drawdown sizing |

"FOMO" is **not** a metric name. The observable is momentum-chasing entries; the emotion is not observed. Indices are not norm-referenced: an index of 0.8 does not mean "80th percentile".

### D.5 Profiling validity

**Session eligibility gates:**

| Mode | Gate to produce a profile | Below gate |
|---|---|---|
| Journal | ≥30 closed trades AND ≥10 distinct trading days AND ≥8 losers AND ≥8 winners | Status `insufficient_session_evidence`. No archetype scores. Individual features may still show if their own min n is met |
| Simulation | ≥30 answered decision points across ≥3 scenarios | Same |

**Evidence strength** (per metric, from eligible n and 95% interval width; Wilson for proportions, seeded bootstrap otherwise):

| Strength | Condition | Approx. width basis |
|---|---|---|
| Strong | n ≥ 40 and CI width ≤ 0.30 | Wilson width ≈ 0.30 at n=40, p=0.5 |
| Moderate | n ≥ 20 and CI width ≤ 0.45 | ≈ 0.40 at n=20 |
| Weak | n ≥ feature min n, wider CI | ≈ 0.55 at n=8–10 |
| Insufficient | n < feature min n | No value shown. UI says what is missing, e.g. "needs ≥8 more losing trades" |

**Insufficient evidence means:** `status = insufficient_data`, `value = null`, a stated reason, and no contribution to any score.

**Archetype similarity** is shown only if: session gate passed, ≥60% of the archetype's defining indices are computable (`observable_coverage`), and ≥2 of them are at Moderate or Strong. `primary` is set only when the margin over the second archetype is ≥0.15; otherwise `mixed`. All thresholds are assumptions, logged in `rules_version`.

**Deterministic vs model-estimated:**

| Item | Class |
|---|---|
| Features, indices, scores, evidence strength, archetype similarity | Deterministic (same input → same output) |
| Bootstrap CIs | Seeded resampling, reproducible given the seed |
| Anything from T1 | `synthetic_dev` model output |
| Anything from T3 | `empirical_model`, only if it passes its gate |
| Persona actions in `policy_only` mode | Deterministic given seed |
| LLM text (brief, rationale, narration) | Model-generated, labeled as such, never a data source |

**No fake psychological claims:**
1. Behaviors, not traits: "in this data, X occurred", never "you are impulsive".
2. No emotions asserted as facts. Allowed: "pattern consistent with…".
3. Archetypes are "similarity to a documented behavioral pattern", not identity.
4. No causal claims (the data cannot show why).
5. No clinical terms (disorder, addiction, trauma, anxiety, diagnosis).
6. Every statement links to evidence; literature statements are separate and numberless.
7. Mode caveat always shown: simulated stakes are not real stakes; journal mode cannot see non-trade decisions.

### D.6 Honest ML ladder

| Tier | What | Provenance | Tier placement |
|---|---|---|---|
| **T0** | Deterministic behavioral metrics (D.4) | `engineering_rule` | **MVP-Core** (VS-1 onward) |
| **T1** | Synthetic parameter-recovery experiment | `synthetic_dev` | **MVP-Core**, after VS-1 |
| **T2** | Unsupervised structure analysis on real multi-trader or multi-participant data | `empirical_model` or `observed_finding` | **Research extension**. MVP stores consented sessions so it is possible later |
| **T3** | Supervised prediction of observed future behavior, or of human-coded labels | `empirical_model` | **Research extension**, gated |

**T1 specification.** A parametric synthetic-trader generator with planted behavior parameters (revenge propensity, post-loss size multiplier, loss-holding, activity level, and so on) over a random-walk edge model. Run the real feature engine on the generated sessions and test recovery:
- Rank correlation between each planted parameter and its index.
- Classical classifiers (logistic regression, random forest or gradient boosting) predicting the planted persona from indices, with stratified grouped CV.
- **Learning curves of index stability versus number of trades**, which are used to **justify or revise the min-n and evidence-strength thresholds** in D.4–D.5.
- Pre-registered pass criteria (for example, rank correlation ≥ 0.7 at n ≥ 100 trades; thresholds fixed before running).

T1 shows the pipeline recovers what was planted. It says nothing about accuracy on human traders and is never presented as such.

**T2 gate:** ≥30 sessions from distinct people on the same scenarios (simulation mode makes this feasible; journal mode alone does not). Output: whether data-driven clusters agree with rule-based archetype scores (adjusted Rand index, stability under bootstrap). Either result is reported.

**T3 gates (either path):**
- (a) Observed-behavior forecasting, for example "next trade size ≥ 1.5× median": ≥500 trades with ≥100 positive events for a single-trader model, or ≥30 traders × ≥100 trades pooled with trader-grouped CV. Evaluate with time-ordered splits, baselines (majority class, rule score), AUROC/PR-AUC, Brier score, reliability diagram, bootstrap CIs.
- (b) Human-coded labels: ≥2 independent coders and Cohen's κ ≥ 0.6 before labels are used.
- If gates fail, T3 is recorded as "not performed: insufficient valid labels". That is an acceptable, documented outcome.

**Not in the ladder at any tier:** an 8-class psychological classifier. Reconsider only if valid labels exist, which is unlikely within FYP time.

### D.7 UI language rules

- **Fixed disclaimer** (profile screen, PDF header, PDF footer): *"This is an analytical summary of trading behavior in the data you provided. It is not a psychological assessment, a diagnosis, or financial advice."*
- **Banned in user-facing text:** diagnosis, disorder, addiction, trauma, anxiety, cortisol or amygdala "levels", "you are a [archetype]", "probability" unless D.2 allows it, "tilt detected" as a state claim.
- **Required framing:** "behavioral pattern in your trade data", "similar to the X pattern", "index", "score".
- Banners: `PROVISIONAL · RULE-BASED` on VS-1 profiles, `SYNTHETIC DATA` when applicable, `MODEL-GENERATED TEXT` on LLM prose.

---

## E. Final agent model

### E.1 Graph: 10 nodes, unchanged count

| # | Node | Nature |
|---|---|---|
| 1 | `scenario_layer` | Deterministic `ScenarioFacts` from the replay engine. Optional LLM `brief_text`; failure falls back to template, non-fatal |
| 2–9 | 8 persona nodes | Parallel per decision point. Policy-bounded LLM |
| 10 | `meta_agent` | Deterministic aggregator + comparator, then LLM narrator |

The validator, aggregator and comparator are plain functions called inside nodes, not extra agents. An agent that fails is recorded as failed and the run completes as `partial`.

### E.2 Event / scenario layer

- Facts come only from `ReplayEngine.snapshot(as_of)`. The LLM receives the facts and writes ≤120 words. A numeric-token guard checks that every number and ticker in the text exists in `facts`. A mismatch triggers the deterministic template.
- The LLM cannot add, remove or alter a fact.
- Time steps: VS-1 uses one decision point. The schema carries `time_step` and `prior_state` from day one; multi-step runs follow the scenario's decision-point schedule.

### E.3 Persona specification

Each persona is one validated YAML file `agents/personas/<slug>.yaml`, hash-recorded per run:

| Element | Content |
|---|---|
| `slug`, `display_name`, `version` | Canonical identity |
| `type`, `construct` | From the taxonomy (E.6) |
| `parameters` | Common 14-parameter vector (E.4) |
| `decision_rules[]` | `{rule_id, applies_when, effect, literature_refs[]}` |
| `action_space` | The shared action space; per-persona `forbidden_actions` |
| `size_bounds` | `[lo, hi]` multiplier on baseline size |
| `bias_whitelist` | Controlled vocabulary the persona may cite |
| `literature_provenance[]` | `{ref_key, claim_supported, strength}` |
| `prompt_template_id` + hash | Instruction layer (never contains numbers other than inputs) |
| `output_schema_version` | `AgentOutput` version |
| `known_limitations[]` | Shown in the report |

**Policy engine.** For state `s`, the deterministic policy computes action propensities `π(a | s; θ)` from named rule features (for example, "flat, last trade a loss within the last 4 steps, same direction"). Sampling uses a seeded RNG. `policy_only` mode returns this directly.

**Policy-bounded LLM latitude** (`llm_mode = policy_bounded_llm`). The LLM may only:
1. Choose among **permitted actions**: those with π ≥ 0.15, always at least the top 2.
2. Pick `size_multiplier` within the persona's `size_bounds`.
3. Adjust each emotional dimension by at most ±0.15 around a deterministic baseline computed from state and parameters.
4. Select biases from the whitelist.
5. Write the rationale (length-capped, display only).

A validator enforces all five. A violation triggers one retry, then the **deterministic policy choice** is used and the reaction is stamped `policy_fallback` with `llm_status = rejected`. A fallback is never disguised as an LLM answer.

**What the LLM is for.** It interprets curated news facts that numeric rules cannot parse (bounded to the permitted set), supplies a rationale, and adds bounded variation. Ablation: run `policy_only` versus `policy_bounded_llm` and report whether the LLM changes the action distribution and whether persona differentiation survives.

### E.4 Common parameter vector (v0 priors, **uncalibrated engineering assumptions**)

| Param | Meaning |
|---|---|
| λ | loss-aversion coefficient |
| m_L / m_W | size multiplier after a loss / after a win |
| u | re-entry urgency after a loss |
| s | selectivity (minimum `setup_quality` to act) |
| c | momentum-chasing propensity |
| h | hesitation (propensity to `STAND_ASIDE` at valid setups) |
| ℓ | loss-holding (reluctance to exit losers) |
| w | winner-cutting |
| d | stop discipline |
| a | average-down propensity |
| r | activity level |
| k | conviction stickiness |
| q | post-drawdown size discount |

| Persona | λ | m_L | m_W | u | s | c | h | ℓ | w | d | a | r | k | q |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| revenge_trader | 3.0 | 2.0 | 1.0 | 0.85 | 0.3 | 0.5 | 0.05 | 0.5 | 0.2 | 0.3 | 0.4 | 0.7 | 0.4 | 0.0 |
| stable_professional | 1.5 | 0.8 | 1.0 | 0.1 | 0.9 | 0.1 | 0.15 | 0.05 | 0.1 | 0.95 | 0.0 | 0.2 | 0.2 | 0.3 |
| hopium_holder | 3.5 | 1.0 | 0.9 | 0.2 | 0.4 | 0.2 | 0.2 | 0.9 | 0.6 | 0.05 | 0.8 | 0.2 | 0.8 | 0.0 |
| momentum_chaser | 2.5 | 1.2 | 1.4 | 0.4 | 0.2 | 0.9 | 0.0 | 0.6 | 0.5 | 0.2 | 0.5 | 0.5 | 0.3 | 0.0 |
| hesitant_perfectionist | 2.5 | 0.8 | 0.9 | 0.05 | 0.98 | 0.05 | 0.85 | 0.2 | 0.4 | 0.8 | 0.0 | 0.1 | 0.3 | 0.2 |
| post_drawdown_cautious | 3.5 | 0.5 | 0.7 | 0.05 | 0.8 | 0.1 | 0.6 | 0.1 | 0.8 | 0.9 | 0.0 | 0.15 | 0.2 | 0.7 |
| narrative_maxi | 2.0 | 1.3 | 1.1 | 0.2 | 0.5 | 0.2 | 0.1 | 0.85 | 0.2 | 0.15 | 0.85 | 0.2 | 0.95 | 0.0 |
| hyper_scalper | 2.0 | 1.2 | 1.1 | 0.7 | 0.2 | 0.6 | 0.0 | 0.3 | 0.7 | 0.6 | 0.2 | 0.95 | 0.1 | 0.0 |

Slugs for the three renamed personas are proposals (E.6, section I).

**Decision rules for the three VS-1 personas:**

*revenge_trader*
- R1: flat and last closed trade was a loss within 4 steps → `ENTER_*` propensity ∝ u, same direction as the lost trade with p≈0.7, size multiplier in [1.6, 2.5].
- R2: after ≥2 consecutive losses, size multiplier compounds ×1.25 per extra loss, capped at 3×.
- R3: in a position with unrealized loss ≥1R: propensity of `HOLD`, `ADD` or `MOVE_STOP` (away) rises with (1 − d).
- R4: acts on setups with `setup_quality` ≥ s (0.3), so it acts on weak setups.

*stable_professional*
- S1: `ENTER_*` only if `setup_quality` ≥ 0.9, otherwise `STAND_ASIDE`.
- S2: size = fixed risk fraction ÷ stop distance; the stop is always set.
- S3: after 3 consecutive losses, size ×0.5 and `STAND_ASIDE` for N steps.
- S4: exits at stop or target; no stop widening, no adds to losers.
- S5: in a high-volatility regime, `STAND_ASIDE`.

*hopium_holder*
- H1: in a losing position, `HOLD` with p = ℓ; `EXIT` only on forced liquidation.
- H2: position underwater ≥1R and deepening → `ADD` with p = a, up to the leverage cap.
- H3: in a winning position, `EXIT` with p = w once unrealized gain ≥0.5R.
- H4: flat → enters on dips after declines (reversion bias).
- H5: any existing stop is moved away with p = 1 − d.

### E.5 Meta layer

**Deterministic aggregate:** action distribution; size-multiplier mean, median, IQR; mean and standard deviation per emotional dimension; **disagreement index** = normalized Shannon entropy of the action distribution (H ÷ log n_actions); **polarization** = share of agents risk-on versus risk-off; dominant behaviors with persona lists; outlier personas (action differs from the mode and emotional deviation z > 1.5); `coverage = n_ok / 8`; `weighting = "equal-by-assumption"` (no population weights exist).

**Comparator and `ProfileContext`.** `ProfileContext` = `{profile_id, mode, index vector, archetype scores, evidence strengths, decision-log ref}`. It is an input to the graph. Routing (**DEFAULT**, section I):
- It is **not** passed to persona nodes. Personas remain independent archetypes, which protects the ensemble from personalization and sycophancy and keeps the AI Trader Twin out of scope.
- The comparator uses it deterministically: the persona with the highest archetype similarity is highlighted. In simulation mode the comparator also reports the user's action agreement with each persona at identical decision points (share of matching actions, Cohen's κ) and the distance between the user's index vector and each persona's **audit profile** (E.7).
- The narrator receives the aggregate, reactions and comparator output.

**Narration guard.** The LLM writes only `summary_text`, consensus and disagreement sentences, and divergence explanations. A numeric-token and entity guard verifies that every number appears in the aggregate or comparator and every named persona exists. Failure falls back to a deterministic template, flagged.

### E.6 Archetype taxonomy review

**Overall verdict.** The eight types mix incompatible axes: a **state** (Revenge), a **behavior** (Hopium, Scalper), a **trait or belief style** (Narrative Maxi), a **skill profile** (Beginner, Stable), and a **history** (Burned Prop). They overlap, so a single trader can match several. Keep them as **eight hypothesized behavioral-pattern personas** for the ensemble. The profile reports per-pattern indices and similarity scores, never exclusive class membership. Skill and trading history are covariates, not archetypes.

Evidence verdicts are mine, to verify against the literature before citing.

| # | Canonical name (slug) | Type | Construct | Observable behavior | Key parameters | Literature basis | Action tendencies | Limitations and verdict |
|---|---|---|---|---|---|---|---|---|
| 1 | Revenge Trader (`revenge_trader`) | **state** (post-loss) | Loss-chasing, break-even effect, escalation of commitment | Fast re-entry, size escalation, same-direction re-entry after a loss (F01–F04) | u 0.85, m_L 2.0, s 0.3, d 0.3 | Thaler & Johnson 1990; loss-chasing in gambling research (Lesieur 1977); Kahneman & Tversky 1979 | `ENTER_*` sooner and larger after losses; adds and widens stops when underwater | A state, not an identity. Gambling-disorder adjacency demands careful wording. **Verdict: strongest observable evidence. Keep** |
| 2 | Hesitant Perfectionist (`hesitant_perfectionist`, was `ict_perfectionist`) | behavior (trait-like) | Maximizing, perfectionism, regret avoidance | Skipped or late entries at valid setups (F14, F15). Not observable from fills | s 0.98, h 0.85 | Schwartz et al. 2002 (maximizing); Loomes & Sugden 1982 (regret). The choice-overload effect is contested (Scheibehenne et al. 2010 meta-analysis found a mean effect near zero) | Mostly `STAND_ASIDE`; enters late and small | No trading-specific measurement. "ICT" is methodology jargon that excludes other traders. Journal mode cannot see it. **Verdict: scientifically weakest. Rename, present as a hypothesis, simulation mode only** |
| 3 | Post-Drawdown Cautious (`post_drawdown_cautious`, was `burned_prop_trader`) | **history** → behavior | Post-loss risk reduction, experience effects | Size reduction and early exits after drawdown (F18, F09, F17); reduced activity | q 0.7, m_L 0.5, w 0.8, h 0.6 | Thaler & Johnson 1990 (prior losses can reduce risk-taking); Malmendier & Nagel 2011 (experience effects) | Small size, quick exits, `STAND_ASIDE` often | "Prop-firm history" is unobservable. "Trauma" is a clinical claim the data cannot support. "Anchoring" in the current concept is the wrong construct. **Verdict: behavior moderately supported, label weak. Rename, drop "trauma" and "anchoring"** |
| 4 | Momentum Chaser (`momentum_chaser`, was `beginner_fomo`) | behavior (+ skill) | Extrapolative expectations, attention-driven buying | Entries after extended moves, late breakout entries (F13) | c 0.9, s 0.2, m_W 1.4 | Greenwood & Shleifer 2014 (extrapolative expectations); Barber & Odean 2008 (attention-driven buying) | `ENTER_*` after surges; `EXIT` at lows | "FOMO" is an unobserved lay emotion; "beginner" is a skill claim that needs a separate experience covariate. Needs market context, so simulation mode only. **Verdict: moderate. Rename; separate skill from behavior** |
| 5 | Narrative Maxi (`narrative_maxi`) | trait / belief style | Confirmation bias, belief perseverance | Adds to losers, holds against stops, one-directional persistence (F12, F08, F10); thesis needs notes or tags | k 0.95, a 0.85, ℓ 0.85 | Nickerson 1998 (confirmation bias) | `HOLD` and `ADD` against price; reads news as confirming | **Poor discriminant validity versus Hopium Holder**: both hold and average down. Separable only by thesis-tagged journal fields or news-reaction decision points. **Verdict: moderate in theory, weak in measurement. Keep as a persona; do not claim it is separable from trade data alone** |
| 6 | Hyper Scalper (`hyper_scalper`) | behavior (activity pattern) | Overtrading from overconfidence and sensation seeking | Trades per day, burst days, fee drag (F06, F07) | r 0.95, s 0.2, u 0.7 | Barber & Odean 2000; Grinblatt & Keloharju 2009 (sensation seeking and overconfidence drive trading frequency) | Frequent `ENTER_*` and `EXIT`; quick profit-taking | A profitable scalper is a strategy, not a bias. "Action bias" is the wrong label for the trading literature. **Verdict: observable, construct moderate. Keep; label "overtrading pattern"** |
| 7 | Hopium Holder (`hopium_holder`) | behavior | Disposition effect, sunk cost, loss-holding | Hold-time asymmetry, stop violations, averaging down (F08, F10, F12) | ℓ 0.9, a 0.8, d 0.05, w 0.6 | Shefrin & Statman 1985; Odean 1998; Arkes & Blumer 1985 | `HOLD` and `ADD` through losses; takes profits early | "Hopium" is slang. Averaging down needs scale-in data. **Verdict: strongest literature support. Keep** |
| 8 | Stable Professional (`stable_professional`) | **skill-profile / benchmark** | Rule-compliant risk management (a reference policy) | Consistent sizing, stops used, selective activity, bounded losses (F09, F10, F11, F15) | s 0.9, d 0.95, q 0.3 | Feng & Seasholes 2005 and Dhar & Zhu 2006 (experience and sophistication reduce but do not eliminate bias) | `STAND_ASIDE` unless a high-quality setup; fixed risk; no adds to losers | A **normative control**, not an empirical population segment. "Emotionally stable" asserts an internal state the data cannot show. **Verdict: keep the slug; define it as a disciplined reference benchmark and drop the emotional claim** |

### E.7 Persona audit (construct validity of the personas, with no LLM)

Run each persona in `policy_only` mode through multi-step scenarios on the replay engine. The execution model produces `persona_sim` sessions. Profile them with the **same feature engine** used for humans. Check that each persona's indices move in the predicted direction (Revenge high on F01–F03; Stable low on risk and escalation indices; Hopium high on F08 and F12; Scalper high on F06). This is deterministic, free and reproducible, and it audits the rule tables with the same instrument that profiles people. Then run the differentiation test from the audit:
1. ≥20 synthetic scenarios + 3 historical, 5 repeats per persona.
2. Pairwise Jensen-Shannon divergence between persona action distributions above a pre-registered threshold for all 28 pairs.
3. A simple classifier recovers persona identity from structured outputs (no names, no rationale text) well above 12.5% chance, under cross-validation across scenarios.
4. Each persona's defining behavior appears in ≥X% of applicable scenarios.
5. Within-persona variance < between-persona variance.

Repeat in `policy_bounded_llm` mode. The comparison is a result either way.

### E.8 Ensemble, not swarm

**Naming (LOCKED).** "Behavioral persona ensemble": independent persona reactions to the same as-of scenario. "Swarm" appears only in future-work language until an interaction round is implemented. Product copy and the jury deck follow this.

**Round-2 interaction experiment (research extension, out of Sprint 1).**
- After round 1, compute an anonymized aggregate signal (action distribution, mean fear and greed).
- Give each persona the signal plus a new parameter `social_susceptibility σ`, with literature basis in herding research (Banerjee 1992; Bikhchandani, Hirshleifer & Welch 1992; Cont & Bouchaud 2000).
- Run round 2 under three conditions: **E1** no signal (measures LLM and sampling noise), **E2** true signal, **E3** sign-flipped signal (tests susceptibility to a fake majority).
- Metrics: shift in action distribution and emotional means relative to E1; per-persona susceptibility.
- Pre-registered hypotheses: Momentum Chaser and Revenge Trader shift more than Stable Professional.
- Cost: 8 extra calls per decision point, plus a graph loop.
- **Seam left now:** `round` (default 1) and `social_signal` (default null) in `AgentInput` and `AgentOutput`. Nothing else is built until the experiment is approved.

### E.9 Schemas (fields)

- **`AgentInput`:** `run_id`, `agent_key`, `persona_version`, `round`, `time_step`, `scenario` (`ScenarioBrief`), `state{position, equity, streak_state}`, `prior_state?`, `policy_output{permitted_actions, π, size_bounds, baseline_emotions}`, `social_signal?`, `seed`.
- **`AgentOutput`:** `action`, `size_multiplier`, `leverage_multiplier?`, `stop_price?`, `emotional_state{fear, greed, stress, confidence, regret, hope}` (shared dimensions, 0–1), `active_biases[]`, `rationale`, `evidence_refs[]` (must exist in `scenario.facts`), `uncertainty`, `llm_status ∈ {ok, rejected, not_used}`, `policy_trace{rules_fired[], π}`, `override_flags[]`. `extra = forbid`.
- **`SimulationResult`:** `status`, `scenario`, `reactions[{agent_key, status ∈ ok/policy_fallback/failed/timeout/invalid, output | null, error, attempts}]`, `aggregate`, `comparator?`, `meta_synthesis{consensus[], disagreements[], divergence_explanations[], summary_text}`, `coverage`, `warnings[]`, `provenance{model_ids, prompt_hashes, persona_hashes, config, llm_mode}`.

---

## F. Final vertical slice (VS-1)

**Path:** CSV → validation → canonical trades → PostgreSQL → 6 deterministic features → provisional diagnosis → one frozen historical event → 3 personas → deterministic aggregate → meta-agent narration → React result.

| Step | VS-1 scope |
|---|---|
| Ingestion | Canonical CSV template + Bybit adapter. Row-level validation report. Derived `decision_events` (`ENTER`/`EXIT` only) |
| Features (6) | F01 `fast_reentry_after_loss`, F02 `size_escalation_after_loss`, F05 `streak_size_sensitivity`, F06 `activity_burstiness`, F08 `hold_time_asymmetry`, F11 `sizing_instability` |
| Provisional profile | Banner `PROVISIONAL · RULE-BASED`. Shows `revenge_tendency_score` (mean of F01 and F02), `loss_holding_index`, `overtrading_index`, `sizing_instability_index`, `risk_escalation_index` (negative side of F05 only), each with n, evidence strength and evidence drawer. **No archetype ranking in VS-1.** Fixed disclaimer on screen |
| Event | One frozen BTC-PERP window, selected and verified from the frozen fixture. One decision point; `time_step` seam present. Anonymization level and its hindsight caveat recorded |
| Personas | `revenge_trader`, `stable_professional`, `hopium_holder`. Policy engine plus bounded LLM |
| Aggregate | Deterministic: action distribution, disagreement index, polarization, dominant behaviors, coverage |
| Narration | LLM over computed aggregate. Guard and template fallback |
| React | Four screens: (1) upload and validation report, (2) provisional profile, (3) run view with live persona cards, (4) aggregate and narration with `MODEL-GENERATED TEXT` labeling |
| LLM modes | CI: deterministic mock LLM and `policy_only`. Demo: real Claude plus a recorded-run fallback labeled "recorded". An opt-in real-LLM smoke test needs a key |
| Excluded | Simulation mode, 8 personas, PDF, ML, archetype ranking, auth, SSE (polling is fine) |

**Acceptance criteria:**
1. A valid CSV yields stored canonical trades; an invalid file yields a row-level report with accepted and rejected counts and no silent drops.
2. All six features pass hand-computed fixtures. Below min n they return `insufficient_data` with reasons.
3. No bare numeric field exists in any response schema (the `Measured` test passes).
4. The profile screen shows `PROVISIONAL · RULE-BASED` and the fixed disclaimer. Every number opens an evidence drawer resolving to trade ids.
5. The event renders with no network access. Look-ahead guard tests pass.
6. The three personas produce schema-valid outputs. In `policy_only` mode their actions differ in the predicted direction on the VS-1 scenario.
7. The validator rejects an out-of-bounds LLM output and the system stamps `policy_fallback`.
8. Killing one persona yields a `partial` run with a visible warning.
9. The aggregate matches a hand calculation on fixed reactions. The narration guard rejects text containing a number absent from the aggregate.
10. Everything above passes in CI with no API key.

---

## G. Final implementation order

Size: S ≤ 2 days, M ≤ 1 week, L > 1 week, at part-time pace (estimates).

**Phase 0 — foundation**

1. **L1 Foundation** (S–M). *Objective:* reproducible dev environment. *Dependency:* none. *Deliverable:* monorepo, FastAPI health, Postgres, React health page, Compose, CI, README, AGENTS.md. *Tests:* health unit and integration, frontend smoke. *DoD:* section H exit criteria.

**Phase 1 — VS-1 (thin slice through layers)**

2. **L2 Contracts** (M). *Objective:* one data contract set before logic. *Dependency:* 1. *Deliverable:* Pydantic models (`Measured`, canonical trade, decision event, `MetricResult`, `MarketEvent`, `ScenarioFacts`/`Brief`, `PersonaConfig`, `AgentInput`/`Output`, `SimulationResult`), enums (kinds, provenance, action space), OpenAPI export, generated TS types, error envelope, `claims_register.md`. *Tests:* schema round-trip, `Measured` introspection test, OpenAPI drift check. *DoD:* frontend and backend compile against the same generated types.
3. **L3 Database core** (M). *Objective:* persistence. *Dependency:* 2. *Deliverable:* 8 tables, Alembic migrations, service layer. *Tests:* migration up and down, service integration on real Postgres. *DoD:* empty DB reaches the schema from migrations alone.
4. **L4 Ingestion, journal mode** (M). *Objective:* trusted canonical trades. *Dependency:* 3. *Deliverable:* canonical CSV template, Bybit adapter, timezone normalization, `ingestion_report`, derived decision events. *Tests:* golden fixtures, malformed files, property tests (time ordering, PnL sign). *DoD:* every bad row is reported, none dropped silently.
5. **L5 Feature engine v0** (M). *Objective:* the six VS-1 features, with evidence. *Dependency:* 4. *Deliverable:* feature registry (modes, required fields, min n, version), evidence templates, evidence-strength computation, CI method. *Tests:* hand-computed fixtures, determinism, `insufficient_data` paths. *DoD:* each feature has a doc entry, a test and a coverage rule.
6. **L6 Provisional profile** (S). *Objective:* indices and scores with correct labeling. *Dependency:* 5. *Deliverable:* index anchors in `rules_version`, composites, eligibility gates, banner and disclaimer constants. *Tests:* anchor boundary tests, gate tests. *DoD:* no output carries a kind or provenance outside the D.2 matrix.
7. **L7 Replay engine and frozen dataset** (M). *Objective:* look-ahead-safe scenario facts. *Dependency:* 2. *Deliverable:* BTC/ETH 15-minute fixtures + manifest, `snapshot(as_of)`, as-of guard, setup detector, one curated event with cited news. *Tests:* look-ahead guard tests, fixture hash check, detector tests on synthetic series. *DoD:* an event renders offline.
8. **L8 Persona contracts and policy engine** (M). *Objective:* deterministic persona behavior. *Dependency:* 2, 7. *Deliverable:* `PersonaConfig` loader, 3 persona YAMLs with provenance, policy engine, shared action space. *Tests:* rule-conformance tests per rule, seeded determinism. *DoD:* `policy_only` outputs differ across the three personas on the VS-1 scenario.
9. **L9 Bounded LLM layer and brief writer** (M). *Objective:* policy-bounded reasoning. *Dependency:* 8. *Deliverable:* LLM adapter (real and mock), prompt templates, validator, `policy_fallback`, brief numeric guard. *Tests:* out-of-bounds output, malformed JSON, timeout, template fallback. *DoD:* the LLM cannot change a persona's permitted set.
10. **L10 Meta layer** (S–M). *Objective:* honest aggregation. *Dependency:* 8. *Deliverable:* aggregator, comparator, narrator, narration guard. *Tests:* hand-calculated aggregates, disagreement preserved, guard rejection. *DoD:* narration never contradicts the aggregate.
11. **L11 Orchestration** (M). *Objective:* the 10-node graph runs. *Dependency:* 9, 10. *Deliverable:* LangGraph fan-out/fan-in, per-node timeout and retry, partial-failure result, persistence, run status polling. *Tests:* timeout, malformed output, API failure, 1-of-3 failure. *DoD:* a failed agent is displayed as failed.
12. **L12 React VS-1 screens** (M). *Objective:* the four-screen flow. *Dependency:* 6, 11 (mock API from step 2 earlier). *Deliverable:* screens plus `<Measured/>`, provenance badges, banners. *Tests:* component tests, contract tests, one E2E smoke (upload to result, mock LLM). *DoD:* all VS-1 acceptance criteria pass.

**VS-1 milestone: tag `v0.2-vs1`. Demo-able end to end.**

**Phase 2 — complete the Core**

13. **Complete journal-mode profiling** (M–L). *Objective:* the full feature set and archetype similarity. *Dependency:* VS-1. *Deliverable:* remaining journal-computable features and indices, 8 archetype defining-index sets, similarity scores, coverage and margin rules, remaining 5 personas. *Tests:* feature fixtures, archetype-score golden tests. *DoD:* `not_computable` reasons render for every mode-limited feature.
14. **T1 synthetic recovery** (M). *Objective:* test the pipeline and calibrate thresholds. *Dependency:* 5 (generator needs only the trade schema; can start earlier in parallel). *Deliverable:* generator, recovery experiments, learning curves, report with pre-registered criteria, `rules_version` threshold update. *Tests:* generator determinism, preprocessing consistency, artifact loading. *DoD:* thresholds in D.4–D.5 confirmed or revised on recorded evidence.
15. **Replay execution model and multi-step scenarios** (M). *Objective:* positions, fills and fees at decision points. *Dependency:* 7. *Deliverable:* position state machine, next-bar-open fills, fee and slippage, leverage cap, liquidation, scenario schedule loader, 3 scenarios. *Tests:* hand-computed P&L fixtures, no same-bar fills, look-ahead guard. *DoD:* a scripted action sequence reproduces expected equity.
16. **Persona audit** (M). *Objective:* prove the personas differ. *Dependency:* 13, 15. *Deliverable:* `policy_only` runs profiled by the feature engine, differentiation test, LLM-mode ablation. *Tests:* pre-registered thresholds. *DoD:* passes, or the swarm claim and persona rules are revised.

**Gate for step 17:** steps 1–16 done, and at least the agreed minimum calendar time remains before the FYP-II deadline (date to be set, section I). Otherwise defer simulation mode to future work.

**Phase 3 — gated**

17. **Simulation mode (human)** (L). *Objective:* standardized behavioral data with known stimulus; measures hesitation, chasing, patience and averaging down; supports a consent-light participant study (no real financial data). *Dependency:* 15, 13. *Deliverable:* decision-point UI, session API, `simulated_human` sessions, debrief with post-hoc counterfactual, comparator extension (agreement with personas). *Tests:* look-ahead guard end to end, session recording completeness, replay determinism. *DoD:* a participant completes 3 scenarios and receives a profile with the S-mode features.

**Phase 4 — Core finish**

18. **PDF report** (S–M). *Objective:* reproducible report. *Dependency:* 13, 11. *Deliverable:* WeasyPrint-in-Docker report with provenance, limitations and disclaimer. *Tests:* content-hash reproducibility. *DoD:* generated from persisted records, no LLM call.
19. **Validation** (M–L). *Objective:* A provenance table; B historical replay versus aggregate retail proxies only (net flows, liquidations, funding, volume); C face-validity with a blind control profile and evidence-level agreement ratings (descriptive only at small n). *Dependency:* 16, 18; C also uses 17 if built. *Tests:* analysis scripts reproducible. *DoD:* results reported as observed, with limitations.
20. **Hardening and deployment** (S). *Objective:* demo reliability. *Deliverable:* recorded-run mode, cost cap, secrets, one-command run. *DoD:* cold start from a clean clone.
21. **Defense package** (M). *Objective:* thesis docs, deck, Q&A prep, claims register reconciled.

**Research extension (only after Core):** R1 T2 analysis (needs the ≥30-session gate); R2 T3 (needs its gates); R3 Round-2 interaction experiment (E.8).

**Parallel streams from step 2:** (A) steps 4→5→6→13; (B) step 7→15; (C) persona research and YAMLs → 8; (D) frontend against mock API; (E) non-code and long-lead: ethics and consent route, participant recruitment, literature mapping, related-work scan, real-data collection.

---

## H. Sprint 1 — revised tasks

**Goal:** a clean, reproducible environment from which VS-1 starts immediately with L2. **Estimate:** 3–5 focused days.

| ID | Task | Acceptance |
|---|---|---|
| S1-01 | Create the repo and branch `feat/layer-01-foundation`. Skeleton: `backend/ frontend/ docs/ scripts/`. Move the three HTML files to `content/site/`. `.gitignore`. `.python-version` and `.nvmrc` pin runtimes | Tree matches the plan. No empty placeholder modules |
| S1-02 | `docs/adr/0001-architecture-lock-in-v1.md` (this document, as the consolidated decision record) and `docs/product/PRD.md` (problem, users, scope from B, requirements, non-goals, risks) | Merged. B.3 deferred list present |
| S1-03 | FastAPI app factory, `pydantic-settings`, stdlib JSON logging with request id, `GET /api/v1/health` and `/health/ready` (DB check), generic exception handler | App boots with no Anthropic key |
| S1-04 | Postgres in Compose, synchronous SQLAlchemy 2 engine and session, Alembic initialized with an empty baseline migration | `make migrate` works on an empty DB |
| S1-05 | Vite + React + TS page showing live backend and DB health | Page reflects real status |
| S1-06 | `docker-compose.yml` (db, backend, frontend, healthchecks), `.env.example` documenting every variable, Makefile: `up down test lint fmt migrate reset-db` | `make up` yields a healthy stack |
| S1-07 | Tooling and tests: ruff, mypy (lenient now), pytest; ESLint, Vitest, `tsc`. Tests: settings unit, health unit, health/ready against real Postgres, frontend health-component with mocked fetch | All pass locally |
| S1-08 | One GitHub Actions workflow: backend lint, mypy, tests with a Postgres service; frontend lint, test, build | Green on a clean push |
| S1-09 | `README.md` quickstart and `AGENTS.md` (one page each). AGENTS.md encodes: the `Measured` rule, provenance levels, vocabulary ban list, as-of rule, shared action space, LLM boundary, no fabricated data, no scope expansion | A teammate reaches a healthy stack from a fresh clone using only the README |
| S1-10 | Tag `v0.1-foundation` | Tag on a green commit |

**Removed from the earlier Sprint 1:** separate ADRs for stack, auth and tooling (folded into ADR-0001); claims-register skeleton and OpenAPI/TS generation (moved to L2); self-hosted fonts and design tokens (moved to step 12).

**Exit criteria:** fresh clone → `cp .env.example .env && make up` gives a healthy stack; `make test` and `make lint` pass locally and in CI; Alembic baseline applies; the app boots without an API key; ADR-0001 and PRD merged; a second person completes setup from the README alone; no domain logic, placeholder implementations or fabricated numbers in the repo.

**Entry to VS-1:** the next task is L2 Contracts. Nothing in Sprint 1 needs rework to begin it.

---

## I. Decisions still requiring Ali's approval

| # | Decision | My recommendation (default if unanswered) |
|---|---|---|
| 1 | Simulation mode placement: MVP-Core or gated extension | **Gated, built as VS-2 after VS-1 and step 16**. It is the strongest answer to the data and validity problem (standardized stimulus, hesitation and chasing become measurable, participants need no real financial data), but it is a trading-simulator-sized feature. Set the gate date now |
| 2 | `ProfileContext` routing | **Comparator and narrator only**; personas stay independent. Passing it to personas would reduce independence and drift toward the Twin |
| 3 | UI naming: "Behavioral Profile" instead of "Diagnosis Engine" | Approve |
| 4 | Persona renames: `ict_perfectionist` → `hesitant_perfectionist`; `burned_prop_trader` → `post_drawdown_cautious`; `beginner_fomo` → `momentum_chaser`; Stable Professional redefined as "disciplined reference benchmark" | Approve. Slugs are free to change before any code exists. The new UI labels drop "trauma", "anchoring" and "emotionally stable" |
| 5 | Reference venue and export: Bybit linear perps for OHLCV fixtures and the CSV adapter | Confirm that your own export format matches, and supply a sample file |
| 6 | Anonymization defaults: personas see L1 (event name and dates hidden); human scenarios mix famous and ordinary windows at L1 | Approve. Residual hindsight contamination is disclosed in limitations either way |
| 7 | Evidence thresholds in D.4–D.5 (30 trades, 10 days, 8 losers and 8 winners; strength tiers) | Approve as provisional; T1 may revise them |
| 8 | ML requirement interpretation: does the rubric demand a model trained on real data? | Needs the rubric. If yes, T3(a) forecasting on consented or personal data moves into MVP-Core and T1 stays supporting |
| 9 | Ethics and consent route for participant data | Confirm with your advisor. Simulation mode lowers the risk (no real financial data) |
| 10 | Demo LLM mode, model choice and per-run cost cap | `policy_bounded_llm` with a recorded-run fallback. Model chosen by the persona-audit ablation. Cost cap set in config |
| 11 | Master Plan, rubric, FYP-II deadline, team roles, gate date for step 17 | Still unseen. Needed before Sprint 2 planning |
