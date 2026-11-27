/**
 * Ensemble event chart: the candles that had closed by the event time, nothing after it.
 */
import { CandlestickSeries, ColorType, createChart } from "lightweight-charts";
import type { Time, UTCTimestamp } from "lightweight-charts";
import { useEffect, useRef } from "react";

import type { Candle } from "../api/client";

const css = (name: string) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();

export function EventChart({ candles, label }: { candles: Candle[]; label: string }) {
  const host = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const el = host.current;
    if (!el) return;
    const chart = createChart(el, {
      layout: { background: { type: ColorType.Solid, color: "transparent" }, textColor: css("--color-ink-dim"), fontFamily: "DM Mono" },
      grid: { vertLines: { color: css("--color-surface-2") }, horzLines: { color: css("--color-surface-2") } },
      rightPriceScale: { borderColor: css("--color-line") },
      timeScale: { borderColor: css("--color-line"), timeVisible: true, secondsVisible: false },
      autoSize: true,
    });
    const series = chart.addSeries(CandlestickSeries, {
      upColor: css("--color-green"),
      downColor: css("--color-red"),
      borderVisible: false,
      wickUpColor: css("--color-green"),
      wickDownColor: css("--color-red"),
    });
    series.setData(candles.map((c) => ({ time: c.time as UTCTimestamp as Time, open: c.open, high: c.high, low: c.low, close: c.close })));
    chart.timeScale().fitContent();
    return () => chart.remove();
  }, [candles]);
  return (
    <figure>
      <div ref={host} className="h-72 w-full" />
      <figcaption className="mt-2 text-xs text-ink-dim">
        {candles.length} candles up to the event time ({label}); nothing after it is shown or used
      </figcaption>
    </figure>
  );
}

export default EventChart;
