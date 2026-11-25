# Persona ensemble

## 1. Graph (10 nodes — jury-approved)

| # | Node | Nature |
|---|---|---|
| 1 | `scenario_layer` | Deterministic facts from `market.snapshot(as_of)`; optional LLM brief (≤120 words, numeric guard, template fallback) |
| 2–9 | 8 persona nodes | Parallel. Deterministic policy core + bounded LLM |
| 10 | `meta_agent` | Deterministic aggregate + comparator, then LLM narration with guard |

Validator, aggregator and comparator are functions inside nodes, not extra agents. A failed agent is recorded as failed; run completes as `partial`. Naming: "behavioral persona ensemble" (not "swarm") until a round-2 interaction experiment exists.

## 2. Personas

Personas are **hypothesized behavioral patterns**, not people types. A trader gets similarity scores to each, never exclusive membership. Skill and history are covariates, not archetypes.

| slug | Display | Pattern | Defining indices | Literature anchor (verify before citing) |
|---|---|---|---|---|
| `revenge_trader` | Revenge Trader | Fast, bigger, same-direction re-entry after losses | revenge_tendency, risk_escalation, stop_discipline_deficit | Thaler & Johnson 1990; Kahneman & Tversky 1979 |
| `hopium_holder` | Hopium Holder | Holds and averages down losers, cuts winners | loss_holding, F12, stop_discipline_deficit, F19 | Shefrin & Statman 1985; Odean 1998; Arkes & Blumer 1985 |
| `stable_professional` | Stable Professional (benchmark) | Fixed risk, stops always, selective | low risk indices, high patience | Reference policy (normative control) |
| `hyper_scalper` | Hyper Scalper | Overtrading, fee drag | overtrading, F07 | Barber & Odean 2000; Grinblatt & Keloharju 2009 |
| `momentum_chaser` | Momentum Chaser | Enters after extended moves | chasing, F20 | Greenwood & Shleifer 2014; Barber & Odean 2008 |
| `hesitant_perfectionist` | Hesitant Perfectionist | Skips/delays valid setups | hesitation, patience | Schwartz et al. 2002; Loomes & Sugden 1982 |
| `post_drawdown_cautious` | Post-Drawdown Cautious | Shrinks size, exits early after drawdown | post_drawdown_caution, early_exit | Thaler & Johnson 1990; Malmendier & Nagel 2011 |
| `narrative_maxi` | Narrative Maxi | Holds/adds against price on conviction | loss_holding, F12 | Nickerson 1998 — not separable from Hopium without thesis data |

## 3. Parameter vector (v0 priors — uncalibrated assumptions)

λ loss aversion · m_L / m_W size multiplier after loss / win · u re-entry urgency · s selectivity (min setup quality) ·
c chasing · h hesitation · ℓ loss holding · w winner cutting · d stop discipline · a average-down · r activity · k conviction · q post-drawdown discount

| Persona | λ | m_L | m_W | u | s | c | h | ℓ | w | d | a | r | k | q |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| revenge_trader | 3.0 | 2.0 | 1.0 | .85 | .3 | .5 | .05 | .5 | .2 | .3 | .4 | .7 | .4 | 0 |
| stable_professional | 1.5 | .8 | 1.0 | .1 | .9 | .1 | .15 | .05 | .1 | .95 | 0 | .2 | .2 | .3 |
| hopium_holder | 3.5 | 1.0 | .9 | .2 | .4 | .2 | .2 | .9 | .6 | .05 | .8 | .2 | .8 | 0 |
| momentum_chaser | 2.5 | 1.2 | 1.4 | .4 | .2 | .9 | 0 | .6 | .5 | .2 | .5 | .5 | .3 | 0 |
| hesitant_perfectionist | 2.5 | .8 | .9 | .05 | .98 | .05 | .85 | .2 | .4 | .8 | 0 | .1 | .3 | .2 |
| post_drawdown_cautious | 3.5 | .5 | .7 | .05 | .8 | .1 | .6 | .1 | .8 | .9 | 0 | .15 | .2 | .7 |
| narrative_maxi | 2.0 | 1.3 | 1.1 | .2 | .5 | .2 | .1 | .85 | .2 | .15 | .85 | .2 | .95 | 0 |
| hyper_scalper | 2.0 | 1.2 | 1.1 | .7 | .2 | .6 | 0 | .3 | .7 | .6 | .2 | .95 | .1 | 0 |

Each persona = one YAML file `ensemble/personas/<slug>.yaml`: slug, version, parameters, `decision_rules[{id, applies_when, effect, refs}]`, forbidden actions, size bounds, bias whitelist, literature refs, prompt template id, known limitations. File hash recorded per run.

### First three (VS-1) decision rules

**revenge_trader** — R1 flat & last loss within 4 steps → enter, same direction p≈0.7, size ×[1.6, 2.5]. R2 ≥2 consecutive losses → size ×1.25 per extra loss, cap 3×. R3 underwater ≥1R → HOLD/ADD/MOVE_STOP-away propensity rises with (1−d). R4 acts on setup_quality ≥ 0.3.

**stable_professional** — S1 enter only if setup_quality ≥ 0.9. S2 size = fixed risk ÷ stop distance; stop always set. S3 after 3 losses size ×0.5 and stand aside N steps. S4 exits at stop/target only; no widening; no adding to losers. S5 high-volatility regime → stand aside.

**hopium_holder** — H1 losing position → HOLD p=ℓ; exit only on liquidation. H2 underwater ≥1R and deepening → ADD p=a up to leverage cap. H3 winning ≥0.5R → EXIT p=w. H4 flat → buys dips after declines. H5 moves existing stop away p=1−d.

## 4. Policy-bounded LLM

Deterministic policy computes π(a|s). The LLM may only: (1) choose among permitted actions (π ≥ 0.15, at least top 2); (2) pick size within bounds; (3) shift each emotion dimension ±0.15 from a deterministic baseline; (4) choose biases from the whitelist; (5) write a rationale. Violation → one retry → deterministic choice, stamped `policy_fallback`. Modes: `policy_only` (tests, audit) and `policy_bounded_llm` (demo). The ablation between them is a reported result.

## 5. Contracts

`AgentInput`: run_id, agent_key, persona_version, round=1, time_step, scenario{facts[], brief_text?}, state, prior_state?, policy_output{permitted_actions, π, size_bounds, baseline_emotions}, social_signal=null, seed.

`AgentOutput`: action, size_multiplier, stop_atr_mult?, emotional_state{fear, greed, stress, confidence, regret, hope} ∈ [0,1], active_biases[], rationale, evidence_refs[] (must exist in facts), uncertainty, llm_status ∈ {ok, rejected, not_used}, policy_trace{rules_fired[], π}, override_flags[].

Emotional state is a **model variable of the persona**, never a measurement of the user.

`SimulationResult`: status, scenario, reactions[{agent_key, status ∈ ok|policy_fallback|failed|timeout|invalid, output?, error?, attempts}], aggregate, comparator?, meta{consensus[], disagreements[], divergence[], summary_text}, coverage = n_ok/8, provenance{model_ids, prompt_hashes, persona_hashes, llm_mode}.

## 6. Meta aggregate (deterministic)

Action distribution · size multiplier mean/median/IQR · emotion means/SD · disagreement = normalized Shannon entropy of actions · polarization = risk-on vs risk-off share · outlier personas (action ≠ mode and emotion z > 1.5) · comparator: user's closest persona by archetype similarity (journal) or state-conditioned policy fit (sim).

## 7. Persona audit (construct validity, no LLM)

Run each persona in `policy_only` through ≥20 synthetic + 3 historical scenarios × 5 seeds; profile its trades with the **same engine used for humans**. Pass if: each persona's defining indices move in the predicted direction; pairwise JS divergence above threshold for all 28 pairs; a simple classifier recovers persona identity from structured outputs well above 12.5% chance (cross-validated by scenario).
