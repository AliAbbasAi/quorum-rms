# Claude Code — session prompts

Open a terminal in `C:\Users\User\OneDrive\Desktop\RMS quorum 1`, run `claude`, paste one prompt per session.

---

## Session 1 — P0: reset the repo to this doc set

```
Read CLAUDE.md and every file in docs/. Do not write any application code in this session.

Task: make GitHub repo AliAbbasAi/quorum-rms contain exactly this folder's P0 doc set on main.

1. This folder is not a git repo yet. Run: git init, then add the remote
   https://github.com/AliAbbasAi/quorum-rms.git and fetch it.
2. Report the latest commit hash on origin/main and list its files. Show me, then wait for "go".
3. After "go": create branch phase/p0-constitution from origin/main. Remove every old file
   (git rm), add all files from this folder, and fill the commit hash into D-001 in docs/DECISIONS.md.
4. Commit: "chore(p0): restart build — replace planning docs with P0 constitution".
5. Push the branch, open a PR to main with gh if it is installed (otherwise give me the compare URL).
6. Report: files removed, files added, commit hash, PR link. Then stop.
```

## Session 2 — P1: foundation + engine

```
Read CLAUDE.md, docs/BUILD_PLAN.md (P1 section), docs/SCHEMA.md and docs/METRICS.md.
Implement phase P1 only, on branch phase/p1-engine.

Before coding, give me: objective, file tree you will create, dependencies (justify each),
order of work, test plan. Wait for "go".

Work order:
  a) backend skeleton: uv project, ruff, mypy, pytest, Makefile targets setup/test/lint
  b) schemas: CanonicalSession, CanonicalTrade, DecisionEvent, Measured (+ the Measured-only test)
  c) engine/evidence.py: Wilson CI, seeded bootstrap, strength tiers
  d) scripts/generate_synthetic.py: seeded sessions with injectable patterns (revenge, escalation, loss-holding, overtrading, clean)
  e) ingestion: generic mapping + presets binance_futures_trade_history, bybit_closed_pnl, mt5_history
  f) engine/behavioral: F01–F12, F15, F18 + indices
  g) engine/systematic: S01–S14
  h) CLI: python -m quorum.report <csv> [--preset] [--balance]

Commit after each letter. Every feature needs: hand-computed fixture test, injected-pattern test,
insufficient-data test. Run make test and make lint at the end and paste the real output.
I will put my own export in data/private/ for the final smoke test. Stop after P1.
```

## Later sessions

Use the same shape for P2–P7: "Read CLAUDE.md + the phase section + relevant contract doc. Plan, wait for go, implement on phase branch, commit per step, run tests, report, stop."
