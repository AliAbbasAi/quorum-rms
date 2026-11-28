/**
 * Position sizing (CHART_SPEC §3): size by the money you are willing to lose at the stop, the
 * reward-to-risk of a plan, and the size slider. Pure, so the arithmetic is unit-tested.
 */

export type RiskUnit = "%" | "$";

/** Cash at risk: a share of equity, or a fixed amount. */
export function riskCash(equity: number, value: number | null, unit: RiskUnit): number | null {
  if (value == null || !(value > 0) || !(equity > 0)) return null;
  return unit === "%" ? (equity * value) / 100 : value;
}

/** Quantity that loses `cash` if price goes from `entry` to `stop` (before fees). */
export function sizeFromRisk(entry: number, stop: number, cash: number): { qty: number; notional: number } | null {
  const distance = Math.abs(entry - stop);
  if (!(entry > 0) || !(distance > 0) || !(cash > 0)) return null;
  const qty = cash / distance;
  return { qty, notional: qty * entry };
}

/** Reward : risk of a plan; null without a stop or target, or with the target on the stop's side. */
export function rewardRisk(entry: number, stop: number | null, target: number | null): number | null {
  if (stop == null || target == null) return null;
  const risk = entry - stop;
  const reward = target - entry;
  if (risk === 0 || Math.sign(risk) !== Math.sign(reward)) return null;
  return Math.abs(reward / risk);
}

/** The order type that enters at `entry`: market near the price, limit on the better side, stop on the worse. */
export function entryType(side: "long" | "short", entry: number, last: number): "market" | "limit" | "stop_market" {
  if (Math.abs(entry - last) / last < 0.0005) return "market";
  const below = entry < last;
  return side === "long" ? (below ? "limit" : "stop_market") : below ? "stop_market" : "limit";
}

/** Slider position (0-100) for a notional, and back. */
export function sliderPct(notional: number | null, max: number): number {
  if (notional == null || !(max > 0)) return 0;
  return Math.max(0, Math.min(100, Math.round((notional / max) * 100)));
}

export function notionalAt(pct: number, max: number): number {
  return Math.floor((max * pct) / 100);
}
