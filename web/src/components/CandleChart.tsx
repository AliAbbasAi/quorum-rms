/**
 * Replay chart: the candles visible at the current decision point, fills and exits marked,
 * the open position's entry / stop / target as price lines. Times are shifted (D-028).
 */
import {
  CandlestickSeries,
  ColorType,
  LineStyle,
  createChart,
  createSeriesMarkers,
  type IChartApi,
  type ISeriesApi,
  type ISeriesMarkersPluginApi,
  type IPriceLine,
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

export function CandleChart({ view }: { view: SimView }) {
  const host = useRef<HTMLDivElement>(null);
  const chartRef = useRef<IChartApi | null>(null);
  const seriesRef = useRef<ISeriesApi<"Candlestick"> | null>(null);
  const markersRef = useRef<ISeriesMarkersPluginApi<Time> | null>(null);
  const linesRef = useRef<IPriceLine[]>([]);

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
    return () => {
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
    linesRef.current.forEach((l) => series.removePriceLine(l));
    linesRef.current = [];
    const p = view.position;
    if (p) {
      const add = (price: number | null | undefined, title: string, color: string, style: LineStyle) => {
        if (price === null || price === undefined) return;
        linesRef.current.push(series.createPriceLine({ price, title, color, lineStyle: style, lineWidth: 1, axisLabelVisible: true }));
      };
      add(p.avg_entry, "Entry", css("--color-ink-dim"), LineStyle.Solid);
      add(p.stop, "Stop", css("--color-red"), LineStyle.Dashed);
      add(p.target, "Target", css("--color-green"), LineStyle.Dashed);
    }
    chartRef.current?.timeScale().scrollToRealTime();
  }, [view]);

  const last = view.candles[view.candles.length - 1];
  return (
    <figure className="h-full">
      <div ref={host} className="h-[420px] w-full" />
      <figcaption className="sr-only">
        {view.symbol} {view.interval} candles, {view.candles.length} shown
        {last ? `, last close ${last.close}` : ""}. Dates are shifted to hide the real period.
      </figcaption>
    </figure>
  );
}
