/**
 * Replay chart: the candles visible now, fills and exits marked at their actual price, and the
 * position's entry / stop / target plus open orders as price lines. Stop, target and order lines
 * can be dragged (D-030): the drop is sent to the server, which checks the side and refuses an
 * invalid level, so the line snaps back. Times are shifted (D-028).
 */
import {
  CandlestickSeries,
  ColorType,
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

/** key: "sl", "tp" or "order:<id>" */
export type DragHandler = (key: string, price: number) => void;

interface Line {
  key: string;
  line: IPriceLine;
  price: number;
  draggable: boolean;
}

const GRAB_PX = 6;

export function CandleChart({ view, onDrag }: { view: SimView; onDrag?: DragHandler }) {
  const host = useRef<HTMLDivElement>(null);
  const chartRef = useRef<IChartApi | null>(null);
  const seriesRef = useRef<ISeriesApi<"Candlestick"> | null>(null);
  const markersRef = useRef<ISeriesMarkersPluginApi<Time> | null>(null);
  const linesRef = useRef<Line[]>([]);
  const dragRef = useRef<Line | null>(null);
  const onDragRef = useRef<DragHandler | undefined>(onDrag);

  useEffect(() => {
    onDragRef.current = onDrag;
  }, [onDrag]);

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
    chartRef.current = chart;
    seriesRef.current = series;
    markersRef.current = createSeriesMarkers(series, []);

    // drag: capture phase, so the chart does not pan while a line is being moved
    const y = (e: PointerEvent) => e.clientY - el.getBoundingClientRect().top;
    const near = (e: PointerEvent) =>
      linesRef.current.find((l) => {
        const c = l.draggable ? series.priceToCoordinate(l.price) : null;
        return c !== null && Math.abs(c - y(e)) <= GRAB_PX;
      }) ?? null;
    const down = (e: PointerEvent) => {
      const hit = onDragRef.current ? near(e) : null;
      if (!hit) return;
      dragRef.current = hit;
      el.setPointerCapture(e.pointerId);
      e.stopPropagation();
      e.preventDefault();
    };
    const move = (e: PointerEvent) => {
      const d = dragRef.current;
      if (!d) {
        el.style.cursor = onDragRef.current && near(e) ? "ns-resize" : "";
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
      onDragRef.current?.(d.key, Number(d.price.toFixed(2)));
    };
    el.addEventListener("pointerdown", down, true);
    el.addEventListener("pointermove", move, true);
    el.addEventListener("pointerup", up, true);
    return () => {
      el.removeEventListener("pointerdown", down, true);
      el.removeEventListener("pointermove", move, true);
      el.removeEventListener("pointerup", up, true);
      chart.remove();
      chartRef.current = null;
      seriesRef.current = null;
      markersRef.current = null;
      linesRef.current = [];
    };
  }, []);

  useEffect(() => {
    const series = seriesRef.current;
    if (!series) return;
    series.setData(view.candles.map((c) => ({ time: c.time as UTCTimestamp, open: c.open, high: c.high, low: c.low, close: c.close })));
    const marks: SeriesMarker<Time>[] = view.markers.map((m) => {
      const bad = m.kind === "stop" || m.kind === "liquidation" || m.kind === "breach";
      const buy = (m.kind === "entry" || m.kind === "add") === (m.side === "long");
      // pinned to the actual fill price, not above/below the candle
      return {
        time: m.time as UTCTimestamp,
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
    chartRef.current?.timeScale().scrollToRealTime();
  }, [view]);

  const last = view.candles[view.candles.length - 1];
  return (
    <figure className="h-full">
      <div ref={host} className="h-[420px] w-full touch-none" />
      <figcaption className="sr-only">
        {view.symbol} {view.interval} candles, {view.candles.length} shown
        {last ? `, last close ${last.close}` : ""}. Dates are shifted to hide the real period.
        {onDrag ? " Stop loss, take profit and open order lines can be dragged; the same levels can be edited in the panels." : ""}
      </figcaption>
    </figure>
  );
}
