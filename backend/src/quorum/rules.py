"""Engineering assumptions for metric computation, versioned as one unit.

Every threshold and anchor used by the engine lives here. Changing any value
requires bumping RULES_VERSION. Values are engineering assumptions (see
docs/METRICS.md and D-016), not empirically calibrated constants.
"""

from __future__ import annotations

from typing import Final

RULES_VERSION: Final = "rules-2026.11.2"  # .1: breakeven rule D-035; .2: sim F10/F06 D-038
SCHEMA_VERSION: Final = "1.0.0"
DEFAULT_SEED: Final = 20261125

# --- outcomes -------------------------------------------------------------
SCRATCH_MAX_R: Final = 0.1  # |net pnl| <= 0.1R -> scratch
SCRATCH_MAX_FEE_FRAC: Final = 0.25  # D-035: <= 25% of the trade's own fees when R unknown
SCRATCH_MAX_NOTIONAL_FRAC: Final = 0.0002  # D-035: <= 0.02% of notional when R and fees unknown

# --- shared behavioral context -------------------------------------------
TAU_MAX_MINUTES: Final = 15.0  # fast re-entry window cap
TAU_PERCENTILE: Final = 25.0  # of the trader's own post-win re-entry latency
TAU_MIN_SAMPLES: Final = 5  # post-win re-entries needed to personalise tau
BASELINE_WINDOW: Final = 10  # previous entries used for rolling median notional
BASELINE_MIN: Final = 3

# --- evidence ---------------------------------------------------------------
BOOTSTRAP_B: Final = 2000
STRONG_MIN_N: Final = 40
STRONG_MAX_WIDTH: Final = 0.30
MODERATE_MIN_N: Final = 20
MODERATE_MAX_WIDTH: Final = 0.45

# --- feature thresholds -----------------------------------------------------
F02_STEP_UP: Final = 1.5
F04_ESCALATION: Final = 1.25
F06_BURST_MULT: Final = 2.0
F18_DRAWDOWN_FRAC: Final = 0.10  # D-016: X in "drawdown from peak > X%"

# Minimum eligible events per feature (METRICS.md §2): (first group, second group).
MIN_N: Final[dict[str, tuple[int, int]]] = {
    "F01": (8, 8),  # losses, wins
    "F02": (8, 8),
    "F03": (8, 0),
    "F04": (5, 0),  # loss streaks of length >= 2
    "F05": (30, 0),
    "F06": (10, 0),  # trading days
    "F07": (20, 0),
    "F08": (10, 10),  # losers, winners
    "F09": (10, 10),
    "F10": (15, 0),
    "F11": (20, 0),
    "F12": (8, 0),
    "F15": (10, 0),
    "F18": (8, 0),
    # simulator variants (D-028)
    "F13": (10, 0),
    "F14": (8, 0),
    "F16": (20, 0),
    "F17": (8, 0),
    "F19": (4, 0),
    "F20": (6, 0),
    "F21": (8, 0),
    "F22": (8, 0),
}

# --- index anchors (METRICS.md §3): input -> (a, b); a maps to 0, b maps to 1 ----
INDEX_INPUTS: Final[dict[str, dict[str, tuple[float, float]]]] = {
    "revenge_tendency": {"F01": (0.0, 0.5), "F02": (0.0, 0.5), "F03": (0.2, 0.7)},
    "loss_holding": {
        "F08": (1.0, 3.0),
        "F10.beyond_stop": (0.1, 0.5),
        "F12": (0.1, 0.5),
        "F19.hold_rate": (0.3, 0.8),
    },
    "early_exit": {"F08": (1.0, 0.4), "F09": (1.0, 0.4), "F21": (0.6, 0.2)},
    "overtrading": {"F06": (0.1, 0.4), "F07": (0.1, 0.5), "F06.action_rate_gap": (0.3, 0.8)},
    "risk_escalation": {"F04": (0.2, 0.7), "F05.negative": (0.0, 0.5)},
    "chasing": {"F13": (0.2, 0.7)},
    "hesitation": {"F14.skip": (0.1, 0.6), "F14.delay": (0.0, 4.0)},
    "patience": {"F15": (0.5, 0.9)},
    "sizing_instability": {"F11": (0.3, 1.0)},
    # D-016: METRICS.md lists only "F10"; the beyond-stop share is used.
    # D-038: plus entries without a stop and stop loosening (simulator), both assumptions
    "stop_discipline_deficit": {
        "F10.beyond_stop": (0.1, 0.5),
        "F10.no_stop": (0.1, 0.6),
        "F10.widen_per_10": (0.0, 3.0),
    },
    "post_drawdown_caution": {"F18": (1.0, 0.4)},
}

INDEX_LABELS: Final[dict[str, str]] = {
    "revenge_tendency": "Post-loss re-entry index",
    "loss_holding": "Loss-holding index",
    "early_exit": "Early-exit index",
    "overtrading": "Overtrading index",
    "risk_escalation": "Risk-escalation index",
    "chasing": "Chasing index",
    "hesitation": "Hesitation index",
    "patience": "Patience index",
    "sizing_instability": "Sizing-instability index",
    "stop_discipline_deficit": "Stop-discipline deficit index",
    "post_drawdown_caution": "Post-drawdown caution index",
}

# --- systematic ---------------------------------------------------------------
S04_MIN_N: Final = 30
S09_RUIN_FRAC: Final = 0.50  # D-016: ruin = equity falls 50% below start
S09_HORIZON: Final = 100  # D-016: over the next N trades
S09_PATHS: Final = 10_000
S07_SHUFFLES: Final = 2000
S10_WINDOW: Final = 20
S10_MIN_N: Final = 40
# D-016: session windows in UTC hours [start, end); overlaps are intentional.
S13_SESSIONS: Final[dict[str, tuple[int, int]]] = {
    "asia": (0, 8),
    "london": (7, 16),
    "new_york": (13, 22),
}
S13_HOLD_BUCKETS_MIN: Final[tuple[float, ...]] = (5.0, 60.0, 240.0, 1440.0)
SEGMENT_MIN_N: Final = 10
SYSTEMATIC_MIN_N: Final = 10  # generic floor for S-metrics without a stated minimum

# --- prop evaluator (PROP_RULES.md, D-020) ------------------------------------------
PROP_MC_PATHS: Final = 10_000
PROP_MIN_TRADES: Final = 10  # minimum closed trades for a pass probability
PROP_WINDOW_HOURS: Final = 24  # breach attribution window with timestamps
PROP_WINDOW_TRADES: Final = 10  # breach attribution window without timestamps

# --- replay simulator (P4, D-028) ------------------------------------------------
SIM_INTERVAL: Final = "15m"
SIM_MARKET: Final = "futures"
SIM_SYMBOLS: Final = ("BTCUSDT", "ETHUSDT")
SIM_WARMUP_BARS: Final = 96  # history shown before the first decision point (1 day)
SIM_DP_EVERY: Final = 4  # bars between scheduled decision points (1 hour)
SIM_N_DPS: Final = 40  # scheduled decision points per session
SIM_POST_BARS: Final = 32  # bars kept after the session for post-path features (never shown)
SIM_WINDOW_FROM: Final = "2023-01-01"  # scenario start dates are drawn from this range (UTC)
SIM_WINDOW_TO: Final = "2025-10-01"
SIM_FEE_RATE: Final = 0.0004  # per side, of notional (Breakout crypto fee, verified 2026-11-26)
SIM_MAINT_MARGIN: Final = 0.005  # liquidation when equity < 0.5% of position notional
SIM_LEVERAGE_CAP: Final = 10.0
# Replay trading parity (D-030, docs/SIM_SPEC.md). Fees unverified (Binance page needs login):
SIM_MAKER_FEE: Final = 0.0002
SIM_TAKER_FEE: Final = 0.0005
SIM_MAINT_RATE: Final = {"BTCUSDT": 0.004, "ETHUSDT": 0.005}  # tier 1; BTC verified, ETH not
SIM_MAX_LEVERAGE: Final = 20
# STE-1 (D-032): instrument precision (Binance USD-M), slippage on market / stop fills
SIM_INSTRUMENTS: Final = {
    "BTCUSDT": {"tick": 0.1, "step": 0.001, "min_qty": 0.001},
    "ETHUSDT": {"tick": 0.01, "step": 0.001, "min_qty": 0.001},
}
SIM_SLIPPAGE: Final = 0.0001  # 0.01% adverse on market and stop fills (configurable per run)
SIM_FUNDING_HOURS: Final = (0, 8, 16)  # UTC settlement times (Binance BTC/ETH perpetuals)
# Backtesting mode (D-031, docs/SIM_SPEC_V2.md)
BT_HISTORY_DAYS: Final = 730  # chart history before the replay start
BT_WARMUP_DAYS: Final = 3  # engine warm-up for the hidden 15m context (EMA50, ATR)
BT_WINDOW_DAYS: Final = 30  # replay window; up to BT_MAX_WINDOW_DAYS
BT_MAX_WINDOW_DAYS: Final = 90
BT_OBS_MINUTES: Final = 60  # observation point every 60 replay minutes
BT_EARLIEST_START: Final = "2021-01-01"
BT_MAX_STEP: Final = 60  # one-minute steps revealed per request (jumps excepted)
SIM_SIZE_OPTIONS: Final = (25, 50, 100, 200, 400)  # % of equity (SCHEMA.md §3)
SIM_STOP_OPTIONS: Final = (0.5, 1.0, 2.0, 3.0)  # x ATR(14)
SIM_TARGET_OPTIONS: Final = (1, 2, 3)  # R
SIM_REDUCE_OPTIONS: Final = (25, 50, 75)  # %
# Setup rule (engineering assumption, D-028): trend = close vs EMA(50) and EMA(50) slope over
# 10 bars agree; pullback = close within 0.5 x ATR of EMA(20) on the trend side.
# setup_quality 1.0 = trend + pullback, 0.5 = trend only, 0.0 = no trend.
SIM_SETUP_EMA_FAST: Final = 20
SIM_SETUP_EMA_SLOW: Final = 50
SIM_SETUP_SLOPE_BARS: Final = 10
SIM_SETUP_PULLBACK_ATR: Final = 0.5
SIM_VALID_SETUP: Final = 0.9  # setup_quality >= this is a valid setup (F14, persona S1)
SIM_NO_SETUP: Final = 0.3  # setup_quality < this is no setup (F15 sim)
SIM_TREND_SETUP: Final = 0.5  # setup_quality >= this: a trend is present (F06 sim, D-038)
SIM_F06_MIN: Final = 10  # decision points per group for F06 sim (chop / trend)
SIM_CHASE_BARS: Final = 8  # F13: move over prior 8 bars
SIM_CHASE_ATR: Final = 2.0  # F13: >= 2 x ATR in entry direction
SIM_SHOCK_BARS: Final = 4  # F19/F20: adverse move over the last 4 bars
SIM_SHOCK_ATR: Final = 2.0  # F19/F20: >= 2 x ATR against the position
SIM_RECOVERY_BARS: Final = 8  # F17/F20: look-ahead after an exit / a shock decision point
SIM_RECOVERY_ATR: Final = 1.0  # F20: >= 1 x ATR recovery after a panic exit

# --- capabilities (SCHEMA.md §4) -------------------------------------------------
CAP_FEES_FRAC: Final = 0.8
CAP_STOPS_FRAC: Final = 0.8
CAP_SETUP_TAGS_FRAC: Final = 0.6

# --- ingestion -------------------------------------------------------------
MIN_VALID_ROW_FRAC: Final = 0.9
