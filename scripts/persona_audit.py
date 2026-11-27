"""P6 persona audit on real candle windows (D-037). Writes docs/research/PERSONA_AUDIT.md.

    uv run python ../scripts/persona_audit.py [--windows 20] [--seeds 5] [--out FILE]

Scenarios: `pick_scenario` seeds 1..N (real Binance windows, 2023-2025) plus the three historical
events, each placed so that decision point 11 sees the event time. Behaviour is scripted, so the
report is labelled synthetic; only the prices are real.
"""

from __future__ import annotations

import argparse
import sys
from datetime import UTC, datetime
from pathlib import Path

from quorum import rules
from quorum.ensemble.audit import run_audit
from quorum.ensemble.audit_report import to_markdown
from quorum.ensemble.scenario import as_of_ms
from quorum.ensemble.schemas import list_events
from quorum.market.bars import INTERVAL_MS
from quorum.market.cache import load_bars
from quorum.sim.scenario import ScenarioSpec, pick_scenario

ROOT = Path(__file__).resolve().parents[1]
EVENT_DP = 10  # 0-based decision point whose last visible candle closes at the event time


def event_spec(ev_id: str, symbol: str, as_of: int) -> ScenarioSpec:
    step = INTERVAL_MS["15m"]
    last_open = as_of - step
    start = last_open - (rules.SIM_WARMUP_BARS - 1 + EVENT_DP * rules.SIM_DP_EVERY) * step
    return ScenarioSpec(scenario_id=ev_id, symbol=symbol, start_ms=start, seed=0)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--windows", type=int, default=20)
    ap.add_argument("--seeds", type=int, default=5)
    ap.add_argument("--out", type=Path, default=ROOT / "docs" / "research" / "PERSONA_AUDIT.md")
    a = ap.parse_args()
    specs = [pick_scenario(s) for s in range(1, a.windows + 1)]
    specs += [event_spec(e.id, e.symbol, as_of_ms(e)) for e in list_events()]
    windows = []
    for sp in specs:
        bars = load_bars(sp.symbol, sp.interval, sp.start_ms, sp.end_ms, market="futures")
        if len(bars) < sp.total_bars:
            sys.exit(f"{sp.scenario_id}: {len(bars)} of {sp.total_bars} candles")
        windows.append((sp, bars.slice(0, sp.total_bars)))
        print(f"window {sp.scenario_id}: {sp.total_bars} candles", flush=True)
    result = run_audit(windows, list(range(1, a.seeds + 1)))
    text = to_markdown(result, datetime.now(UTC), rules.RULES_VERSION)
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(text, encoding="utf-8", newline="\n")
    passed = sum(d.result == "pass" for d in result.direction)
    print(
        f"direction {passed}/{len(result.direction)} pass; "
        f"JS {'pass' if result.js_pass else 'FAIL'}; "
        f"classifier {result.accuracy:.1%} ({'pass' if result.classifier_pass else 'FAIL'})"
    )
    print(f"report -> {a.out}")


if __name__ == "__main__":
    main()
