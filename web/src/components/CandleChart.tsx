/**
 * Replay chart (D-028 / D-030 / D-031): candles up to the replay minute, fills and exits at their
 * price, position and order lines (SL / TP / orders draggable; the server checks the side and an
 * invalid drop snaps back), volume, EMAs and drawings. New candles are applied incrementally so
 * the view does not jump while you scroll back through history; reaching the left edge asks the
 * parent for older candles.
 */
import {
  CandlestickSeries,
  ColorType,
  HistogramSeries,
  LineSeries,
  LineStyle,
  createChart,
  createSeriesMarkers,
  type IChartApi,
  type IPriceLine,
  type ISeriesApi,
  type ISeriesMarkersPluginApi,
  type SeriesMarker,
  type Time,
  type UTCTimestamp,
} from "lightweight-charts";
import { useEffect, useRef } from "react";

import type { SimView } from "../api/client";
import { TF_SECONDS, ema } from "../lib/indicators";
import {
  ONE_POINT,
  TimeMap,
  hitTest,
  moved,
  reshaped,
  riskTool,
  snapToCandle,
  type Hit,
} from "./chart/geometry";
import { DrawingsPrimitive, type Drawing, type Point, type Tool } from "./drawings";

const css = (name: string) => getComputedStyle(document.documentElement).getPropertyValue(name).trim() || "#888";

const LABEL: Record<string, string> = {
  entry: "In",
  add: "Add",
  reduce: "Cut",
  exit: "Out",
  stop: "Stop",
  target: "Target",
  liquidation: "Liq",
  breach: "Breach",
};
const EMA_COLORS = ["--color-cyan", "--color-amber", "--color-ink-dim"];

/** key: "sl", "tp" or "order:<id>" */
export type DragHandler = (key: string, price: number) => void;

interface Line {
  key: string;
  line: IPriceLine;
  price: number;
  draggable: boolean;
}

interface Props {
  view: SimView;
  onDrag?: DragHandler;
  tf?: string;
  emas?: number[];
  volume?: boolean;
  drawings?: Drawing[];
  tool?: Tool;
  /** every add, move, resize or delete of a drawing (CHART_SPEC §1) */
  onDrawingsChange?: (next: Drawing[]) => void;
  /** a drawing was finished or Esc pressed: the parent returns to the cursor unless locked */
  onToolDone?: () => void;
  magnet?: boolean; // always snap to open / high / low / close (Ctrl does it per move)
  riskCash?: number | null; // wallet risk for the long/short tools' size label
  onSelect?: (d: Drawing | null) => void;
  onReachLeft?: () => void;
}

const GRAB_PX = 6;
const t = (s: number) => s as UTCTimestamp;

export function CandleChart({
  view,
  onDrag,
  tf,
  emas = [],
  volume = false,
  drawings = [],
  tool = "none",
  onDrawingsChange,
  onToolDone,
  magnet = false,
  riskCash = null,
  onSelect,
  onReachLeft,
}: Props) {
  const host = useRef<HTMLDivElement>(null);
  const chartRef = useRef<IChartApi | null>(null);
  const seriesRef = useRef<ISeriesApi<"Candlestick"> | null>(null);
  const volRef = useRef<ISeriesApi<"Histogram"> | null>(null);
  const emaRefs = useRef<ISeriesApi<"Line">[]>([]);
  const markersRef = useRef<ISeriesMarkersPluginApi<Time> | null>(null);
  const drawRef = useRef<DrawingsPrimitive | null>(null);
  const linesRef = useRef<Line[]>([]);
  const dragRef = useRef<Line | null>(null);
  const shapeRef = useRef<{ first: number; len: number; tf: string }>({ first: -1, len: 0, tf: "" });
  const pendingRef = useRef<Drawing | null>(null); // the drawing being placed
  const downRef = useRef<{ x: number; y: number; second: boolean } | null>(null);
  const editRef = useRef<{ id: string; hit: Exclude<Hit, null>; start: Point; orig: Drawing } | null>(null);
  const candlesRef = useRef(view.candles);
  const cb = useRef({ onDrag, onDrawingsChange, onToolDone, onSelect, onReachLeft, tool, magnet, drawings });

  useEffect(() => {
    cb.current = { onDrag, onDrawingsChange, onToolDone, onSelect, onReachLeft, tool, magnet, drawings };
    candlesRef.current = view.candles;
  }, [onDrag, onDrawingsChange, onToolDone, onSelect, onReachLeft, tool, magnet, drawings, view.candles]);

  useEffect(() => {
    const el = host.current;
    if (!el || typeof window.matchMedia !== "function") return;
    const chart = createChart(el, {
      layout: { background: { type: ColorType.Solid, color: "transparent" }, textColor: css("--color-ink-dim"), fontFamily: "DM Mono" },
      grid: { vertLines: { color: css("--color-surface-2") }, horzLines: { color: css("--color-surface-2") } },
      rightPriceScale: { borderColor: css("--color-line") },
      timeScale: { borderColor: css("--color-line"), timeVisible: true, secondsVisible: false, rightOffset: 6 },
      autoSize: true,
    });
    const series = chart.addSeries(CandlestickSeries, {
      upColor: css("--color-green"),
      downColor: css("--color-red"),
      borderVisible: false,
      wickUpColor: css("--color-green"),
      wickDownColor: css("--color-red"),
    });
    const vol = chart.addSeries(HistogramSeries, { priceScaleId: "vol", priceFormat: { type: "volume" }, lastValueVisible: false, priceLineVisible: false });
    chart.priceScale("vol").applyOptions({ scaleMargins: { top: 0.82, bottom: 0 } });
    const drawn = new DrawingsPrimitive();
    drawn.colors = {
      line: css("--color-amber"),
      fill: `${css("--color-amber")}22`,
      buy: css("--color-buy"),
      sell: css("--color-sell"),
      text: css("--color-ink"),
      handle: css("--color-cyan"),
    };
    series.attachPrimitive(drawn);
    chartRef.current = chart;
    seriesRef.current = series;
    volRef.current = vol;
    drawRef.current = drawn;
    markersRef.current = createSeriesMarkers(series, []);
    shapeRef.current = { first: -1, len: 0, tf: "" };

    chart.timeScale().subscribeVisibleLogicalRangeChange((r) => {
      if (r && r.from < 10) cb.current.onReachLeft?.();
    });


    // drawings (CHART_SPEC §1) and SL / TP / order lines share the pointer, in the capture phase
    // so the chart does not pan while a shape is drawn, moved or a line dragged
    const y = (e: PointerEvent) => e.clientY - el.getBoundingClientRect().top;
    const x = (e: PointerEvent) => e.clientX - el.getBoundingClientRect().left;
    const halt = (e: PointerEvent) => {
      e.stopPropagation();
      e.preventDefault();
    };
    const pointAt = (e: PointerEvent): Point | null => {
      const q = drawn.fromScreen(x(e), y(e));
      if (!q) return null;
      if (!(e.ctrlKey || e.metaKey || cb.current.magnet)) return q;
      const c = candlesRef.current.find((k) => k.time === q.time);
      return { time: q.time, price: snapToCandle(c, q.price) };
    };
    const shaped = (kind: Drawing["kind"], first: Point, q: Point): Point[] =>
      ONE_POINT.has(kind) ? [q] : kind === "long" || kind === "short" ? riskTool(first, q) : [first, q];
    const repaint = () => drawn.update();
    const commit = (next: Drawing[]) => {
      drawn.drawings = next;
      repaint();
      cb.current.onDrawingsChange?.(next);
    };
    const select = (d: Drawing | null) => {
      drawn.selected = d?.id ?? null;
      repaint();
      cb.current.onSelect?.(d);
    };
    const shapeUnder = (e: PointerEvent) => {
      const p = { x: x(e), y: y(e) };
      const box = el.getBoundingClientRect();
      for (let i = drawn.drawings.length - 1; i >= 0; i--) {
        const d = drawn.drawings[i] as Drawing;
        const hit = hitTest(d, p, d.pts.map((q) => drawn.toScreen(q)), box.width, box.height);
        if (hit) return { d, hit };
      }
      return null;
    };
    const drawDown = (e: PointerEvent): boolean => {
      const tl = cb.current.tool;
      if (e.button !== 0 || !cb.current.onDrawingsChange) return false;
      if (tl !== "none") {
        const q = pointAt(e);
        if (!q) return false;
        halt(e);
        el.setPointerCapture(e.pointerId);
        if (pendingRef.current) {
          downRef.current = { x: x(e), y: y(e), second: true };
        } else {
          select(null);
          pendingRef.current = { id: `${Date.now()}`, kind: tl, pts: shaped(tl, q, q) };
          drawn.preview = pendingRef.current;
          downRef.current = { x: x(e), y: y(e), second: false };
          repaint();
        }
        return true;
      }
      const under = shapeUnder(e);
      if (!under) {
        if (drawn.selected) select(null);
        return false;
      }
      const q = pointAt(e);
      if (!q) return false;
      halt(e);
      el.setPointerCapture(e.pointerId);
      select(under.d);
      editRef.current = { id: under.d.id, hit: under.hit, start: q, orig: under.d };
      return true;
    };
    const drawMove = (e: PointerEvent): boolean => {
      const pending = pendingRef.current;
      if (pending) {
        const q = pointAt(e);
        if (q) {
          const first = pending.pts[0] as Point;
          pendingRef.current = { ...pending, pts: shaped(pending.kind, ONE_POINT.has(pending.kind) ? q : first, q) };
          drawn.preview = pendingRef.current;
          repaint();
        }
        e.stopPropagation();
        return true;
      }
      const ed = editRef.current;
      if (ed) {
        const q = pointAt(e);
        if (q) {
          const next =
            ed.hit.kind === "body" ? moved(ed.orig, q.time - ed.start.time, q.price - ed.start.price) : reshaped(ed.orig, ed.hit.index, q);
          drawn.drawings = drawn.drawings.map((d) => (d.id === ed.id ? next : d));
          repaint();
        }
        e.stopPropagation();
        return true;
      }
      return false;
    };
    const drawUp = (e: PointerEvent): boolean => {
      const pending = pendingRef.current;
      if (pending) {
        const dn = downRef.current;
        const travelled = dn ? Math.hypot(x(e) - dn.x, y(e) - dn.y) > 4 : false;
        e.stopPropagation();
        // press-drag-release draws in one go; a plain click waits for the second click
        if (ONE_POINT.has(pending.kind) || travelled || dn?.second) {
          pendingRef.current = null;
          drawn.preview = null;
          downRef.current = null;
          commit([...drawn.drawings, pending]);
          select(pending);
          cb.current.onToolDone?.();
        }
        return true;
      }
      if (editRef.current) {
        editRef.current = null;
        e.stopPropagation();
        commit(drawn.drawings);
        return true;
      }
      return false;
    };
    const key = (e: KeyboardEvent) => {
      const target = e.target as HTMLElement | null;
      if (target && /^(INPUT|TEXTAREA|SELECT)$/.test(target.tagName)) return;
      if (e.key === "Escape") {
        if (pendingRef.current) {
          pendingRef.current = null;
          drawn.preview = null;
          repaint();
        }
        if (drawn.selected) select(null);
      } else if ((e.key === "Delete" || e.key === "Backspace") && drawn.selected && cb.current.onDrawingsChange) {
        e.preventDefault();
        const id = drawn.selected;
        select(null);
        commit(drawn.drawings.filter((d) => d.id !== id));
      }
    };
    window.addEventListener("keydown", key);
    const near = (e: PointerEvent) =>
      linesRef.current.find((l) => {
        const c = l.draggable ? series.priceToCoordinate(l.price) : null;
        return c !== null && Math.abs(c - y(e)) <= GRAB_PX;
      }) ?? null;
    const down = (e: PointerEvent) => {
      if (drawDown(e)) return;
      const hit = cb.current.onDrag && cb.current.tool === "none" ? near(e) : null;
      if (!hit) return;
      dragRef.current = hit;
      el.setPointerCapture(e.pointerId);
      e.stopPropagation();
      e.preventDefault();
    };
    const move = (e: PointerEvent) => {
      if (drawMove(e)) return;
      const d = dragRef.current;
      if (!d) {
        el.style.cursor =
          cb.current.tool !== "none"
            ? "crosshair"
            : cb.current.onDrawingsChange && shapeUnder(e)
              ? "move"
              : cb.current.onDrag && near(e)
                ? "ns-resize"
                : "";
        return;
      }
      e.stopPropagation();
      const p = series.coordinateToPrice(y(e));
      if (p !== null) {
        d.price = p;
        d.line.applyOptions({ price: p });
      }
    };
    const up = (e: PointerEvent) => {
      if (drawUp(e)) return;
      const d = dragRef.current;
      if (!d) return;
      dragRef.current = null;
      e.stopPropagation();
      cb.current.onDrag?.(d.key, Number(d.price.toFixed(2)));
    };
    el.addEventListener("pointerdown", down, true);
    el.addEventListener("pointermove", move, true);
    el.addEventListener("pointerup", up, true);
    return () => {
      el.removeEventListener("pointerdown", down, true);
      el.removeEventListener("pointermove", move, true);
      el.removeEventListener("pointerup", up, true);
      window.removeEventListener("keydown", key);
      chart.remove();
      chartRef.current = null;
      seriesRef.current = null;
      volRef.current = null;
      emaRefs.current = [];
      drawRef.current = null;
      markersRef.current = null;
      linesRef.current = [];
    };
  }, []);

  // candles: incremental when only the tail changed, full reload otherwise
  useEffect(() => {
    const series = seriesRef.current;
    const chart = chartRef.current;
    if (!series || !chart) return;
    const c = view.candles;
    const bar = (k: (typeof c)[number]) => ({ time: t(k.time), open: k.open, high: k.high, low: k.low, close: k.close });
    const volBar = (k: (typeof c)[number]) => ({ time: t(k.time), value: k.volume, color: k.close >= k.open ? `${css("--color-green")}55` : `${css("--color-red")}55` });
    const prev = shapeRef.current;
    const first = c[0]?.time ?? -1;
    const frame = tf ?? view.interval;
    const sameTf = prev.tf === frame;
    if (sameTf && prev.first === first && c.length >= prev.len && prev.len > 0) {
      for (let i = prev.len - 1; i < c.length; i++) {
        const k = c[i];
        if (!k) continue;
        series.update(bar(k));
        if (volume) volRef.current?.update(volBar(k));
      }
    } else {
      const range = chart.timeScale().getVisibleLogicalRange();
      // older candles prepended on the same timeframe: the previous first candle moved right
      const oldIndex = sameTf && prev.first >= 0 && first < prev.first ? c.findIndex((k) => k.time === prev.first) : -1;
      series.setData(c.map(bar));
      volRef.current?.setData(volume ? c.map(volBar) : []);
      if (range && oldIndex > 0) {
        // older candles were prepended: keep the same candles in view
        chart.timeScale().setVisibleLogicalRange({ from: range.from + oldIndex, to: range.to + oldIndex });
      } else {
        chart.timeScale().scrollToRealTime(); // first load, timeframe switch or reload
      }
    }
    shapeRef.current = { first, len: c.length, tf: frame };
  }, [view.candles, volume, tf, view.interval]);

  // EMAs from the candles on screen (never ahead of the replay minute)
  useEffect(() => {
    const chart = chartRef.current;
    if (!chart) return;
    while (emaRefs.current.length > emas.length) {
      const s = emaRefs.current.pop();
      if (s) chart.removeSeries(s);
    }
    const closes = view.candles.map((k) => k.close);
    emas.forEach((n, i) => {
      let s = emaRefs.current[i];
      if (!s) {
        s = chart.addSeries(LineSeries, { color: css(EMA_COLORS[i] ?? "--color-ink-dim"), lineWidth: 1, priceLineVisible: false, lastValueVisible: false, title: `EMA ${n}` });
        emaRefs.current[i] = s;
      } else {
        s.applyOptions({ title: `EMA ${n}` });
      }
      const values = ema(closes, n);
      s.setData(view.candles.flatMap((k, j) => (values[j] == null ? [] : [{ time: t(k.time), value: values[j] as number }])));
    });
  }, [view.candles, emas]);

  // drawings and the time map they are placed through (CHART_SPEC §1)
  useEffect(() => {
    const d = drawRef.current;
    if (!d) return;
    d.drawings = drawings;
    d.update();
  }, [drawings]);

  useEffect(() => {
    const d = drawRef.current;
    if (!d) return;
    d.map = new TimeMap(view.candles.map((k) => k.time), TF_SECONDS[tf ?? view.interval] ?? 900);
    d.riskCash = riskCash;
    d.base = view.symbol.replace("USDT", "");
    d.update();
  }, [view.candles, tf, view.interval, view.symbol, riskCash]);

  useEffect(() => {
    const d = drawRef.current;
    if (tool !== "none" || !d || !pendingRef.current) return;
    pendingRef.current = null; // tool switched off mid-drawing
    d.preview = null;
    d.update();
  }, [tool]);

  // the open position as a box with its fills (CHART_SPEC §2)
  useEffect(() => {
    const d = drawRef.current;
    if (!d) return;
    const p = view.position;
    const last = view.candles[view.candles.length - 1];
    d.position =
      p && last
        ? {
            side: p.side,
            entry: p.avg_entry,
            stop: p.stop,
            target: p.target,
            qty: p.qty,
            upnl: p.unrealized,
            start: p.opened_time,
            end: last.time + 8 * (TF_SECONDS[tf ?? view.interval] ?? 900), // a few bars ahead, like a platform
            fills: p.fills.map((f) => ({ time: f.time, price: f.price, effect: f.effect, qty: f.qty })),
          }
        : null;
    d.update();
  }, [view.position, view.candles, tf, view.interval]);

  // markers and price lines
  useEffect(() => {
    const series = seriesRef.current;
    if (!series) return;
    const marks: SeriesMarker<Time>[] = view.markers.map((m) => {
      const bad = m.kind === "stop" || m.kind === "liquidation" || m.kind === "breach";
      const buy = (m.kind === "entry" || m.kind === "add") === (m.side === "long");
      return {
        time: t(m.time),
        position: buy ? "atPriceBottom" : "atPriceTop",
        price: m.price,
        color: bad ? css("--color-red") : m.kind === "target" ? css("--color-green") : css("--color-cyan"),
        shape: buy ? "arrowUp" : "arrowDown",
        text: LABEL[m.kind] ?? m.kind,
      };
    });
    markersRef.current?.setMarkers(marks);
    if (dragRef.current) return; // keep the line under the pointer until it is dropped
    linesRef.current.forEach((l) => series.removePriceLine(l.line));
    linesRef.current = [];
    const add = (key: string, price: number | null | undefined, title: string, color: string, style: LineStyle, draggable: boolean) => {
      if (price === null || price === undefined) return;
      const line = series.createPriceLine({ price, title, color, lineStyle: style, lineWidth: draggable ? 2 : 1, axisLabelVisible: true });
      linesRef.current.push({ key, line, price, draggable });
    };
    const p = view.position;
    const live = view.status === "active";
    if (p) {
      add("entry", p.avg_entry, p.side === "long" ? "Long" : "Short", css("--color-ink-dim"), LineStyle.Solid, false);
      add("sl", p.stop, "SL", css("--color-red"), LineStyle.Dashed, live);
      add("tp", p.target, "TP", css("--color-green"), LineStyle.Dashed, live);
      add("liq", p.liquidation_price, "Liq", css("--color-amber"), LineStyle.Dotted, false);
    }
    for (const o of view.open_orders) {
      const name = `${o.side === "buy" ? "Buy" : "Sell"} ${o.type === "limit" ? "limit" : "stop"}`;
      add(`order:${o.id}`, o.price, name, css("--color-cyan"), o.type === "limit" ? LineStyle.Dashed : LineStyle.Dotted, live);
    }
  }, [view.markers, view.position, view.open_orders, view.status]);

  const last = view.candles[view.candles.length - 1];
  return (
    <figure className="h-full">
      <div ref={host} className="h-[clamp(420px,62vh,680px)] w-full touch-none" />
      <figcaption className="sr-only">
        {view.symbol} {tf ?? view.interval} candles, {view.candles.length} shown
        {last ? `, last close ${last.close}` : ""}.{view.dates_hidden ? " Dates are shifted to hide the real period." : ""}
        {onDrag ? " Stop loss, take profit and open order lines can be dragged; the same levels can be edited in the panels." : ""}
      </figcaption>
    </figure>
  );
}
