"""Scenario layer (node 1, ENSEMBLE_SPEC §2): deterministic facts from candles closed by `as_of`,
plus an optional LLM brief that may only repeat those facts."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Literal

import numpy as np

from quorum.engine.evidence import MeasuredFactory
from quorum.ensemble.guards import numeric_guard
from quorum.ensemble.llm import LLMClient, LLMError, run_call
from quorum.ensemble.policy import MarketView
from quorum.ensemble.schemas import CallRecord, EventSpec, Fact, Scenario
from quorum.market.bars import Bars
from quorum.market.snapshot import snapshot_hash, visible
from quorum.sim.scenario import build_context

BARS_1H, BARS_4H, BARS_24H = 4, 16, 96  # 15-minute bars
MIN_BARS = 200  # indicator warm-up (EMA 50 + slope) plus a day
BRIEF_MAX_WORDS = 120
TREND = {1: "up", -1: "down", 0: "none"}


def as_of_ms(event: EventSpec) -> int:
    d = datetime.fromisoformat(event.as_of.replace("Z", "+00:00")).astimezone(UTC)
    return int(d.timestamp() * 1000)


def _pct(a: float, b: float) -> float:
    return round((a / b - 1.0) * 100.0, 2)


def compute_facts(bars: Bars, as_of: int) -> tuple[list[Fact], MarketView, str]:
    """Facts at `as_of` from bars with close_time <= as_of only (ARCHITECTURE §5)."""
    seen = visible(bars, as_of)
    n = len(seen)
    if n < MIN_BARS:
        raise ValueError(f"need at least {MIN_BARS} closed candles before the event, got {n}")
    ctx = build_context(seen)
    c, h, v = seen.close, seen.high, seen.volume
    i = n - 1
    atr = float(ctx.atr[i])
    sq_raw = float(ctx.setup_quality[i])
    sq = sq_raw if np.isfinite(sq_raw) else 0.0
    trend = int(ctx.trend[i])
    sums = np.convolve(v, np.ones(BARS_4H), mode="valid")
    f = MeasuredFactory("real")

    def num(fid: str, label: str, value: float, unit: str, used: int) -> Fact:
        m = f.observed(round(value, 4), unit, n_obs=used, refs=[f"bars:{used}"])
        return Fact(id=fid, label=label, value=m)

    facts = [
        num("px", "Last price", float(c[i]), "USDT", 1),
        num("ret_1h", "Change over 1h", _pct(c[i], c[i - BARS_1H]), "%", BARS_1H + 1),
        num("ret_4h", "Change over 4h", _pct(c[i], c[i - BARS_4H]), "%", BARS_4H + 1),
        num("ret_24h", "Change over 24h", _pct(c[i], c[i - BARS_24H]), "%", BARS_24H + 1),
        num(
            "move_atr_4h",
            "4h move in ATR",
            round((c[i] - c[i - BARS_4H]) / atr, 2),
            "ATR",
            BARS_4H + 1,
        ),
        num("atr_pct", "ATR(14) as % of price", round(atr / c[i] * 100, 2), "%", 15),
        num(
            "off_24h_high",
            "Below the 24h high",
            round((float(h[-BARS_24H:].max()) - c[i]) / float(h[-BARS_24H:].max()) * 100, 2),
            "%",
            BARS_24H,
        ),
        num(
            "vol_ratio",
            "4h volume vs the window's median 4h volume",
            round(float(sums[-1]) / float(np.median(sums)), 2),
            "ratio",
            n,
        ),
        num("setup_quality", "Setup quality (simulator rule)", sq, "score 0-1", n),
        Fact(id="trend", label="Trend (EMA 50 slope)", text=TREND[trend]),
        Fact(id="vol_regime", label="Volatility regime", text=ctx.vol_regime[i]),
    ]
    by = {x.id: x for x in facts}

    def val(fid: str) -> float:
        m = by[fid].value
        assert m is not None and m.value is not None
        return m.value

    mv = MarketView(
        setup_quality=sq,
        trend=trend,
        ret_4h=val("ret_4h"),
        ret_24h=val("ret_24h"),
        vol_regime=ctx.vol_regime[i],
        move_atr_4h=val("move_atr_4h"),
    )
    return facts, mv, snapshot_hash(seen)


def fact_line(x: Fact) -> str:
    if x.text is not None:
        return f"- {x.id}: {x.label} = {x.text}"
    assert x.value is not None
    shown = "unknown" if x.value.value is None else f"{x.value.value:g} {x.value.unit}"
    return f"- {x.id}: {x.label} = {shown}"


def fact_numbers(facts: list[Fact]) -> list[float]:
    return [x.value.value for x in facts if x.value is not None and x.value.value is not None]


def template_brief(event: EventSpec, facts: list[Fact]) -> str:
    by = {x.id: x for x in facts}

    def g(fid: str) -> str:
        x = by[fid]
        if x.text is not None:
            return x.text
        assert x.value is not None and x.value.value is not None
        return f"{x.value.value:g}"

    return (
        f"{event.label}. {event.symbol} at {g('px')} USDT: {g('ret_1h')}% over 1h, "
        f"{g('ret_4h')}% over 4h, {g('ret_24h')}% over 24h, "
        f"{g('off_24h_high')}% below the 24h high. "
        f"Volatility regime {g('vol_regime')}, ATR {g('atr_pct')}% of price, trend {g('trend')}."
    )


BRIEF_SYSTEM = (
    "You write a short market brief for a trading-behaviour study. Use only the facts given. "
    "Every number you write must be one of the given values, written as given. No forecasts, no "
    "advice, no news beyond the event label. At most 120 words, plain prose."
)


def write_brief(
    event: EventSpec, facts: list[Fact], llm: LLMClient | None, calls: list[CallRecord]
) -> tuple[str, Literal["llm", "template"]]:
    """(text, source). LLM brief only if it passes the numeric guard; one retry, then template."""
    template = template_brief(event, facts)
    if llm is None:
        return template, "template"
    lines = [fact_line(x) for x in facts]
    prompt = f"Event: {event.label} ({event.symbol}, as of {event.as_of}).\nFacts:\n" + "\n".join(
        lines
    )
    allowed = fact_numbers(facts) + _label_numbers(event.label)
    for _ in range(2):
        try:
            text = run_call(llm, "scenario_layer", BRIEF_SYSTEM, prompt, None, 20.0, calls)
        except LLMError:
            return template, "template"
        ok = len(text.split()) <= BRIEF_MAX_WORDS and numeric_guard(text, [*allowed, 1, 4, 24])
        if ok:
            return text.strip(), "llm"
        calls[-1] = calls[-1].model_copy(update={"status": "rejected"})
    return template, "template"


def _label_numbers(label: str) -> list[float]:
    import re

    return [float(x) for x in re.findall(r"\d+(?:\.\d+)?", label)]


def build_scenario(
    event: EventSpec, bars: Bars, llm: LLMClient | None, calls: list[CallRecord]
) -> tuple[Scenario, MarketView]:
    facts, mv, h = compute_facts(bars, as_of_ms(event))
    text, source = write_brief(event, facts, llm, calls)
    return (
        Scenario(
            event_id=event.id,
            label=event.label,
            symbol=event.symbol,
            as_of=event.as_of,
            facts=facts,
            brief_text=text,
            brief_source=source,
            snapshot_hash=h,
        ),
        mv,
    )
