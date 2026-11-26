/**
 * Free-play replay (D-029, parity D-030 / docs/SIM_SPEC.md): the chart keeps running; trade like
 * on a futures platform in one-way mode. Market / Limit / Stop orders, Buy-Long and Sell-Short
 * (selling a long reduces, closes or flips it), TP/SL as prices or by dragging their lines,
 * open orders with cancel and edit, leverage. The server reveals one candle per request, so the
 * browser never holds a candle ahead of the one on screen. Prototype polish until PD (D-027).
 */
import { useCallback, useEffect, useRef, useState } from "react";

import { api, type OrderIn, type SimView } from "../api/client";
import { Button } from "../components/Button";
import { Panel, Row, TerminalLayout, mergeView, price } from "../components/TerminalParts";
import { money } from "../lib/format";

const SPEEDS = [1, 2, 5, 10];
const LEVERAGES = [1, 2, 3, 5, 10, 20];
const PCTS = [25, 50, 75, 100];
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

export function ReplayTerminal({ initial }: { initial: SimView }) {
  const id = initial.run_id;
  const [view, setView] = useState<SimView>(initial);
  const [playing, setPlaying] = useState(false);
  const [speed, setSpeed] = useState(5);
  const [error, setError] = useState<Error | null>(null);
  const [busy, setBusy] = useState(false);
  const viewRef = useRef(view);
  const inflight = useRef(false);
  const queue = useRef<Promise<void>>(Promise.resolve());

  // order ticket
  const [type, setType] = useState<OrderType>("market");
  const [size, setSize] = useState("1000");
  const [px, setPx] = useState("");
  const [sl, setSl] = useState("");
  const [tp, setTp] = useState("");
  const [reduceOnly, setReduceOnly] = useState(false);
  // open position edits
  const [editSl, setEditSl] = useState("");
  const [editTp, setEditTp] = useState("");

  const apply = useCallback((next: SimView) => {
    const prev = viewRef.current;
    const merged = mergeView(prev, next);
    viewRef.current = merged;
    setView(merged);
    const p = merged.position;
    const changed = p?.stop !== prev.position?.stop || p?.target !== prev.position?.target || p?.side !== prev.position?.side;
    if (changed) {
      setEditSl(p?.stop != null ? String(p.stop) : "");
      setEditTp(p?.target != null ? String(p.target) : "");
    }
    if (merged.status !== "active") setPlaying(false);
  }, []);

  /** Requests run one at a time, in order (ticks and actions share one queue). */
  const send = useCallback(
    (call: (from: number) => Promise<SimView>, user = false, after?: () => void) => {
      inflight.current = true;
      if (user) setBusy(true);
      queue.current = queue.current
        .then(async () => {
          apply(await call(viewRef.current.candles.length));
          if (user) setError(null);
          after?.();
        })
        .catch((e: Error) => {
          setError(e);
          if (!user) setPlaying(false);
          // an invalid drag snaps back: redraw from the last good state
          setView({ ...viewRef.current });
        })
        .finally(() => {
          inflight.current = false;
          if (user) setBusy(false);
        });
    },
    [apply],
  );

  const step = useCallback(() => send((from) => api.simAdvance(id, 1, from)), [id, send]);

  useEffect(() => {
    if (!playing) return;
    const t = window.setInterval(() => {
      if (!inflight.current && viewRef.current.status === "active") step();
    }, 1000 / speed);
    return () => window.clearInterval(t);
  }, [playing, speed, step]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const tag = (e.target as HTMLElement | null)?.tagName;
      if (e.code !== "Space" || tag === "INPUT" || tag === "BUTTON" || tag === "SELECT") return;
      e.preventDefault();
      if (viewRef.current.status === "active") setPlaying((p) => !p);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const done = view.status !== "active";
  const pos = view.position;
  const last = view.candles[view.candles.length - 1];
  const sizeNum = num(size);
  const needsPrice = type !== "market";

  const submit = (side: "buy" | "sell") =>
    send(
      (from) =>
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
          },
          from,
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
      send((from) => api.simTpsl(id, { stop_price: key === "sl" ? p : (cur?.stop ?? null), target_price: key === "tp" ? p : (cur?.target ?? null) }, from), true);
    } else if (key.startsWith("order:")) {
      send((from) => api.simModify(id, key.slice(6), { price: p, qty: null }, from), true);
    }
  };

  const controls = (
    <div className="flex flex-wrap items-center gap-2 rounded-lg border border-line bg-surface-1 px-3 py-2">
      <Button onClick={() => setPlaying((p) => !p)} disabled={done} sound={null} aria-keyshortcuts="Space">
        {playing ? "Pause" : "Play"}
      </Button>
      <Button variant="secondary" onClick={step} disabled={done || playing} sound={null}>
        Next candle
      </Button>
      <div className="flex gap-1" role="group" aria-label="Replay speed">
        {SPEEDS.map((s) => (
          <button
            key={s}
            type="button"
            aria-pressed={speed === s}
            onClick={() => setSpeed(s)}
            className={`num min-h-9 rounded-md border px-2.5 text-sm ${speed === s ? "border-cyan text-ink" : "border-line text-ink-dim hover:text-ink"}`}
          >
            {s}×
          </button>
        ))}
      </div>
      <span className="num ml-auto text-xs text-ink-dim" aria-live="off">
        Candle {view.candles_shown} of {view.window_candles} · {speed} per second
      </span>
    </div>
  );

  const maxNotional = view.available * view.leverage;
  const ticket = done ? null : (
    <Panel title="Order">
      <div className="flex gap-1" role="group" aria-label="Order type">
        {TYPES.map(([t, label]) => (
          <button
            key={t}
            type="button"
            aria-pressed={type === t}
            onClick={() => setType(t)}
            className={`min-h-9 flex-1 rounded-md border text-sm ${type === t ? "border-cyan bg-surface-2 text-ink" : "border-line text-ink-dim hover:text-ink"}`}
          >
            {label}
          </button>
        ))}
      </div>
      <fieldset className="mt-3">
        <legend className="mb-1.5 text-xs text-ink-dim">Leverage (cross, max {view.max_leverage}×)</legend>
        <div className="flex flex-wrap gap-1">
          {LEVERAGES.filter((l) => l <= view.max_leverage).map((l) => (
            <button
              key={l}
              type="button"
              aria-pressed={view.leverage === l}
              disabled={busy}
              onClick={() => send((from) => api.simLeverage(id, l, from), true)}
              className={`num min-h-8 rounded-md border px-2 text-xs ${view.leverage === l ? "border-cyan text-ink" : "border-line text-ink-dim hover:text-ink"}`}
            >
              {l}×
            </button>
          ))}
        </div>
      </fieldset>
      {needsPrice && (
        <div className="mt-3">
          <Field label={type === "limit" ? "Limit price" : "Trigger price"} value={px} onChange={setPx} unit="USDT" />
        </div>
      )}
      <div className="mt-3">
        <Field label="Size" value={size} onChange={setSize} unit="USDT" />
        <div className="mt-1.5 flex gap-1">
          {PCTS.map((p) => (
            <button
              key={p}
              type="button"
              onClick={() => setSize(String(Math.floor((maxNotional * p) / 100)))}
              className="num min-h-8 flex-1 rounded-md border border-line text-xs text-ink-dim hover:text-ink"
            >
              {p}%
            </button>
          ))}
        </div>
        {sizeNum && last && <p className="num mt-1 text-xs text-ink-dim">≈ {(sizeNum / (num(px) ?? last.close)).toFixed(4)} {view.symbol.replace("USDT", "")} · margin {money(sizeNum / view.leverage)}</p>}
      </div>
      <div className="mt-3 grid grid-cols-2 gap-2">
        <Field label="Take profit" value={tp} onChange={setTp} />
        <Field label="Stop loss" value={sl} onChange={setSl} />
      </div>
      <label className="mt-3 flex items-center gap-2 text-xs text-ink-dim">
        <input type="checkbox" checked={reduceOnly} onChange={(e) => setReduceOnly(e.target.checked)} />
        Reduce-only
      </label>
      <div className="mt-3 grid grid-cols-2 gap-2">
        <Button onClick={() => submit("buy")} disabled={busy || !sizeNum || (needsPrice && !num(px))} sound="confirm">
          Buy / Long
        </Button>
        <Button variant="secondary" onClick={() => submit("sell")} disabled={busy || !sizeNum || (needsPrice && !num(px))} sound="confirm">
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
    </Panel>
  );

  const orders = view.open_orders;
  const position = (
    <div className="grid content-start gap-4">
      <Panel title="Position">
        {pos ? (
          <>
            <Row k="Side" v={`${pos.side === "long" ? "Long" : "Short"} · ${view.leverage}×`} />
            <Row k="Size" v={pos.qty.toFixed(4)} />
            <Row k="Entry" v={price(pos.avg_entry)} />
            <Row k="Liquidation" v={pos.liquidation_price != null ? price(pos.liquidation_price) : "none"} />
            <Row k="Margin" v={money(pos.margin)} />
            <Row k="Unrealised P&L" v={money(pos.unrealized)} tone={pos.unrealized < 0 ? "red" : pos.unrealized > 0 ? "green" : undefined} />
            {!done && (
              <>
                <div className="mt-3 grid grid-cols-[1fr_1fr_auto] items-end gap-2">
                  <Field label="Take profit" value={editTp} onChange={setEditTp} />
                  <Field label="Stop loss" value={editSl} onChange={setEditSl} />
                  <Button variant="secondary" disabled={busy} sound="tick" onClick={() => send((from) => api.simTpsl(id, { stop_price: num(editSl), target_price: num(editTp) }, from), true)}>
                    Update
                  </Button>
                </div>
                <p className="mt-1 text-xs text-ink-dim">Or drag the TP / SL lines on the chart.</p>
                <div className="mt-3 flex flex-wrap items-center gap-1.5">
                  <span className="text-xs text-ink-dim">Close</span>
                  {([25, 50, 75, 100] as const).map((p) => (
                    <button
                      key={p}
                      type="button"
                      disabled={busy}
                      onClick={() => send((from) => api.simClose(id, p, from), true)}
                      className="num min-h-9 rounded-md border border-line px-2.5 text-sm text-ink-dim hover:text-ink disabled:opacity-50"
                    >
                      {p === 100 ? "All" : `${p}%`}
                    </button>
                  ))}
                </div>
              </>
            )}
          </>
        ) : (
          <p className="text-sm text-ink-dim">Flat</p>
        )}
      </Panel>
      <Panel title={`Open orders · ${orders.length}`}>
        {orders.length === 0 ? (
          <p className="text-sm text-ink-dim">None.</p>
        ) : (
          <ul className="grid gap-1.5 text-sm">
            {orders.map((o) => (
              <li key={o.id} className="flex items-center justify-between gap-2">
                <span>
                  <span className={o.side === "buy" ? "text-green" : "text-red"}>{o.side === "buy" ? "Buy" : "Sell"}</span>{" "}
                  {o.type === "limit" ? "limit" : "stop"} <span className="num">{price(o.price)}</span>{" "}
                  <span className="num text-ink-dim">× {o.qty.toFixed(4)}</span>
                  {o.reduce_only && <span className="text-xs text-ink-dim"> · reduce-only</span>}
                </span>
                {!done && (
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => send((from) => api.simCancel(id, o.id, from), true)}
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
        send((from) => api.simEnd(id, from), true);
      }}
      onDrag={done ? undefined : onDrag}
      controls={controls}
      side={ticket}
      position={position}
    />
  );
}

