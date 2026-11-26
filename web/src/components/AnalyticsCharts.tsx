/**
 * Analytics charts (D-034): closed-trade equity with its drawdown underneath, and daily P&L bars.
 * Values come from the API (chart series, D-024); nothing is computed here.
 */
import { ColorType, HistogramSeries, LineSeries, createChart, type Time, type UTCTimestamp } from "lightweight-charts";
import { useEffect, useRef } from "react";

import type { AnalyticsOut } from "../api/client";
import { money } from "../lib/format";

const css = (name: string) => getComputedStyle(document.documentElement).getPropertyValue(name).trim() || "#888";

function base(el: HTMLElement) {
  return createChart(el, {
    layout: { background: { type: ColorType.Solid, color: "transparent" }, textColor: css("--color-ink-dim"), fontFamily: "DM Mono" },
    grid: { vertLines: { visible: false }, horzLines: { color: css("--color-surface-2") } },
    rightPriceScale: { borderColor: css("--color-line") },
    timeScale: { borderColor: css("--color-line"), timeVisible: true, minBarSpacing: 0.5 },
    handleScroll: false,
    handleScale: false,
    autoSize: true,
  });
}

export function EquityChart({ data }: { data: AnalyticsOut }) {
  const host = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const el = host.current;
    if (!el || data.equity.length === 0 || typeof window.matchMedia !== "function") return;
    const chart = base(el);
    // x = trade number: an account may chain sessions that replayed overlapping periods
    chart.applyOptions({
      timeScale: { tickMarkFormatter: (t: Time) => `#${String(t)}` },
      localization: { timeFormatter: (t: Time) => `Trade ${String(t)}`, priceFormatter: (p: number) => money(p) },
    });
    const times = data.equity.map((_, i) => i + 1);
    const bal = chart.addSeries(LineSeries, { color: css("--color-cyan"), lineWidth: 2, priceLineVisible: false, title: "Balance" });
    bal.setData(data.equity.map((p, i) => ({ time: times[i] as UTCTimestamp, value: p.balance })));
    const dd = chart.addSeries(HistogramSeries, {
      priceScaleId: "dd",
      color: `${css("--color-red")}88`,
      priceLineVisible: false,
      lastValueVisible: false,
      title: "Drawdown",
      priceFormat: { type: "custom", formatter: (v: number) => `${v.toFixed(1)}%` },
    });
    chart.priceScale("dd").applyOptions({ scaleMargins: { top: 0.75, bottom: 0 } });
    dd.setData(data.equity.map((p, i) => ({ time: times[i] as UTCTimestamp, value: -p.drawdown_pct })));
    chart.timeScale().fitContent();
    return () => chart.remove();
  }, [data]);
  if (data.equity.length === 0) return <p className="text-sm text-ink-dim">No closed trades yet.</p>;
  const last = data.equity[data.equity.length - 1];
  return (
    <figure>
      <div ref={host} className="h-72 w-full" />
      <figcaption className="mt-2 text-xs text-ink-dim">
        Balance after each of {data.equity.length} closed trades, net of fees and funding
        {last ? <>, ending at <span className="num">{money(last.balance)}</span></> : null}. Red bars underneath: drawdown from the running peak.
      </figcaption>
    </figure>
  );
}

export function DailyChart({ data }: { data: AnalyticsOut }) {
  const host = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const el = host.current;
    if (!el || data.daily.length === 0 || typeof window.matchMedia !== "function") return;
    const chart = base(el);
    chart.applyOptions({ timeScale: { timeVisible: false } });
    const s = chart.addSeries(HistogramSeries, { priceLineVisible: false, lastValueVisible: false });
    s.setData(
      data.daily.map((d) => ({
        time: (Date.parse(`${d.day}T00:00:00Z`) / 1000) as UTCTimestamp,
        value: d.net_pnl,
        color: d.net_pnl >= 0 ? css("--color-green") : css("--color-red"),
      })),
    );
    chart.timeScale().fitContent();
    return () => chart.remove();
  }, [data]);
  if (data.daily.length === 0) return <p className="text-sm text-ink-dim">No dated trades.</p>;
  return (
    <figure>
      <div ref={host} className="h-48 w-full" />
      <figcaption className="mt-2 text-xs text-ink-dim">Net P&L per UTC day of the close, {data.daily.length} days.</figcaption>
    </figure>
  );
}
