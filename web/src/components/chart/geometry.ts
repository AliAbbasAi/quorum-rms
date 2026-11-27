/**
 * Drawing geometry (CHART_SPEC §1, D-041). Pure functions, no chart or DOM, so they are unit-tested.
 *
 * Points are (time in seconds, price). Time is turned into the chart's *logical index* through a
 * TimeMap built from the candles on screen, extrapolated by the timeframe beyond both ends — that
 * is what lets a point sit right of the last candle (into the future) or on history not loaded yet.
 */

export type Tool =
  | "none"
  | "trend"
  | "ray"
  | "extended"
  | "hline"
  | "hray"
  | "vline"
  | "rect"
  | "fib"
  | "measure"
  | "long"
  | "short";

export type Kind = Exclude<Tool, "none">;

export interface Point {
  time: number;
  price: number;
}

export interface Drawing {
  id: string;
  kind: Kind;
  /** 1 point (hline, hray, vline), 2 (lines, rect, fib, measure) or 3 (long/short: entry, stop, target;
   * stop and target carry the box's end time). */
  pts: Point[];
}

export const ONE_POINT: ReadonlySet<Kind> = new Set(["hline", "hray", "vline"]);
export const FIB_LEVELS = [0, 0.236, 0.382, 0.5, 0.618, 0.786, 1] as const;
export const DEFAULT_RR = 2;

export interface Candle {
  time: number;
  open: number;
  high: number;
  low: number;
  close: number;
}

/** Time <-> logical index over the candles on screen, extrapolated outside them. */
export class TimeMap {
  constructor(
    readonly times: number[],
    readonly step: number, // seconds per bar
  ) {}

  toLogical(t: number): number | null {
    const n = this.times.length;
    if (!n || this.step <= 0) return null;
    const first = this.times[0] as number;
    const last = this.times[n - 1] as number;
    if (t >= last) return n - 1 + (t - last) / this.step;
    if (t <= first) return (t - first) / this.step;
    let lo = 0;
    let hi = n - 1;
    while (hi - lo > 1) {
      const mid = (lo + hi) >> 1;
      if ((this.times[mid] as number) <= t) lo = mid;
      else hi = mid;
    }
    const a = this.times[lo] as number;
    const b = this.times[hi] as number;
    return lo + (b > a ? (t - a) / (b - a) : 0);
  }

  /** The bar time at a logical index (rounded to a bar), extrapolated outside the candles. */
  toTime(logical: number): number | null {
    const n = this.times.length;
    if (!n || this.step <= 0) return null;
    const i = Math.round(logical);
    if (i >= 0 && i < n) return this.times[i] as number;
    if (i >= n) return (this.times[n - 1] as number) + (i - (n - 1)) * this.step;
    return (this.times[0] as number) + i * this.step;
  }
}

/** Magnet: the open, high, low or close of the candle nearest to `price`. */
export function snapToCandle(c: Candle | undefined, price: number): number {
  if (!c) return price;
  let best = c.open;
  for (const v of [c.high, c.low, c.close]) if (Math.abs(v - price) < Math.abs(best - price)) best = v;
  return best;
}

/** Price of a Fibonacci level drawn from a (level 1) to b (level 0), TradingView's convention. */
export function fibPrice(a: Point, b: Point, level: number): number {
  return b.price + (a.price - b.price) * level;
}

/** New long/short tool from an entry and a stop: the target sits DEFAULT_RR times the risk away,
 * on the other side of the entry (above for a long whose stop is below). */
export function riskTool(entry: Point, stopPt: Point): Point[] {
  const risk = entry.price - stopPt.price;
  return [entry, stopPt, { time: stopPt.time, price: entry.price + risk * DEFAULT_RR }];
}

export interface RiskNumbers {
  rr: number | null; // reward : risk
  stopPct: number; // stop distance, % of entry
  qty: number | null; // quantity that risks `riskCash` at this stop
  wrongSide: boolean; // stop on the profit side for the tool's direction
}

export function riskNumbers(kind: "long" | "short", pts: Point[], riskCash: number | null): RiskNumbers {
  const [e, s, t] = pts as [Point, Point, Point];
  const risk = Math.abs(e.price - s.price);
  const reward = Math.abs(t.price - e.price);
  const wrongSide = kind === "long" ? s.price >= e.price : s.price <= e.price;
  return {
    rr: risk > 0 ? reward / risk : null,
    stopPct: e.price > 0 ? (risk / e.price) * 100 : 0,
    qty: riskCash != null && risk > 0 ? riskCash / risk : null,
    wrongSide,
  };
}

// --- hit testing in screen space ---------------------------------------------------------

export interface XY {
  x: number;
  y: number;
}

export function distToSegment(p: XY, a: XY, b: XY): number {
  const dx = b.x - a.x;
  const dy = b.y - a.y;
  const len = dx * dx + dy * dy;
  const t = len === 0 ? 0 : Math.max(0, Math.min(1, ((p.x - a.x) * dx + (p.y - a.y) * dy) / len));
  return Math.hypot(p.x - (a.x + t * dx), p.y - (a.y + t * dy));
}

/** Distance from p to the infinite line (or ray from a) through a and b. */
export function distToLine(p: XY, a: XY, b: XY, ray: boolean): number {
  const dx = b.x - a.x;
  const dy = b.y - a.y;
  const len = Math.hypot(dx, dy);
  if (len === 0) return Math.hypot(p.x - a.x, p.y - a.y);
  const t = ((p.x - a.x) * dx + (p.y - a.y) * dy) / (len * len);
  if (ray && t < 0) return Math.hypot(p.x - a.x, p.y - a.y);
  return Math.abs((p.x - a.x) * dy - (p.y - a.y) * dx) / len;
}

export type Hit = { kind: "handle"; index: number } | { kind: "body" } | null;

export const HANDLE_PX = 7;
export const LINE_PX = 6;

/**
 * What of drawing `d` lies under p. `screen` gives each point's screen position (null if it cannot
 * be placed); `width` / `height` are the pane size. Handles win over the body.
 */
export function hitTest(d: Drawing, p: XY, screen: (XY | null)[], width: number, height: number): Hit {
  for (let i = 0; i < screen.length; i++) {
    const s = screen[i];
    if (s && Math.hypot(p.x - s.x, p.y - s.y) <= HANDLE_PX) return { kind: "handle", index: i };
  }
  const [a, b, c] = screen;
  if (!a) return null;
  switch (d.kind) {
    case "hline":
      return Math.abs(p.y - a.y) <= LINE_PX ? { kind: "body" } : null;
    case "hray":
      return p.x >= a.x - LINE_PX && Math.abs(p.y - a.y) <= LINE_PX ? { kind: "body" } : null;
    case "vline":
      return Math.abs(p.x - a.x) <= LINE_PX && p.y >= 0 && p.y <= height ? { kind: "body" } : null;
    case "trend":
      return b && distToSegment(p, a, b) <= LINE_PX ? { kind: "body" } : null;
    case "ray":
      return b && distToLine(p, a, b, true) <= LINE_PX ? { kind: "body" } : null;
    case "extended":
      return b && distToLine(p, a, b, false) <= LINE_PX ? { kind: "body" } : null;
    case "rect":
    case "measure":
    case "fib": {
      if (!b) return null;
      const x0 = Math.min(a.x, b.x) - LINE_PX;
      const x1 = d.kind === "fib" ? width : Math.max(a.x, b.x) + LINE_PX;
      const y0 = Math.min(a.y, b.y) - LINE_PX;
      const y1 = Math.max(a.y, b.y) + LINE_PX;
      return p.x >= x0 && p.x <= x1 && p.y >= y0 && p.y <= y1 ? { kind: "body" } : null;
    }
    case "long":
    case "short": {
      if (!b || !c) return null;
      const x0 = Math.min(a.x, b.x);
      const x1 = Math.max(a.x, b.x);
      const y0 = Math.min(a.y, b.y, c.y);
      const y1 = Math.max(a.y, b.y, c.y);
      return p.x >= x0 && p.x <= x1 && p.y >= y0 && p.y <= y1 ? { kind: "body" } : null;
    }
  }
}

/** Move every point of a drawing by a time / price offset. */
export function moved(d: Drawing, dt: number, dp: number): Drawing {
  return { ...d, pts: d.pts.map((q) => ({ time: q.time + dt, price: q.price + dp })) };
}

/** Drag handle `i` to q. Long/short: the stop and target handles share the box's end time. */
export function reshaped(d: Drawing, i: number, q: Point): Drawing {
  const pts = d.pts.map((x) => ({ ...x }));
  if ((d.kind === "long" || d.kind === "short") && i > 0) {
    const target = pts[i] as Point;
    target.price = q.price;
    for (let k = 1; k < pts.length; k++) (pts[k] as Point).time = q.time;
  } else {
    pts[i] = q;
  }
  return { ...d, pts };
}

/** Read drawings saved before CHART_SPEC (fields a / b) as well as the current format. */
export function migrate(raw: unknown): Drawing[] {
  if (!Array.isArray(raw)) return [];
  const out: Drawing[] = [];
  for (const x of raw as Record<string, unknown>[]) {
    if (!x || typeof x !== "object" || typeof x.kind !== "string" || typeof x.id !== "string") continue;
    if (Array.isArray(x.pts)) out.push(x as unknown as Drawing);
    else if (x.a) out.push({ id: x.id, kind: x.kind as Kind, pts: [x.a as Point, ...(x.b ? [x.b as Point] : [])] });
  }
  return out;
}
