/**
 * Replay simulator (P4, prototype polish until phase PD): start screen and trading terminal.
 * Decisions happen at decision points; the market moves on between them. Numbers here are the
 * simulator's own account bookkeeping (D-028); metrics about the trader come from the report.
 */
import { Suspense, lazy, useId, useState } from "react";

import { api, type DecisionIn, type RuleSet, type SimView } from "../api/client";
import { Button } from "../components/Button";
import { ProgressCard } from "../components/Progress";
import { ErrorNote, Loading } from "../components/Shell";
import { Chips, Panel, Row, TerminalLayout, price } from "../components/TerminalParts";
import { ReplayTerminal } from "./Replay";

const StartPicker = lazy(() => import("../components/StartPicker").then((m) => ({ default: m.StartPicker })));
import { Link, navigate, useTitle } from "../lib/router";
import { money } from "../lib/format";
import { useAsync } from "../lib/useAsync";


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
  const [accountId, setAccountId] = useState(""); // "" = open a new account
  const [accountsTick, setAccountsTick] = useState(0);
  const accounts = useAsync(() => api.accounts(), [accountsTick]);
  const chosen = accounts.status === "ready" ? accounts.data.find((a) => a.id === accountId) : undefined;
  const [symbol, setSymbol] = useState("");
  const [mode, setMode] = useState<"free" | "guided">("free");
  const [startAt, setStartAt] = useState(""); // empty = random
  const [pickerTf, setPickerTf] = useState<"1d" | "4h">("1d");
  const [windowDays, setWindowDays] = useState(30);
  const [dates, setDates] = useState<"shown" | "hidden">("shown");
  const [maxNotional, setMaxNotional] = useState("");
  const [maxTrades, setMaxTrades] = useState("");
  const [maxRisk, setMaxRisk] = useState("");
  const preview = useAsync(
    () => (mode === "free" && symbol ? api.simPreview(symbol, pickerTf, windowDays) : Promise.resolve(null)),
    [mode, symbol, pickerTf, windowDays],
  );
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<Error | null>(null);

  const start = async () => {
    setBusy(true);
    setError(null);
    try {
      const v = await api.simStart({
        profile_id: profileId || null,
        account_size: Number(size) || 10000,
        account_id: accountId || null,
        symbol: symbol ? (symbol as "BTCUSDT" | "ETHUSDT") : null,
        mode,
        ...(mode === "free"
          ? {
              start: startAt ? `${startAt}:00Z` : null,
              window_days: windowDays,
              dates,
              risk_limits:
                maxNotional || maxTrades || maxRisk
                  ? {
                      max_notional: Number(maxNotional) || null,
                      max_trades_per_day: Math.round(Number(maxTrades)) || null,
                      max_risk_pct: Number(maxRisk) || null,
                    }
                  : null,
            }
          : {}),
      });
      navigate(`/sim/${v.run_id}`);
    } catch (e) {
      setError(e as Error);
      setBusy(false);
    }
  };

  return (
    // the progress card sits beside the form on wide screens, after it on phones (PD-4)
    <div className="grid grid-cols-[minmax(0,1fr)] gap-10 lg:grid-cols-[minmax(0,36rem)_22rem] lg:items-start">
      <div className="min-w-0 max-w-xl">
        <h1 className="font-display text-4xl font-black">Practice on replayed market data</h1>
        <p className="mt-3 text-ink-dim">
          Real Binance futures candles. At the end you get the same report as for an uploaded history, plus
          the patterns only a replay can show.
        </p>
        <div className="mt-8 grid grid-cols-[minmax(0,1fr)] gap-5">
          <fieldset>
            <legend className="mb-2 text-sm text-ink-dim">Mode</legend>
            <div className="grid gap-2 sm:grid-cols-2">
              {(
                [
                  ["free", "Backtest", "History on 1m to 1D, replay from a start you pick, trade like on a futures platform."],
                  ["guided", "Guided", "The chart stops every 4 candles and asks what you want to do."],
                ] as const
              ).map(([value, title, text]) => (
                <label
                  key={value}
                  className={`cursor-pointer rounded-md border p-3 has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-cyan ${mode === value ? "border-cyan bg-surface-2" : "border-line"}`}
                >
                  <input type="radio" name="mode" value={value} checked={mode === value} onChange={() => setMode(value)} className="sr-only" />
                  <span className="block text-ink">{title}</span>
                  <span className="mt-1 block text-xs text-ink-dim">{text}</span>
                </label>
              ))}
            </div>
          </fieldset>
          {mode === "free" && (
            <div className="grid gap-4 rounded-md border border-line p-4">
              <label className="grid gap-2" htmlFor={`${ids}-start`}>
                <span className="text-sm text-ink-dim">Replay starts at (UTC, empty = random from 2023 to 2025)</span>
                <input
                  id={`${ids}-start`}
                  type="datetime-local"
                  value={startAt}
                  min="2021-01-01T00:00"
                  onChange={(e) => setStartAt(e.target.value)}
                  className="num min-h-11 rounded-md border border-line bg-surface-2 px-3 text-ink"
                />
              </label>
              {symbol ? (
                <div>
                  <div className="mb-1.5 flex items-center justify-between text-xs text-ink-dim">
                    <span>Or pick it on the chart</span>
                    <div className="flex gap-1" role="group" aria-label="Picker timeframe">
                      {(["1d", "4h"] as const).map((t) => (
                        <button
                          key={t}
                          type="button"
                          aria-pressed={pickerTf === t}
                          onClick={() => setPickerTf(t)}
                          className={`num min-h-8 rounded-md border px-2 ${pickerTf === t ? "border-cyan text-ink" : "border-line hover:text-ink"}`}
                        >
                          {t.toUpperCase()}
                        </button>
                      ))}
                    </div>
                  </div>
                  {preview.status === "ready" && preview.data ? (
                    <Suspense fallback={<div className="h-48" />}>
                      <StartPicker candles={preview.data} value={startAt} onPick={setStartAt} />
                    </Suspense>
                  ) : preview.status === "error" ? (
                    <ErrorNote error={preview.error} />
                  ) : (
                    <p className="h-48 text-xs text-ink-dim">Loading candles…</p>
                  )}
                </div>
              ) : (
                <p className="text-xs text-ink-dim">Choose a market below (BTC or ETH) to pick the start on a chart.</p>
              )}
              <label className="grid gap-2" htmlFor={`${ids}-window`}>
                <span className="text-sm text-ink-dim">Replay window</span>
                <select
                  id={`${ids}-window`}
                  value={windowDays}
                  onChange={(e) => setWindowDays(Number(e.target.value))}
                  className="min-h-11 w-full min-w-0 rounded-md border border-line bg-surface-2 px-3 text-ink"
                >
                  {[1, 3, 7, 14, 30, 60, 90].map((d) => (
                    <option key={d} value={d}>
                      {d} {d === 1 ? "day" : "days"}
                    </option>
                  ))}
                </select>
              </label>
              <fieldset>
                <legend className="mb-2 text-sm text-ink-dim">Dates</legend>
                <div className="flex gap-4 text-sm">
                  {(["shown", "hidden"] as const).map((d) => (
                    <label key={d} className="flex items-center gap-2">
                      <input type="radio" name="dates" checked={dates === d} onChange={() => setDates(d)} />
                      {d === "shown" ? "Show real dates" : "Hide dates (for studies)"}
                    </label>
                  ))}
                </div>
              </fieldset>
              <fieldset>
                <legend className="mb-2 text-sm text-ink-dim">Your practice limits (optional, refused orders show why)</legend>
                <div className="grid grid-cols-3 gap-2">
                  {(
                    [
                      ["Max position (USDT)", maxNotional, setMaxNotional],
                      ["Max trades per day", maxTrades, setMaxTrades],
                      ["Max risk per trade (%)", maxRisk, setMaxRisk],
                    ] as [string, string, (v: string) => void][]
                  ).map(([label, value, set]) => (
                    <label key={label} className="grid gap-1 text-xs text-ink-dim">
                      {label}
                      <input
                        inputMode="decimal"
                        value={value}
                        onChange={(e) => set(e.target.value)}
                        placeholder="none"
                        className="num min-h-10 w-full min-w-0 rounded-md border border-line bg-surface-2 px-2 text-sm text-ink"
                      />
                    </label>
                  ))}
                </div>
              </fieldset>
              <p className="text-xs text-ink-dim">The chart opens with up to two years of history before the start. Study it, then press Play.</p>
            </div>
          )}
          <label className="grid gap-2" htmlFor={`${ids}-profile`}>
            <span className="text-sm text-ink-dim">Play under prop rules (optional)</span>
            <select
              id={`${ids}-profile`}
              value={profileId}
              onChange={(e) => setProfileId(e.target.value)}
              className="min-h-11 w-full min-w-0 rounded-md border border-line bg-surface-2 px-3 text-ink"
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
          <label className="grid gap-2" htmlFor={`${ids}-account`}>
            <span className="text-sm text-ink-dim">Account</span>
            <select
              id={`${ids}-account`}
              value={accountId}
              onChange={(e) => setAccountId(e.target.value)}
              className="min-h-11 w-full min-w-0 rounded-md border border-line bg-surface-2 px-3 text-ink"
            >
              <option value="">New account</option>
              {accounts.status === "ready" &&
                accounts.data.map((a) => (
                  <option key={a.id} value={a.id}>
                    {a.name} · {money(a.balance)} · {a.status}
                    {a.active_session_id ? " · session running" : ""}
                  </option>
                ))}
            </select>
          </label>
          {chosen ? (
            <div className="flex flex-wrap items-center gap-3 text-xs text-ink-dim">
              <span>
                <Link href={`/accounts/${chosen.id}`} className="text-cyan underline">
                  Account analytics
                </Link>{" "}
                · Started with <span className="num text-ink">{money(chosen.starting_balance)}</span> · {chosen.sessions} sessions ·
                fees <span className="num">{money(chosen.fees)}</span> · funding <span className="num">{money(chosen.funding)}</span>
              </span>
              {(chosen.status !== "active" || Math.abs(chosen.balance - chosen.starting_balance) > 0.005) && !chosen.active_session_id && (
                <Button
                  variant="secondary"
                  sound="tick"
                  onClick={() => void api.resetAccount(chosen.id).then(() => setAccountsTick((t) => t + 1), (e: Error) => setError(e))}
                >
                  Reset to {money(chosen.starting_balance)}
                </Button>
              )}
            </div>
          ) : (
            <label className="grid gap-2" htmlFor={`${ids}-size`}>
              <span className="text-sm text-ink-dim">Starting balance (USDT)</span>
              <input
                id={`${ids}-size`}
                inputMode="decimal"
                value={size}
                onChange={(e) => setSize(e.target.value)}
                className="num min-h-11 rounded-md border border-line bg-surface-2 px-3 text-ink"
              />
            </label>
          )}
          <label className="grid gap-2" htmlFor={`${ids}-symbol`}>
            <span className="text-sm text-ink-dim">Market</span>
            <select
              id={`${ids}-symbol`}
              value={symbol}
              onChange={(e) => setSymbol(e.target.value)}
              className="min-h-11 w-full min-w-0 rounded-md border border-line bg-surface-2 px-3 text-ink"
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
      <aside aria-label="Your progress" className="lg:sticky lg:top-6">
        <ProgressCard />
      </aside>
    </div>
  );
}

// --- terminal ------------------------------------------------------------------------------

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
  const loaded = useAsync(() => api.simView(id), [id]);
  if (loaded.status === "loading") return <Loading what="the simulation" />;
  if (loaded.status === "error") return <ErrorNote error={loaded.error} />;
  return loaded.data.mode === "free" ? <ReplayTerminal initial={loaded.data} /> : <GuidedTerminal initial={loaded.data} />;
}

function GuidedTerminal({ initial }: { initial: SimView }) {
  const id = initial.run_id;
  const [view, setView] = useState<SimView>(initial);
  const [error, setError] = useState<Error | null>(null);
  const [busy, setBusy] = useState(false);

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

  return (
    <TerminalLayout
      view={view}
      busy={busy}
      error={error}
      onEnd={() => void run(api.simEnd(id))}
      side={view.status === "active" ? <OrderPanel key={view.decision_point?.number ?? 0} view={view} onSubmit={submit} busy={busy} /> : null}
      position={<PositionView view={view} />}
    />
  );
}

function PositionView({ view }: { view: SimView }) {
  const pos = view.position;
  return (
    <Panel title="Position">
      {pos ? (
        <>
          <Row k="Side" v={pos.side === "long" ? "Long" : "Short"} />
          <Row k="Size" v={pos.qty.toFixed(4)} />
          <Row k="Entry" v={price(pos.avg_entry)} />
          <Row k="Stop" v={pos.stop != null ? price(pos.stop) : "none"} />
          <Row k="Target" v={pos.target != null ? price(pos.target) : "none"} />
          <Row k="Open P&L" v={money(pos.unrealized)} tone={pos.unrealized < 0 ? "red" : pos.unrealized > 0 ? "green" : undefined} />
        </>
      ) : (
        <p className="text-sm text-ink-dim">Flat</p>
      )}
    </Panel>
  );
}
