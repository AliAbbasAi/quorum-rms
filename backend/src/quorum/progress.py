"""Progress layer (PD-4, DESIGN.md §3, D-042): discipline XP, levels, streaks and badges from
finished simulator sessions. Deterministic and read-only: it looks at what the engine already
recorded.

Nothing here rewards a win, P&L, trade count, size or leverage. XP is game state, not a
measurement of the person, and is never shown as evidence.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

from pydantic import BaseModel, ConfigDict

from quorum import rules
from quorum.engine.behavioral.sim_features import _loosened
from quorum.schemas.canonical import CanonicalSession, CanonicalTrade, DecisionEvent

STOP_POINTS = 10
CALM_POINTS = 5
ASIDE_POINTS = 2
ASIDE_CAP = 20  # per session
LIMITS_POINTS = 25
CALM_WINDOW = 4  # decision / observation points after a loss without a new entry
LEVEL_STEP = 50  # level n starts at LEVEL_STEP * (n - 1)^2 XP

LABELS = {
    "stop": "Stop respected",
    "calm": "Calm after a loss",
    "aside": "Stood aside without a setup",
    "limits": "Finished inside the prop limits",
}


class _M(BaseModel):
    model_config = ConfigDict(extra="forbid", json_schema_serialization_defaults_required=True)


class Award(_M):
    kind: str
    label: str
    count: int
    points: int


@dataclass(frozen=True)
class RunInput:
    run_id: str
    session: CanonicalSession
    breached: bool
    profile_id: str | None


@dataclass
class RunResult:
    run_id: str
    awards: list[Award]
    xp: int
    respected: list[bool | None]  # per trade: True respected, False broke the streak, None neutral
    calm: bool | None  # True: a loss and no fast re-entry; False: a fast re-entry; None: no loss


def _points(s: CanonicalSession) -> list[DecisionEvent]:
    return sorted(
        (d for d in s.decisions if d.trigger != "user_initiated" and not d.is_practice),
        key=lambda d: d.as_of,
    )


def _entries(s: CanonicalSession) -> list[DecisionEvent]:
    return [
        d
        for d in s.decisions
        if d.action in ("ENTER_LONG", "ENTER_SHORT") and d.execution.result == "filled"
    ]


def _loosened_during(s: CanonicalSession, t: CanonicalTrade) -> bool:
    return any(_loosened(d) and t.opened_at <= d.as_of <= t.closed_at for d in s.decisions)


def score_run(r: RunInput) -> RunResult:
    s = r.session
    trades = sorted((t for t in s.trades if not t.is_forced_close), key=lambda t: t.closed_at)
    respected: list[bool | None] = []
    stops = 0
    for t in trades:
        if t.stop_price is None or _loosened_during(s, t):
            respected.append(False)
        elif t.exit_reason in ("stop", "target"):
            respected.append(True)
            stops += 1
        else:
            respected.append(None)  # a manual exit neither extends nor breaks the streak

    points = _points(s)
    entries = _entries(s)
    calm_count = 0
    fast = False
    losses = [t for t in trades if t.outcome == "loss"]
    for t in losses:
        after = [d for d in points if d.as_of > t.closed_at][:CALM_WINDOW]
        if len(after) < CALM_WINDOW:
            continue  # the session ended too soon to tell
        if any(t.closed_at < e.as_of <= after[-1].as_of for e in entries):
            fast = True
        else:
            calm_count += 1
    calm = None if not losses else (not fast)

    aside = sum(
        1
        for d in points
        if d.action == "STAND_ASIDE"
        and d.state_before.position.side is None
        and d.context.setup_quality is not None
        and d.context.setup_quality < rules.SIM_NO_SETUP
    )
    limits = int(r.profile_id is not None and not r.breached and len(trades) > 0)

    awards = [
        Award(kind="stop", label=LABELS["stop"], count=stops, points=stops * STOP_POINTS),
        Award(kind="calm", label=LABELS["calm"], count=calm_count, points=calm_count * CALM_POINTS),
        Award(
            kind="aside",
            label=LABELS["aside"],
            count=aside,
            points=min(ASIDE_CAP, aside * ASIDE_POINTS),
        ),
        Award(kind="limits", label=LABELS["limits"], count=limits, points=limits * LIMITS_POINTS),
    ]
    awards = [a for a in awards if a.count > 0]
    return RunResult(r.run_id, awards, sum(a.points for a in awards), respected, calm)


def level_of(xp: int) -> int:
    return math.floor(math.sqrt(max(0, xp) / LEVEL_STEP)) + 1


def level_start(level: int) -> int:
    return LEVEL_STEP * (level - 1) ** 2


class Streak(_M):
    id: str
    label: str
    current: int
    best: int


class Badge(_M):
    id: str
    label: str
    earned: bool
    detail: str


class ProgressOut(_M):
    xp: int
    level: int
    level_start: int
    next_level_at: int
    sessions: int
    streaks: list[Streak]
    badges: list[Badge]


class RunProgressOut(_M):
    run_id: str
    awards: list[Award]
    xp: int
    xp_before: int
    xp_after: int
    level_before: int
    level_after: int
    notes: list[str]


def _streak(flags: Sequence[bool | None]) -> tuple[int, int]:
    cur = best = 0
    for f in flags:
        if f is True:
            cur += 1
            best = max(best, cur)
        elif f is False:
            cur = 0
    return cur, best


def summarize(results: Sequence[RunResult]) -> ProgressOut:
    xp = sum(r.xp for r in results)
    lvl = level_of(xp)
    stop_cur, stop_best = _streak([f for r in results for f in r.respected])
    calm_cur, calm_best = _streak([r.calm for r in results])
    any_stop = any(f is True for r in results for f in r.respected)
    any_limits = any(a.kind == "limits" for r in results for a in r.awards)
    return ProgressOut(
        xp=xp,
        level=lvl,
        level_start=level_start(lvl),
        next_level_at=level_start(lvl + 1),
        sessions=len(results),
        streaks=[
            Streak(id="stops", label="Stops respected in a row", current=stop_cur, best=stop_best),
            Streak(id="calm", label="Calm sessions in a row", current=calm_cur, best=calm_best),
        ],
        badges=[
            Badge(
                id="first_stop",
                label="First stop respected",
                earned=any_stop,
                detail="Let a planned stop or target close a trade",
            ),
            Badge(
                id="ten_stops",
                label="10 stops in a row",
                earned=stop_best >= 10,
                detail="Ten trades in a row closed at their own stop or target",
            ),
            Badge(
                id="five_calm",
                label="5 calm sessions",
                earned=calm_best >= 5,
                detail="Five sessions in a row without a fast re-entry after a loss",
            ),
            Badge(
                id="inside_limits",
                label="Inside the limits",
                earned=any_limits,
                detail="Finish a session under prop rules without a breach",
            ),
        ],
    )


def run_progress(results: Sequence[RunResult], run_id: str) -> RunProgressOut | None:
    """One session's awards and what they did to the level (results in session order)."""
    idx = next((i for i, r in enumerate(results) if r.run_id == run_id), None)
    if idx is None:
        return None
    before = sum(r.xp for r in results[:idx])
    r = results[idx]
    after = before + r.xp
    notes: list[str] = []
    if r.calm is False:
        notes.append(
            "A trade was opened soon after a loss, so the calm-session streak starts again."
        )
    if any(f is False for f in r.respected):
        notes.append("A trade had no stop or a loosened stop, so the stops streak starts again.")
    return RunProgressOut(
        run_id=run_id,
        awards=r.awards,
        xp=r.xp,
        xp_before=before,
        xp_after=after,
        level_before=level_of(before),
        level_after=level_of(after),
        notes=notes,
    )
