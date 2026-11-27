# ENSEMBLE_SPEC_P6 — full ensemble, persona audit, comparator

Status: **Approved 2026-11-27 (D-037): real windows for the audit (option A), other defaults kept.** Builds on `ENSEMBLE_SPEC.md` (P5, D-036). Items marked
**[assumption]** are v0 choices, written here so the audit can test them. **[verify]** = a fact to check before it is
shown or cited.

BUILD_PLAN P6 scope: remaining 5 personas; FTX Nov 2022, spot ETF Jan 2024, one CPI print as scenarios; persona audit
suite (PERSONAS.md §7); comparator (user vs personas). DoD: audit report generated from code; all 8 personas pass
their direction tests, or failures are documented honestly.

Proposed order, one commit set each: **P6a** personas + events + 8-tile screen → **P6b** audit → **P6c** comparator.

## 1. Five more personas (parameters from PERSONAS.md §3; rules [assumption])

| Persona | Rules (weights before normalising) |
|---|---|
| `hyper_scalper` | X1 flat: P(enter) = r (0.95) whenever setup_quality ≥ 0.2, split 80/20 with the move. X2 in profit (any) → EXIT w (0.7), HOLD 1−w. X3 losing < 1R → HOLD 0.5, EXIT 0.5. Size ×[1.0, 1.4] after a loss (m_L 1.2). |
| `momentum_chaser` | C1 flat and \|4h move\| ≥ 2 ATR → enter with the move c (0.9), stand aside 1−c; otherwise ordinary gate s = 0.2. C2 in profit → ADD 0.4, HOLD 0.6 (pyramids winners, m_W 1.4). C3 a sharp move against the position (≥ 2 ATR over 4h) → EXIT 0.6 (panic exit), HOLD 0.4. |
| `hesitant_perfectionist` | P1 flat: enters only at setup_quality 1.0, and even then stands aside with p = h (0.85) → enter 0.15. P2 in profit ≥ 0.5R → EXIT w (0.4). P3 losing → EXIT d (0.8), HOLD 0.2 (respects stops). |
| `post_drawdown_cautious` | Q1 in drawdown (new state below) → stand aside 0.7, size ×[1−q, 1−q+0.2] = ×[0.3, 0.5]. Q2 in profit → EXIT w (0.8) early. Q3 otherwise like the benchmark with s = 0.8. |
| `narrative_maxi` | N1 flat: enters long on conviction k (0.95) × r, whatever the trend. N2 losing → HOLD ℓ (0.85), ADD a (0.85), MOVE_STOP_AWAY 1−d (0.85), no EXIT. N3 in profit → HOLD 0.8. Known limit (PERSONAS.md): not separable from Hopium Holder without thesis data. |

New persona state `flat_in_drawdown`: flat, 3 losses in a row, account 10% below its peak. All 8 personas get
rules for all 6 states; the P5 tests (π sums to 1, forbidden actions 0, bounds) run for every persona.

## 2. Two more historical events [verify]

| id | Label | as_of (UTC) | Why this time |
|---|---|---|---|
| `spot_etf_2024_01` | US spot bitcoin ETFs start trading, Jan 2024 | 2024-01-11 16:00 | 90 min after the first US session opened |
| `cpi_2022_11` | US CPI release, Nov 2022 | 2022-11-10 14:00 | 30 min after the 13:30 UTC release |

Both dates are from memory and must be checked against a primary source (SEC / exchange notices; BLS release
calendar) before the jury sees them. As with FTX, only label and time are hand-written; every number comes from
candles closed by as_of.

## 3. Persona audit (PERSONAS.md §7, no LLM)

**Play:** each persona plays the guided simulator in `policy_only` (the same engine humans use): its π is computed
at every decision point from the simulator's own state and market context, one action is drawn (seeded), and
mapped to a simulator decision [assumption]: size % of equity = 50 × size multiplier rounded to {25, 50, 100, 200,
400}; a stop is set with probability d at 1.5 ATR (the benchmark always), target 2R for the benchmark only;
MOVE_STOP_AWAY = move the stop 1 ATR further away. R for open positions = distance to the stop (1 ATR when none).

**Scenarios [assumption, deviation]:** PERSONAS.md says ≥ 20 *synthetic* + 3 historical. I propose **20 seeded real
windows** (`pick_scenario` seeds 1-20, 2023-2025, from the local candle cache) + the 3 events, because generated
price paths would test the personas on markets that never existed. If you prefer synthetic paths, the generator is
a seeded regime-switching random walk; say so and I switch. Each scenario × 5 seeds = 115 sessions per persona,
920 in all. Every audit output is `data_origin = "synthetic"` (scripted behavior, real prices).

**Profile:** each persona's 115 sessions are pooled into one session (each session shifted one day after the
previous, so no re-entry can cross a boundary) and run through the **same report engine** as a human upload.

**Pass criteria [assumption]:**
1. *Direction:* each persona's defining indices (PERSONAS.md §2) are higher than the benchmark's; for the
   benchmark, its risk indices are the lowest of all 8 and patience the highest. An index that is not computable
   counts as "not testable", reported, not passed.
2. *Distinctness:* Jensen-Shannon divergence of the action distribution (per persona state bucket, pooled) above
   0.05 nats for every one of the 28 pairs.
3. *Identifiability:* a nearest-centroid classifier on per-session features (action shares per state bucket, mean
   size, stop use) recovers the persona with accuracy ≥ 25% (2× chance), leave-one-scenario-out. numpy only, no new
   dependency.

Output: `scripts/persona_audit.py` writes `docs/research/PERSONA_AUDIT.md` (generated, with the seed list and file
hashes). Failures are reported as failures; parameters are not tuned to pass in the same commit.

## 4. Comparator (you vs personas)

- **Uploaded history:** archetype similarity per METRICS.md §5 (equal-weight mean of each persona's defining
  indices; shown only if the session gate passes, coverage ≥ 0.6 and ≥ 2 defining indices ≥ Moderate; `primary` if
  the margin over the runner-up is ≥ 0.15, else `mixed`; Hopium vs Narrative top-two → "loss-holding pattern").
- **Simulator session:** state-conditioned policy fit — at each of your decision points, the probability each
  persona's π gives your actual action; similarity = mean of those probabilities, with the session gate of METRICS.md
  §1 (≥ 30 scored decisions over ≥ 3 scenarios).
- Both are `Measured` (kind `score`), wording "your decisions resemble …", never a label of the person.
- Screen: a "You vs personas" panel on the report, and the ensemble screen shows 8 tiles plus the benchmark marker.

## 5. Tests

All P5 policy tests for 8 personas × 6 states; rules by hand for each new persona; event as-of guard for the two new
events; audit on a small fixture run (2 scenarios × 2 seeds) end to end; comparator by hand on a constructed
session; similarity hidden when the gate fails; e2e on `/ensemble` with 8 tiles and axe.

## 5a. Built in P6a (choices made while building)

- Forbidden actions: Narrative Maxi never shorts (its thesis is fixed long); Hesitant Perfectionist and Post-Drawdown
  Cautious never add or move a stop away (high stop discipline d).
- Momentum Chaser's C3 (panic exit) uses the scenario's 4h move ≤ −2 ATR, since its positions in the fixed states are
  long; the audit will use the actual position side.
- Drawdown raises the persona-model fear baseline by 0.2 × q × (drawdown / 20%), so only personas with q > 0 react.

## 5b. P6b built

Audit as specified; events enter the audit as windows whose decision point 11 sees the event time. First run and its
reading: `docs/research/PERSONA_AUDIT.md` (generated) and `PERSONA_AUDIT_NOTES.md` (hand-written).

## 5c. P6c built (D-039)

`ensemble/comparator.py`: `GET /api/sessions/{id}/compare` (archetype similarity from the session's report) and
`GET /api/ensemble/compare/simulator[?account_id]` (policy fit pooled over finished simulator sessions); a
"You vs personas" section on the report screen. Checks on known generators: synthetic histories escalation -> Revenge
Trader, loss holding -> Hopium Holder (primary), clean -> none stands out; simulator sessions played by each of the 8
personas are fitted best by that persona. Ali's workbook is declined (no trade dates). The dev database's pooled
simulator sessions (271 decisions, 8 windows) read "several patterns about equally" — those sessions include the
builder's own test play, so they are not a reading of Ali.

## 6. Open questions

A. Audit scenarios: 20 seeded real windows (recommended) or synthetic price paths (PERSONAS.md wording)?
B. Confirm or change the ETF and CPI times.
C. Pass thresholds (JS 0.05, classifier ≥ 25%) are my proposal; there is no literature value to copy.
