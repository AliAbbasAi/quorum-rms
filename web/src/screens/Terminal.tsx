/**
 * Replay simulator (P4, prototype polish until phase PD): start screen and trading terminal.
 * Decisions happen at decision points; the market moves on between them. Numbers here are the
 * simulator's own account bookkeeping (D-028); metrics about the trader come from the report.
 */
import { Suspense, lazy, useEffect, useId, useMemo, useState, type ReactNode } from "react";

import { api, type DecisionIn, type RuleSet, type SimView } from "../api/client";
import { Button } from "../components/Button";
import { ErrorNote, Loading } from "../components/Shell";
import { Link, navigate, useTitle } from "../lib/router";
import { money } from "../lib/format";
import { useAsync } from "../lib/useAsync";

const CandleChart = lazy(() => import("../components/CandleChart").then((m) => ({ default: m.CandleChart })));

type Action = DecisionIn["action"];

const ACTION_LABEL: Record<string, string> = {
  ENTER_LONG: "Buy / long",
  ENTER_SHORT: "Sell / short",
  STAND_ASIDE: "Stand aside",
  HOLD: "Hold",
  ADD: "Add",
  REDUCE: "Reduce",
  EXIT: "Exit",
  MOVE_STOP: "Move stop",
};
const REASONS = ["trend", "pullback", "breakout", "reversal", "range", "no setup", "other"];

// --- start ------------------------------------------------------------------------------

export function SimStartScreen() {
  useTitle("Simulator");
  const ids = useId();
  const profiles = useAsync(() => api.profiles(), []);
  const [profileId, setProfileId] = useState("");
  const [size, setSize] = useState("10000");
  const [symbol, setSymbol] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<Error | null>(null);

  const start = async () => {
    setBusy(true);
    setError(null);
    try {
      const v = await api.simStart({
        profile_id: profileId || null,
        account_size: Number(size) || 10000,
        symbol: symbol ? (symbol as "BTCUSDT" | "ETHUSDT") : null,
      });
      navigate(`/sim/${v.run_id}`);
    } catch (e) {
      setError(e as Error);
      setBusy(false);
    }
  };

  return (
    <div className="max-w-xl">
      <h1 className="text-3xl font-medium">Practice on replayed market data</h1>
      <p className="mt-3 text-ink-dim">
        A random window of real 15-minute futures candles, with the dates hidden. Every 4 candles you
        decide what to do. At the end you get the same report as for an uploaded history, plus the
        patterns only a replay can show.
      </p>
      <div className="mt-8 grid gap-5">
        <label className="grid gap-2" htmlFor={`${ids}-profile`}>
          <span className="text-sm text-ink-dim">Play under prop rules (optional)</span>
          <select
            id={`${ids}-profile`}
            value={profileId}
            onChange={(e) => setProfileId(e.target.value)}
            className="min-h-11 rounded-md border border-line bg-surface-2 px-3 text-ink"
          >
            <option value="">No limits</option>
            {profiles.status === "ready" &&
              profiles.data.map((p: RuleSet) => (
                <option key={p.id} value={p.id}>
                  {p.display_name}
                </option>
              ))}
          </select>
        </label>
        <label className="grid gap-2" htmlFor={`${ids}-size`}>
          <span className="text-sm text-ink-dim">Account size (USDT)</span>
          <input
            id={`${ids}-size`}
            inputMode="decimal"
            value={size}
            onChange={(e) => setSize(e.target.value)}
            className="num min-h-11 rounded-md border border-line bg-surface-2 px-3 text-ink"
          />
        </label>
        <label className="grid gap-2" htmlFor={`${ids}-symbol`}>
          <span className="text-sm text-ink-dim">Market</span>
          <select
            id={`${ids}-symbol`}
            value={symbol}
            onChange={(e) => setSymbol(e.target.value)}
            className="min-h-11 rounded-md border border-line bg-surface-2 px-3 text-ink"
          >
            <option value="">Random</option>
            <option value="BTCUSDT">BTCUSDT perpetual</option>
            <option value="ETHUSDT">ETHUSDT perpetual</option>
          </select>
        </label>
        {profileId && (
          <p className="text-xs text-ink-dim">
            Rules modelled on public firm pages for practice only. Not affiliated with, endorsed by or a
            substitute for any firm.
          </p>
        )}
        {error && <ErrorNote error={error} />}
        <div>
          <Button onClick={start} disabled={busy} sound="confirm">
            {busy ? "Loading candles…" : "Start session"}
          </Button>
        </div>
      </div>
    </div>
  );
}

// --- terminal ------------------------------------------------------------------------------

function Panel({ title, children, className = "" }: { title: string; children: ReactNode; className?: string }) {
  return (
    <section className={`rounded-lg border border-line bg-surface-1 ${className}`} aria-label={title}>
      <h2 className="border-b border-line px-4 py-2 text-xs text-ink-dim">{title}</h2>
      <div className="p-4">{children}</div>
    </section>
  );
}

function Row({ k, v, tone }: { k: string; v: ReactNode; tone?: "red" | "green" }) {
  return (
    <div className="flex justify-between gap-4 py-0.5 text-sm">
      <span className="text-ink-dim">{k}</span>
      <span className={`num ${tone === "red" ? "text-red" : tone === "green" ? "text-green" : "text-ink"}`}>{v}</span>
    </div>
  );
}

function Chips<T extends string | number>({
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

interface Draft {
  action: Action | null;
  size: number | null;
  stop: number | null;
  target: number | null;
  reduce: number | null;
  reason: string | null;
  confidence: number | null;
}
const EMPTY: Draft = { action: null, size: null, stop: null, target: null, reduce: null, reason: null, confidence: null };

function missing(d: Draft): string | null {
  if (!d.action) return "Choose an action";
  if ((d.action.startsWith("ENTER") || d.action === "ADD") && d.size === null) return "Choose a size";
  if (d.action === "REDUCE" && d.reduce === null) return "Choose how much to reduce";
  if (d.action === "MOVE_STOP" && d.stop === null) return "Choose a stop distance";
  if (d.target !== null && d.stop === null) return "A target needs a stop";
  return null;
}

function OrderPanel({ view, onSubmit, busy }: { view: SimView; onSubmit: (d: Draft) => void; busy: boolean }) {
  const [d, setD] = useState<Draft>(EMPTY);
  const dp = view.decision_point;
  if (!dp) return null;
  const a = d.action;
  const set = (p: Partial<Draft>) => setD((x) => ({ ...x, ...p }));
  const why = missing(d);
  const o = view.options;
  return (
    <Panel title={`Decision ${dp.number}${dp.trigger === "post_outcome" ? " · after a trade closed" : ` · ${(dp.scheduled_index ?? 0) + 1} of ${dp.n_scheduled}`}`}>
      <div className="grid grid-cols-2 gap-1.5">
        {dp.allowed_actions.map((act) => (
          <button
            key={act}
            type="button"
            aria-pressed={a === act}
            onClick={() => setD({ ...EMPTY, action: act as Action, reason: d.reason, confidence: d.confidence })}
            className={`min-h-10 rounded-md border px-3 text-sm ${
              a === act ? "border-cyan bg-surface-2 text-ink" : "border-line text-ink-dim hover:text-ink"
            }`}
          >
            {ACTION_LABEL[act] ?? act}
          </button>
        ))}
      </div>
      {a && (a.startsWith("ENTER") || a === "ADD") && (
        <Chips label="Size, % of equity" options={o.size_pct_equity} value={d.size} onChange={(v) => set({ size: v })} fmt={(v) => `${v}%`} />
      )}
      {a && (a.startsWith("ENTER") || a === "MOVE_STOP") && (
        <Chips label="Stop distance, x ATR" options={o.stop_atr_mult} value={d.stop} onChange={(v) => set({ stop: v })} fmt={(v) => `${v}×`} />
      )}
      {a?.startsWith("ENTER") && (
        <Chips label="Target, x risk (optional)" options={o.target_r} value={d.target} onChange={(v) => set({ target: v })} fmt={(v) => `${v}R`} />
      )}
      {a === "REDUCE" && (
        <Chips label="Reduce by" options={o.reduce_fraction} value={d.reduce} onChange={(v) => set({ reduce: v })} fmt={(v) => `${v}%`} />
      )}
      <Chips label="Why (optional)" options={REASONS} value={d.reason} onChange={(v) => set({ reason: v })} />
      <Chips label="Confidence (optional)" options={[1, 2, 3, 4, 5]} value={d.confidence} onChange={(v) => set({ confidence: v })} />
      <div className="mt-4 flex items-center gap-3">
        <Button onClick={() => onSubmit(d)} disabled={busy || why !== null} sound="confirm">
          Submit
        </Button>
        <span className="text-xs text-ink-dim" aria-live="polite">{why ?? "Fills at the next candle's open"}</span>
      </div>
    </Panel>
  );
}

export function TerminalScreen({ id }: { id: string }) {
  useTitle("Simulator");
  const [view, setView] = useState<SimView | null>(null);
  const [error, setError] = useState<Error | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    let live = true;
    api.simView(id).then(
      (v) => live && setView(v),
      (e: Error) => live && setError(e),
    );
    return () => {
      live = false;
    };
  }, [id]);

  const run = async (p: Promise<SimView>) => {
    setBusy(true);
    setError(null);
    try {
      setView(await p);
    } catch (e) {
      setError(e as Error);
    } finally {
      setBusy(false);
    }
  };

  const submit = (d: Draft) => {
    if (!d.action) return;
    void run(
      api.simDecide(id, {
        action: d.action,
        size_pct_equity: d.size as DecisionIn["size_pct_equity"],
        stop_atr_mult: d.stop,
        target_r: d.target as DecisionIn["target_r"],
        reduce_fraction: d.reduce as DecisionIn["reduce_fraction"],
        reason_tag: d.reason,
        confidence_1to5: d.confidence,
      }),
    );
  };

  const last = useMemo(() => view?.candles[view.candles.length - 1], [view]);
  if (error && !view) return <ErrorNote error={error} />;
  if (!view) return <Loading what="the simulation" />;

  const acc = view.account;
  const pnl = acc.equity - acc.account_size;
  const lim = view.limits;
  const pos = view.position;
  const done = view.status !== "active";

  return (
    <div className="grid gap-4">
      <header className="flex flex-wrap items-baseline justify-between gap-3">
        <h1 className="text-xl font-medium">
          {view.symbol} <span className="text-ink-dim">perpetual · {view.interval}</span>
          {last && <span className="num ml-3 text-ink">{last.close.toLocaleString()}</span>}
        </h1>
        <div className="flex items-center gap-3 text-xs text-ink-dim">
          {view.data_origin === "synthetic" && <span className="rounded border border-amber px-2 py-0.5 text-amber">Scripted session</span>}
          <span>Dates shifted to hide the period</span>
          {!done && (
            <Button variant="secondary" onClick={() => void run(api.simEnd(id))} disabled={busy} sound="tick">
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
            </p>
          )}
        </div>
      )}

      <div className="grid gap-4 lg:grid-cols-[1fr_320px]">
        <div className="rounded-lg border border-line bg-surface-1 p-2">
          <Suspense fallback={<div className="h-[420px]" />}>
            <CandleChart view={view} />
          </Suspense>
        </div>
        <div className="grid content-start gap-4">
          {!done && <OrderPanel key={view.decision_point?.number ?? 0} view={view} onSubmit={submit} busy={busy} />}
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
              <p className="mt-2 text-xs text-ink-dim">Checked on every candle at its worst price, open positions included.</p>
            </Panel>
          )}
        </div>
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <Panel title="Position">
          {pos ? (
            <>
              <Row k="Side" v={pos.side === "long" ? "Long" : "Short"} />
              <Row k="Size" v={pos.qty.toFixed(4)} />
              <Row k="Entry" v={pos.avg_entry.toLocaleString()} />
              <Row k="Stop" v={pos.stop?.toLocaleString() ?? "none"} />
              <Row k="Target" v={pos.target?.toLocaleString() ?? "none"} />
              <Row k="Open P&L" v={money(pos.unrealized)} tone={pos.unrealized < 0 ? "red" : pos.unrealized > 0 ? "green" : undefined} />
            </>
          ) : (
            <p className="text-sm text-ink-dim">Flat</p>
          )}
        </Panel>
        <Panel title={`Closed trades · ${view.trades.length}`}>
          {view.trades.length === 0 ? (
            <p className="text-sm text-ink-dim">None yet. {view.decisions_made} decisions made.</p>
          ) : (
            <table className="w-full text-sm">
              <thead className="text-xs text-ink-dim">
                <tr>
                  <th className="pb-1 text-left font-normal">Side</th>
                  <th className="pb-1 text-right font-normal">Entry</th>
                  <th className="pb-1 text-right font-normal">Exit</th>
                  <th className="pb-1 text-left font-normal pl-3">How</th>
                  <th className="pb-1 text-right font-normal">Net</th>
                </tr>
              </thead>
              <tbody>
                {view.trades.slice(-8).reverse().map((t) => (
                  <tr key={t.trade_id}>
                    <td>{t.side}</td>
                    <td className="num text-right">{t.entry_price.toLocaleString()}</td>
                    <td className="num text-right">{t.exit_price.toLocaleString()}</td>
                    <td className="pl-3 text-ink-dim">{t.exit_reason.replace(/_/g, " ")}</td>
                    <td className={`num text-right ${t.net_pnl < 0 ? "text-red" : "text-green"}`}>{money(t.net_pnl)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </Panel>
      </div>
    </div>
  );
}
