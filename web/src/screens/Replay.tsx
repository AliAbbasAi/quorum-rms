/**
 * Backtesting replay (D-029, parity D-030 / SIM_SPEC.md, backtesting D-031 / SIM_SPEC_V2.md).
 * Study up to two years of history on 1m-1D, then replay one minute at a time from the chosen
 * start: Play / Next candle / speed / jump to the next day or session. Trade like on a futures
 * platform in one-way mode (Market / Limit / Stop, Buy-Long and Sell-Short, TP/SL by price or by
 * dragging, open orders, leverage). Drawings, EMAs and volume on the chart. The server never sends
 * a candle after the replay minute. Prototype polish until phase PD (D-027).
 */
import { Suspense, useCallback, useEffect, useRef, useState } from "react";

import { api, type Candle, type OrderIn, type OrderPreview, type SimView } from "../api/client";
import { HistoryTabs } from "../components/HistoryTabs";
import { Button } from "../components/Button";
import { CandleChart, Panel, Row, TerminalLayout, price } from "../components/TerminalParts";
import { ChartTools } from "../components/ChartTools";
import { PositionTable } from "../components/PositionTable";
import { PositionsBar } from "../components/PositionsBar";
import { entryType, notionalAt, rewardRisk, riskCash, sizeFromRisk, sliderPct, type RiskUnit } from "../lib/sizing";
import { loadDrawings, saveDrawings, type Drawing, type Tool } from "../components/drawings";
import { money } from "../lib/format";
import { TF_SECONDS } from "../lib/indicators";

const TFS = ["1m", "5m", "15m", "1h", "4h", "1d"] as const;
const SPEEDS = [1, 2, 5, 10, 30, 60];
const MAX_STEP = 60; // minutes revealed per playback request (rules.BT_MAX_STEP)
const LEVERAGES = [1, 2, 3, 5, 10, 20];
const TICKS = [0, 25, 50, 75, 100];
const EMA_CHOICES = [20, 50, 200];
const JUMPS: ["day" | "asia" | "london" | "new_york", string][] = [
  ["day", "Next day"],
  ["asia", "Asia open"],
  ["london", "London open"],
  ["new_york", "New York open"],
];
type OrderType = OrderIn["type"];
const TYPES: [OrderType, string][] = [
  ["market", "Market"],
  ["limit", "Limit"],
  ["stop_market", "Stop"],
];

function num(s: string): number | null {
  const v = Number(s.replace(/,/g, "").trim());
  return s.trim() === "" || !Number.isFinite(v) || v <= 0 ? null : v;
}

/** Upsert the newest candles of the viewed timeframe; null when a gap needs a full reload. */
export function mergeTail(prev: Candle[], tail: Candle[], tfSec: number): Candle[] | null {
  if (tail.length === 0) return prev;
  const first = tail[0] as Candle;
  const idx = prev.findIndex((c) => c.time === first.time);
  if (idx >= 0) return [...prev.slice(0, idx), ...tail];
  const last = prev[prev.length - 1];
  if (!last || first.time - last.time === tfSec) return [...prev, ...tail];
  return null;
}

function clock(sec: number, hidden: boolean): string {
  const d = new Date(sec * 1000);
  const time = d.toISOString().slice(11, 16);
  const wd = d.toLocaleDateString("en-GB", { weekday: "short", timeZone: "UTC" });
  return hidden ? `${wd} ${time} UTC (date hidden)` : `${d.toISOString().slice(0, 10)} ${wd} ${time} UTC`;
}

function Field({ label, value, onChange, unit }: { label: string; value: string; onChange: (v: string) => void; unit?: string }) {
  return (
    <label className="grid gap-1 text-xs text-ink-dim">
      {label}
      <span className="flex items-center rounded-md border border-line bg-surface-2 pr-2">
        <input
          inputMode="decimal"
          value={value}
          onChange={(e) => onChange(e.target.value)}
          placeholder="none"
          className="num min-h-9 w-full bg-transparent px-2 text-sm text-ink outline-none"
        />
        {unit && <span className="text-xs text-ink-dim">{unit}</span>}
      </span>
    </label>
  );
}

function Seg<T extends string | number>({
  label,
  items,
  value,
  onPick,
  fmt = String,
}: {
  label: string;
  items: readonly T[];
  value: T | null;
  onPick: (v: T) => void;
  fmt?: (v: T) => string;
}) {
  return (
    <div className="flex flex-wrap gap-1" role="group" aria-label={label}>
      {items.map((v) => (
        <button
          key={String(v)}
          type="button"
          aria-pressed={value === v}
          onClick={() => onPick(v)}
          className={`num min-h-8 rounded-md border px-2 text-xs ${value === v ? "border-cyan text-ink" : "border-line text-ink-dim hover:text-ink"}`}
        >
          {fmt(v)}
        </button>
      ))}
    </div>
  );
}

export function ReplayTerminal({ initial }: { initial: SimView }) {
  const id = initial.run_id;
  const [view, setView] = useState<SimView>(initial);
  const [tf, setTf] = useState<string>(initial.tf);
  const [playing, setPlaying] = useState(false);
  const [speed, setSpeed] = useState(5);
  const [error, setError] = useState<Error | null>(null);
  const [busy, setBusy] = useState(false);
  const [emas, setEmas] = useState<number[]>([20, 50]);
  const [volume, setVolume] = useState(true);
  const [tool, setTool] = useState<Tool>("none");
  const [drawings, setDrawings] = useState<Drawing[]>(() => loadDrawings(id));
  const [magnet, setMagnet] = useState(false);
  const [lock, setLock] = useState(false);
  const [hidden, setHidden] = useState(false);
  const viewRef = useRef(view);
  const tfRef = useRef(tf);
  const inflight = useRef(false);
  const queue = useRef<Promise<void>>(Promise.resolve());
  const older = useRef<{ loading: boolean; done: boolean }>({ loading: false, done: false });

  // order ticket
  const [type, setType] = useState<OrderType>("market");
  const [size, setSize] = useState("1000");
  const [sizeMode, setSizeMode] = useState<"usdt" | "risk">("usdt"); // CHART_SPEC §3
  const [riskVal, setRiskVal] = useState("1");
  const [riskUnit, setRiskUnit] = useState<RiskUnit>("%");
  const [riskSel, setRiskSel] = useState<Drawing | null>(null); // a selected long/short tool
  const [barOpen, setBarOpen] = useState(true);
  const [px, setPx] = useState("");
  const [sl, setSl] = useState("");
  const [tp, setTp] = useState("");
  const [reduceOnly, setReduceOnly] = useState(false);
  const [editSl, setEditSl] = useState("");
  const [review, setReview] = useState<{ buy?: OrderPreview; sell?: OrderPreview }>({});
  const [editTp, setEditTp] = useState("");

  const q = (tail: number) => `tf=${tfRef.current}&tail=${tail}`;

  /** Show a response; false when its candles do not join the ones on screen (reload needed). */
  const apply = useCallback((next: SimView, full = false): boolean => {
    const prev = viewRef.current;
    let candles = next.candles;
    if (!full) {
      const merged = mergeTail(prev.candles, next.candles, TF_SECONDS[next.tf] ?? 60);
      if (merged === null) return false; // a jump skipped more candles than the tail holds
      candles = merged;
    }
    const merged = { ...next, candles };
    viewRef.current = merged;
    setView(merged);
    const p = merged.position;
    if (p?.stop !== prev.position?.stop || p?.target !== prev.position?.target || p?.side !== prev.position?.side) {
      setEditSl(p?.stop != null ? String(p.stop) : "");
      setEditTp(p?.target != null ? String(p.target) : "");
    }
    if (merged.status !== "active") setPlaying(false);
    return true;
  }, []);

  /** Requests run one at a time, in order (ticks and actions share one queue). */
  const send = useCallback(
    (call: (q: string) => Promise<SimView>, user = false, after?: () => void, full = false) => {
      inflight.current = true;
      if (user) setBusy(true);
      queue.current = queue.current
        .then(async () => {
          if (!apply(await call(q(full ? 500 : 3)), full)) apply(await api.simView(id, q(500)), true);
          if (user) setError(null);
          after?.();
        })
        .catch((e: Error) => {
          setError(e);
          if (!user) setPlaying(false);
          setView({ ...viewRef.current }); // an invalid drag snaps back
        })
        .finally(() => {
          inflight.current = false;
          if (user) setBusy(false);
        });
    },
    [apply, id],
  );

  const tfMin = (TF_SECONDS[tf] ?? 60) / 60;

  const step = useCallback(
    (minutes: number) => send((qs) => api.simAdvance(id, Math.max(1, Math.round(minutes)), qs)),
    [id, send],
  );

  const nextCandle = () => {
    const into = Math.floor(viewRef.current.replay_time / 60) % tfMin;
    step(tfMin - into);
  };

  useEffect(() => {
    if (!playing) return;
    const perSec = Math.min(10, speed);
    const minutes = Math.min(MAX_STEP, Math.max(1, Math.round((tfMin * speed) / perSec)));
    const timer = window.setInterval(() => {
      if (!inflight.current && viewRef.current.status === "active") step(minutes);
    }, 1000 / perSec);
    return () => window.clearInterval(timer);
  }, [playing, speed, step, tfMin]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const tag = (e.target as HTMLElement | null)?.tagName;
      if (tag === "INPUT" || tag === "BUTTON" || tag === "SELECT") return;
      if (e.code === "Space") {
        e.preventDefault();
        if (viewRef.current.status === "active") setPlaying((p) => !p);
      } else if (e.code === "Escape") {
        setTool("none");
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const togglePlay = () => setPlaying((p) => !p);

  // research events for play / pause (button and Space key alike), once per change
  const playedOnce = useRef(false);
  useEffect(() => {
    if (!playing && !playedOnce.current) return;
    playedOnce.current = true;
    api.simUiEvent(id, playing ? "replay_played" : "replay_paused", tfRef.current);
  }, [playing, id]);

  const switchTf = (next: string) => {
    api.simUiEvent(id, "timeframe_changed", next);
    tfRef.current = next;
    setTf(next);
    older.current = { loading: false, done: false };
    send((qs) => api.simView(id, qs), false, undefined, true); // same replay time, new candles
  };

  const loadOlder = useCallback(() => {
    const o = older.current;
    const first = viewRef.current.candles[0];
    if (o.loading || o.done || !first) return;
    o.loading = true;
    const frame = tfRef.current;
    api
      .simCandles(id, frame, first.time, 500)
      .then((page) => {
        if (frame !== tfRef.current) return;
        if (page.length === 0) o.done = true;
        else {
          const cur = viewRef.current;
          const merged = { ...cur, candles: [...page.filter((c) => c.time < (cur.candles[0]?.time ?? Infinity)), ...cur.candles] };
          viewRef.current = merged;
          setView(merged);
        }
      })
      .catch(setError)
      .finally(() => {
        o.loading = false;
      });
  }, [id]);

  const changeDrawings = (next: Drawing[]) => {
    setDrawings(next);
    saveDrawings(id, next);
  };

  const done = view.status !== "active";
  const pos = view.position;
  const last = view.candles[view.candles.length - 1];
  const needsPrice = type !== "market";
  const lastClose = last?.close;
  // size by risk (CHART_SPEC §3): the quantity that loses the chosen cash if the stop is hit
  const entryPx = needsPrice ? num(px) : (lastClose ?? null);
  const cash = riskCash(view.account.equity, num(riskVal), riskUnit);
  const stopNum = num(sl);
  const riskSize = entryPx != null && stopNum != null && cash != null ? sizeFromRisk(entryPx, stopNum, cash) : null;
  const sizeNum = sizeMode === "risk" ? (riskSize ? Math.floor(riskSize.notional) : null) : num(size);
  const rr = entryPx != null ? rewardRisk(entryPx, stopNum, num(tp)) : null;

  // a long/short tool's entry, stop and target go into the ticket, sized by risk (CHART_SPEC §3)
  const applyLevels = (d: Drawing) => {
    const [e, st, tg] = d.pts;
    if (!e || !st || !tg || !lastClose) return;
    const kind = entryType(d.kind === "short" ? "short" : "long", e.price, lastClose);
    setType(kind);
    setPx(kind === "market" ? "" : e.price.toFixed(2));
    setSl(st.price.toFixed(2));
    setTp(tg.price.toFixed(2));
    setSizeMode("risk");
    setReduceOnly(false);
  };

  // order review (D-033): the server dry-runs both sides; values are informational
  useEffect(() => {
    if (done || !sizeNum || (needsPrice && !num(px))) return;
    let live = true;
    const t = window.setTimeout(() => {
      const body = {
        type,
        notional: sizeNum,
        price: needsPrice ? num(px) : null,
        reduce_only: reduceOnly,
        stop_price: num(sl),
        target_price: num(tp),
      };
      void Promise.all([
        api.simOrderPreview(id, { side: "buy", ...body }),
        api.simOrderPreview(id, { side: "sell", ...body }),
      ]).then(([buy, sell]) => live && setReview({ buy, sell }), () => undefined);
    }, 400);
    return () => {
      live = false;
      window.clearTimeout(t);
    };
  }, [id, done, type, sizeNum, px, sl, tp, reduceOnly, needsPrice, lastClose]);

  const submit = (side: "buy" | "sell") =>
    send(
      (qs) =>
        api.simOrder(
          id,
          {
            side,
            type,
            notional: sizeNum,
            price: needsPrice ? num(px) : null,
            reduce_only: reduceOnly,
            stop_price: num(sl),
            target_price: num(tp),
            client_order_id: crypto.randomUUID(), // a double click cannot place two orders (D-032)
          },
          qs,
        ),
      true,
      () => {
        setSl("");
        setTp("");
      },
    );

  const onDrag = (key: string, p: number) => {
    const cur = viewRef.current.position;
    if (key === "sl" || key === "tp") {
      send((qs) => api.simTpsl(id, { stop_price: key === "sl" ? p : (cur?.stop ?? null), target_price: key === "tp" ? p : (cur?.target ?? null) }, qs), true);
    } else if (key.startsWith("order:")) {
      send((qs) => api.simModify(id, key.slice(6), { price: p, qty: null }, qs), true);
    }
  };

  const controls = (
    <div className="grid gap-2 px-3 py-2">
      <div className="flex flex-wrap items-center gap-2">
        <Button onClick={togglePlay} disabled={done} sound={null} aria-keyshortcuts="Space">
          {playing ? "Pause" : "Play"}
        </Button>
        <Button variant="secondary" onClick={nextCandle} disabled={done || playing} sound={null}>
          Next candle
        </Button>
        <Seg label="Replay speed" items={SPEEDS} value={speed} onPick={setSpeed} fmt={(s) => `${s}×`} />
        <span className="num ml-auto text-xs text-ink" aria-live="off">
          {clock(view.replay_time, view.dates_hidden)}
        </span>
      </div>
      <div className="flex flex-wrap items-center gap-2">
        <Seg label="Timeframe" items={TFS} value={tf as (typeof TFS)[number]} onPick={switchTf} fmt={(v) => v.toUpperCase()} />
        <span className="mx-1 h-5 w-px bg-line" aria-hidden="true" />
        <div className="flex flex-wrap gap-1" role="group" aria-label="Jump forward">
          {JUMPS.map(([to, label]) => (
            <button
              key={to}
              type="button"
              disabled={done || playing || busy}
              onClick={() => send((qs) => api.simJump(id, to, qs), true)}
              className="min-h-8 rounded-md border border-line px-2 text-xs text-ink-dim hover:text-ink disabled:opacity-50"
            >
              {label}
            </button>
          ))}
        </div>
        <span className="num ml-auto text-xs text-ink-dim">
          {Math.floor(view.candles_shown / 60)} h of {Math.floor(view.window_candles / 60)} h replayed
        </span>
      </div>
      <div className="flex flex-wrap items-center gap-2 text-xs text-ink-dim">
        <span className="mx-1 h-5 w-px bg-line" aria-hidden="true" />
        <Seg
          label="EMA"
          items={EMA_CHOICES}
          value={null}
          onPick={(n) => setEmas((e) => (e.includes(n) ? e.filter((x) => x !== n) : [...e, n].sort((a, b) => a - b)))}
          fmt={(n) => `${emas.includes(n) ? "✓ " : ""}EMA ${n}`}
        />
        <label className="flex items-center gap-1.5">
          <input type="checkbox" checked={volume} onChange={(e) => setVolume(e.target.checked)} />
          Volume
        </label>
        {tool !== "none" && (
          <span className="text-amber">
            {tool === "hline" || tool === "hray" || tool === "vline" ? "Click to place" : "Drag, or click two points"} · Ctrl snaps to the candle · Esc to cancel
          </span>
        )}
      </div>
    </div>
  );

  const chart = (
    <div className="flex">
      <ChartTools
        tool={tool}
        onTool={setTool}
        magnet={magnet}
        onMagnet={setMagnet}
        lock={lock}
        onLock={setLock}
        hidden={hidden}
        onHidden={setHidden}
        onClear={() => changeDrawings([])}
        count={drawings.length}
      />
      <div className="min-w-0 flex-1">
        <PositionsBar
          view={view}
          open={barOpen}
          onToggle={() => setBarOpen((o) => !o)}
          busy={busy}
          done={done}
          onCloseAll={() => send((qs) => api.simClose(id, 100, qs), true)}
          riskSel={riskSel}
          onUseLevels={applyLevels}
        />
    <Suspense fallback={<div className="h-[clamp(420px,62vh,680px)]" />}>
      <CandleChart
        view={view}
        tf={tf}
        emas={emas}
        volume={volume}
        drawings={hidden ? [] : drawings}
        tool={tool}
        onDrawingsChange={hidden ? undefined : changeDrawings}
        onToolDone={() => !lock && setTool("none")}
        magnet={magnet}
        riskCash={cash}
        onSelect={(d) => setRiskSel(d && (d.kind === "long" || d.kind === "short") ? d : null)}
        onReachLeft={loadOlder}
        onDrag={done ? undefined : onDrag}
      />
    </Suspense>
      </div>
    </div>
  );

  const maxNotional = view.available * view.leverage;
  const ticket = done ? null : (
    <Panel title="Order">
      <div className="flex gap-1" role="group" aria-label="Order type">
        {TYPES.map(([tp_, label]) => (
          <button
            key={tp_}
            type="button"
            aria-pressed={type === tp_}
            onClick={() => setType(tp_)}
            className={`-mb-px min-h-10 flex-1 border-b-2 text-sm ${type === tp_ ? "border-cyan text-ink" : "border-line text-ink-dim hover:text-ink"}`}
          >
            {label}
          </button>
        ))}
      </div>
      <fieldset className="mt-3">
        <legend className="mb-1.5 text-xs text-ink-dim">Leverage (cross, max {view.max_leverage}×)</legend>
        <Seg
          label="Leverage"
          items={LEVERAGES.filter((l) => l <= view.max_leverage)}
          value={view.leverage}
          onPick={(l) => send((qs) => api.simLeverage(id, l, qs), true)}
          fmt={(l) => `${l}×`}
        />
      </fieldset>
      {needsPrice && (
        <div className="mt-3">
          <Field label={type === "limit" ? "Limit price" : "Trigger price"} value={px} onChange={setPx} unit="USDT" />
        </div>
      )}
      <div className="mt-3">
        <div className="mb-1.5 flex items-center justify-between">
          <span className="text-xs text-ink-dim">Size by</span>
          <span className="flex gap-1" role="group" aria-label="Sizing method">
            {(
              [
                ["usdt", "USDT"],
                ["risk", "Risk"],
              ] as const
            ).map(([m, label]) => (
              <button
                key={m}
                type="button"
                aria-pressed={sizeMode === m}
                onClick={() => setSizeMode(m)}
                className={`min-h-8 rounded-md border px-2.5 text-xs ${sizeMode === m ? "border-cyan text-ink" : "border-line text-ink-dim hover:text-ink"}`}
              >
                {label}
              </button>
            ))}
          </span>
        </div>
        {sizeMode === "usdt" ? (
          <>
            <Field label="Size" value={size} onChange={setSize} unit="USDT" />
            <div className="mt-2">
              <input
                type="range"
                min={0}
                max={100}
                step={1}
                value={sliderPct(sizeNum, maxNotional)}
                onChange={(e) => setSize(String(notionalAt(Number(e.target.value), maxNotional)))}
                aria-label="Share of buying power"
                aria-valuetext={`${sliderPct(sizeNum, maxNotional)}% of buying power`}
                className="w-full accent-cyan"
              />
              <div className="flex justify-between">
                {TICKS.map((t) => (
                  <button
                    key={t}
                    type="button"
                    onClick={() => setSize(String(notionalAt(t, maxNotional)))}
                    className="num min-h-6 px-1 text-[11px] text-ink-dim hover:text-ink"
                  >
                    {t}%
                  </button>
                ))}
              </div>
            </div>
          </>
        ) : (
          <>
            <div className="grid grid-cols-[1fr_auto] items-end gap-2">
              <Field label="Risk" value={riskVal} onChange={setRiskVal} unit={riskUnit === "%" ? "% of wallet" : "USDT"} />
              <span className="flex gap-1" role="group" aria-label="Risk unit">
                {(["%", "$"] as const).map((u) => (
                  <button
                    key={u}
                    type="button"
                    aria-pressed={riskUnit === u}
                    onClick={() => setRiskUnit(u)}
                    className={`num min-h-9 w-9 rounded-md border text-sm ${riskUnit === u ? "border-cyan text-ink" : "border-line text-ink-dim hover:text-ink"}`}
                  >
                    {u}
                  </button>
                ))}
              </span>
            </div>
            <p className="mt-1 text-xs text-ink-dim" aria-live="polite">
              {stopNum == null
                ? "Set a stop loss: the size is what loses this amount there."
                : riskSize
                  ? `Size ${money(Math.floor(riskSize.notional))} · loses ${money(cash ?? 0)} at the stop${riskSize.notional > maxNotional ? " · above your buying power at this leverage" : ""}`
                  : "The stop is at the entry price."}
            </p>
          </>
        )}
        {sizeNum && last && (
          <p className="num mt-1 text-xs text-ink-dim">
            ≈ {(sizeNum / (num(px) ?? last.close)).toFixed(4)} {view.symbol.replace("USDT", "")} · margin {money(sizeNum / view.leverage)}
          </p>
        )}
      </div>
      <div className="mt-3 grid grid-cols-2 gap-2">
        <Field label="Take profit" value={tp} onChange={setTp} />
        <Field label="Stop loss" value={sl} onChange={setSl} />
      </div>
      {rr != null && (
        <p className="num mt-2 text-xs text-ink-dim">
          Reward : risk <span className="text-ink">{rr.toFixed(2)}</span>
          {cash != null && sizeMode === "risk" ? ` · risking ${money(cash)}` : ""}
        </p>
      )}
      <label className="mt-3 flex items-center gap-2 text-xs text-ink-dim">
        <input type="checkbox" checked={reduceOnly} onChange={(e) => setReduceOnly(e.target.checked)} />
        Reduce-only
      </label>
      <div className="mt-3 grid grid-cols-2 gap-2">
        <Button variant="buy" onClick={() => submit("buy")} disabled={busy || !sizeNum || (needsPrice && !num(px))} sound="confirm">
          Buy / Long
        </Button>
        <Button variant="sell" onClick={() => submit("sell")} disabled={busy || !sizeNum || (needsPrice && !num(px))} sound="confirm">
          Sell / Short
        </Button>
      </div>
      <p className="mt-2 text-xs text-ink-dim">
        {type === "market"
          ? `Fills at ${last ? price(last.close) : "the last price"} · taker 0.05%.`
          : type === "limit"
            ? "Rests until price reaches it · maker 0.02%."
            : "Triggers when price reaches it, then fills at market · taker 0.05%."}{" "}
        {pos ? "Opposite side reduces, closes or flips the position." : ""}
      </p>
      {review.buy && review.sell && (
        <table className="mt-3 w-full text-xs" aria-label="Order review">
          <thead className="text-ink-dim">
            <tr>
              <th className="pb-1 text-left font-normal">If you</th>
              <th className="pb-1 text-right font-normal">Buy</th>
              <th className="pb-1 text-right font-normal">Sell</th>
            </tr>
          </thead>
          <tbody>
            {(
              [
                ["Size", (p: OrderPreview) => (p.qty != null ? p.qty.toFixed(3) : "")],
                ["Fee", (p: OrderPreview) => (p.fee != null ? money(p.fee) : "")],
                ["Margin", (p: OrderPreview) => (p.margin != null ? money(p.margin) : "")],
                ["Liquidation", (p: OrderPreview) => (p.liquidation_price != null ? price(p.liquidation_price) : "none")],
                ["Risk to stop", (p: OrderPreview) => (p.risk_amount != null ? `${money(p.risk_amount)} · ${p.risk_pct?.toFixed(2)}%` : "no stop")],
              ] as [string, (p: OrderPreview) => string][]
            ).map(([label, f]) => (
              <tr key={label}>
                <td className="py-0.5 text-ink-dim">{label}</td>
                {[review.buy as OrderPreview, review.sell as OrderPreview].map((p, i) => (
                  <td key={i} className="num py-0.5 text-right">
                    {p.ok ? f(p) : label === "Size" ? <span className="text-red">refused</span> : ""}
                  </td>
                ))}
              </tr>
            ))}
            {[review.buy, review.sell].some((p) => p && !p.ok) && (
              <tr>
                <td colSpan={3} className="pt-1 text-red">
                  {review.buy && !review.buy.ok ? `Buy: ${review.buy.reason}. ` : ""}
                  {review.sell && !review.sell.ok ? `Sell: ${review.sell.reason}.` : ""}
                </td>
              </tr>
            )}
          </tbody>
        </table>
      )}
    </Panel>
  );

  const rk = view.risk;
  const limitsPanel =
    rk && (rk.max_notional != null || rk.max_trades_per_day != null || rk.max_risk_pct != null) ? (
      <Panel title="Your practice limits">
        <Row k="Open positions" v={`${pos ? 1 : 0} of ${rk.max_positions}`} />
        {rk.max_notional != null && <Row k="Position value" v={`${money(rk.notional_used)} of ${money(rk.max_notional)}`} />}
        {rk.max_trades_per_day != null && <Row k="Trades today" v={`${rk.trades_today} of ${rk.max_trades_per_day}`} />}
        {rk.max_risk_pct != null && <Row k="Max risk per trade" v={`${rk.max_risk_pct}% of equity, stop required`} />}
      </Panel>
    ) : null;

  const orders = view.open_orders;
  const position = (
    <div className="grid content-start gap-4 lg:grid-cols-2">
      <section aria-label="Position" className="lg:col-span-2">
        {pos ? (
          <PositionTable
            view={view}
            pos={pos}
            busy={busy}
            done={done}
            onClose={(p) => send((qs) => api.simClose(id, p, qs), true)}
            tpsl={
              <div>
                <div className="grid max-w-md grid-cols-[1fr_1fr_auto] items-end gap-2">
                  <Field label="Take profit" value={editTp} onChange={setEditTp} />
                  <Field label="Stop loss" value={editSl} onChange={setEditSl} />
                  <Button variant="secondary" disabled={busy} sound="tick" onClick={() => send((qs) => api.simTpsl(id, { stop_price: num(editSl), target_price: num(editTp) }, qs), true)}>
                    Update
                  </Button>
                </div>
                <p className="mt-1 text-xs text-ink-dim">Or drag the TP / SL lines on the chart.</p>
              </div>
            }
          />
        ) : (
          <p className="text-sm text-ink-dim">No open position (flat).</p>
        )}
      </section>
      <Panel title={`Open orders · ${orders.length}`} className="lg:col-span-2">
        {orders.length === 0 ? (
          <p className="text-sm text-ink-dim">None.</p>
        ) : (
          <ul className="grid gap-1.5 text-sm">
            {orders.map((o) => (
              <li key={o.id} className="flex items-center justify-between gap-2">
                <span>
                  <span className={o.side === "buy" ? "text-green" : "text-red"}>{o.side === "buy" ? "Buy" : "Sell"}</span> {o.type === "limit" ? "limit" : "stop"}{" "}
                  <span className="num">{price(o.price)}</span> <span className="num text-ink-dim">× {o.qty.toFixed(4)}</span>
                  {o.reduce_only && <span className="text-xs text-ink-dim"> · reduce-only</span>}
                </span>
                {!done && (
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => send((qs) => api.simCancel(id, o.id, qs), true)}
                    className="min-h-8 rounded-md border border-line px-2 text-xs text-ink-dim hover:text-ink"
                    aria-label={`Cancel ${o.side} ${o.type === "limit" ? "limit" : "stop"} at ${price(o.price)}`}
                  >
                    Cancel
                  </button>
                )}
              </li>
            ))}
          </ul>
        )}
        {orders.length > 0 && !done && <p className="mt-2 text-xs text-ink-dim">Drag an order line on the chart to move it.</p>}
      </Panel>
    </div>
  );

  return (
    <TerminalLayout
      view={view}
      busy={busy}
      error={error}
      onEnd={() => {
        setPlaying(false);
        send((qs) => api.simEnd(id, qs), true);
      }}
      chart={chart}
      controls={controls}
      side={
        <>
          {ticket}
          {limitsPanel}
        </>
      }
      position={position}
      below={
        <HistoryTabs
          runId={id}
          hidden={view.dates_hidden}
          version={`${view.status}-${view.decisions_made}-${view.trades.length}-${view.open_orders.length}-${Math.floor(view.replay_time / 3600)}`}
        />
      }
    />
  );
}
