/**
 * Chart drawings renderer (CHART_SPEC §1, D-041): every tool, the live preview while drawing and
 * the handles of the selected shape, drawn by one series primitive on the candle pane. Geometry and
 * hit testing live in ./chart/geometry (unit-tested); this file only paints.
 */
import type { CanvasRenderingTarget2D } from "fancy-canvas";
import type {
  IChartApi,
  IPrimitivePaneRenderer,
  IPrimitivePaneView,
  ISeriesApi,
  ISeriesPrimitive,
  Logical,
  SeriesAttachedParameter,
  Time,
} from "lightweight-charts";

import {
  FIB_LEVELS,
  TimeMap,
  fibPrice,
  migrate,
  riskNumbers,
  type Drawing,
  type Point,
  type XY,
} from "./chart/geometry";

export type { Drawing, Point, Tool } from "./chart/geometry";

export interface Palette {
  line: string;
  fill: string;
  buy: string;
  sell: string;
  text: string;
  handle: string;
}

/** The open position drawn as a box (CHART_SPEC §2). */
export interface PositionOverlay {
  side: "long" | "short";
  entry: number;
  stop: number | null;
  target: number | null;
  qty: number;
  upnl: number;
  start: number; // time the position opened
  end: number; // time of the last candle
  fills: { time: number; price: number; effect: "open" | "add" | "reduce" | "close"; qty: number }[];
}

export class DrawingsPrimitive implements ISeriesPrimitive<Time> {
  private chart: IChartApi | null = null;
  private series: ISeriesApi<"Candlestick"> | null = null;
  private request: (() => void) | null = null;
  drawings: Drawing[] = [];
  preview: Drawing | null = null;
  selected: string | null = null;
  position: PositionOverlay | null = null;
  map = new TimeMap([], 900);
  riskCash: number | null = null; // wallet risk used by the long/short tools' size label
  base = "";
  colors: Palette = { line: "#f5a524", fill: "#f5a52422", buy: "#2ebd85", sell: "#f6465d", text: "#f4f4f1", handle: "#22d3ee" };

  attached(p: SeriesAttachedParameter<Time>): void {
    this.chart = p.chart as IChartApi;
    this.series = p.series as ISeriesApi<"Candlestick">;
    this.request = p.requestUpdate;
  }

  detached(): void {
    this.chart = this.series = this.request = null;
  }

  update(): void {
    this.request?.();
  }

  /** Screen position of a point (null if it cannot be placed right now). */
  toScreen(q: Point): XY | null {
    const l = this.map.toLogical(q.time);
    if (l === null || !this.chart || !this.series) return null;
    const x = this.chart.timeScale().logicalToCoordinate(l as Logical);
    const y = this.series.priceToCoordinate(q.price);
    return x === null || y === null ? null : { x, y };
  }

  /** The point under a screen position (time snapped to a bar, extrapolated past the candles). */
  fromScreen(x: number, y: number): Point | null {
    if (!this.chart || !this.series) return null;
    const l = this.chart.timeScale().coordinateToLogical(x);
    const price = this.series.coordinateToPrice(y);
    const time = l === null ? null : this.map.toTime(l);
    return time === null || price === null ? null : { time, price };
  }

  paneViews(): readonly IPrimitivePaneView[] {
    const renderer: IPrimitivePaneRenderer = {
      draw: (target: CanvasRenderingTarget2D) => {
        target.useBitmapCoordinateSpace(({ context: ctx, horizontalPixelRatio: hr, verticalPixelRatio: vr, bitmapSize }) => {
          const all = this.preview ? [...this.drawings, this.preview] : this.drawings;
          ctx.save();
          ctx.lineWidth = Math.max(1, hr * 1.5);
          ctx.font = `${Math.round(11 * vr)}px DM Mono, monospace`;
          if (this.position) this.paintPosition(ctx, this.position, hr, vr);
          for (const d of all) {
            const pts = d.pts.map((q) => this.toScreen(q));
            this.paint(ctx, d, pts, hr, vr, bitmapSize.width, bitmapSize.height);
            if (d.id === this.selected || d === this.preview) this.handles(ctx, pts, hr, vr);
          }
          ctx.restore();
        });
      },
    };
    return [{ renderer: () => renderer }];
  }

  /** Text on a dark pill so it stays readable over candles. */
  private label(ctx: CanvasRenderingContext2D, text: string, x: number, y: number, color: string): void {
    const m = ctx.measureText(text);
    const h = (m.actualBoundingBoxAscent || 9) + (m.actualBoundingBoxDescent || 3);
    const pad = h * 0.35;
    ctx.fillStyle = "rgba(7, 8, 10, 0.82)";
    ctx.fillRect(x - pad, y - (m.actualBoundingBoxAscent || 9) - pad, m.width + 2 * pad, h + 2 * pad);
    ctx.fillStyle = color;
    ctx.fillText(text, x, y);
  }

  private paint(
    ctx: CanvasRenderingContext2D,
    d: Drawing,
    s: (XY | null)[],
    hr: number,
    vr: number,
    W: number,
    H: number,
  ): void {
    const c = this.colors;
    const [a, b, t] = s;
    if (!a) return;
    const ax = a.x * hr;
    const ay = a.y * vr;
    ctx.strokeStyle = c.line;
    ctx.fillStyle = c.fill;
    const line = (x1: number, y1: number, x2: number, y2: number) => {
      ctx.beginPath();
      ctx.moveTo(x1, y1);
      ctx.lineTo(x2, y2);
      ctx.stroke();
    };
    // a line through a and b continued to the pane edge (forward only for a ray)
    const extend = (bx: number, by: number, both: boolean) => {
      const dx = bx - ax;
      const dy = by - ay;
      if (dx === 0 && dy === 0) return;
      const k = (W + H) * 4 / Math.hypot(dx, dy);
      line(both ? ax - dx * k : ax, both ? ay - dy * k : ay, ax + dx * k, ay + dy * k);
    };
    switch (d.kind) {
      case "hline":
        line(0, ay, W, ay);
        return;
      case "hray":
        line(ax, ay, W, ay);
        return;
      case "vline":
        line(ax, 0, ax, H);
        return;
    }
    if (!b) return;
    const bx = b.x * hr;
    const by = b.y * vr;
    switch (d.kind) {
      case "trend":
        line(ax, ay, bx, by);
        return;
      case "ray":
        extend(bx, by, false);
        return;
      case "extended":
        extend(bx, by, true);
        return;
      case "rect":
        ctx.fillRect(Math.min(ax, bx), Math.min(ay, by), Math.abs(bx - ax), Math.abs(by - ay));
        ctx.strokeRect(Math.min(ax, bx), Math.min(ay, by), Math.abs(bx - ax), Math.abs(by - ay));
        return;
      case "measure": {
        const [pa, pb] = d.pts as [Point, Point];
        const up = pb.price >= pa.price;
        ctx.fillStyle = `${up ? c.buy : c.sell}22`;
        ctx.fillRect(Math.min(ax, bx), Math.min(ay, by), Math.abs(bx - ax), Math.abs(by - ay));
        const diff = pb.price - pa.price;
        const bars = Math.round(((this.map.toLogical(pb.time) ?? 0) - (this.map.toLogical(pa.time) ?? 0)));
        const text = `${diff >= 0 ? "+" : ""}${diff.toFixed(2)} (${((diff / pa.price) * 100).toFixed(2)}%) · ${bars} bars`;
        this.label(ctx, text, Math.min(ax, bx), Math.min(ay, by) - 6 * vr, up ? c.buy : c.sell);
        return;
      }
      case "fib": {
        const [pa, pb] = d.pts as [Point, Point];
        const x0 = Math.min(ax, bx);
        for (const lv of FIB_LEVELS) {
          const price = fibPrice(pa, pb, lv);
          const y = this.series?.priceToCoordinate(price);
          if (y == null) continue;
          line(x0, y * vr, W, y * vr);
          this.label(ctx, `${lv} (${price.toFixed(2)})`, x0 + 4 * hr, y * vr - 3 * vr, c.line);
        }
        line(ax, ay, bx, by);
        return;
      }
      case "long":
      case "short": {
        if (!t) return;
        const ty = t.y * vr;
        const x0 = Math.min(ax, bx);
        const w = Math.abs(bx - ax);
        ctx.fillStyle = `${c.buy}33`;
        ctx.fillRect(x0, Math.min(ay, ty), w, Math.abs(ty - ay));
        ctx.fillStyle = `${c.sell}33`;
        ctx.fillRect(x0, Math.min(ay, by), w, Math.abs(by - ay));
        ctx.strokeStyle = c.text;
        line(x0, ay, x0 + w, ay);
        const n = riskNumbers(d.kind, d.pts, this.riskCash);
        const size = n.qty != null ? ` · ${n.qty.toFixed(4)} ${this.base}` : "";
        const text = n.wrongSide
          ? "Stop is on the wrong side"
          : `R:R ${n.rr != null ? n.rr.toFixed(2) : "–"} · stop ${n.stopPct.toFixed(2)}%${size}`;
        this.label(ctx, text, x0 + 4 * hr, ay - 6 * vr, n.wrongSide ? c.sell : c.text);
        return;
      }
    }
  }

  private paintPosition(ctx: CanvasRenderingContext2D, p: PositionOverlay, hr: number, vr: number): void {
    const c = this.colors;
    const a = this.toScreen({ time: p.start, price: p.entry });
    const b = this.toScreen({ time: p.end, price: p.entry });
    if (!a || !b) return;
    const x0 = a.x * hr;
    const x1 = Math.max(b.x * hr, x0 + 6 * hr);
    const ey = a.y * vr;
    const zone = (to: number | null, color: string) => {
      if (to == null) return;
      const y = this.series?.priceToCoordinate(to);
      if (y == null) return;
      ctx.fillStyle = `${color}26`;
      ctx.fillRect(x0, Math.min(ey, y * vr), x1 - x0, Math.abs(y * vr - ey));
    };
    zone(p.target, c.buy);
    zone(p.stop, c.sell);
    const long = p.side === "long";
    ctx.strokeStyle = long ? c.buy : c.sell;
    ctx.lineWidth = Math.max(1, hr * 1.5);
    ctx.beginPath();
    ctx.moveTo(x0, ey);
    ctx.lineTo(x1, ey);
    ctx.stroke();
    for (const f of p.fills) {
      const q = this.toScreen({ time: f.time, price: f.price });
      if (!q) continue;
      const adds = f.effect === "open" || f.effect === "add";
      ctx.fillStyle = adds ? c.buy : c.sell;
      ctx.beginPath();
      ctx.arc(q.x * hr, q.y * vr, 3.5 * hr, 0, Math.PI * 2);
      ctx.fill();
      if (f.effect === "add" || f.effect === "reduce") {
        this.label(ctx, `${adds ? "+" : "−"}${f.qty.toFixed(4)}`, q.x * hr + 6 * hr, q.y * vr - 6 * vr, adds ? c.buy : c.sell);
      }
    }
    const risk = p.stop != null ? Math.abs(p.entry - p.stop) * p.qty : 0;
    const r = risk > 0 ? ` (${p.upnl >= 0 ? "+" : ""}${(p.upnl / risk).toFixed(2)}R)` : "";
    const text = `${long ? "LONG" : "SHORT"} ${p.qty.toFixed(4)} ${this.base} · ${p.upnl >= 0 ? "+" : ""}${p.upnl.toFixed(2)}${r}`;
    // inside the box when it is wide enough, otherwise just left of it (the right edge holds price tags)
    const w = ctx.measureText(text).width;
    const lx = x1 - x0 > w + 16 * hr ? x0 + 6 * hr : Math.max(4 * hr, x0 - w - 10 * hr);
    this.label(ctx, text, lx, ey - 8 * vr, p.upnl < 0 ? c.sell : c.buy);
  }

  private handles(ctx: CanvasRenderingContext2D, s: (XY | null)[], hr: number, vr: number): void {
    ctx.fillStyle = this.colors.handle;
    for (const q of s) {
      if (!q) continue;
      const r = 4 * hr;
      ctx.fillRect(q.x * hr - r, q.y * vr - r, 2 * r, 2 * r);
    }
  }
}

export function loadDrawings(runId: string): Drawing[] {
  try {
    const raw = window.localStorage.getItem(`quorum.drawings.${runId}`);
    return raw ? migrate(JSON.parse(raw)) : [];
  } catch {
    return [];
  }
}

export function saveDrawings(runId: string, drawings: Drawing[]): void {
  try {
    window.localStorage.setItem(`quorum.drawings.${runId}`, JSON.stringify(drawings));
  } catch {
    /* storage full or disabled: drawings stay for this page only */
  }
}
