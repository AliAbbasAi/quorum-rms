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
  type MouseEventParams,
  type SeriesMarker,
  type Time,
  type UTCTimestamp,
} from "lightweight-charts";
import { useEffect, useRef } from "react";

import type { SimView } from "../api/client";
import { ema, snap } from "../lib/indicators";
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
  onDraw?: (d: Drawing) => void;
  onReachLeft?: () => void;
}

const GRAB_PX = 6;
const t = (s: number) => s as UTCTimestamp;

export function CandleChart({ view, onDrag, tf, emas = [], volume = false, drawings = [], tool = "none", onDraw, onReachLeft }: Props) {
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
  const pendingRef = useRef<Point | null>(null);
  const cb = useRef({ onDrag, onDraw, onReachLeft, tool, tf });

  useEffect(() => {
    cb.current = { onDrag, onDraw, onReachLeft, tool, tf };
  }, [onDrag, onDraw, onReachLeft, tool, tf]);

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
    drawn.color = css("--color-amber");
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

    // drawing tools: one click (horizontal line) or two clicks (trend line, rectangle)
    const click = (p: MouseEventParams<Time>) => {
      const { tool: tl, onDraw: draw, tf: frame } = cb.current;
      if (tl === "none" || !p.point || !draw) return;
      const price = series.coordinateToPrice(p.point.y);
      const time = (p.time as number | undefined) ?? (chart.timeScale().coordinateToTime(p.point.x) as number | null);
      if (price === null || time === null || time === undefined) return;
      const pt = { time: frame ? snap(time, frame) : time, price };
      const id = `${Date.now()}`;
      if (tl === "hline") {
        draw({ id, kind: "hline", a: pt });
      } else if (!pendingRef.current) {
        pendingRef.current = pt;
      } else if (pendingRef.current.time === pt.time && pendingRef.current.price === pt.price) {
        return; // the same click reported twice: wait for the second point
      } else {
        draw({ id, kind: tl, a: pendingRef.current, b: pt });
        pendingRef.current = null;
      }
    };
    chart.subscribeClick(click);

    // dragging SL / TP / order lines: capture phase, so the chart does not pan meanwhile
    const y = (e: PointerEvent) => e.clientY - el.getBoundingClientRect().top;
    const near = (e: PointerEvent) =>
      linesRef.current.find((l) => {
        const c = l.draggable ? series.priceToCoordinate(l.price) : null;
        return c !== null && Math.abs(c - y(e)) <= GRAB_PX;
      }) ?? null;
    const down = (e: PointerEvent) => {
      const hit = cb.current.onDrag && cb.current.tool === "none" ? near(e) : null;
      if (!hit) return;
      dragRef.current = hit;
      el.setPointerCapture(e.pointerId);
      e.stopPropagation();
      e.preventDefault();
    };
    const move = (e: PointerEvent) => {
      const d = dragRef.current;
      if (!d) {
        el.style.cursor = cb.current.tool !== "none" ? "crosshair" : cb.current.onDrag && near(e) ? "ns-resize" : "";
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
      chart.unsubscribeClick(click);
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

  useEffect(() => {
    drawRef.current?.set(drawings, tf ?? view.interval);
  }, [drawings, tf, view.interval]);

  useEffect(() => {
    if (tool === "none") pendingRef.current = null;
  }, [tool]);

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
