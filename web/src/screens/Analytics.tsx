/**
 * Analytics (STE-3, D-034): one session or an account since its last reset. Summary figures are
 * `Measured`; charts, calendar and tables show the API's series. Prototype polish until PD (D-027).
 */
import { Suspense, lazy, useMemo, useState } from "react";

import { api, type AnalyticsOut, type MetricResult, type TradeOut } from "../api/client";
import { Measured } from "../components/Measured";
import { ErrorNote, Loading } from "../components/Shell";
import { Panel, price } from "../components/TerminalParts";
import { formatValue, money } from "../lib/format";
import { Link, useTitle } from "../lib/router";
import { useAsync } from "../lib/useAsync";

const EquityChart = lazy(() => import("../components/AnalyticsCharts").then((m) => ({ default: m.EquityChart })));
const DailyChart = lazy(() => import("../components/AnalyticsCharts").then((m) => ({ default: m.DailyChart })));

const GROUP_LABEL: Record<string, string> = { side: "Side", symbol: "Market", exit_reason: "How it closed" };

function cell(r: MetricResult): string {
  const m = r.measured;
  if (m.status !== "computed" || m.value == null) return m.status === "insufficient_data" ? "not enough trades" : "n/a";
  return formatValue(m.value, m.unit);
}

function moneyOf(m: AnalyticsOut["net_pnl"]): string {
  return m.status === "computed" && m.value != null ? money(m.value) : "n/a";
}

/** Month grid of daily net P&L (UTC days). */
function Calendar({ daily }: { daily: AnalyticsOut["daily"] }) {
  const months = useMemo(() => {
    const by = new Map<string, Map<number, { net: number; n: number }>>();
    for (const d of daily) {
      const key = d.day.slice(0, 7);
      if (!by.has(key)) by.set(key, new Map());
      by.get(key)?.set(Number(d.day.slice(8, 10)), { net: d.net_pnl, n: d.trades });
    }
    return [...by.entries()];
  }, [daily]);
  const max = Math.max(1, ...daily.map((d) => Math.abs(d.net_pnl)));
  if (months.length === 0) return <p className="text-sm text-ink-dim">No dated trades.</p>;
  return (
    <div className="grid gap-4 sm:grid-cols-2">
      {months.map(([ym, days]) => {
        const [y, m] = ym.split("-").map(Number) as [number, number];
        const first = new Date(Date.UTC(y, m - 1, 1)).getUTCDay(); // 0 = Sunday
        const count = new Date(Date.UTC(y, m, 0)).getUTCDate();
        const lead = (first + 6) % 7; // weeks start on Monday
        return (
          <div key={ym}>
            <p className="mb-1 text-xs text-ink-dim">{new Date(Date.UTC(y, m - 1, 1)).toLocaleDateString("en-GB", { month: "long", year: "numeric", timeZone: "UTC" })}</p>
            <div className="grid grid-cols-7 gap-1 text-center text-[10px] text-ink-dim">
              {["Mo", "Tu", "We", "Th", "Fr", "Sa", "Su"].map((w) => (
                <span key={w}>{w}</span>
              ))}
              {Array.from({ length: lead }, (_, i) => (
                <span key={`l${i}`} />
              ))}
              {Array.from({ length: count }, (_, i) => {
                const v = days.get(i + 1);
                const a = v ? 0.2 + (0.8 * Math.abs(v.net)) / max : 0;
                const bg = v ? (v.net >= 0 ? `rgba(61, 214, 140, ${a})` : `rgba(240, 68, 56, ${a})`) : "transparent";
                return (
                  <span
                    key={i}
                    className={`num rounded border border-line py-1 ${a >= 0.55 ? "text-black" : "text-ink"}`}
                    style={{ background: bg }}
                    title={v ? `${ym}-${String(i + 1).padStart(2, "0")}: ${money(v.net)} over ${v.n} trades` : undefined}
                    aria-label={v ? `${i + 1}: ${money(v.net)}, ${v.n} trades` : `${i + 1}: no trades`}
                  >
                    {i + 1}
                  </span>
                );
              })}
            </div>
          </div>
        );
      })}
    </div>
  );
}

function TradeList({ sessionId, data }: { sessionId: string; data: AnalyticsOut }) {
  const trades = useAsync(() => api.trades(sessionId, { limit: 500 }), [sessionId]);
  const [side, setSide] = useState("all");
  const [outcome, setOutcome] = useState("all");
  const [how, setHow] = useState("all");
  const closeTime = useMemo(() => new Map(data.equity.map((p) => [p.trade_id, p.time])), [data]);
  if (trades.status === "loading") return <Loading what="trades" />;
  if (trades.status === "error") return <ErrorNote error={trades.error} />;
  const rows = trades.data.trades.filter(
    (t: TradeOut) => (side === "all" || t.side === side) && (outcome === "all" || t.outcome === outcome) && (how === "all" || (t.exit_reason ?? "unknown") === how),
  );
  const hows = [...new Set(trades.data.trades.map((t) => t.exit_reason ?? "unknown"))];
  const select = (label: string, value: string, set: (v: string) => void, opts: string[]) => (
    <label className="flex items-center gap-2 text-xs text-ink-dim">
      {label}
      <select value={value} onChange={(e) => set(e.target.value)} className="min-h-9 rounded-md border border-line bg-surface-2 px-2 text-ink">
        {["all", ...opts].map((o) => (
          <option key={o} value={o}>
            {o.replace("_", " ")}
          </option>
        ))}
      </select>
    </label>
  );
  return (
    <>
      <div className="mb-3 flex flex-wrap gap-3">
        {select("Side", side, setSide, ["long", "short"])}
        {select("Result", outcome, setOutcome, ["win", "loss", "scratch"])}
        {select("Closed by", how, setHow, hows)}
        <span className="ml-auto self-center text-xs text-ink-dim">{rows.length} of {trades.data.trades.length} trades</span>
      </div>
      <div className="max-h-80 overflow-auto" tabIndex={0} role="region" aria-label="Trade list">
        <table className="w-full text-sm">
          <thead className="text-xs text-ink-dim">
            <tr>
              {["Closed (UTC)", "Side", "Entry", "Exit", "Closed by", "Fees", "Net", "R"].map((h, i) => (
                <th key={h} className={`pb-1 pr-3 font-normal ${i >= 2 && h !== "Closed by" ? "text-right" : "text-left"}`}>
                  {h}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((t) => {
              const ts = closeTime.get(t.trade_id);
              return (
                <tr key={t.trade_id}>
                  <td className="num py-0.5 pr-3 text-ink-dim">{ts ? new Date(ts * 1000).toISOString().slice(0, 16).replace("T", " ") : ""}</td>
                  <td className="pr-3">{t.side}</td>
                  <td className="num pr-3 text-right">{price(t.entry_price)}</td>
                  <td className="num pr-3 text-right">{price(t.exit_price)}</td>
                  <td className="pr-3 text-ink-dim">{(t.exit_reason ?? "unknown").replace("_", " ")}</td>
                  <td className="num pr-3 text-right">{t.fees != null ? money(t.fees) : ""}</td>
                  <td className={`num pr-3 text-right ${t.net_pnl < 0 ? "text-red" : "text-green"}`}>{money(t.net_pnl)}</td>
                  <td className="num text-right">{t.r_multiple != null ? t.r_multiple.toFixed(2) : ""}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </>
  );
}

export function AnalyticsView({ data, sessionId, title }: { data: AnalyticsOut; sessionId?: string; title: string }) {
  const groups = ["side", "symbol", "exit_reason"].map((by) => [by, data.groups.filter((g) => g.by === by)] as const);
  return (
    <div className="grid gap-4">
      <header className="flex flex-wrap items-baseline justify-between gap-3">
        <h1 className="font-display text-4xl font-black">{title}</h1>
        <span className="text-xs text-ink-dim">
          {data.trades} closed trades{data.start_balance != null ? ` · started with ${money(data.start_balance)}` : ""}
          {data.net_pnl.data_origin === "synthetic" ? " · synthetic data" : ""}
        </span>
      </header>
      <div className="grid gap-4 sm:grid-cols-3">
        <Measured label="Net P&L" m={data.net_pnl} />
        <Measured label="Return" m={data.return_pct} />
        <Measured label="Max drawdown" m={data.max_drawdown_pct} />
      </div>
      <Panel title="Equity and drawdown">
        <Suspense fallback={<div className="h-72" />}>
          <EquityChart data={data} />
        </Suspense>
      </Panel>
      <div className="grid gap-4 lg:grid-cols-2">
        <Panel title="Daily P&L">
          <Suspense fallback={<div className="h-48" />}>
            <DailyChart data={data} />
          </Suspense>
        </Panel>
        <Panel title="Calendar">
          <Calendar daily={data.daily} />
        </Panel>
      </div>
      <div className="grid gap-4 lg:grid-cols-[2fr_1fr]">
        <Panel title="Breakdown">
          <table className="w-full text-sm">
            <thead className="text-xs text-ink-dim">
              <tr>
                {["", "Trades", "Net P&L", "Win rate", "Expectancy", "Profit factor"].map((h, i) => (
                  <th key={i} className={`pb-1 pr-3 font-normal ${i ? "text-right" : "text-left"}`}>
                    {h}
                  </th>
                ))}
              </tr>
            </thead>
            {groups.map(([by, rows]) => (
              <tbody key={by}>
                <tr>
                  <td colSpan={6} className="pt-2 text-xs text-ink-dim">
                    {GROUP_LABEL[by]}
                  </td>
                </tr>
                {rows.map((g) => (
                  <tr key={g.key}>
                    <td className="pr-3">{g.key.replace("_", " ")}</td>
                    <td className="num pr-3 text-right">{g.trades}</td>
                    <td className={`num pr-3 text-right ${(g.net_pnl.value ?? 0) < 0 ? "text-red" : ""}`}>{moneyOf(g.net_pnl)}</td>
                    <td className="num pr-3 text-right">{cell(g.win_rate)}</td>
                    <td className="num pr-3 text-right">{cell(g.expectancy)}</td>
                    <td className="num text-right">{cell(g.profit_factor)}</td>
                  </tr>
                ))}
              </tbody>
            ))}
          </table>
          <p className="mt-2 text-xs text-ink-dim">Win rate, expectancy and profit factor use the report's definitions and need enough trades in the group.</p>
        </Panel>
        <Panel title="Costs">
          {(
            [
              ["Gross P&L", data.costs.gross_pnl],
              ["Fees", data.costs.fees],
              ["Funding (+ received)", data.costs.funding],
              ["Slippage cost", data.costs.slippage],
              ["Net P&L", data.costs.net_pnl],
            ] as const
          ).map(([k, m]) => (
            <div key={k} className="flex justify-between gap-4 py-0.5 text-sm">
              <span className="text-ink-dim">{k}</span>
              <span className="num text-ink" title={m.status !== "computed" ? (m.reason ?? "") : undefined}>
                {m.status === "computed" ? moneyOf(m) : "n/a"}
              </span>
            </div>
          ))}
          <p className="mt-2 text-xs text-ink-dim">Slippage is already inside fill prices; it is shown so you can see what it cost.</p>
        </Panel>
      </div>
      {sessionId && (
        <Panel title="Trades">
          <TradeList sessionId={sessionId} data={data} />
        </Panel>
      )}
      {data.notes.length > 0 && <p className="text-xs text-ink-dim">{data.notes.join(" ")}</p>}
    </div>
  );
}

export function SessionAnalyticsScreen({ id }: { id: string }) {
  useTitle("Analytics");
  const a = useAsync(() => api.sessionAnalytics(id), [id]);
  if (a.status === "loading") return <Loading what="analytics" />;
  if (a.status === "error") return <ErrorNote error={a.error} />;
  return <AnalyticsView data={a.data} sessionId={id} title="Session analytics" />;
}

export function AccountScreen({ id }: { id: string }) {
  useTitle("Account");
  const acc = useAsync(() => api.account(id), [id]);
  const a = useAsync(() => api.accountAnalytics(id), [id]);
  if (a.status === "loading" || acc.status === "loading") return <Loading what="account analytics" />;
  if (a.status === "error") return <ErrorNote error={a.error} />;
  if (acc.status === "error") return <ErrorNote error={acc.error} />;
  return (
    <div className="grid gap-4">
      <p className="text-sm text-ink-dim">
        <Link href="/sim" className="text-cyan underline">
          Back to the simulator
        </Link>{" "}
        · {acc.data.name} · balance <span className="num text-ink">{money(acc.data.balance)}</span> · {acc.data.status} · {acc.data.sessions} sessions
      </p>
      <AnalyticsView data={a.data} title={`${acc.data.name}: since ${acc.data.reset_at ? "the last reset" : "it was opened"}`} />
    </div>
  );
}
