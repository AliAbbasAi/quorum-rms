/**
 * Free-play replay (D-029): the chart keeps running at the chosen speed; buy, sell, set TP/SL
 * and close at any time. The server reveals one candle per request, so the browser never holds
 * a candle ahead of the one on screen. Prototype polish until phase PD (D-027).
 */
import { useCallback, useEffect, useRef, useState } from "react";

import { api, type OrderIn, type SimView } from "../api/client";
import { Button } from "../components/Button";
import { Chips, Panel, Row, TerminalLayout, mergeView, price } from "../components/TerminalParts";
import { money } from "../lib/format";

const SPEEDS = [1, 2, 5, 10];
const REASONS = ["trend", "pullback", "breakout", "reversal", "range", "other"];

function parsePrice(s: string): number | null {
  const v = Number(s.replace(/,/g, "").trim());
  return s.trim() === "" || !Number.isFinite(v) || v <= 0 ? null : v;
}

function PriceInput({ label, value, onChange }: { label: string; value: string; onChange: (v: string) => void }) {
  return (
    <label className="grid gap-1 text-xs text-ink-dim">
      {label}
      <input
        inputMode="decimal"
        value={value}
        onChange={(e) => onChange(e.target.value)}
        placeholder="none"
        className="num min-h-9 rounded-md border border-line bg-surface-2 px-2 text-sm text-ink"
      />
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

  // ticket
  const [size, setSize] = useState<number | null>(50);
  const [sl, setSl] = useState("");
  const [tp, setTp] = useState("");
  const [reason, setReason] = useState<string | null>(null);
  // open position edits
  const [editSl, setEditSl] = useState("");
  const [editTp, setEditTp] = useState("");

  const apply = useCallback((next: SimView) => {
    const merged = mergeView(viewRef.current, next);
    const hadPos = viewRef.current.position !== null;
    viewRef.current = merged;
    setView(merged);
    if (merged.position && !hadPos) {
      setSl(""); // the ticket's levels now live on the position
      setTp("");
      setEditSl(merged.position.stop != null ? String(merged.position.stop) : "");
      setEditTp(merged.position.target != null ? String(merged.position.target) : "");
    }
    if (merged.status !== "active") setPlaying(false);
  }, []);

  /** Requests run one at a time, in order (ticks and orders share one queue). */
  const send = useCallback(
    (call: (from: number) => Promise<SimView>, user = false) => {
      inflight.current = true;
      if (user) setBusy(true);
      queue.current = queue.current
        .then(async () => {
          apply(await call(viewRef.current.candles.length));
          if (user) setError(null);
        })
        .catch((e: Error) => {
          setError(e);
          if (!user) setPlaying(false);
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

  const order = (body: OrderIn) => send((from) => api.simOrder(id, body, from), true);
  const done = view.status !== "active";
  const pos = view.position;
  const last = view.candles[view.candles.length - 1];

  const enter = (kind: "BUY" | "SELL") =>
    order({
      kind,
      size_pct_equity: size as OrderIn["size_pct_equity"],
      stop_price: parsePrice(sl),
      target_price: parsePrice(tp),
      close_pct: null,
      reason_tag: reason,
      confidence_1to5: null,
    });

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

  const ticket = done ? null : (
    <Panel title="Order">
      <Chips label="Size, % of equity" options={view.options.size_pct_equity} value={size} onChange={(v) => v !== null && setSize(v)} fmt={(v) => `${v}%`} />
      <div className="mt-3 grid grid-cols-2 gap-2">
        <PriceInput label="Stop loss (price)" value={sl} onChange={setSl} />
        <PriceInput label="Take profit (price)" value={tp} onChange={setTp} />
      </div>
      <Chips label="Why (optional)" options={REASONS} value={reason} onChange={setReason} />
      <div className="mt-4 grid grid-cols-2 gap-2">
        <Button onClick={() => enter("BUY")} disabled={busy || size === null || pos?.side === "short"} sound="confirm">
          Buy
        </Button>
        <Button variant="secondary" onClick={() => enter("SELL")} disabled={busy || size === null || pos?.side === "long"} sound="confirm">
          Sell
        </Button>
      </div>
      <p className="mt-2 text-xs text-ink-dim">
        Market order at {last ? price(last.close) : "the last price"} plus 0.04% fee. {pos ? "Same side adds to the position." : ""}
      </p>
      {view.message && <p role="alert" className="mt-2 text-xs text-red">Order rejected: {view.message}</p>}
    </Panel>
  );

  const position = (
    <Panel title="Position">
      {pos ? (
        <>
          <Row k="Side" v={pos.side === "long" ? "Long" : "Short"} />
          <Row k="Size" v={pos.qty.toFixed(4)} />
          <Row k="Entry" v={price(pos.avg_entry)} />
          <Row k="Open P&L" v={money(pos.unrealized)} tone={pos.unrealized < 0 ? "red" : pos.unrealized > 0 ? "green" : undefined} />
          {!done && (
            <>
              <div className="mt-3 grid grid-cols-[1fr_1fr_auto] items-end gap-2">
                <PriceInput label="Stop loss" value={editSl} onChange={setEditSl} />
                <PriceInput label="Take profit" value={editTp} onChange={setEditTp} />
                <Button
                  variant="secondary"
                  disabled={busy}
                  sound="tick"
                  onClick={() =>
                    order({ kind: "SET_TPSL", stop_price: parsePrice(editSl), target_price: parsePrice(editTp), size_pct_equity: null, close_pct: null, reason_tag: null, confidence_1to5: null })
                  }
                >
                  Update
                </Button>
              </div>
              <div className="mt-3 flex flex-wrap items-center gap-1.5">
                <span className="text-xs text-ink-dim">Close</span>
                {([25, 50, 75, 100] as const).map((p) => (
                  <button
                    key={p}
                    type="button"
                    disabled={busy}
                    onClick={() => order({ kind: "CLOSE", close_pct: p, size_pct_equity: null, stop_price: null, target_price: null, reason_tag: null, confidence_1to5: null })}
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
      controls={controls}
      side={ticket}
      position={position}
    />
  );
}
