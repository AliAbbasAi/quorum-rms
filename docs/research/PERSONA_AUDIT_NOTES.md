# Persona audit — reading the results (hand-written, 2026-11-27)

Companion to the generated audit reports. Run 1 (`PERSONA_AUDIT_run1_rules-2026.11.1.md`, first full run: 23 real windows × 5 seeds × 8 personas = 920
sessions, 2 min 16 s). Behaviour is scripted (`data_origin = synthetic`); these notes interpret the personas as
constructs and say where the **measurement** rather than the persona is the problem. Nothing was tuned after the
run; parameters are unchanged from D-037.

## Results

| Check (D-037 threshold) | Result |
|---|---|
| Identifiability: nearest-centroid ≥ 25% | **Pass, 85.1%** (chance 12.5%) |
| Distinctness: JS ≥ 0.05 nats for all 28 pairs | **Fail on 1 pair**: Hopium Holder vs Narrative Maxi 0.025; the other 27 pairs 0.066-0.271 |
| Direction: defining metric above the benchmark | **12 pass, 7 fail, 6 not testable** |

## What the failures mean

1. **Hopium Holder ≈ Narrative Maxi (distinctness).** PERSONAS.md predicted this ("not separable from Hopium
   without thesis data"): both hold, add and widen stops when losing. The audit confirms the limitation rather than
   revealing a bug. The classifier still separates them 105/115 and 93/115, by entry behaviour (Narrative never
   shorts). Options: merge them for the study, or give Narrative Maxi a thesis input.
2. **Cautious cluster.** Stable Professional, Hesitant Perfectionist and Post-Drawdown Cautious all stand aside in
   94-96% of flat decision points, so most confusion in the classifier is among these three. They differ mainly in
   rare events (exits in profit: 0.04 / 0.65 / 0.77).
3. **Overtrading index does not measure trade frequency (measurement).** The Hyper Scalper made 1,792 trades
   against the benchmark's 207 yet scores lower. The index has three inputs (`rules.py`): F06 burstiness (relative
   to the trader's own median day), F07 fee drag (fees ÷ gross profit) and `sim.action_rate_gap`, which **no code
   computes** — so in the simulator it is fee drag and burstiness only, and fee drag depends on profitability, not
   on how often one trades.
4. **Stop discipline is not measurable for the personas that need it (measurement).** F10 implements only the
   journal definition (losses beyond the planned stop, needs stops on most trades). METRICS.md also defines a
   **simulator variant (share of decisions with no stop; stop-widening events per 10 positions) that is not
   implemented**. Result: Revenge Trader and Hopium Holder, which rarely set stops, are "not testable".
5. **Saturating indices (measurement).** Hesitation maps F14 skip share 0.1 → 0, 0.6 → 1. The benchmark skips
   82% of valid setups by design (selective, r = 0.2) and the Hesitant Perfectionist 87%: the raw values differ in
   the predicted direction but both indices are 1.0, so the check fails. Patience saturates the same way.
6. **Holding to a stop counts as loss holding (definition).** The benchmark holds losing positions until its stop
   (95% HOLD), so F19's adverse hold rate is 1.0 and its loss-holding index 0.33 — higher than several personas that
   cut losses early. F19 cannot tell disciplined stop-holding from hoping.
7. **Not enough events.** Post-drawdown caution needs entries made in a > 10% drawdown of the pooled account; the
   cautious persona almost never reaches one, so its defining index is not testable.

## Conflicts found (resolved by D-038, see Run 2 below)

- **C1. F10 simulator variant** (METRICS.md §2) is specified but not implemented.
- **C2. `sim.action_rate_gap`** (overtrading input, `rules.py`) is specified but not implemented; METRICS.md's F06
  simulator variant ("risk-on action rate chop vs trend") likewise.

Both affect human simulator reports too, not only the audit. Fixing them is an engine change (P1/P4 code, new
`rules_version`), so it should be its own step, after which the audit is re-run unchanged and both runs are kept.

## Not changed

Persona parameters, thresholds and anchors are as approved. Re-running with tuned values to make checks pass would
turn the audit into a fit; any change goes through DECISIONS.md and is reported next to this first run.

## Run 2 (rules-2026.11.2, after fixing C1 and C2 — D-038)

Same windows, seeds and persona files; only the two simulator metrics changed. Report: `PERSONA_AUDIT.md`.

| | Run 1 | Run 2 |
|---|---|---|
| Direction | 12 pass / 7 fail / 6 not testable | **15 pass / 6 fail / 4 not testable** |
| Overtrading, Hyper Scalper vs benchmark | 0.262 vs 0.518 (fail) | **0.343 vs 0.071 (pass)**; the scalper is now the highest of all 8 |
| Stop discipline, Revenge / Hopium vs benchmark | not testable | **0.333 / 0.610 vs 0.000 (pass)** |
| Distinctness / identifiability | 1 pair below / 85.1% | unchanged (they read decisions, not metrics) |

Still failing, all explained above: hesitation and patience saturate (5); F19 and loss holding count the benchmark's
holding to its stop (6); the benchmark's overtrading 0.071 is not the lowest because Hopium Holder (0.022) and
Narrative Maxi (0.007) rarely enter at all; its revenge tendency 0.019 vs the Hesitant Perfectionist's 0.000.
Bug found while building D-038 and fixed: when chop or trend had too few decision points, the shared
difference-of-shares helper dropped the action-rate gap component.
