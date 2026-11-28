/**
 * Prop timeline (DESIGN §5.5): account balance after each closed trade against the daily and
 * max-loss floors, breach marked. X axis = trade number (journals may have no timestamps).
 */
import {
  ColorType,
  LineSeries,
  LineStyle,
  createChart,
  createSeriesMarkers,
  type Time,
  type UTCTimestamp,
} from "lightweight-charts";
import { useEffect, useRef } from "react";

import type { PropResult } from "../api/client";
import { money } from "../lib/format";

const css = (name: string) => getComputedStyle(document.documentElement).getPropertyValue(name).trim() || "#888";

export function PropChart({ result }: { result: PropResult }) {
  const host = useRef<HTMLDivElement>(null);
  const points = result.timeline;

  useEffect(() => {
    const el = host.current;
    if (!el || points.length === 0 || typeof window.matchMedia !== "function") return;
    const chart = createChart(el, {
      height: 320,
      layout: { background: { type: ColorType.Solid, color: "transparent" }, textColor: css("--color-ink-dim"), fontFamily: "DM Mono" },
      grid: { vertLines: { color: css("--color-line") }, horzLines: { color: css("--color-line") } },
      rightPriceScale: { borderColor: css("--color-line") },
      timeScale: { borderColor: css("--color-line"), rightOffset: 4, tickMarkFormatter: (t: Time) => `#${String(t)}` },
      localization: { timeFormatter: (t: Time) => `Trade ${String(t)}`, priceFormatter: (p: number) => money(p) },
      handleScroll: false,
      handleScale: false,
      autoSize: true,
    });
    const t = (e: number) => (e + 1) as UTCTimestamp;
    const balance = chart.addSeries(LineSeries, { color: css("--color-cyan"), lineWidth: 2, title: "Balance", priceLineVisible: false });
    balance.setData(points.map((p) => ({ time: t(p.event), value: p.balance })));
    const maxFloor = points.filter((p) => p.max_loss_floor !== null && p.max_loss_floor !== undefined);
    if (maxFloor.length) {
      const s = chart.addSeries(LineSeries, { color: css("--color-ink-dim"), lineWidth: 1, lineStyle: LineStyle.Dashed, title: "Max-loss floor", priceLineVisible: false });
      s.setData(maxFloor.map((p) => ({ time: t(p.event), value: p.max_loss_floor as number })));
    }
    const dayFloor = points.filter((p) => p.daily_floor !== null && p.daily_floor !== undefined);
    if (dayFloor.length) {
      const s = chart.addSeries(LineSeries, { color: css("--color-amber"), lineWidth: 1, lineStyle: LineStyle.Dotted, title: "Daily floor", priceLineVisible: false });
      s.setData(dayFloor.map((p) => ({ time: t(p.event), value: p.daily_floor as number })));
    }
    if (result.breach) {
      const at = points.find((p) => p.trade_id === result.breach?.trade_id);
      if (at) {
        createSeriesMarkers(balance, [
          { time: t(at.event), position: "belowBar", color: css("--color-ink"), shape: "arrowUp", text: "Breach" },
        ]);
      }
    }
    chart.timeScale().fitContent();
    return () => chart.remove();
  }, [points, result.breach]);

  if (points.length === 0) return null;
  const last = points[points.length - 1];
  const hasMax = points.some((p) => p.max_loss_floor !== null && p.max_loss_floor !== undefined);
  const hasDaily = points.some((p) => p.daily_floor !== null && p.daily_floor !== undefined);
  return (
    <figure className="rounded-lg border border-line bg-surface-1 p-4">
      <div ref={host} className="h-80 w-full" />
      <figcaption className="mt-3 text-xs text-ink-dim">
        Account balance after each of {points.length} closed trades
        {last ? <>, ending at <span className="num">{money(last.balance)}</span></> : null}.
        {hasMax ? " Dashed grey: max-loss floor." : ""}
        {hasDaily ? " Dotted amber: daily floor." : " No daily floor shown: this export has no dates."}
        {result.breach ? " Arrow: the trade that breached." : ""}
      </figcaption>
    </figure>
  );
}
