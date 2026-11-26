/** Chart indicators computed in the browser from the candles it already has (D-031).
 * The browser never holds a candle after the replay minute, so these cannot look ahead. */

/** Exponential moving average, seeded with the simple average of the first `n` values. */
export function ema(values: number[], n: number): (number | null)[] {
  const out: (number | null)[] = new Array(values.length).fill(null);
  if (n < 1 || values.length < n) return out;
  const k = 2 / (n + 1);
  let prev = values.slice(0, n).reduce((a, b) => a + b, 0) / n;
  out[n - 1] = prev;
  for (let i = n; i < values.length; i++) {
    prev = (values[i] as number) * k + prev * (1 - k);
    out[i] = prev;
  }
  return out;
}

export const TF_SECONDS: Record<string, number> = { "1m": 60, "5m": 300, "15m": 900, "1h": 3600, "4h": 14400, "1d": 86400 };

/** Snap a time (seconds) to the start of its candle on a timeframe. */
export function snap(t: number, tf: string): number {
  const s = TF_SECONDS[tf] ?? 60;
  return Math.floor(t / s) * s;
}
