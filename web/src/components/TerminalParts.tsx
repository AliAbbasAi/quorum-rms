/** Shared pieces of the simulator terminal (guided and replay modes), laid out Binance-style (PD-2). */
import { Suspense, lazy, useId, useState, type ReactNode } from "react";

import type { SimView } from "../api/client";
import type { DragHandler } from "./CandleChart";
import { money } from "../lib/format";
import { Link } from "../lib/router";
import { Button } from "./Button";
import { SessionProgress } from "./Progress";
import { ErrorNote } from "./Shell";

export const CandleChart = lazy(() => import("./CandleChart").then((m) => ({ default: m.CandleChart })));

export function Panel({ title, children, className = "" }: { title: string; children: ReactNode; className?: string }) {
  return (
    <section className={`rounded-xl border border-line bg-surface-1 ${className}`} aria-label={title}>
      <h2 className="border-b border-line px-4 py-2.5 text-xs font-medium text-ink-dim">{title}</h2>
      <div className="p-4">{children}</div>
    </section>
  );
}

export function Row({ k, v, tone }: { k: string; v: ReactNode; tone?: "red" | "green" }) {
  return (
    <div className="flex justify-between gap-4 py-0.5 text-sm">
      <span className="text-ink-dim">{k}</span>
      <span className={`num ${tone === "red" ? "text-sell" : tone === "green" ? "text-buy" : "text-ink"}`}>{v}</span>
    </div>
  );
}

export function Chips<T extends string | number>({
  label,
  options,
  value,
  onChange,
  fmt = String,
}: {
  label: string;
  options: T[];
  value: T | null;
  onChange: (v: T | null) => void;
  fmt?: (v: T) => string;
}) {
  return (
    <fieldset className="mt-3">
      <legend className="mb-1.5 text-xs text-ink-dim">{label}</legend>
      <div className="flex flex-wrap gap-1.5">
        {options.map((o) => (
          <button
            key={String(o)}
            type="button"
            aria-pressed={value === o}
            onClick={() => onChange(value === o ? null : o)}
            className={`num min-h-9 rounded-md border px-2.5 text-sm ${
              value === o ? "border-cyan bg-surface-2 text-ink" : "border-line text-ink-dim hover:text-ink"
            }`}
          >
            {fmt(o)}
          </button>
        ))}
      </div>
    </fieldset>
  );
}

/** Keep the candles already on screen; the server sends only those from `first_index` on. */
export function mergeView(prev: SimView | null, next: SimView): SimView {
  if (!prev || next.first_index === 0) return next;
  return { ...next, candles: [...prev.candles.slice(0, next.first_index), ...next.candles], first_index: 0 };
}

// --- shared layout (PD-2, DESIGN.md §2.2: Binance-style terminal) -------------------------

function Stat({ label, value, tone }: { label: string; value: ReactNode; tone?: "buy" | "sell" }) {
  return (
    <div className="min-w-0">
      <p className="text-[11px] text-ink-dim">{label}</p>
      <p className={`num text-sm ${tone === "buy" ? "text-buy" : tone === "sell" ? "text-sell" : "text-ink"}`}>{value}</p>
    </div>
  );
}

/** Room left before a prop floor, as a small bar that empties as you approach it. */
function Room({ label, pct, limit }: { label: string; pct: number | null | undefined; limit: number | null | undefined }) {
  if (pct == null || limit == null || limit <= 0) return null;
  const share = Math.max(0, Math.min(1, pct / limit));
  const tone = share < 0.25 ? "bg-sell" : share < 0.5 ? "bg-amber" : "bg-cyan";
  return (
    <div className="min-w-24">
      <p className="text-[11px] text-ink-dim">{label}</p>
      <div className="mt-1 flex items-center gap-2">
        <span className="relative h-1.5 w-16 rounded-full bg-surface-3" aria-hidden="true">
          <span className={`absolute inset-y-0 left-0 rounded-full ${tone}`} style={{ width: `${share * 100}%` }} />
        </span>
        <span className="num text-xs">{pct.toFixed(2)}%</span>
      </div>
    </div>
  );
}

/** How far the floor sits below the account size, % - the full length of a room bar. */
function roomAtStart(size: number, floor: number | null): number | null {
  return floor == null || size <= 0 ? null : ((size - floor) / size) * 100;
}

function dayStats(view: SimView) {
  const c = view.candles;
  const last = c[c.length - 1];
  if (!last) return null;
  const day = c.filter((x) => x.time > last.time - 86_400);
  const first = day[0] ?? last;
  return {
    high: Math.max(...day.map((x) => x.high)),
    low: Math.min(...day.map((x) => x.low)),
    volume: day.reduce((a, x) => a + x.volume, 0),
    change: ((last.close - first.open) / first.open) * 100,
    up: last.close >= (c[c.length - 2]?.close ?? last.open),
  };
}

function Tabs({ tabs }: { tabs: [string, ReactNode][] }) {
  const [active, setActive] = useState(0);
  const ids = useId();
  return (
    <section className="overflow-hidden rounded-xl border border-line bg-surface-1" aria-label="Positions and history">
      <div role="tablist" aria-label="Positions and history" className="flex gap-1 overflow-x-auto border-b border-line px-2">
        {tabs.map(([label], i) => (
          <button
            key={label}
            role="tab"
            type="button"
            id={`${ids}-t${i}`}
            aria-selected={active === i}
            aria-controls={`${ids}-p${i}`}
            onClick={() => setActive(i)}
            className={`-mb-px min-h-11 shrink-0 border-b-2 px-3 text-sm ${
              active === i ? "border-cyan text-ink" : "border-transparent text-ink-dim hover:text-ink"
            }`}
          >
            {label}
          </button>
        ))}
      </div>
      {tabs.map(([label, body], i) => (
        <div key={label} role="tabpanel" id={`${ids}-p${i}`} aria-labelledby={`${ids}-t${i}`} hidden={active !== i} className="p-4">
          {body}
        </div>
      ))}
    </section>
  );
}

export function TerminalLayout({
  view,
  busy,
  error,
  onEnd,
  onDrag,
  chart,
  controls,
  side,
  position,
  below,
}: {
  view: SimView;
  busy: boolean;
  error: Error | null;
  onEnd: () => void;
  onDrag?: DragHandler;
  chart?: ReactNode; // replaces the default chart (replay mode brings its own)
  controls?: ReactNode;
  side: ReactNode;
  position: ReactNode;
  below?: ReactNode;
}) {
  const last = view.candles[view.candles.length - 1];
  const acc = view.account;
  const pnl = acc.equity - acc.account_size;
  const lim = view.limits;
  const done = view.status !== "active";
  const d = dayStats(view);

  const closed =
    view.trades.length === 0 ? (
      <p className="text-sm text-ink-dim">No closed trades yet.</p>
    ) : (
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead className="text-xs text-ink-dim">
            <tr>
              <th className="pb-2 text-left font-normal">Side</th>
              <th className="pb-2 text-right font-normal">Entry</th>
              <th className="pb-2 text-right font-normal">Exit</th>
              <th className="pb-2 pl-4 text-left font-normal">How it closed</th>
              <th className="pb-2 text-right font-normal">Net</th>
            </tr>
          </thead>
          <tbody>
            {view.trades.slice(-20).reverse().map((t) => (
              <tr key={t.trade_id} className="border-t border-line">
                <td className={`py-1.5 ${t.side === "long" ? "text-buy" : "text-sell"}`}>{t.side === "long" ? "Long" : "Short"}</td>
                <td className="num text-right">{price(t.entry_price)}</td>
                <td className="num text-right">{price(t.exit_price)}</td>
                <td className="pl-4 text-ink-dim">{t.exit_reason.replace(/_/g, " ")}</td>
                <td className={`num text-right ${t.net_pnl < 0 ? "text-sell" : "text-buy"}`}>{money(t.net_pnl)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    );

  return (
    <div className="grid gap-3">
      <header className="flex flex-wrap items-center gap-x-8 gap-y-3 rounded-xl border border-line bg-surface-1 px-4 py-3">
        <div className="flex items-baseline gap-3">
          <h1 className="text-lg font-medium">{view.symbol}</h1>
          <span className="rounded border border-line px-1.5 text-[11px] text-ink-dim">
            Perp · {view.mode === "free" ? view.tf.toUpperCase() : view.interval}
          </span>
        </div>
        {last && d && (
          <>
            <p className={`num text-2xl ${d.up ? "text-buy" : "text-sell"}`} aria-label={`Last price ${price(last.close)}`}>
              {price(last.close)}
            </p>
            <Stat label="24h change" value={`${d.change >= 0 ? "+" : ""}${d.change.toFixed(2)}%`} tone={d.change >= 0 ? "buy" : "sell"} />
            <Stat label="24h high" value={price(d.high)} />
            <Stat label="24h low" value={price(d.low)} />
            <Stat label={`24h volume (${view.symbol.replace("USDT", "")})`} value={d.volume.toLocaleString(undefined, { maximumFractionDigits: 0 })} />
          </>
        )}
        <div className="ml-auto flex flex-wrap items-center gap-x-6 gap-y-2">
          <Stat label="Equity" value={money(acc.equity, acc.currency)} />
          <Stat label="Since start" value={money(pnl, acc.currency)} tone={pnl < 0 ? "sell" : pnl > 0 ? "buy" : undefined} />
          {lim && <Room label="Room to daily floor" pct={lim.daily_buffer_pct} limit={roomAtStart(lim.account_size, lim.daily_floor)} />}
          {lim && <Room label="Room to max loss" pct={lim.max_loss_buffer_pct} limit={roomAtStart(lim.account_size, lim.max_loss_floor)} />}
          {!done && (
            <Button variant="secondary" onClick={onEnd} disabled={busy} sound="tick">
              End session
            </Button>
          )}
        </div>
      </header>

      <p className="flex flex-wrap items-center gap-2 px-1 text-xs text-ink-dim">
        {view.data_origin === "synthetic" && <span className="rounded border border-amber px-2 py-0.5 text-amber">Scripted session</span>}
        <span title={`${view.data.source}. Triggers use the ${view.data.price_basis}.`}>
          {view.data.mode} · Binance USD-M · funding {view.data.funding} · {view.dates_hidden ? "dates hidden" : "real dates"}
        </span>
      </p>

      {done && (
        <div role="status" className={`rounded-xl border p-4 ${view.status === "breached" ? "border-sell" : "border-line"} bg-surface-1`}>
          <p className="text-ink">
            {view.status === "breached" && lim?.breach_rule
              ? `Session stopped: ${lim.breach_rule.replace(/_/g, " ")} limit broken (${lim.breach_value_pct?.toFixed(2)}% against a ${lim.breach_limit_pct}% limit).`
              : (
                <span className="font-display text-5xl leading-none">
                  Session <em className="sweep text-lime">complete</em>.
                </span>
              )}
          </p>
          {view.session_id && (
            <p className="mt-2 flex flex-wrap gap-4 text-sm">
              <Link className="text-cyan underline" href={`/s/${view.session_id}/report`}>Open the report</Link>
              <Link className="text-cyan underline" href={`/s/${view.session_id}/prop`}>Run a prop check</Link>
              <Link className="text-cyan underline" href={`/s/${view.session_id}/analytics`}>Analytics</Link>
              {view.account_id && (
                <Link className="text-cyan underline" href={`/accounts/${view.account_id}`}>Account</Link>
              )}
            </p>
          )}
          {view.session_id && <SessionProgress runId={view.run_id} />}
        </div>
      )}

      <div className="grid items-start gap-3 xl:grid-cols-[minmax(0,1fr)_340px]">
        <div className="grid min-w-0 gap-3">
          <div className="min-w-0 overflow-hidden rounded-xl border border-line bg-surface-1">
            {controls && <div className="border-b border-line">{controls}</div>}
            <div className="p-1">
              <Suspense fallback={<div className="h-[clamp(420px,62vh,680px)]" />}>
                {chart ?? <CandleChart view={view} onDrag={onDrag} />}
              </Suspense>
            </div>
          </div>
          <Tabs
            tabs={[
              ["Positions & orders", position],
              [`Closed trades · ${view.trades.length}`, closed],
              ...(below ? ([["History", below]] as [string, ReactNode][]) : []),
            ]}
          />
        </div>
        <aside className="grid content-start gap-3" aria-label="Order and account">
          {side}
          {error && <ErrorNote error={error} />}
          <Panel title="Account">
            <Row k="Balance" v={money(acc.balance, acc.currency)} />
            <Row k="Equity" v={money(acc.equity, acc.currency)} />
            <Row k="Since start" v={money(pnl, acc.currency)} tone={pnl < 0 ? "red" : pnl > 0 ? "green" : undefined} />
          </Panel>
          {lim && (
            <Panel title={`Limits · ${lim.display_name}`}>
              {lim.daily_floor != null && <Row k="Daily floor" v={money(lim.daily_floor)} />}
              {lim.max_loss_floor != null && <Row k="Max-loss floor" v={money(lim.max_loss_floor)} />}
              {lim.open_risk_floor != null && <Row k="Open-loss floor" v={money(lim.open_risk_floor)} />}
              {lim.daily_buffer != null && (
                <Row k="Room to daily floor" v={`${money(lim.daily_buffer)} · ${lim.daily_buffer_pct?.toFixed(2)}%`} tone={lim.daily_buffer < 0 ? "red" : undefined} />
              )}
              {lim.max_loss_buffer != null && (
                <Row k="Room to max-loss floor" v={`${money(lim.max_loss_buffer)} · ${lim.max_loss_buffer_pct?.toFixed(2)}%`} tone={lim.max_loss_buffer < 0 ? "red" : undefined} />
              )}
              <p className="mt-2 text-xs text-ink-dim">Checked on every candle at its worst price, open positions included.</p>
            </Panel>
          )}
        </aside>
      </div>

    </div>
  );
}

export function price(v: number): string {
  return v.toLocaleString(undefined, { minimumFractionDigits: 1, maximumFractionDigits: 2 });
}

