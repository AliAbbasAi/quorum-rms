# Architecture

## 1. System overview

```
           ┌──────────────── INPUTS ────────────────┐
           │ CSV (any platform)    Replay simulator │
           │   └ preset/mapping      └ decisions +  │
           │                           intent       │
           └───────────┬────────────────┬───────────┘
                       ▼                ▼
              ingestion/adapters   sim/session
                       └──────┬─────────┘
                              ▼
                    CanonicalSession (SCHEMA.md)
                              │
          ┌───────────────────┼────────────────────┐
          ▼                   ▼                    ▼
   engine/behavioral   engine/systematic    engine/prop
   (F-features, indices) (S-metrics)        (rule replay)
          └───────────────────┼────────────────────┘
                              ▼
                     Report (Measured[])  ──► PDF
                              │
                              ▼
                 ensemble/ (10-node graph, P5+)
      scenario layer → 8 personas (parallel) → validator → meta
                              │
                              ▼
                       API (FastAPI) ──► web (React)
```

## 2. Module boundaries

| Module | Owns | Must not |
|---|---|---|
| `ingestion` | CSV parsing, presets, column mapping, validation, canonicalization | Compute features |
| `engine.behavioral` | F01–F22, indices, evidence tiers | Call LLMs, touch DB |
| `engine.systematic` | S01–S14, Monte Carlo | Call LLMs, touch DB |
| `engine.prop` | Rule presets, timeline replay, breach attribution | Call LLMs |
| `market` | Binance candles fetch/cache, as-of snapshots | Expose future bars |
| `sim` | Replay sessions, decision logging, fills | Compute profiles |
| `ensemble` | Personas, policy engine, LLM calls, meta aggregate + narration | Produce user-facing numbers from LLM text |
| `api` | HTTP, persistence orchestration | Business logic |
| `report` | PDF rendering | Compute metrics |

`engine/*` is pure: input `CanonicalSession` (+ config), output Pydantic models. 100% unit-testable without DB or network.

## 3. Repository layout

```
quorum-rms/
├── CLAUDE.md  README.md  Makefile  .gitignore  .env.example
├── docs/                 PRD, ARCHITECTURE, SCHEMA, METRICS, PROP_RULES, PERSONAS, DESIGN, BUILD_PLAN, DECISIONS
├── backend/
│   ├── pyproject.toml
│   ├── src/quorum/
│   │   ├── schemas/      canonical.py, measured.py, report.py, ensemble.py
│   │   ├── ingestion/    presets/, mapping.py, validate.py, canonicalize.py
│   │   ├── engine/       behavioral/, systematic/, prop/, evidence.py
│   │   ├── market/       binance.py, cache.py, snapshot.py
│   │   ├── sim/          session.py, fills.py, scenarios/
│   │   ├── ensemble/     personas/*.yaml, policy.py, agents.py, graph.py, meta.py, guards.py
│   │   ├── report/       pdf.py, templates/
│   │   ├── db/           models.py, migrations/
│   │   └── api/          main.py, routes/
│   └── tests/            unit/, integration/, fixtures/
├── web/                  Vite React TS app (see DESIGN.md)
├── data/
│   ├── samples/          real anonymized sample CSVs (committed only with consent)
│   ├── synthetic/        seeded generator outputs (gitignored except small fixtures)
│   └── market/           cached candles (gitignored)
├── research/             provenance table, validation protocol, study materials
└── scripts/              generate_synthetic.py, fetch_candles.py
```

## 4. Where LLMs appear (only here)

1. Scenario brief text (≤120 words) from deterministic facts — numeric guard, template fallback
2. Persona choice among permitted actions + bounded emotion deltas + rationale — validator, policy fallback
3. Meta narration of deterministic aggregate — numeric/entity guard, template fallback

Every LLM call records model id, prompt hash, latency, status. Tests use a fake LLM client.

## 5. Market data

- Historical: Binance public klines (`/api/v3/klines` spot, `/fapi/v1/klines` USDⓈ-M futures), no key.
  Bulk event windows from `data.binance.vision` saved as parquet fixtures with SHA-256 recorded.
- Live (startup track): Binance WebSocket kline streams.
- As-of guard: `snapshot(as_of)` returns only bars with `close_time ≤ as_of`; a test asserts no future leakage.

## 6. Persistence (minimal)

Tables: `users`, `uploads`, `sessions`, `trades`, `decision_events`, `reports`, `market_events`,
`simulation_runs`, `agent_reactions`, `study_responses`. JSON columns for versioned payloads.
Reports are immutable; recomputation creates a new row with a new `rules_version`.
