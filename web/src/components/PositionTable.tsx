/**
 * Open position, Binance-style (CHART_SPEC §4): one row with size, entry, mark, liquidation, margin,
 * P&L with ROE, TP/SL and close buttons; "History" expands every fill of this position — the open,
 * each add, each cut — so you can see how much you added and how much you took off.
 */
import { useId, useState } from "react";

import type { SimView } from "../api/client";
import { money } from "../lib/format";
import { price } from "./TerminalParts";

type Pos = NonNullable<SimView["position"]>;

const EFFECT: Record<Pos["fills"][number]["effect"], string> = { open: "Open", add: "Add", reduce: "Cut", close: "Close" };

function clockOf(sec: number, hidden: boolean): string {
  const d = new Date(sec * 1000);
  const hm = d.toISOString().slice(11, 16);
  return hidden ? hm : `${d.toISOString().slice(5, 10)} ${hm}`;
}

export function PositionTable({
  view,
  pos,
  busy,
  done,
  onClose,
  tpsl,
}: {
  view: SimView;
  pos: Pos;
  busy: boolean;
  done: boolean;
  onClose: (pct: 25 | 50 | 75 | 100) => void;
  tpsl: React.ReactNode;
}) {
  const [open, setOpen] = useState(false);
  const ids = useId();
  const mark = view.candles[view.candles.length - 1]?.close ?? pos.avg_entry;
  const roe = pos.margin > 0 ? (pos.unrealized / pos.margin) * 100 : 0;
  const tone = pos.unrealized < 0 ? "text-sell" : pos.unrealized > 0 ? "text-buy" : "text-ink";
  const base = view.symbol.replace("USDT", "");
  const long = pos.side === "long";
  const added = pos.fills.filter((f) => f.effect === "add").reduce((a, f) => a + f.qty, 0);
  const cut = pos.fills.filter((f) => f.effect === "reduce").reduce((a, f) => a + f.qty, 0);

  return (
    <div className="grid gap-3">
      <div className="overflow-x-auto">
        <table className="w-full min-w-[720px] text-sm" aria-label="Open position">
          <thead className="text-xs text-ink-dim">
            <tr>
              {["Symbol", "Size", "Entry", "Mark", "Liq.", "Margin", "PnL (ROE)", "TP / SL"].map((h, i) => (
                <th key={h} className={`pb-2 font-normal ${i === 0 ? "text-left" : "text-right"}`}>{h}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            <tr className="border-t border-line">
              <td className="py-2">
                <span className={`mr-1 inline-block h-3.5 w-1 rounded-sm align-middle ${long ? "bg-buy" : "bg-sell"}`} aria-hidden="true" />
                {view.symbol}{" "}
                <span className={long ? "text-buy" : "text-sell"}>{`${long ? "Long" : "Short"} · ${view.leverage}×`}</span>
              </td>
              <td className="num text-right">{pos.qty.toFixed(4)} {base}</td>
              <td className="num text-right">{price(pos.avg_entry)}</td>
              <td className="num text-right">{price(mark)}</td>
              <td className="num text-right text-amber">{pos.liquidation_price != null ? price(pos.liquidation_price) : "none"}</td>
              <td className="num text-right">{money(pos.margin)}</td>
              <td className={`num text-right ${tone}`}>
                {money(pos.unrealized)} <span className="text-xs">({roe >= 0 ? "+" : ""}{roe.toFixed(2)}%)</span>
              </td>
              <td className="num text-right">
                <span className="text-buy">{pos.target != null ? price(pos.target) : "–"}</span>
                {" / "}
                <span className="text-sell">{pos.stop != null ? price(pos.stop) : "–"}</span>
              </td>
            </tr>
          </tbody>
        </table>
      </div>

      <div className="flex flex-wrap items-center gap-x-6 gap-y-2 text-xs text-ink-dim">
        <span>
          Added <span className="num text-ink">{added.toFixed(4)}</span> · cut <span className="num text-ink">{cut.toFixed(4)}</span> · realized so far{" "}
          <span className={`num ${pos.realized < 0 ? "text-sell" : pos.realized > 0 ? "text-buy" : "text-ink"}`}>{money(pos.realized)}</span>
        </span>
        {!done && (
          <span className="flex flex-wrap items-center gap-1.5">
            Close
            {([25, 50, 75, 100] as const).map((p) => (
              <button
                key={p}
                type="button"
                disabled={busy}
                onClick={() => onClose(p)}
                className="num min-h-9 rounded-md border border-line px-2.5 text-sm text-ink-dim hover:text-ink disabled:opacity-50"
              >
                {p === 100 ? "All" : `${p}%`}
              </button>
            ))}
          </span>
        )}
        <button
          type="button"
          aria-expanded={open}
          aria-controls={`${ids}-h`}
          onClick={() => setOpen((o) => !o)}
          className="min-h-9 rounded-md border border-line px-3 text-sm text-ink-dim hover:text-ink"
        >
          History · {pos.fills.length} {open ? "▴" : "▾"}
        </button>
      </div>

      {open && (
        <div id={`${ids}-h`} className="overflow-x-auto rounded-lg border border-line">
          <table className="w-full min-w-[560px] text-sm" aria-label="Fills of this position">
            <thead className="text-xs text-ink-dim">
              <tr>
                {["Time", "Action", "Quantity", "Price", "Fee", "Realized"].map((h, i) => (
                  <th key={h} className={`px-3 py-2 font-normal ${i < 2 ? "text-left" : "text-right"}`}>{h}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {pos.fills.map((f, i) => {
                const adds = f.effect === "open" || f.effect === "add";
                return (
                  <tr key={i} className="border-t border-line">
                    <td className="num px-3 py-1.5 text-ink-dim">{clockOf(f.time, view.dates_hidden)}</td>
                    <td className="px-3">{EFFECT[f.effect]}</td>
                    <td className={`num px-3 text-right ${adds ? "text-buy" : "text-sell"}`}>
                      {adds ? "+" : "−"}{f.qty.toFixed(4)}
                    </td>
                    <td className="num px-3 text-right">{price(f.price)}</td>
                    <td className="num px-3 text-right text-ink-dim">{money(f.fee)}</td>
                    <td className={`num px-3 text-right ${f.realized == null ? "text-ink-dim" : f.realized < 0 ? "text-sell" : "text-buy"}`}>
                      {f.realized == null ? "–" : money(f.realized)}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}

      {!done && tpsl}
    </div>
  );
}
