/**
 * Evidence drawer (DESIGN §1.2, FR-10): shows the result's components, notes and the actual
 * trades behind a number. Native <dialog> gives focus trapping and Escape for free.
 */
import { useEffect, useRef, useState } from "react";

import { api, type MetricResult, type TradeOut } from "../api/client";
import { formatValue, money } from "../lib/format";
import { StrengthDots } from "./StrengthDots";

interface Props {
  sessionId: string;
  result: MetricResult | null;
  onClose: () => void;
}

const MAX_TRADES = 50;

export function EvidenceDrawer({ sessionId, result, onClose }: Props) {
  const ref = useRef<HTMLDialogElement>(null);
  const [trades, setTrades] = useState<TradeOut[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  // Indices carry their trades on their components, so gather from both.
  const refs = result
    ? [...new Set([result.measured.evidence_refs, ...Object.values(result.components).map((c) => c.evidence_refs)].flat())]
    : [];
  const tradeIds = refs.filter((r) => !r.includes(":")).slice(0, MAX_TRADES);
  const otherRefs = refs.filter((r) => r.includes(":"));

  useEffect(() => {
    const d = ref.current;
    if (!d) return;
    if (result && !d.open) d.showModal();
    if (!result && d.open) d.close();
  }, [result]);

  useEffect(() => {
    if (!result || tradeIds.length === 0) return;
    let live = true;
    api
      .trades(sessionId, { ids: tradeIds, limit: MAX_TRADES })
      .then((r) => live && setTrades(r.trades))
      .catch((e: Error) => live && setError(e.message));
    return () => {
      live = false;
      setTrades(null);
      setError(null);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [result, sessionId]);

  return (
    <dialog
      ref={ref}
      onClose={onClose}
      aria-labelledby="evidence-title"
      className="m-0 ml-auto h-full max-h-none w-full max-w-xl border-l border-line bg-surface-1 p-0 text-ink backdrop:bg-black/60"
    >
      {result && (
        <div className="flex h-full flex-col">
          <header className="flex items-start justify-between gap-4 border-b border-line p-6">
            <div>
              <p className="text-xs uppercase text-ink-dim">{result.id}</p>
              <h2 id="evidence-title" className="mt-1 text-lg font-medium">{result.label}</h2>
            </div>
            <button type="button" onClick={() => ref.current?.close()} className="min-h-11 rounded-md px-3 text-ink-dim hover:text-ink">
              Close
            </button>
          </header>
          <div className="flex-1 space-y-6 overflow-y-auto p-6" tabIndex={0} role="region" aria-label="Details and evidence">
            {Object.keys(result.components).length > 0 && (
              <section aria-label="Parts of this result">
                <h3 className="text-sm text-ink-dim">Parts of this result</h3>
                <ul className="mt-2 divide-y divide-line rounded-md border border-line">
                  {Object.entries(result.components).map(([k, c]) => (
                    <li key={k} className="flex items-center justify-between gap-3 px-3 py-2 text-sm">
                      <span className="text-ink-dim">{k.replaceAll("_", " ")}</span>
                      <span className="flex items-center gap-3">
                        <span className="num">
                          {c.value !== null && c.value !== undefined ? formatValue(c.value, c.unit) : (c.reason ?? "n/a")}
                        </span>
                        <StrengthDots strength={c.evidence_strength} />
                      </span>
                    </li>
                  ))}
                </ul>
              </section>
            )}
            {result.notes.length > 0 && (
              <section aria-label="Notes">
                <h3 className="text-sm text-ink-dim">How to read it</h3>
                <ul className="mt-2 list-disc space-y-1 pl-5 text-sm">
                  {result.notes.map((n) => <li key={n}>{n}</li>)}
                </ul>
              </section>
            )}
            <section aria-label="Evidence">
              <h3 className="text-sm text-ink-dim">
                Evidence ({refs.length} reference{refs.length === 1 ? "" : "s"}
                {tradeIds.length < refs.filter((r) => !r.includes(":")).length ? `, first ${MAX_TRADES} shown` : ""})
              </h3>
              {refs.length === 0 && <p className="mt-2 text-sm text-ink-dim">This number is computed over all eligible trades; there is no specific subset to list.</p>}
              {otherRefs.length > 0 && <p className="num mt-2 text-sm">{otherRefs.join(", ")}</p>}
              {error && <p className="mt-2 text-sm text-red">{error}</p>}
              {trades && trades.length > 0 && (
                <table className="mt-2 w-full text-sm">
                  <thead className="text-left text-xs text-ink-dim">
                    <tr>
                      <th className="py-1 font-normal">Trade</th>
                      <th className="py-1 font-normal">Symbol</th>
                      <th className="py-1 font-normal">Side</th>
                      <th className="py-1 text-right font-normal">Notional</th>
                      <th className="py-1 text-right font-normal">Net P&amp;L</th>
                    </tr>
                  </thead>
                  <tbody className="num">
                    {trades.map((t) => (
                      <tr key={t.trade_id} className="border-t border-line">
                        <td className="py-1.5">{t.trade_id}</td>
                        <td>{t.symbol}</td>
                        <td>{t.side}</td>
                        <td className="text-right">{money(t.notional)}</td>
                        <td className={`text-right ${t.net_pnl < 0 ? "text-red" : ""}`}>{money(t.net_pnl)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </section>
          </div>
        </div>
      )}
    </dialog>
  );
}
