# Quorum

**Shows traders which habits cost them money, and says when the data can't prove an edge.**

![Quorum's profile screen for a synthetic 60-trade history: the strongest pattern is re-entering after a loss, scored 0.98](docs/design/signoff-bplus/07-profile.jpg)

Upload a trade history, or trade in the replay simulator, and Quorum answers three questions:

| Question | What it checks |
|---|---|
| **Which habits show up?** | Re-entering right after a loss, sizing up on losing streaks, overtrading, holding losers, cutting winners early, ignoring stops |
| **Is there a real edge?** | Average result per trade with a 95% interval, drawdown, losing streaks, risk of ruin |
| **Would it pass a prop-firm evaluation?** | Replays the history against the rules, finds the first breach, and shows what came before it |

## What it found in the sample data

The sample is 60 synthetic trades that grow $10,000 to $10,241. The average trade makes **+0.31R**, where R is the amount risked.

That looks like an edge. The 95% interval runs from **−0.01 to +0.65**, which includes zero, so Quorum rates the evidence as **weak**. It also finds that 26 of the 60 trades were fast re-entries after a loss.

## How it works

1. **Import.** Any CSV or Excel export becomes one standard trade format. Bad rows are listed, not silently dropped.
2. **Measure.** 22 behaviors, 11 combined indices and 14 performance statistics, all in plain Python with no language model. ([behaviors](backend/src/quorum/engine/behavioral/features.py), [performance](backend/src/quorum/engine/systematic/metrics.py))
3. **Weigh the evidence.** Every result carries its sample size and an evidence rating, with bootstrap or Wilson intervals where they apply. If the data can't support a result, Quorum says what is missing. ([evidence.py](backend/src/quorum/engine/evidence.py))
4. **Compare.** Eight rule-based trader personas react to the same real market events, so you can see which one your trading resembles.

Python, pandas, NumPy, FastAPI and SQLAlchemy behind a React and TypeScript app. The backend has 493 tests.

## What it can't tell you yet

- **It hasn't been tested with real traders.** A study with participants is the next phase, along with the PDF report.
- **The evidence cut-offs are design choices**, not an industry standard. They are all listed in [`rules.py`](backend/src/quorum/rules.py).
- **The personas are hypotheses.** In their own audit, 15 of 25 direction checks pass, 6 fail and 4 can't be tested. The [audit](docs/research/PERSONA_AUDIT.md) and the [notes on the failures](docs/research/PERSONA_AUDIT_NOTES.md) are both here.
- **The language-model layer has never run live.** It is optional and has only been tested with a stand-in.
- **It is not a psychological assessment**, and it isn't affiliated with any prop firm.

Final Year Project, BS Business Analytics, FAST-NUCES Karachi. Built with Claude Code. The [decision log](docs/DECISIONS.md) records what was decided and why.

## Run the app

```
make setup     # backend (uv) + web (npm) + Playwright browser
make dev       # API on :8000, web on http://localhost:5173
```

If PowerShell says `make` is not recognised (a terminal opened before the tools were installed), run
`python scripts/dev.py` from the repo root instead, or open a new terminal.

Open http://localhost:5173 and pick a door: drop a CSV or .xlsx trade history (no file? use `data/synthetic/fixtures/revenge_n60_s7.csv`), or trade the replay simulator.
Windows: install `uv` with `pip install uv`, GNU make with `winget install ezwinports.make`, Node with `winget install OpenJS.NodeJS.LTS`.
Uploads and the local database stay in `data/private/` (gitignored).

## Run the engine from the command line

```
make setup
make test
cd backend
uv run python -m quorum.report path/to/your_export.csv --balance 10000
uv run python -m quorum.prop path/to/your_export.csv --preset two_step_standard --size 10000 --balance 10000
```

Prints a JSON report in which every number is a `Measured` object (value, unit, sample size, evidence
strength, and where they apply a confidence interval and the trades behind it). Supported exports: Binance USD-M futures trade history,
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
| [Build plan](docs/BUILD_PLAN.md) | Phases, what is done and what is next |
| [Decisions](docs/DECISIONS.md) | Locked decisions and open questions |
