/**
 * Slim bar above the chart (CHART_SPEC §3, Ali: "a toggle bar to see how much position we are
 * executing"): what is open right now, live, with a close-all; collapsible. When a long/short
 * risk tool is selected on the chart it also offers to copy its levels into the order ticket.
 */
import type { SimView } from "../api/client";
import type { Drawing } from "./chart/geometry";
import { money } from "../lib/format";
import { rewardRisk } from "../lib/sizing";
import { price } from "./TerminalParts";

export function PositionsBar({
  view,
  open,
  onToggle,
  busy,
  done,
  onCloseAll,
  riskSel,
  onUseLevels,
}: {
  view: SimView;
  open: boolean;
  onToggle: () => void;
  busy: boolean;
  done: boolean;
  onCloseAll: () => void;
  riskSel: Drawing | null;
  onUseLevels: (d: Drawing) => void;
}) {
  const pos = view.position;
  const base = view.symbol.replace("USDT", "");
  const roe = pos && pos.margin > 0 ? (pos.unrealized / pos.margin) * 100 : 0;
  const [e, s, t] = riskSel?.pts ?? [];
  const rr = e && s && t ? rewardRisk(e.price, s.price, t.price) : null;

  return (
    <div className="border-b border-line text-xs">
      <div className="flex flex-wrap items-center gap-x-4 gap-y-1 px-3 py-1.5" role="status" aria-label="Open position summary">
        <button
          type="button"
          aria-expanded={open}
          onClick={onToggle}
          className="min-h-7 rounded px-1.5 text-ink-dim hover:text-ink"
        >
          Positions {open ? "▴" : "▾"}
        </button>
        {open &&
          (pos ? (
            <>
              <span className={pos.side === "long" ? "text-buy" : "text-sell"}>
                {pos.side === "long" ? "LONG" : "SHORT"} <span className="num">{pos.qty.toFixed(4)}</span> {base}
              </span>
              <span className="num text-ink-dim">@ {price(pos.avg_entry)}</span>
              <span className={`num ${pos.unrealized < 0 ? "text-sell" : pos.unrealized > 0 ? "text-buy" : "text-ink"}`}>
                {money(pos.unrealized)} ({roe >= 0 ? "+" : ""}
                {roe.toFixed(2)}%)
              </span>
              <span className="num text-ink-dim">
                TP {pos.target != null ? price(pos.target) : "–"} · SL {pos.stop != null ? price(pos.stop) : "–"}
              </span>
              <span className="text-ink-dim">Orders {view.open_orders.length}</span>
              {!done && (
                <button
                  type="button"
                  disabled={busy}
                  onClick={onCloseAll}
                  className="ml-auto min-h-7 rounded border border-line px-2 text-ink-dim hover:border-sell hover:text-sell disabled:opacity-50"
                >
                  Close all at market
                </button>
              )}
            </>
          ) : (
            <span className="text-ink-dim">
              Flat · {view.open_orders.length} open order{view.open_orders.length === 1 ? "" : "s"}
            </span>
          ))}
      </div>
      {riskSel && e && s && t && !done && (
        <div className="flex flex-wrap items-center gap-x-4 gap-y-1 border-t border-line bg-surface-2 px-3 py-1.5">
          <span className={riskSel.kind === "long" ? "text-buy" : "text-sell"}>{riskSel.kind === "long" ? "Long" : "Short"} setup</span>
          <span className="num">entry {price(e.price)}</span>
          <span className="num text-sell">SL {price(s.price)}</span>
          <span className="num text-buy">TP {price(t.price)}</span>
          <span className="num text-ink-dim">R:R {rr != null ? rr.toFixed(2) : "–"}</span>
          <button
            type="button"
            onClick={() => onUseLevels(riskSel)}
            className="ml-auto min-h-7 rounded border border-cyan px-2 text-cyan hover:bg-surface-3"
          >
            Use these levels
          </button>
        </div>
      )}
    </div>
  );
}
