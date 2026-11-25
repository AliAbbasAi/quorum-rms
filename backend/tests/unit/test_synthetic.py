from __future__ import annotations

import numpy as np

from quorum.synthetic import SynthConfig, generate_session


def test_same_seed_same_session() -> None:
    a = generate_session(SynthConfig(n_trades=50, seed=3, patterns=frozenset({"revenge"})))
    b = generate_session(SynthConfig(n_trades=50, seed=3, patterns=frozenset({"revenge"})))
    assert a.model_dump() == b.model_dump()


def test_marked_synthetic_and_valid() -> None:
    s = generate_session(SynthConfig(n_trades=30))
    assert s.data_origin == "synthetic"
    assert {"trades", "fees", "stops", "equity", "scale_ins"} <= s.capabilities
    assert all(t.closed_at >= t.opened_at for t in s.trades)
    # sequential, non-overlapping positions
    for prev, nxt in zip(s.trades, s.trades[1:], strict=False):
        assert nxt.opened_at >= prev.closed_at


def _post_loss_gaps(patterns: frozenset[str]) -> np.ndarray:
    s = generate_session(SynthConfig(n_trades=300, seed=11, patterns=patterns))  # type: ignore[arg-type]
    gaps = [
        (n.opened_at - p.closed_at).total_seconds() / 60
        for p, n in zip(s.trades, s.trades[1:], strict=False)
        if p.outcome == "loss"
    ]
    return np.asarray(gaps)


def test_revenge_injection_shortens_post_loss_gaps() -> None:
    clean = _post_loss_gaps(frozenset())
    revenge = _post_loss_gaps(frozenset({"revenge"}))
    assert (clean < 15).mean() == 0.0
    assert (revenge < 15).mean() > 0.7
