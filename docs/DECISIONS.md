# Decisions log

Format: ID · date · decision · why. Locked unless a later entry supersedes it.

## Locked

| ID | Date | Decision | Why |
|---|---|---|---|
| D-001 | 2026-11-25 | Restart the build in `quorum-rms`; old planning docs removed from `main`, kept in git history (last pre-restart commit: `f5c5dfef51d97570b40fa24ec5a084c8a1e29c3e`) | Previous attempt produced 215 KB of plans and no code across too many tools |
| D-002 | 2026-11-25 | Claude Code is the only builder; planning happens in docs committed to the repo | Inconsistency came from relaying code across tools |
| D-003 | 2026-11-25 | Three lenses over one canonical schema: behavioral, systematic, prop check | Unifies the "neuroscience" and "systematic" ideas and the prop idea |
| D-004 | 2026-11-25 | 10-node ensemble (scenario + 8 personas + meta) and validation study are mandatory | Jury approved them |
| D-005 | 2026-11-25 | Personas are the explanation layer on top of deterministic metrics, built after the engine | Metrics must exist before anything can explain them |
| D-006 | 2026-11-25 | CSV from any platform via presets + generic column mapping | Users come from many venues |
| D-007 | 2026-11-25 | Simulator market data from Binance public endpoints (no key), cached; BTC/ETH for FYP | Free, deep history, matches crypto-perp focus |
| D-008 | 2026-11-25 | Journal symbols are free strings; sim restricted to BTCUSDT/ETHUSDT | Generic import, bounded sim |
| D-009 | 2026-11-25 | `Measured` wrapper for every user-facing number; LLMs never originate numbers | Traceability, jury defensibility |
| D-010 | 2026-11-25 | Name: "behavioral persona ensemble", not swarm, until round-2 interaction exists | Accuracy of claims |
| D-011 | 2026-11-25 | Engine first, then one UI flow at final quality; design system defined in P0 | Avoid bolted-on UI; avoid building ten 60% screens |
| D-012 | 2026-11-25 | Gamification rewards rule adherence, never activity | Rewarding activity would reinforce overtrading |
| D-013 | 2026-11-25 | Prop presets are generic; no firm names or branding; no cash prizes | Trademark and contest/prize legal exposure |
| D-014 | 2026-11-25 | SQLite dev, Postgres deploy; Docker only at deploy | Proportional infrastructure |
| D-015 | 2026-11-25 | ML ladder T0→T3; no supervised psychology classifier without valid labels | Research integrity |

## Open — need Ali's decision

| ID | Question | Default if undecided |
|---|---|---|
| U-01 | **Jury-approved plan says "trained classifier" for the Diagnosis Engine.** No labeled data exists. Reframe as: deterministic indices (T0) + synthetic parameter recovery (T1) + clustering if enough participants (T2)? Must be raised with the supervisor before mid-defense | Reframe; Ali confirms with supervisor |
| U-02 | Display font beyond DM Sans/DM Mono for headline moments? | DM Sans/DM Mono only |
| U-03 | Commit Ali's real CSV (anonymized) as a fixture? | No — keep locally under `data/private/` (gitignored) |
| U-04 | Face-validity study: ethics/consent requirements at FAST-NUCES | Use a written consent form + anonymized storage |
| U-05 | Teammates' roles (who owns validation study, who owns frontend QA) | Ali owns all until assigned |
| U-06 | Exact prop preset values verified against current public rule pages | Starter values in PROP_RULES.md, marked unverified |
