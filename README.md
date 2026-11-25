# Quorum

Find the execution leaks in your trading. Upload a trade history (any platform) or trade in a replay
simulator, and get three answers:

- **Behavioral** — which patterns show up in your data: post-loss re-entry, size escalation, overtrading, loss holding, early exits, stop violations.
- **Systematic** — whether your results show an edge: expectancy, payoff, drawdown, risk of ruin, model consistency.
- **Prop check** — whether this history would pass common prop-style evaluation rules, and which behavior caused the breach.

A persona ensemble (8 behavioral personas, a scenario layer and a meta-agent) then reacts to real
historical market events, so you can see which pattern your behavior resembles and where you diverge
from a disciplined benchmark.

> Not a clinical or psychological assessment. Every number is traceable to the trades that produced it.

Academic context: Final Year Project, BS Business Analytics, FAST-NUCES Karachi (RMS).

## Status

Phases P1 (engine), P2 (prop evaluator) and P3 (API + web app) done; P4 (replay simulator) next. See [`docs/BUILD_PLAN.md`](docs/BUILD_PLAN.md).

## Run the app (P3)

```
make setup     # backend (uv) + web (npm) + Playwright browser
make dev       # API on :8000, web on http://localhost:5173
```

If PowerShell says `make` is not recognised (a terminal opened before the tools were installed), run
`python scripts/dev.py` from the repo root instead, or open a new terminal.

Open http://localhost:5173, drop a CSV or .xlsx trade history, and follow upload → preview → reveal → report → prop check.
Uploads and the local database stay in `data/private/` (gitignored).

## Run the engine from the command line

```
make setup
make test
cd backend
uv run python -m quorum.report path/to/your_export.csv --balance 10000
uv run python -m quorum.prop path/to/your_export.csv --preset two_step_standard --size 10000 --balance 10000
```

Prints a JSON report in which every number is a `Measured` object (value, unit, evidence strength,
confidence interval, the trades behind it). Supported exports: Binance USD-M futures trade history,
Bybit closed P&L, MT5 positions, or any CSV with canonical column names (see `docs/SCHEMA.md`).

## Docs

| Doc | What it defines |
|---|---|
| [PRD](docs/PRD.md) | Problem, users, scope, non-goals, success criteria |
| [Architecture](docs/ARCHITECTURE.md) | Modules, boundaries, repo layout, where LLMs are allowed |
| [Schema](docs/SCHEMA.md) | Canonical trade, decision events, `Measured`, CSV ingestion |
| [Metrics](docs/METRICS.md) | Behavioral features, indices, systematic metrics, evidence rules |
| [Prop rules](docs/PROP_RULES.md) | Rule presets, evaluator, breach attribution |
| [Personas](docs/PERSONAS.md) | 10-node ensemble, 8 personas, contracts, audit |
| [Design](docs/DESIGN.md) | Tokens, motion, sound/haptics, screens |
| [Decisions](docs/DECISIONS.md) | Locked decisions and open questions |
