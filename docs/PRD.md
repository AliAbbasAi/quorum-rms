# PRD — Quorum (RMS)

Version 2.0 · 2026-11-25 · Owner: Ali Abbas Haider · Status: approved scope (jury), restart of build

## 1. Problem

Retail traders lose money mostly through execution, not information: re-entering after losses,
sizing up under stress, overtrading, cutting winners, holding losers, ignoring stops. They rarely
know which of these they do, how often, or what it costs. Separately, many pay for prop-firm
evaluations without knowing whether their own history would ever pass the rules.

## 2. Product statement

Upload a trade history (any platform) or trade in a replay simulator. Get back:

1. **Behavioral profile** — which execution patterns appear in *your* data, with counts, evidence and strength.
2. **Systematic audit** — whether your results show an edge, and what your risk profile looks like.
3. **Prop check** — whether this history would pass common evaluation rule sets, and which behavior caused the breach.
4. **Persona ensemble** — eight behavioral personas react to the same market event; you see which one your behavior resembles and where you diverge from the disciplined benchmark.

## 3. Users

| User | Need | Mode |
|---|---|---|
| Active retail trader (crypto perps first) | "Why do I keep losing?" | Journal upload |
| Prop-challenge candidate | "Would I pass before I pay?" | Journal upload + prop check, later sim challenge |
| Learner without history | "How do I behave under pressure?" | Simulation |
| FYP jury / researcher | Defensible method, traceable outputs | Both + validation report |

## 4. Scope

### FYP core (jury-approved — must ship)

1. Ingestion: CSV from any platform via column mapping + presets; canonical trade schema
2. Behavioral feature engine + indices (deterministic, evidence-tracked)
3. Systematic metrics
4. Prop rule evaluator (config-driven)
5. Replay simulator: BTC/ETH, Binance historical candles, no look-ahead, captures intent at entry
6. Persona ensemble: scenario layer + 8 personas + meta-agent (10 nodes)
7. React product flow
8. PDF report
9. Validation: rule provenance table, historical event replay (FTX Nov 2022, spot ETF Jan 2024, one CPI print), face-validity study (10–15 participants)

### Startup track (after core, not graded)

- Paid prop-style practice challenges (~$3–4), live paper trading on Binance streams
- Accounts, payments, Discord, public hosting
- Gamification beyond the core flow

### Non-goals

- Live order execution on any exchange; holding user funds; cash prizes for passing challenges
- Clinical or psychological diagnosis of any kind
- Multi-asset terminal (stocks, forex, options) in the FYP
- Supervised "psychology classifier" without valid labels
- Using any prop firm's branding (logos, colours, trade dress), or implying affiliation; firm *names* may label practice profiles under D-022

## 5. Functional requirements (summary — detail in contract docs)

| ID | Requirement |
|---|---|
| FR-01 | Accept CSV; auto-detect known presets; otherwise guided column mapping; validate; show row-level errors |
| FR-02 | Produce canonical trades with per-field provenance (reported / derived / missing) |
| FR-03 | Compute behavioral features F01–F22 where data allows; return `not_computable` with reason otherwise |
| FR-04 | Compute systematic metrics S01–S14 |
| FR-05 | Evaluate history against selected prop preset; report pass/fail, breach event, linked behavior |
| FR-06 | Replay sessions on BTC/ETH with decision logging and intent capture |
| FR-07 | Run persona ensemble on a scenario; validated structured output; partial failure tolerated |
| FR-08 | Meta synthesis: deterministic aggregate + LLM narration with numeric guard |
| FR-09 | Export PDF report with limitations section |
| FR-10 | Every displayed number traceable to evidence (Measured + evidence drawer) |

## 6. Non-functional requirements

- Determinism: same input + same `rules_version` → identical metrics
- Reproducibility: seeds and versions stored on every run
- Report generation for 500 trades < 3 s excluding LLM calls
- Ensemble run (8 personas, one decision point) < 30 s; per-agent timeout 20 s
- Privacy: uploaded CSVs stored locally per user; participant study data anonymized
- Accessibility: keyboard navigable; motion respects `prefers-reduced-motion`

## 7. Success criteria

- End-to-end demo: upload → profile → prop check → ensemble → PDF, live, without manual fixes
- Persona audit: each persona's own simulated trades produce its predicted feature signature
- Face-validity study completed with real participants and reported honestly, whatever the result
- Engine test coverage ≥ 85% on `engine/`

## 8. Research questions

- RQ1: Can execution patterns associated with behavioral-finance constructs be measured reliably from ordinary trade histories, and which require simulation data?
- RQ2: Do rule-based personas produce distinguishable behavior on identical market events?
- RQ3: Do traders judge their behavioral profile as accurate (face validity)?
- RQ4 (exploratory): How often does a prop-rule breach coincide with a detected behavioral pattern in the preceding window?

## 9. Risks

| Risk | Mitigation |
|---|---|
| CSVs lack stops, equity, intent | Field provenance; features degrade to `not_computable`; sim mode fills the gap |
| Personas collapse into one prompt | Deterministic policy core; LLM bounded; persona audit tests |
| Small study sample | Report as face validity only; no generalization claims |
| Scope creep from startup ideas | Startup track gated behind P8 in BUILD_PLAN |
| Binance API rate limits / regional blocks | Cache candles; bulk fixtures from data.binance.vision; fixture-based tests |
