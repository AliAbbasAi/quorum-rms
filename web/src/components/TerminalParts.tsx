/** Shared pieces of the simulator terminal (guided and replay modes). Prototype polish (D-027). */
import { Suspense, lazy, type ReactNode } from "react";

import type { SimView } from "../api/client";
import type { DragHandler } from "./CandleChart";
import { money } from "../lib/format";
import { Link } from "../lib/router";
import { Button } from "./Button";
import { ErrorNote } from "./Shell";

export const CandleChart = lazy(() => import("./CandleChart").then((m) => ({ default: m.CandleChart })));

export function Panel({ title, children, className = "" }: { title: string; children: ReactNode; className?: string }) {
  return (
    <section className={`rounded-lg border border-line bg-surface-1 ${className}`} aria-label={title}>
      <h2 className="border-b border-line px-4 py-2 text-xs text-ink-dim">{title}</h2>
      <div className="p-4">{children}</div>
    </section>
  );
}

export function Row({ k, v, tone }: { k: string; v: ReactNode; tone?: "red" | "green" }) {
  return (
    <div className="flex justify-between gap-4 py-0.5 text-sm">
      <span className="text-ink-dim">{k}</span>
      <span className={`num ${tone === "red" ? "text-red" : tone === "green" ? "text-green" : "text-ink"}`}>{v}</span>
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

// --- shared layout ------------------------------------------------------------------------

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

  return (
    <div className="grid gap-4">
      <header className="flex flex-wrap items-baseline justify-between gap-3">
        <h1 className="text-xl font-medium">
          {view.symbol} <span className="text-ink-dim">perpetual · {view.mode === "free" ? view.tf.toUpperCase() : view.interval}</span>
          {last && <span className="num ml-3 text-ink">{last.close.toLocaleString()}</span>}
        </h1>
        <div className="flex items-center gap-3 text-xs text-ink-dim">
          {view.data_origin === "synthetic" && <span className="rounded border border-amber px-2 py-0.5 text-amber">Scripted session</span>}
          <span title={`${view.data.source}. Triggers use the ${view.data.price_basis}.`}>
            {view.data.mode} · Binance USD-M · funding {view.data.funding} · {view.dates_hidden ? "dates hidden" : "real dates"}
          </span>
          {!done && (
            <Button variant="secondary" onClick={onEnd} disabled={busy} sound="tick">
              End session
            </Button>
          )}
        </div>
      </header>

      {done && (
        <div role="status" className={`rounded-lg border p-4 ${view.status === "breached" ? "border-red" : "border-line"} bg-surface-1`}>
          <p className="text-ink">
            {view.status === "breached" && lim?.breach_rule
              ? `Session stopped: ${lim.breach_rule.replace(/_/g, " ")} limit broken (${lim.breach_value_pct?.toFixed(2)}% against a ${lim.breach_limit_pct}% limit).`
              : "Session finished."}
          </p>
          {view.session_id && (
            <p className="mt-2 flex gap-4 text-sm">
              <Link className="text-cyan underline" href={`/s/${view.session_id}/report`}>Open the report</Link>
              <Link className="text-cyan underline" href={`/s/${view.session_id}/prop`}>Run a prop check</Link>
              <Link className="text-cyan underline" href={`/s/${view.session_id}/analytics`}>Analytics</Link>
              {view.account_id && (
                <Link className="text-cyan underline" href={`/accounts/${view.account_id}`}>Account</Link>
              )}
            </p>
          )}
        </div>
      )}

      <div className="grid gap-4 lg:grid-cols-[1fr_320px]">
        <div className="grid content-start gap-2">
          {controls}
          <div className="rounded-lg border border-line bg-surface-1 p-2">
            <Suspense fallback={<div className="h-[420px]" />}>
              {chart ?? <CandleChart view={view} onDrag={onDrag} />}
            </Suspense>
          </div>
        </div>
        <div className="grid content-start gap-4">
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
        </div>
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        {position}
        <Panel title={`Closed trades · ${view.trades.length}`}>
          {view.trades.length === 0 ? (
            <p className="text-sm text-ink-dim">None yet.</p>
          ) : (
            <table className="w-full text-sm">
              <thead className="text-xs text-ink-dim">
                <tr>
                  <th className="pb-1 text-left font-normal">Side</th>
                  <th className="pb-1 text-right font-normal">Entry</th>
                  <th className="pb-1 text-right font-normal">Exit</th>
                  <th className="pb-1 pl-3 text-left font-normal">How</th>
                  <th className="pb-1 text-right font-normal">Net</th>
                </tr>
              </thead>
              <tbody>
                {view.trades.slice(-8).reverse().map((t) => (
                  <tr key={t.trade_id}>
                    <td>{t.side}</td>
                    <td className="num text-right">{price(t.entry_price)}</td>
                    <td className="num text-right">{price(t.exit_price)}</td>
                    <td className="pl-3 text-ink-dim">{t.exit_reason.replace(/_/g, " ")}</td>
                    <td className={`num text-right ${t.net_pnl < 0 ? "text-red" : "text-green"}`}>{money(t.net_pnl)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </Panel>
      </div>
      {below}
    </div>
  );
}

export function price(v: number): string {
  return v.toLocaleString(undefined, { minimumFractionDigits: 1, maximumFractionDigits: 2 });
}

