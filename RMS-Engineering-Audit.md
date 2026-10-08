# RMS FYP — Engineering Audit

**Role:** Chief Architect / Lead Software Engineer
**Date:** 2026-10-06
**Status:** Audit only. No production code, no placeholder implementations.
**Next step:** Sprint 1 (foundation). Do not proceed to Sprint 2 automatically.

---

## Input check

**Received:** `RMS-Project-Instructions.md`, `RMS-Knowledge-Base.md`, `RMS-Setup-Guide.md`, `retail-mind-simulator.html`, `rms-roadmap.html`, `concept-explainer.html`, and the AI-Native Build System.

**Not received:**
- Any repository or codebase.
- The **"RMS FYP Master Project Plan"**, which both the Build System and the master prompt name as source of truth.
- The FAST-NUCES FYP rubric and calendar.

The behavioral-gate prototype, the Revenge Trader system prompt and the architecture diagram are also not attached, so they were not audited.

**Consequence:** the "existing codebase" is three static marketing/concept pages. The engineering is greenfield. Where the Master Plan could override this audit, it is flagged.

**Mapping to the requested tasks:** §1→A, §2→B, §6→C.2, §5→D, §3 and §4→E, §7→F, §8→G, §9→H, §10→I and J.

---

## A. Current understanding

**Problem.** Retail traders' losses are partly driven by recurring execution behaviors: loss-chasing, disposition effect, overtrading, overconfidence and sunk-cost holding. Journals report P&L statistics but do not turn execution sequences into evidence-backed behavioral diagnoses. They also can't show how different behavioral profiles would react to the same market event. This positioning is a claim to support with a related-work scan, not a given.

**Target user.**
- Primary: a retail discretionary trader (crypto-first, given the Bybit/ccxt/BTC-event orientation) who has a trade log.
- Secondary: the jury, and the participants in the validation study.
- Prop firms, brokers and enterprise users are future.

**Academic objective.** Demonstrate an end-to-end analytics system for a Business Analytics degree: data pipeline, feature engineering, diagnostic model, simulation as decision support, and validation, with defensible claims. Defensible claims matter more to a jury than ambitious ones.

**Core system (Build System §3).**
- Ingestion
- Diagnosis Engine
- 10-node agent graph (1 event agent, 8 personas, 1 meta-agent)
- React frontend
- PDF export
- 3-part validation (rule provenance, historical replay, face-validity study)

**Out of scope for the FYP.**
- Instagram, audience and content engine
- Pricing tiers, Discord, waitlist
- Prop-firm/broker API
- AI Trader Twin (Phase 04)
- Live tilt alerts and TradingView webhooks
- Auth and billing
- Screenshot OCR (stretch only)

**Future work.**
- Twin
- Live triggers
- Enterprise tier
- Domain-agnostic generalization, as a discussion section only, not a feature. A general business simulator would have no validation anchor.

**Technically novel (honest version).** No single component is novel. LLM persona simulation (Park et al. 2023), multi-agent LLM finance systems (TradingAgents-type, which model *trading* agents rather than retail psychology) and agent-based heterogeneous-trader models all exist. The defensible novelty is the *integration plus the evidence discipline*:
1. Trade log to evidence-trailed behavioral metrics, with deterministic evidence rendering.
2. Archetype-conditioned persona simulation on frozen historical events, with a meta-layer that preserves disagreement.
3. An explicit validity protocol that separates literature, rule, model estimate and observed finding.

Verify the related work before claiming novelty.

**Must be shown to the jury.**
1. Real trade data in, and an evidence-backed diagnosis out, live and reproducible.
2. A swarm run where the 8 agents are *measurably* different and disagreement survives synthesis.
3. A failure demo: one agent killed, a partial result shown honestly.
4. The provenance and limitations story, plus validation results, with nothing fabricated.
5. Engineering quality: schemas, tests, ADRs, a one-command setup.
6. The PDF report.

---

## B. Current architecture (audit of what exists)

**Technologies.** HTML/CSS/vanilla JS, GSAP 3.12.5 + ScrollTrigger (cdnjs), Canvas 2D, and Google Fonts (Syne, DM Mono, Cormorant Garamond; IBM Plex Mono in the concept page). There is no backend, DB, tests, build tooling, LLM calls or data.

| Asset | What it is | Status |
|---|---|---|
| `retail-mind-simulator.html` | Pitch site: 8 agent cards, event replay, neuro section | All values hard-coded, buttons inert |
| `rms-roadmap.html` | 7-phase roadmap, mock diagnosis UI, pricing | Same; contains startup/GTM content |
| `concept-explainer.html` | Cinema × trading content concept | Different palette/fonts; belongs to the content track |
| Instructions / Knowledge Base | Archetypes, events, metrics, design system | Mixes domain knowledge with illustration |
| Build System | Process, layers, prompts | Strong; gaps noted below |

**Reusable.**
- Design tokens (once one palette is chosen).
- UI patterns for the React app: agent card (status, metric bars, likely action), diagnosis input/output split panel, event-replay list, and the diagnosis metric names.
- The 3 reference events as validation scenarios.
- The market-event → reaction table, as *hypotheses to test*, not facts.
- Persona one-liners as prompt style seeds, never as evidence.

**Incomplete.**
- Personas exist only as 4–5 line blurbs. They have no decision rules, parameters or provenance.
- There is no event schema, no data, no labels, no action space, no swarm aggregation logic and no population weights.
- Event reactions in the KB are illustrative, not documented behavior.

### Contradictions

1. **Scope.** Instructions, roadmap and KB describe a 7-phase startup. The Build System says the FYP core is Diagnosis + Simulation + ingestion + validation + PDF. Resolution: FYP core = Phases 03 and 05 plus support. Everything else goes on a "future work" slide.
2. **Output rule.** Instructions say "single-file HTML, no deps except GSAP/Three/particles". The Build System says React + FastAPI. Scope the HTML rule to marketing and the jury deck only.
3. **Layer numbering.** §7 defines L0–L10, §22 lists 17 steps, and §15 uses branch names like `layer-12-validation`. A canonical numbering is in section G.
4. **Archetype naming drift.** "ICT Purist/Perfectionist", "Stable Pro/Professional", "FOMO Beginner/Beginner FOMO". The fix is canonical slugs (`revenge_trader`, `ict_perfectionist`, …).
5. **Per-agent metrics vs one interface.** The agent cards use different metrics per agent (Cortisol, Trauma, FOMO Level, Hope). Build System §Layer 8 demands one shared schema. The fix is shared emotional dimensions plus per-persona trait activations.
6. **Pricing.** The roadmap puts the AI Twin at "$29/mo" while the KB puts the Twin at $99 and the Diagnosis at $29. Out of FYP scope, but fix before reuse.
7. **Two visual identities.** Cyan/purple/Syne/DM Mono vs amber/Cormorant/IBM Plex Mono.
8. **Terminology vs research-integrity rule.** "Neuroscience-powered", "quantified", "measured as reaction-time degradation" and "swarm" are not true of an app with no physiological data and no agent interaction. Also, a rule-derived 0.72 labeled "probability" is an index, not a probability (see D).
9. **Stale content.** "© 2025", "Roadmap 2025–2028".
10. **Undecided.** `users` table plus "authentication boundary if needed".

### Illustrative statistics that must never appear as findings

- 97% / 83% / 61% / 73%
- "4.2 candles past optimal trigger"
- "Friday −34% win rate"
- "38% too early"
- "2M+ impressions"
- Every `CONF 87–94%`
- Per-event archetype outcomes, e.g. "Stable Pro bought BTC at $15,700"

The "97%" figure appears to trace to a Brazilian day-trader study (Chague et al.), which covers *persistent* futures day traders, not retail traders in general. Broker risk warnings typically show roughly 70–90% of CFD accounts losing. Verify before citing anything.

### Technical debt (marketing pages only; low priority, not product code)

- Invalid CSS (`flex-wrap:gap`) and a broken `#finale section` media-query selector.
- Global `cursor:none` with no touch or keyboard fallback, and no `prefers-reduced-motion`.
- 3–4 perpetual rAF canvas loops with O(n²) link checks, running even when off-screen.
- Runtime font `@import` (breaks offline demos).
- Fake loader progress, which must never be ported into the app.
- Inert CTAs.

### Missing requirements

- Master Plan, rubric, FYP-II deadline and team roles.
- Asset universe, venue and export format.
- Real-data sources.
- NFRs: reproducibility, privacy and consent, LLM data egress, cost cap, offline demo.
- Ethics path for human participants.
- Language policy (non-clinical, no signals).
- Swarm action space and population weights.
- Pass thresholds for validation.
- Persona rule tables.
- An event-curation protocol.

---

## C. Architecture risks

### C.1 Risk register

| ID | Sev | Risk | Mitigation |
|---|---|---|---|
| R1 | CRIT | Unsupported numbers reach the jury | `provenance` enum on every metric; claims register; no hard-coded numbers in the app |
| R2 | CRIT | No labels, so a "trained classifier" claim is indefensible | Tiered ML plan (section D) |
| R3 | CRIT | **Hindsight contamination**: Claude knows how FTX and the ETF approval played out, so "replays" can be recall rather than simulation | As-of information policy, anonymized event briefs, a leakage check on outputs, disclosure in limitations |
| R4 | HIGH | Persona collapse: LLMs drift toward "reasonable" outputs, so Hopium Holder acts rationally | Policy-first design, differentiation test (C.2) |
| R5 | HIGH | 8 non-interacting calls marketed as "swarm intelligence / contagion" | Call it a *persona ensemble*, or add an interaction round (optional extension) |
| R6 | HIGH | Scope: 17 layers + study + PDF + UI. Horizontal progress with nothing demo-able | Vertical slice first; cut list in section G |
| R7 | HIGH | Silent parse/PnL errors | Golden fixtures, invariant checks, property tests |
| R8 | HIGH | API outage, rate limit or no internet in the jury room | Recorded-run fallback, clearly labeled "recorded"; retries and timeouts |
| R9 | MED | Face-validity agreement is inflated by the Barnum/Forer effect | Blind control profile and evidence-level ratings (L14) |
| R10 | MED | Participant trade data is personal financial data, sent to a third-party LLM | Consent form, pseudonymization, no PII to the LLM, advisor/ethics check |
| R11 | MED | Live market data breaks reproducibility. CoinGecko's free history window is limited (verify); exchange APIs change | Frozen OHLCV and event fixtures committed with SHA-256 |
| R12 | MED | WeasyPrint needs Pango/GTK, painful on Windows | PDF generation inside Docker |
| R13 | MED | Multi-tool drift (ChatGPT/Claude/Antigravity) | Contracts + ADRs + `AGENTS.md` as the single source; one merge owner |
| R14 | LOW | UI polish ahead of contracts | Frontend builds on mock API first |

### C.2 Agent architecture stress test

**Verdict.** The 10-node graph is justified as an *orchestration structure* (fan-out, validate, fan-in). It is **not yet justified as a behavioral model**. Whether it is depends on a differentiation test that must pass.

**Node-level findings.**

- **Event agent.** Event facts (price, volatility, volume, structure flags) are deterministic from data. An LLM may only write the *briefing prose* over those facts. Keep the node, but split it into a deterministic `ScenarioFacts` builder plus an LLM `brief` field. Otherwise facts can be hallucinated.
- **Persona agents.** Distinct names and prompts do not guarantee distinct behavior. Define each persona as a **parameter vector plus decision rules**. Illustrative parameters: loss-aversion λ, post-loss risk multiplier, hesitation threshold, conviction stickiness, stop discipline, action frequency, narrative weight, fee insensitivity. Each parameter maps to a literature source in `ARCHETYPE_RULE_PROVENANCE.md`.
- **Policy-first vs LLM-decides** (ADR-003, decided by a spike):
  - *Policy-first:* the deterministic policy yields action propensities. The LLM produces rationale, emotional state and evidence refs, constrained to the policy's action support. This is reproducible and guarantees differentiation.
  - *LLM-decides:* the LLM picks the action and a validator checks it against rule bounds.
  - Run both and compare on the differentiation test. The ablation is itself a finding.
- **Meta-agent.** Compute consensus, dispersion, disagreement index and dominant behaviors **deterministically**, and let the LLM narrate over those numbers only. This prevents the "erase disagreement for a neat answer" failure.
- **Swarm.** Non-interacting parallel calls are an ensemble. An optional round 2, where agents see anonymized round-1 aggregate sentiment, would make contagion testable (8 more calls plus a loop). If you stay with a plain ensemble, say so.

**Archetype-taxonomy weaknesses.**
- The 8 types mix a *state* (Revenge), a *trait* (Narrative Maxi), a *skill level* (Beginner, Stable Pro) and a *history* (Burned Prop). They are not mutually exclusive, so diagnosis must return a score vector, not a single label.
- ICT Perfectionist is methodology-specific jargon, not a general behavior.
- The swarm needs population weights over archetypes, and none exist. Equal weights is an assumption that must be flagged.

**Differentiation test (pre-register thresholds before running).**
1. At least 20 synthetic scenarios + 3 historical, each run 5 times per persona.
2. Pairwise Jensen-Shannon divergence between persona action distributions exceeds a threshold for all 28 persona pairs.
3. A simple classifier recovers persona identity from *structured* outputs (no names or rationale text) well above 12.5% chance, under cross-validation across scenarios.
4. Each persona's defining behavior appears in at least X% of applicable scenarios (rule conformance).
5. Within-persona variance is below between-persona variance.

If this fails, the agents are not distinct and the swarm claim is dropped or redesigned.

---

## D. Data/ML risks

**What data exists.**
- *None.* The project files contain zero trade records and zero labels.
- Candidate sources:
  - Your own exports (Bybit via ccxt), n=1.
  - Teammates' exports.
  - Consented participants.
  - Public on-chain perp-DEX wallet histories (Hyperliquid exposes per-wallet fills; verify API terms and ethics). Those histories are unlabeled.

**Does it support supervised ML?**
- Archetype classification: **no**, definitively.
  - No archetype ground truth exists.
  - Labels generated by the same rules/features that feed the classifier are circular: the model only reproduces the rule.
  - With about 8 classes and tens of traders, it is statistically indefensible anyway.
- Behavior *forecasting* (target = an observed future action): **possible**, and honest, because the label is observed rather than assigned. Example: "next trade's size exceeds 1.5× the trader's median, given loss-sequence features."

**Required labels, by target.**

| Target | Label source | Problem |
|---|---|---|
| Archetype (8-class) | Self-report instrument + ≥2 independent expert coders (Cohen's κ) | Needs many traders; none collected |
| Revenge-trade event | Rule-derived | Circular |
| Revenge-trade event | Human-adjudicated sample | Feasible, labor-intensive |
| Next-action escalation | Observed outcome | Non-circular; predicts behavior, not psychology |

**Honest implementation ladder (label every tier in the UI and the report).**
- **T0, now:** deterministic features and rule-scored metrics. Provenance is `engineering_rule`. Do not call it ML.
- **T1:** a parametric synthetic-trader generator with planted behaviors. A classical classifier (logistic regression, random forest or gradient boosting) trained on it measures *parameter recovery of the feature pipeline*, not accuracy on humans. Provenance is `synthetic_dev`.
- **T2:** unsupervised structure check on real multi-trader data, using clustering and stability bootstraps. It asks whether rule-based archetypes agree with data-driven clusters (adjusted Rand index). Either outcome is a finding.
- **T3:** supervised models with non-circular labels, either the observed-action forecast or human-coded labels with inter-rater κ.

**Recommended framing for the "classical ML" requirement.** Present T1 (recoverability, dev-only) plus T3 forecasting on real trades, with T2 if data allows. Claim exactly what each shows.

**Evaluation protocol.**
- Time-ordered or trader-grouped CV (trades are autocorrelated, so random k-fold leaks).
- Baselines: majority class and the rule score.
- Metrics: AUROC/PR-AUC for imbalanced events; Brier score and reliability diagram for calibration; bootstrap CIs; permutation test.
- Ablation: ML vs rules.
- Leakage audit, and label-noise sensitivity.
- Report effect sizes with CIs, never a bare "accuracy".

**Metric computability from a broker export.**

| Metric | Computable now? | Needs |
|---|---|---|
| Revenge tendency | Yes: re-entry latency, post-loss size ratio, same-direction re-entry | Enough loss events |
| Fear / winner truncation | Partial: avg win R vs loss R, hold-time asymmetry | Stops/targets; post-exit OHLCV for "too early" |
| Hesitation | **No** | Planned entry time/price (journal field). Missed setups are not trades, so they are unobservable from fills |
| Confidence instability | Yes: sizing vs streak | None |
| Execution consistency | Partial: sizing CV, stop-usage rate | Setup tags and the trader's own rules for true adherence |
| Overtrading | Yes: trades/day, fee drag | None |
| Hopium / averaging down | Partial | Fill-level adds; round-trip data loses scale-ins (store `adds_count` or defer fills) |

Hesitation as defined ("4.2 candles past optimal trigger") has no definition of "optimal trigger". Either require journal planned-entry fields or label it `not_computable`.

**Naming and schema rules.**
- `value_kind ∈ {index, calibrated_probability}`. "Probability" is allowed only after a calibration check; otherwise it is an index.
- `provenance ∈ {literature, engineering_rule, synthetic_dev, empirical_model, observed_finding}` on every output.
- Every feature returns `{value | None, status, n_obs}`. Features below minimum sample (for example, fewer than ~10 loss events, an engineering threshold to document, not an empirical one) return `insufficient_data`.

**Literature candidates for provenance (verify before citing).**
- Prospect theory: Kahneman & Tversky 1979.
- Disposition effect: Shefrin & Statman 1985; Odean 1998.
- Overtrading and overconfidence: Barber & Odean 2000/2001.
- Loss-chasing and house money: Thaler & Johnson 1990.
- Trader physiology: Lo & Repin 2002; Coates & Herbert 2008.
- Neural risk-taking: Kuhnen & Knutson 2005.
- Sunk cost: Arkes & Blumer 1985.
- Anchoring: Tversky & Kahneman 1974.
- Confirmation bias: Nickerson 1998.
- Choice overload and maximizing: Iyengar & Lepper 2000.
- Recency and experience effects: Malmendier & Nagel 2011.
- Barnum/Forer effect (for the face-validity design): Forer 1949.

**Data-collection strategy (start now; the lead time is long).**
- Consent form and pseudonymized IDs.
- A canonical export template plus a Bybit adapter.
- A short validated self-report instrument (verify licensing).
- A 2-coder labeling protocol on sampled trade sequences.
- Target at least 20–30 consented traders as feasibility only. That is exploratory, not enough for a trained 8-class model.

---

## E. Target architecture

### E.1 Topology

```
React SPA ──HTTP / SSE──▶ FastAPI /api/v1
                            │
          ┌─────────────────┼────────────────────┐
          ▼                 ▼                    ▼
     svc.ingestion     svc.diagnosis       svc.simulation ──▶ LangGraph
          │                 │                    │            ├ event_agent
          ▼                 ▼                    ▼            ├ persona × 8 (parallel)
   domain/ (pure, no I/O): trades → features → metrics →      ├ reaction_validator
   archetype scores │ event detectors │ persona policy │      └ meta_agent
   swarm aggregator                                 ▲
          │                                         │
          ▼                                  LLM adapter (Claude API; mockable)
     PostgreSQL
          ▲
   ml/ offline: synthetic generator → experiments → versioned artifacts → loaded by diagnosis
   fixtures/: frozen OHLCV + curated event context with citations (SHA-256 pinned)
```

**Layering rule.** `domain` has no I/O and no LLM imports. `services` orchestrate. `api` is thin. `agents` holds prompts, the LLM adapter and the graph, and depends on `domain`, never the reverse.

### E.2 Data flow

1. Upload CSV → validate → parse → normalize → persist journal, trades and row-level ingestion issues.
2. Versioned feature computation → metrics with templated evidence → 8-vector archetype scores → persist profile.
3. Select an event fixture → deterministic `MarketEvent` context.
4. Start a run → event agent builds `ScenarioBrief` (deterministic facts plus constrained brief text).
5. Fan out 8 personas (policy → LLM) → each reaction schema-validated → persist as `ok/failed/timeout/invalid`.
6. Aggregator computes distributions and disagreement index deterministically.
7. Meta-agent narrates over aggregate and reactions; its references are validated against existing agents and fields.
8. Persist `SimulationResult`; SSE streams per-agent completion.
9. Frontend renders structured fields. Prose is shown as labeled text and is never parsed.
10. The PDF renders from persisted records with no LLM re-call, so it is reproducible.

### E.3 Components

- **Frontend:** Vite + React + TS. Types generated from the OpenAPI schema. Fonts self-hosted (offline demo). Built against a mock API first.
- **Backend:** FastAPI, SQLAlchemy 2, Alembic, pydantic-settings, structured JSON logs with `trace_id`.
- **PostgreSQL:** relational columns for queryable fields, JSONB for contract-validated payloads with `schema_version`.
- **Ingestion:** one canonical CSV template plus a Bybit adapter. Missing fields are explicit (`field_provenance`).
- **Features and diagnosis:** feature registry with declared required fields, minimum n, and version. Rule layer → optional ML artifact → archetype vector → deterministic evidence templates.
- **Market event engine:** frozen OHLCV (ccxt-sourced, committed), deterministic detectors for range breakout, liquidity sweep and liquidation cascade (documented thresholds, labeled as heuristics), and curated news context with citations.
- **Orchestration:** LangGraph for the static fan-out/fan-in DAG with per-node retry and timeout, **without LangChain**. Use the Anthropic SDK directly with tool-use JSON schema (or the API's native structured-output mode, which should be verified in the docs at build time) plus Pydantic validation and one repair retry. Wrap domain logic in plain functions so the graph stays a thin shell.
- **Async runs:** FastAPI background task and DB-persisted status, with no Celery/Redis (single-user). On startup, mark orphaned `running` runs as `failed`.
- **Reporting:** WeasyPrint in the backend container, rendered from persisted records.
- **Deployment:** `docker-compose` (db, backend, frontend) is the primary demo target. Cloud hosting is optional. Recorded-run fallback for the demo. API key server-side only, with a per-run cost cap.
- **Reproducibility record per reaction:** model id, prompt hash, persona version, temperature, seed, tokens, latency.

### E.4 Contracts

#### DB entities

| Entity | Key fields |
|---|---|
| `users` | id, pseudonym, role, consent_version, consent_at (no PII, no passwords) |
| `trade_journals` | id, user_id, source_type (csv/manual/synthetic), data_origin (real/synthetic/public_onchain), file_sha256, parse_status, row_counts, schema_version |
| `trades` (supporting, justified: queryable canonical records) | per canonical schema below |
| `behavioral_profiles` | id, journal_id, feature_set_version, rules_version, features, metrics, archetype_scores, coverage (immutable, versioned) |
| `market_events` | id, slug, event_type, asset, window, context JSONB, sources JSONB, fixture_sha256, data_origin |
| `simulation_runs` | id, event_id, profile_id (nullable), graph_version, config JSONB, scenario JSONB, status (running/completed/partial/failed), aggregate, meta_result, token and cost totals |
| `agent_reactions` | id, run_id, agent_key, persona_version, status, attempts, output JSONB, raw_response (audit-only, never served), latency, error_code |

Deferred: `validation_responses`, `report_exports`.
Indexes: `trades(journal_id, closed_at)`, `agent_reactions(run_id)`, `simulation_runs(event_id, created_at)`.

#### Canonical trade (MVP unit = round-trip trade; raw fills deferred, ADR-002)

- **Identity and trace:** `trade_id`, `journal_id`, `source_row`
- **Instrument:** `symbol` (normalized), `instrument_type`
- **Position:** `side`, `opened_at` / `closed_at` (UTC, with declared source timezone), `entry_price`, `exit_price`, `quantity`, `notional_usd`, `leverage?`
- **Costs:** `fees?`, `funding?`
- **Outcome:** `realized_pnl?` plus `pnl_source ∈ {reported, derived}`
- **Risk plan:** `stop_price?`, `target_price?`, `r_multiple?`, `account_equity_at_open?`
- **Scale-ins and adverse excursion:** `adds_count?`, `mae?`
- **Journal fields:** `setup_tag?`, `planned_entry_time?`, `planned_entry_price?`, `notes?`, `emotion_tag?`
- **Provenance:** `field_provenance{field → reported | derived | missing}`

Validators:
- `closed_at ≥ opened_at`
- prices > 0
- side enum
- PnL sign consistent with price, side and fees (within a tolerance)
- duplicate detection by hash

#### API (versioned `/api/v1`)

- `GET /health`, `GET /health/ready`
- `POST /journals`, `GET /journals/{id}`, `GET /journals/{id}/trades`, `GET /journals/{id}/issues`
- `POST /journals/{id}/profile`, `GET /profiles/{id}`
- `GET /events`, `GET /events/{id}`
- `POST /simulations` → 202 `{run_id}`; `GET /simulations/{id}`; `GET /simulations/{id}/stream` (SSE)
- `POST /simulations/{id}/report`, `GET /reports/{id}.pdf`
- Errors: one envelope `{code, message, details, trace_id}`

#### Pydantic models (fields only)

**`MetricResult`**
- `metric_key`, `value_kind`, `value | None`, `status`, `provenance`
- `n_obs`, `ci?`, `rule_id` / `rule_version`
- `evidence[]`, `limitations[]`, `disclaimer_code`

**`Evidence`**
- `kind`, `trade_ids[]`, `template_id`, `params`, `rendered_text`
- Rendered deterministically, never by an LLM.

**`ArchetypeScores`**
- `scores{archetype_key → 0–1}`
- `contributing_metrics[]`, `observable_coverage`
- `primary` only if the margin exceeds a threshold, else `mixed`

**`MarketEvent`**
- `event_type`, `asset`, `window{t_start, t_event, t_end}`
- `price_context`, `volatility_context`, `volume_context`
- `market_structure_flags` (heuristic detectors)
- `derivatives_context?`
- `news_context[{headline, source, url, published_at, curated_by}]`
- `as_of_policy`, `provenance`

**`ScenarioBrief`**
- `facts[{fact_id, text, source_field}]` (deterministic)
- `brief_text` (LLM, constrained)
- `as_of`, `time_step`, `anonymized: bool`

**`AgentInput`**
- `run_id`, `agent_key`, `persona_version`, `scenario`
- `prior_state?`, `action_space[]`, `seed`
- Persona-policy output is injected here.

**`AgentOutput`**
- `action{primary_action enum, size_multiplier, leverage_multiplier, stop_present, secondary[]}`
- `emotional_state{fear, greed, stress, confidence, regret, hope}` (one shared dimension set, 0–1)
- `active_biases[{bias_key (controlled vocab), intensity}]`
- `rationale` (max length, display only)
- `evidence_refs[]` (must exist in `scenario.facts`)
- `uncertainty`
- `extra="forbid"`
- A policy violation is flagged as `rule_violation`, never silently fixed.

**`SimulationResult`**
- `status`, `scenario`
- `reactions[{agent_key, status, output | None, error, attempts}]`
- `aggregate{action_distribution, emotion_mean/dispersion, disagreement_index, dominant_behaviors, weighting: "equal-by-assumption"}`
- `meta_synthesis{consensus[], disagreements[{agents, axis, description}], divergence_explanations[], summary_text}`
- `coverage{n_ok / 8}`, `warnings[]`
- `provenance{model_ids, prompt_hashes, config}`

#### Prose/data separation rules

1. The frontend binds only to typed fields.
2. Evidence text comes from deterministic templates.
3. LLM output is limited to `brief_text`, `rationale` and `summary_text`, each labeled `model-generated`.
4. LLM output is schema-forced and validated, with one repair retry, then `invalid`.
5. Raw responses stay server-side.
6. Meta-agent references are validated against existing agents and aggregate fields.

#### ADRs to write

| ADR | Topic |
|---|---|
| 001 | Monorepo and stack |
| 002 | Canonical trade unit |
| 003 | Policy-first vs LLM-decides personas |
| 004 | LangGraph without LangChain |
| 005 | Structured-output enforcement |
| 006 | Async runs without a queue |
| 007 | ML scope and label strategy |
| 008 | No auth (pseudonymous users) |
| 009 | Hindsight control |
| 010 | Frozen market-data fixtures |
| 011 | Python tooling (`uv` + `pyproject.toml`) |

---

## F. Dependency graph

```
L0 constitution ─▶ L1 foundation ─▶ L2 contracts+ADRs ─▶ L3 DB/core
                                          │                  │
                         ┌────────────────┼──────────────────┤
                         ▼                ▼                  ▼
                   L4 ingestion      L7 event engine    L8 agent contracts
                         ▼                │                  ▼
                   L5 features            │            L9 personas ─▶ L10 event+meta
                         ▼                │                  │            │
                   L6 diagnosis ──────────┴──────────────────┴────────────┘
                                                             ▼
                                                    L11 orchestration
                                                             ▼
        L12 React flow (mock-API first; real integration after L6 and L11) ─▶ L13 PDF
                                                             ▼
                                                  L14 validation ─▶ L15 hardening ─▶ L16 defense
```

**Parallel streams (after L2, assuming at least 2 contributors).**
- **A.** L4 → L5 → L6, plus the T1 synthetic generator, which needs only the trade schema.
- **B.** L7 fixture curation (data and sources).
- **C.** L8 → L9 persona rules. The *research* (provenance doc) can start immediately with no code dependency.
- **D.** L12 against OpenAPI mocks.
- **E.** **Long-lead, non-code, start now:** ethics/consent path, participant recruitment, real-data collection, literature mapping, related-work scan.

---

## G. Layer roadmap

Canonical numbering below supersedes the inconsistent §7 / §15 / §22 numbering in the Build System.

### L0 — Constitution
- **Prereq:** none.
- **Modules:** `docs/product/{PRD,REQUIREMENTS}.md`, `docs/architecture/ARCHITECTURE.md`.
- **Tasks:** PRD, requirements (FR/NFR), risk register, claims register.
- **Tests:** n/a.
- **DoD:** reviewed against the Master Plan and rubric; non-goals explicit.
- **Risk:** the Master Plan is unseen.

### L1 — Foundation
- **Prereq:** L0.
- **Modules:** repo skeleton, FastAPI app, Vite app, Compose, CI.
- **Tests:** health unit/integration, frontend smoke.
- **DoD:** see section J.
- **Risk:** toolchain time sink.

### L2 — Contracts + ADRs
- **Prereq:** L1.
- **Modules:** `schemas/`, `docs/api/`, `docs/adr/`.
- **Tasks:** Pydantic models from E.4, OpenAPI export, TS type generation, error model, logging fields.
- **Tests:** schema round-trip, OpenAPI drift check, contract tests.
- **DoD:** frontend and backend compile against the same generated types.
- **Risk:** over-specifying; keep versions explicit.

### L3 — DB + backend core
- **Prereq:** L2.
- **Modules:** `db/`, `models/`, `services/`, Alembic migrations.
- **Tasks:** 6 core tables plus `trades`, CRUD/service layer, transactions, indexes only where justified.
- **Tests:** migration up/down, service integration on real Postgres.
- **DoD:** migrations reproducible from an empty DB.
- **Risk:** JSONB sprawl.

### L4 — Ingestion
- **Prereq:** L3.
- **Modules:** `ingestion/{validators,parsers,normalizers,adapters}`.
- **Tasks:** canonical CSV template, Bybit adapter, timezone normalization, row-level issues, explicit missing fields, duplicate detection.
- **Tests:** golden fixtures, malformed files, property tests (hypothesis) for invariants (PnL sign, time ordering).
- **DoD:** bad rows are reported, never silently dropped.
- **Risk:** PnL conventions (fees, funding, hedge mode).

### L5 — Feature engine
- **Prereq:** L4.
- **Modules:** `domain/features/` (registry).
- **Tasks:** raw → derived features with versioning, required-fields and min-n declarations, `insufficient_data` handling.
- **Tests:** hand-computed fixtures, consistency tests.
- **DoD:** every feature has a doc, a unit test and a coverage rule.
- **Risk:** definition drift.

### L6 — Diagnosis
- **Prereq:** L5.
- **Modules:** `diagnosis/`, `ml/`.
- **Tasks:** rule scoring, evidence templates, archetype vector, T1 generator and baseline experiments, `provenance` and `value_kind` enforcement.
- **Tests:** metric golden tests, evidence determinism, ML preprocessing consistency, artifact loading.
- **DoD:** no output labeled "probability" without calibration; UI disclaimer.
- **Risk:** see section D.

### L7 — Market event engine
- **Prereq:** L2.
- **Modules:** `simulation/events/`, fixtures.
- **Tasks:** freeze OHLCV for 3 events, deterministic detectors, curated cited news context, as-of and anonymization modes.
- **Tests:** fixture hash checks, detector tests on synthetic series.
- **DoD:** an event renders without network access.
- **Risk:** curation effort; thresholds are arbitrary (label them).

### L8 — Agent contracts
- **Prereq:** L2.
- **Modules:** `schemas/agents.py`, action-space enum, bias vocabulary.
- **Tests:** schema validation, rejection of extra and invalid fields.
- **DoD:** mock agents emit valid output.
- **Risk:** vocabulary too narrow or too wide.

### L9 — Persona agents
- **Prereq:** L8 (+ provenance research).
- **Modules:** `agents/personas/*.yaml`, `domain/policy/`, `docs/research/ARCHETYPE_RULE_PROVENANCE.md`.
- **Tasks:** 8 configs (parameters, rules, provenance), policy engine, ADR-003 spike.
- **Tests:** rule conformance; **differentiation test (C.2)**.
- **DoD:** differentiation test passes pre-registered thresholds.
- **Risk:** persona collapse.

### L10 — Event + meta agents
- **Prereq:** L7, L9.
- **Modules:** `agents/{event,meta}`, `domain/aggregator.py`.
- **Tasks:** deterministic aggregation, narrator, reference validation.
- **Tests:** disagreement preserved on contrived divergent reactions; partial-coverage warnings.
- **DoD:** meta output never contradicts the aggregate.
- **Risk:** prose smoothing.

### L11 — Orchestration
- **Prereq:** L10.
- **Modules:** `agents/graph.py`, LLM adapter.
- **Tasks:** LangGraph fan-out/fan-in, per-node timeout and retry, rate-limit handling, partial-failure result, persistence, SSE, mock and real LLM modes.
- **Tests:** timeout, malformed output, API failure, 1/8 and 4/8 failure scenarios.
- **DoD:** a failed agent is shown as failed, never faked.
- **Risk:** demo-time API instability.

### L12 — React product flow
- **Prereq:** L2 to start (mock API); L6 and L11 to integrate.
- **Tasks:** upload, preview, diagnosis, event select, live swarm view, synthesis, export.
- **Tests:** contract tests, component tests, one E2E smoke.
- **DoD:** every number shows a provenance badge.
- **Risk:** polish before contracts.

### L13 — PDF reporting
- **Prereq:** L6, L11.
- **Tasks:** report from persisted records, limitations section, non-clinical language.
- **Tests:** reproducibility (same inputs → same content hash modulo timestamp).
- **DoD:** runs in Docker.
- **Risk:** WeasyPrint system dependencies.

### L14 — Validation
- **Prereq:** L9–L11.
- **Tasks:**
  - **A.** Provenance table, complete.
  - **B.** Replay vs *aggregate* retail proxies only (net flows, liquidations, funding, volume). Archetype-level documented behavior does not exist.
  - **C.** Face-validity study with a blind control profile and evidence-level agreement ratings; no inferential claims at small n.
- **Tests:** analysis scripts reproducible.
- **DoD:** results reported as observed, with limitations.
- **Risk:** participants and ethics.

### L15 — Hardening and deployment
- **Tasks:** recorded-run mode, cost cap, secret handling, README one-command run.
- **DoD:** cold start from a clean clone.
- **Risk:** late scope creep.

### L16 — Defense package
- **Tasks:** thesis docs, jury deck, Q&A prep ("is it accurate?" gets a prepared, honest answer), claims register reconciled.

### Cut list if time collapses

| Priority | Items |
|---|---|
| **Must** | L1–L6 (rule-based), L7 (≥1 event, ideally 3), L8–L11, a minimal L12, L13 |
| **Should** | ML T1 plus the forecasting baseline, L14 A and B |
| **Could** | L14 C, screenshot ingestion, SSE polish, round-2 contagion |
| **Won't** | Everything in the out-of-scope list (section A) |

---

## H. First vertical slice (VS-1)

**Path.**
CSV → parse → DB → 5–6 features → provisional diagnosis (2–3 rule metrics, banner "provisional / rule-based") → 1 frozen event (FTX) → **3 maximally contrasting agents** → deterministic aggregate → meta narration → React screens.

**The three agents.**
- Revenge Trader (escalate)
- Stable Professional (stand aside / limit orders)
- Hopium Holder (hold / average down)

**Acceptance.**
- Upload, preview, diagnosis card with evidence, run with live per-agent cards, synthesis showing disagreement.
- CI uses a deterministic mock LLM. A separate opt-in real-LLM smoke test requires an API key.
- Killing one agent in test yields a `partial` result with a visible warning.
- Every number on screen carries a provenance badge.
- No fabricated values anywhere.

---

## I. Sprint 1 tasks (foundation only)

Estimate: about one week part-time. Adjust to your calendar.

| ID | Task | Acceptance |
|---|---|---|
| S1-01 | Create the repo, branch `feat/layer-01-foundation`, and the skeleton for `backend/ frontend/ docs/ scripts/` only. Move the 3 HTML files to `content/site/` (small structural change, justified: keeps marketing out of the product tree). `.gitignore` | Tree matches the plan; no empty placeholder modules |
| S1-02 | `docs/product/{PRD,REQUIREMENTS}.md`, `docs/architecture/ARCHITECTURE.md` v0 (from this audit), claims register skeleton | Reviewed by you; non-goals explicit |
| S1-03 | ADR-001 (monorepo/stack), ADR-008 (no auth), ADR-011 (Python tooling: `uv` + `pyproject.toml`, single lockfile) | Merged, each with tradeoff and migration impact |
| S1-04 | FastAPI app factory, `pydantic-settings`, JSON logging with request id, `/api/v1/health` and `/health/ready` (DB check), base error envelope | App boots **without** an Anthropic key |
| S1-05 | Postgres in Compose, SQLAlchemy engine/session, Alembic initialized with a baseline migration containing no domain tables | `make migrate` succeeds on an empty DB |
| S1-06 | Vite + React + TS app showing live health status; tokens file with the single chosen palette; self-hosted fonts, no runtime CDN | Shows backend and DB status |
| S1-07 | `docker-compose.yml` (db, backend, frontend) with healthchecks, `.env.example` (all vars documented), Makefile (`up down test lint fmt migrate`) | `make up` gives a healthy stack |
| S1-08 | Quality tooling: ruff, mypy, pytest (+coverage); ESLint, Prettier, Vitest, `tsc` | Lint, type-check and tests all execute locally |
| S1-09 | Tests: settings unit test; health integration test against real Postgres; frontend health-component test with mocked fetch | All pass |
| S1-10 | GitHub Actions: backend lint, mypy and tests with a Postgres service container; frontend lint, test and build | Green on a clean push |
| S1-11 | `README.md` quickstart and `AGENTS.md` (repo conventions, commands, definition of done, the never-fabricate rules, no scope expansion) | A teammate reaches a healthy stack from a fresh clone using only the README |
| S1-12 | Tag `v0.1-foundation` | Tag exists on a green commit |

### Decisions required before Sprint 2

1. Master Plan, FYP rubric, FYP-II deadline and team roles.
2. Asset universe, venue and export format (assumed: crypto perps, Bybit plus the canonical CSV).
3. Ethics and consent route for participant data (confirm with your advisor).
4. Hindsight stance: anonymized events vs disclosed-limitation replay.
5. Which real trade data will exist by Sprint 4.

---

## J. Definition of done for Sprint 1

- [ ] Fresh clone, then `cp .env.example .env && make up`, gives a healthy stack: backend, frontend and DB all start.
- [ ] `make test` and `make lint` pass locally and in CI. The Postgres integration test runs against a real database.
- [ ] `/api/v1/health` and `/api/v1/health/ready` return the documented shape. The frontend displays live status.
- [ ] Alembic baseline migration applies to an empty DB.
- [ ] Every environment variable is documented in `.env.example` and the README. The app boots without an API key.
- [ ] PRD, REQUIREMENTS, ARCHITECTURE v0 and ADR-001, 008 and 011 are merged. `AGENTS.md` exists.
- [ ] A second person completes setup from the README alone.
- [ ] No domain logic, no placeholder implementations, and no fabricated data or numbers are in the repository.
- [ ] Branch merged with a green CI run, and tag `v0.1-foundation` created.
