/**
 * Session history (D-033): orders with every state change and reason, fills, ledger lines and the
 * event timeline, read from the append-only tables. Refetched when the session changes.
 */
import { useEffect, useId, useState } from "react";

import { api, type LedgerLineOut, type OrderRecordOut, type SessionEventOut } from "../api/client";
import { money } from "../lib/format";
import { price } from "./TerminalParts";

type Tab = "orders" | "fills" | "ledger" | "events";
const TABS: [Tab, string][] = [
  ["orders", "Orders"],
  ["fills", "Fills"],
  ["ledger", "Ledger"],
  ["events", "Events"],
];

function time(iso: string | null | undefined, hidden: boolean): string {
  if (!iso) return "";
  const d = new Date(iso);
  const t = d.toISOString().slice(11, 16);
  return hidden ? `${d.toLocaleDateString("en-GB", { weekday: "short", timeZone: "UTC" })} ${t}` : `${d.toISOString().slice(5, 10)} ${t}`;
}

// times arrive already shifted for hidden-date sessions (the server shifts them)
const evTime = (iso: string | null, hidden: boolean) => time(iso, hidden);

export function HistoryTabs({ runId, version, hidden }: { runId: string; version: string; hidden: boolean }) {
  const ids = useId();
  const [tab, setTab] = useState<Tab>("orders");
  const [orders, setOrders] = useState<OrderRecordOut[]>([]);
  const [events, setEvents] = useState<SessionEventOut[]>([]);
  const [ledger, setLedger] = useState<LedgerLineOut[]>([]);

  useEffect(() => {
    let live = true;
    const t = window.setTimeout(() => {
      const load: Promise<void> =
        tab === "orders"
          ? api.simOrders(runId).then((o) => void (live && setOrders(o)))
          : tab === "ledger"
            ? api.simLedger(runId).then((l) => void (live && setLedger(l)))
            : api.simEvents(runId).then((e) => void (live && setEvents(e)));
      load.catch(() => undefined);
    }, 250); // coalesce rapid replay updates
    return () => {
      live = false;
      window.clearTimeout(t);
    };
  }, [runId, tab, version]);

  const fills = events.filter((e) => e.event_type === "fill");
  const th = "pb-1 pr-3 text-left font-normal";
  const td = "py-0.5 pr-3";

  return (
    <section className="rounded-lg border border-line bg-surface-1" aria-label="Session history">
      <div className="flex gap-1 border-b border-line px-3 pt-2" role="tablist" aria-label="History">
        {TABS.map(([k, label]) => (
          <button
            key={k}
            id={`${ids}-${k}`}
            type="button"
            role="tab"
            aria-selected={tab === k}
            aria-controls={`${ids}-panel`}
            onClick={() => setTab(k)}
            className={`-mb-px border-b-2 px-3 py-2 text-sm ${tab === k ? "border-cyan text-ink" : "border-transparent text-ink-dim hover:text-ink"}`}
          >
            {label}
          </button>
        ))}
      </div>
      <div id={`${ids}-panel`} role="tabpanel" aria-labelledby={`${ids}-${tab}`} tabIndex={0} className="max-h-72 overflow-auto p-3 text-sm">
        {tab === "orders" &&
          (orders.length === 0 ? (
            <p className="text-ink-dim">No orders yet.</p>
          ) : (
            <table className="w-full">
              <thead className="text-xs text-ink-dim">
                <tr>
                  <th className={th}>Order</th>
                  <th className={th}>Side</th>
                  <th className={th}>Type</th>
                  <th className={`${th} text-right`}>Qty</th>
                  <th className={`${th} text-right`}>Price</th>
                  <th className={th}>Status</th>
                  <th className={th}>Reason</th>
                </tr>
              </thead>
              <tbody>
                {[...orders].reverse().map((o) => {
                  const last = o.history[o.history.length - 1] as { reason?: string | null } | undefined;
                  return (
                    <tr key={o.id}>
                      <td className={`${td} num text-ink-dim`}>{o.id}</td>
                      <td className={`${td} ${o.side === "buy" ? "text-green" : "text-red"}`}>{o.side}</td>
                      <td className={td}>{o.type.replace("_", " ")}{o.reduce_only ? " · reduce-only" : ""}</td>
                      <td className={`${td} num text-right`}>{o.qty.toFixed(3)}</td>
                      <td className={`${td} num text-right`}>{o.price != null ? price(o.price) : "market"}</td>
                      <td className={td}>{o.status.toLowerCase()}</td>
                      <td className={`${td} text-ink-dim`}>{last?.reason ?? ""}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          ))}
        {tab === "fills" &&
          (fills.length === 0 ? (
            <p className="text-ink-dim">No fills yet.</p>
          ) : (
            <table className="w-full">
              <thead className="text-xs text-ink-dim">
                <tr>
                  <th className={th}>Time</th>
                  <th className={th}>Side</th>
                  <th className={th}>Effect</th>
                  <th className={`${th} text-right`}>Qty</th>
                  <th className={`${th} text-right`}>Reference</th>
                  <th className={`${th} text-right`}>Fill</th>
                  <th className={`${th} text-right`}>Slippage</th>
                  <th className={`${th} text-right`}>Fee</th>
                </tr>
              </thead>
              <tbody>
                {[...fills].reverse().map((e) => {
                  const p = e.payload as Record<string, number | string>;
                  return (
                    <tr key={e.seq}>
                      <td className={`${td} num text-ink-dim`}>{evTime(e.event_time, hidden)}</td>
                      <td className={td}>{String(p.side)}</td>
                      <td className={td}>{String(p.effect)}</td>
                      <td className={`${td} num text-right`}>{Number(p.qty).toFixed(3)}</td>
                      <td className={`${td} num text-right`}>{price(Number(p.reference_price))}</td>
                      <td className={`${td} num text-right`}>{price(Number(p.price))}</td>
                      <td className={`${td} num text-right`}>{Number(p.slippage).toFixed(2)}</td>
                      <td className={`${td} num text-right`}>{money(Number(p.fee))}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          ))}
        {tab === "ledger" &&
          (ledger.length === 0 ? (
            <p className="text-ink-dim">No ledger lines for this session yet.</p>
          ) : (
            <table className="w-full">
              <thead className="text-xs text-ink-dim">
                <tr>
                  <th className={th}>Time</th>
                  <th className={th}>Kind</th>
                  <th className={`${th} text-right`}>Amount</th>
                  <th className={`${th} text-right`}>Account balance</th>
                </tr>
              </thead>
              <tbody>
                {[...ledger].reverse().map((l, i) => (
                  <tr key={i}>
                    <td className={`${td} num text-ink-dim`}>{evTime(l.event_time, hidden)}</td>
                    <td className={td}>{l.kind.replace("_", " ")}</td>
                    <td className={`${td} num text-right ${l.amount < 0 ? "text-red" : "text-green"}`}>{money(l.amount)}</td>
                    <td className={`${td} num text-right`}>{money(l.balance_after)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          ))}
        {tab === "events" &&
          (events.length === 0 ? (
            <p className="text-ink-dim">No events yet.</p>
          ) : (
            <ol className="grid gap-0.5">
              {[...events].reverse().map((e) => (
                <li key={e.seq} className="grid grid-cols-[3rem_7rem_1fr] gap-2">
                  <span className="num text-ink-dim">#{e.seq}</span>
                  <span className="num text-ink-dim">{evTime(e.event_time, hidden)}</span>
                  <span>
                    {e.event_type.replace(/_/g, " ")}
                    <span className="text-ink-dim">
                      {" "}
                      {Object.entries(e.payload)
                        .filter(([k, v]) => ["reason", "detail", "side", "qty", "notional", "price", "amount", "rule", "trade_id"].includes(k) && v != null && v !== 0)
                        .map(([k, v]) => `${k} ${typeof v === "number" ? Number(v.toFixed(4)) : String(v)}`)
                        .join(" · ")}
                    </span>
                  </span>
                </li>
              ))}
            </ol>
          ))}
      </div>
    </section>
  );
}
