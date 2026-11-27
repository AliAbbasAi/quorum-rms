# ENSEMBLE_SPEC — P5 persona ensemble, vertical slice 1 (VS-1)

Status: **Approved 2026-11-27 with defaults (D-036) and built** (`backend/src/quorum/ensemble/`, tests in
`tests/unit/ensemble/` and `tests/integration/test_ensemble_api.py`, e2e `/ensemble`). Live LLM run waits for an API key. Fills the gaps `PERSONAS.md` leaves open (action set,
how π is computed, emotion baseline, scenario facts, guards) so VS-1 can be built and tested. Everything marked
**[assumption]** is an uncalibrated v0 choice: written down here, versioned in the persona YAML, and checked by the
persona audit in P6. Nothing here is a finding.

## 1. Scope

VS-1 = 5 of the 10 jury-approved nodes: `scenario_layer` → `revenge_trader`, `stable_professional`,
`hopium_holder` (in parallel) → `meta_agent`. The other 5 personas, the comparator ("you vs personas") and the
historical scenarios FTX / ETF / CPI as a set are P6. Coverage in VS-1 = n_ok / 3 (n_ok / 8 from P6).

DoD (BUILD_PLAN): one historical event → 3 persona reactions + meta synthesis rendered in the web app; `policy_only`
and `policy_bounded_llm` both run.

## 2. Scenario layer (node 1)

**Event registry:** `ensemble/events/<id>.yaml`: id, label, symbol, interval (15m), `as_of` (UTC), window
(bars shown), note. Only the label and date are written by hand. Every number is computed from Binance candles
(the same cache as the simulator) using **bars with close_time ≤ as_of only** (the as-of guard; a test asserts it).

**VS-1 event [assumption, change freely]:** `ftx_2022_11`: "FTX collapse, Nov 2022", BTCUSDT 15m,
as_of 2022-11-08 20:00 UTC, 7 days of bars shown. Nothing about the news itself is asserted beyond the label.

**Facts** (each has an id that persona rationales must cite; each leaves the API as `Measured`,
kind `observed_finding`, data origin `real`):

| id | Fact |
|---|---|
| `px` | last close |
| `ret_1h`, `ret_4h`, `ret_24h` | % change over 4 / 16 / 96 bars |
| `move_atr_4h` | 4h move in ATR(14) units |
| `atr_pct` | ATR(14) as % of price |
| `vol_regime` | low / normal / high (same causal tertiles as the simulator) |
| `trend` | up / down / none (simulator definition, EMA 50 slope) |
| `setup_quality` | 0 / 0.5 / 1 (simulator definition) |
| `off_24h_high` | % below the 24h high |
| `vol_ratio` | last 4h volume ÷ median 4h volume of the window |

**Brief (optional LLM):** ≤ 120 words from the facts. Numeric guard: every number in the text must match a fact
(after rounding to the precision shown); otherwise one retry, then the template brief.

## 3. Persona starting state

The persona reacts to the same market moment from a starting state the user picks (all persona-side, never the
user's own):

| state | meaning |
|---|---|
| `flat` | no position, last trade 5+ steps ago |
| `flat_after_loss` | flat, last trade a −1R long, closed 1 step ago, 1 loss in a row |
| `flat_after_losses` | flat, last 2 trades −1R longs, 2 losses in a row |
| `long_underwater` | long, −1.2R, still falling (deepening) |
| `long_in_profit` | long, +0.8R |

## 4. Actions [assumption]

Flat: `ENTER_LONG`, `ENTER_SHORT`, `STAND_ASIDE`. In a position: `HOLD`, `ADD`, `EXIT`, `MOVE_STOP_AWAY`.
"With the move" = the trend direction, or the sign of `ret_4h` when there is no trend.

## 5. Policy π (deterministic) [assumption]

Each rule from `PERSONAS.md §3` adds weight to actions; weights are normalised to π. Base entry weight when flat:
P(enter) = r (activity) if `setup_quality` ≥ s, else 0.2·r; entries split 80 / 20 with / against the move
(momentum personas weight "with" by c later). Rule-by-rule:

- **revenge_trader:** R1 last loss ≤ 4 steps ago → same direction as the lost trade 0.7, other 0.1, stand aside 0.2,
  setup gate ignored; size ×[1.6, 2.5]. R2 n ≥ 2 losses in a row → size bounds ×1.25^(n−1), cap 3×. R3 underwater ≥ 1R
  → HOLD 0.5·(1−d), ADD a·(1−d), MOVE_STOP_AWAY (1−d), EXIT d. R4 setup gate s = 0.3 for ordinary entries.
- **stable_professional:** S1 gate s = 0.9. S2 size ×[1.0, 1.0] (fixed risk), stop always 1.5 ATR. S3 within 4 steps of
  a 3rd loss in a row → stand aside, size ×0.5 after. S4 in a position: HOLD 0.95, EXIT 0.05; ADD and MOVE_STOP_AWAY
  forbidden (π = 0). S5 `vol_regime` high → stand aside.
- **hopium_holder:** H1 losing → HOLD ℓ. H2 underwater ≥ 1R and deepening → ADD a. H3 winning ≥ 0.5R → EXIT w, HOLD 1−w.
  H4 flat after a decline (`ret_24h` < 0) → ENTER_LONG 0.6. H5 in a position → MOVE_STOP_AWAY 1−d. Remaining weight
  to EXIT. Weights normalised.

Default size bounds ×[0.8, 1.2]; after a loss ×m_L, after a win ×m_W (±0.2). `policy_only` samples one action from
π with the run seed (same seed → same action). Every fired rule id is returned in `policy_trace`.

**Emotion baseline [assumption]** (a variable of the persona model, never a measurement of the user, labelled so
in the UI): each of fear, greed, stress, confidence, regret, hope ∈ [0, 1] is a fixed formula of the persona
parameters and the state (for example fear rises with λ × R underwater and with high volatility; hope rises with ℓ
when underwater). Formulas live in `ensemble/policy.py` and are listed in the persona YAML docs.

## 6. Bounded LLM (persona nodes)

Per `PERSONAS.md §4`: the model sees the facts, the state, π, the permitted actions (π ≥ 0.15, at least the top 2),
size bounds, baseline emotions and the bias whitelist, and returns structured output (JSON schema). Guards: action
permitted; size inside bounds; each emotion within ±0.15 of baseline; biases from the whitelist; `evidence_refs`
are real fact ids; numeric guard on the rationale. Any violation → one retry → deterministic choice stamped
`policy_fallback`. Timeout 20 s per agent (PRD) → `timeout`, run completes as `partial`.

Model: `claude-opus-5-5`, effort `low` (the calls are short and the PRD budget is 20 s per agent and 30 s per run),
overridable by `QUORUM_LLM_MODEL`. Key from `ANTHROPIC_API_KEY` in `.env` (gitignored) — **you add it, I never
type it**. Without a key, `policy_bounded_llm` refuses with a clear message; tests use a fake client.
Every call records model id, prompt hash, latency and status.

## 7. Meta agent (node 10)

Deterministic aggregate (`PERSONAS.md §6`, minus the comparator): action distribution, size multiplier
mean / median / IQR, emotion means / SD, disagreement = normalised Shannon entropy of actions, polarization =
risk-on (enter / add / move stop away) vs risk-off (stand aside / exit) share, outliers. LLM narration with a
numeric and entity guard (only fact values, aggregate values and the 3 persona names), else a template.

## 8. Orchestration and storage

LangGraph `StateGraph` (locked stack: CLAUDE.md "LangGraph from P5 onward"; new dependencies `langgraph` and
`anthropic`). Tables `simulation_runs` and `agent_reactions` (ARCHITECTURE §6), new migration. Provenance per run:
model ids, prompt hashes, persona file hashes, llm mode, seed. Persona numbers (π, size, emotions) leave the API
as `Measured` kind `model_prediction`, provenance `engineering_rule`, data origin `synthetic`.

## 9. API and screen (prototype quality, D-027)

`GET /ensemble/events`, `POST /ensemble/runs {event_id, state, mode, seed}`, `GET /ensemble/runs/{id}`.
Screen `/ensemble`: event chart up to as_of, state and mode pickers, 3 persona tiles (action, π bars, size, emotion
bars labelled "persona model", biases, rationale, status badge: ok / policy fallback / failed / timeout), the meta
panel, and the provenance line. Persona characters stay placeholders until PD.

## 10. Tests

Schema validation of persona YAML; π sums to 1 and matches each rule by hand for every state; forbidden actions
have π = 0; seeded determinism; as-of guard (no bar after as_of); fake LLM: valid output accepted, out-of-bounds
action / size / emotion / unknown evidence ref / invented number → retry → `policy_fallback`; timeout → `partial`;
meta numbers by hand; API round trip; e2e on `/ensemble` with axe. Real path: the FTX event in `policy_only`, and
in `policy_bounded_llm` once a key is in `.env`.

## 10a. Choices made while building (v0, recorded here)

- In a position with no specific rule firing: winning ≥ 0.5R → EXIT w, HOLD 1−w; otherwise HOLD ℓ, EXIT 1−ℓ.
- H5 (move stop away) applies only while losing; hopium's EXIT weight while losing is 0 (exits only on liquidation).
- Permitted actions exclude π = 0 (so the benchmark standing aside can have a single permitted action).
- `policy_only` draws from the full π (not only permitted actions), so audit distributions keep the tails.
- With 3 personas the emotion z-score cannot exceed 1.15, so the outlier rule (z > 1.5) never fires in VS-1; it
  becomes meaningful with 8 personas in P6.
- Disagreement is entropy normalised by log(n answering): 0 all agree, 1 all different.
- A brief or narration is checked by the numeric guard (each number must be a given value or its rounding; ISO dates
  and clock times are skipped) and, for narration, by a name check (no persona outside the run).

## 11. Open questions

A. Event for VS-1: FTX Nov 2022 (default), spot ETF Jan 2024, or a CPI print.
B. Live LLM run needs your Anthropic API key in `.env`; until then only `policy_only` and the fake client run.
