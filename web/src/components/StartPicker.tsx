/**
 * Pick the backtest start by clicking a candle (SIM_SPEC_V2 §1). Shows daily or 4-hour candles from
 * the earliest allowed start to the latest one; a click sets the start to that candle's open time.
 * The date field next to it stays the keyboard way to do the same.
 */
import {
  CandlestickSeries,
  ColorType,
  createChart,
  createSeriesMarkers,
  type IChartApi,
  type ISeriesApi,
  type ISeriesMarkersPluginApi,
  type MouseEventParams,
  type Time,
  type UTCTimestamp,
} from "lightweight-charts";
import { useEffect, useRef } from "react";

import type { Candle } from "../api/client";

const css = (name: string) => getComputedStyle(document.documentElement).getPropertyValue(name).trim() || "#888";

/** "YYYY-MM-DDTHH:mm" in UTC, the value of a datetime-local field read as UTC. */
export function toField(sec: number): string {
  return new Date(sec * 1000).toISOString().slice(0, 16);
}

export function fromField(v: string): number | null {
  if (!v) return null;
  const ms = Date.parse(`${v}:00Z`);
  return Number.isFinite(ms) ? ms / 1000 : null;
}

export function StartPicker({ candles, value, onPick }: { candles: Candle[]; value: string; onPick: (v: string) => void }) {
  const host = useRef<HTMLDivElement>(null);
  const chartRef = useRef<IChartApi | null>(null);
  const seriesRef = useRef<ISeriesApi<"Candlestick"> | null>(null);
  const markRef = useRef<ISeriesMarkersPluginApi<Time> | null>(null);
  const pick = useRef(onPick);

  useEffect(() => {
    pick.current = onPick;
  }, [onPick]);

  useEffect(() => {
    const el = host.current;
    if (!el || typeof window.matchMedia !== "function") return;
    const chart = createChart(el, {
      layout: { background: { type: ColorType.Solid, color: "transparent" }, textColor: css("--color-ink-dim"), fontFamily: "DM Mono" },
      grid: { vertLines: { visible: false }, horzLines: { color: css("--color-surface-2") } },
      rightPriceScale: { borderColor: css("--color-line") },
      timeScale: { borderColor: css("--color-line"), minBarSpacing: 0.05 }, // fit years of daily candles
      autoSize: true,
    });
    const series = chart.addSeries(CandlestickSeries, {
      upColor: css("--color-green"),
      downColor: css("--color-red"),
      borderVisible: false,
      wickUpColor: css("--color-green"),
      wickDownColor: css("--color-red"),
    });
    const click = (p: MouseEventParams<Time>) => {
      if (p.time !== undefined) pick.current(toField(p.time as number));
    };
    chart.subscribeClick(click);
    chartRef.current = chart;
    seriesRef.current = series;
    markRef.current = createSeriesMarkers(series, []);
    return () => {
      chart.unsubscribeClick(click);
      chart.remove();
      chartRef.current = seriesRef.current = markRef.current = null;
    };
  }, []);

  useEffect(() => {
    seriesRef.current?.setData(candles.map((c) => ({ time: c.time as UTCTimestamp, open: c.open, high: c.high, low: c.low, close: c.close })));
    chartRef.current?.timeScale().fitContent();
  }, [candles]);

  useEffect(() => {
    const at = fromField(value);
    // mark the candle that holds the chosen start
    const held = at === null ? undefined : [...candles].reverse().find((c) => c.time <= at);
    markRef.current?.setMarkers(
      held ? [{ time: held.time as UTCTimestamp, position: "aboveBar", shape: "arrowDown", color: css("--color-cyan"), text: "Start" }] : [],
    );
  }, [value, candles]);

  return (
    <figure>
      <div ref={host} className="h-48 w-full cursor-crosshair" />
      <figcaption className="mt-1 text-xs text-ink-dim">Click a candle to start the replay there, or type the date above.</figcaption>
    </figure>
  );
}
