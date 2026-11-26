from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pytest

from quorum.market.bars import Bars
from quorum.market.binance import parse_klines
from quorum.market.cache import load_bars
from quorum.market.snapshot import atr, ema, snapshot_hash, visible
from tests.market_fixture import btc_bars, fake_fetcher


def ms(*a: int) -> int:
    return int(datetime(*a, tzinfo=UTC).timestamp() * 1000)


def tiny() -> Bars:
    # 4 bars, 15m apart; hand-checkable values
    t0 = ms(2024, 1, 1)
    ot = np.array([t0 + i * 900_000 for i in range(4)], dtype=np.int64)
    return Bars(
        "X",
        "15m",
        ot,
        np.array([10.0, 11, 12, 11]),
        np.array([12.0, 13, 13, 12]),
        np.array([9.0, 10, 11, 9]),
        np.array([11.0, 12, 11, 10]),
        np.ones(4),
        ot + 899_999,
    )


def test_fixture_is_real_and_valid() -> None:
    b = btc_bars()
    b.validate()
    assert len(b) == 480 and b.symbol == "BTCUSDT"
    assert np.all(np.diff(b.open_time) == 900_000)


def test_visible_never_includes_unclosed_bars() -> None:
    b = btc_bars()
    for k in (0, 1, 100, 479):
        as_of = int(b.close_time[k])
        v = visible(b, as_of)
        assert len(v) == k + 1
        assert v.close_time[-1] <= as_of
        # one millisecond earlier, bar k is still forming and must be hidden
        assert len(visible(b, as_of - 1)) == k
    # randomised: no visible bar closes after as_of
    rng = np.random.default_rng(0)
    for as_of in rng.integers(int(b.open_time[0]), int(b.close_time[-1]), 200):
        assert np.all(visible(b, int(as_of)).close_time <= as_of)


def test_atr_hand_computed() -> None:
    b = tiny()
    # true ranges from bar 1: max(13-10, |13-11|, |10-11|)=3, max(13-11,|13-12|,|11-12|)=2,
    # max(12-9,|12-11|,|9-11|)=3. ATR(2): first value at index 2 = mean(3,2)=2.5,
    # then (2.5*1 + 3)/2 = 2.75
    out = atr(b, n=2)
    assert np.isnan(out[:2]).all()
    assert out[2] == pytest.approx(2.5) and out[3] == pytest.approx(2.75)


def test_ema_and_hash() -> None:
    e = ema(np.array([1.0, 2, 3, 4]), 2)
    assert np.isnan(e[0]) and e[1] == pytest.approx(1.5)
    assert e[2] == pytest.approx(3 * 2 / 3 + 1.5 / 3)
    b = btc_bars()
    assert snapshot_hash(b.slice(0, 10)) == snapshot_hash(b.slice(0, 10))
    assert snapshot_hash(b.slice(0, 10)) != snapshot_hash(b.slice(0, 11))


def test_parse_and_concat_dedupes() -> None:
    rows = [
        [0, "1", "2", "0.5", "1.5", "10", 899_999],
        [900_000, "1.5", "2", "1", "1.8", "5", 1_799_999],
    ]
    b = parse_klines("X", "15m", rows)  # type: ignore[arg-type]
    assert b.close.tolist() == [1.5, 1.8]
    merged = Bars.concat([b, b.slice(1, 2)])
    assert len(merged) == 2


def test_cache_stores_complete_months_with_sha(tmp_path: Path) -> None:
    src = btc_bars()  # all in March 2024 (complete month in the past)
    calls: list[tuple[int, int]] = []
    start, end = ms(2024, 3, 12), ms(2024, 3, 13)
    b1 = load_bars(
        "BTCUSDT", "15m", start, end, fetcher=fake_fetcher(src, calls), cache_dir=tmp_path
    )
    assert len(b1) == 96 and len(calls) == 1
    month = tmp_path / "futures" / "BTCUSDT" / "15m" / "2024-03.parquet"
    assert month.exists()
    manifest = json.loads((month.parent / "manifest.json").read_text())
    assert len(manifest["2024-03.parquet"]["sha256"]) == 64
    # second load is served from cache, no new fetch
    b2 = load_bars(
        "BTCUSDT", "15m", start, end, fetcher=fake_fetcher(src, calls), cache_dir=tmp_path
    )
    assert len(calls) == 1 and np.array_equal(b1.close, b2.close)


def test_fetch_retries_network_errors_and_rate_limits(monkeypatch: pytest.MonkeyPatch) -> None:
    import httpx

    from quorum.market import binance

    monkeypatch.setattr(binance.time, "sleep", lambda s: None)
    row = [
        1_700_000_000_000,
        "1",
        "2",
        "0.5",
        "1.5",
        "10",
        1_700_000_059_999,
        "0",
        1,
        "0",
        "0",
        "0",
    ]
    calls = {"n": 0}

    def handler(req: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        if calls["n"] == 1:
            raise httpx.ConnectError("getaddrinfo failed", request=req)  # DNS blip
        if calls["n"] == 2:
            return httpx.Response(429, request=req)  # rate limited
        return httpx.Response(200, json=[row], request=req)

    c = httpx.Client(transport=httpx.MockTransport(handler))
    b = binance.fetch_klines("BTCUSDT", "1m", row[0], row[0] + 60_000, client=c)
    assert len(b) == 1 and calls["n"] == 3

    def down(req: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("offline", request=req)

    with pytest.raises(httpx.ConnectError):
        binance.fetch_klines(
            "BTCUSDT",
            "1m",
            row[0],
            row[0] + 60_000,
            client=httpx.Client(transport=httpx.MockTransport(down)),
        )


def test_funding_cache_keeps_complete_months(tmp_path: Path) -> None:
    from quorum.market.funding import load_funding

    calls: list[tuple[int, int]] = []
    t = int(datetime(2024, 3, 1, tzinfo=UTC).timestamp() * 1000)

    def fake(symbol: str, s: int, e: int) -> dict[int, float]:
        calls.append((s, e))
        return {t + k * 8 * 3_600_000: 0.0001 for k in range(3)}

    a = load_funding("BTCUSDT", t, t + 86_400_000, fetcher=fake, cache_dir=tmp_path)
    b = load_funding("BTCUSDT", t, t + 86_400_000, fetcher=fake, cache_dir=tmp_path)
    assert a == b and len(a) == 3 and len(calls) == 1  # second read from the cache
    assert (tmp_path / "futures" / "BTCUSDT" / "funding" / "2024-03.json").exists()
