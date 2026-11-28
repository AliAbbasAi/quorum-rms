/** Prop check result (DESIGN §5.5): verdict, phases, breach + attributed trades, conditions, odds. */
import { Suspense, lazy } from "react";

import type { PropResult } from "../api/client";
import { formatValue, money } from "../lib/format";
import { Measured } from "./Measured";
import { TradeStrip } from "./TradeStrip";

// Chart library is large: load it only when a full prop result is shown.
const PropChart = lazy(() => import("./PropChart").then((m) => ({ default: m.PropChart })));

// DESIGN.md §3: a breach gets a calm explanation and the evidence, never a red flash
const VERDICT: Record<PropResult["status"], { text: string; cls: string }> = {
  passed: { text: "Would have passed", cls: "text-cyan" },
  failed: { text: "Would have failed", cls: "text-ink" },
  incomplete: { text: "Not resolved: no pass, no breach", cls: "text-ink" },
};

const RULE_TEXT: Record<string, string> = {
  max_loss: "Maximum loss",
  daily_loss: "Daily loss",
  max_risk_per_trade: "Risk per trade",
  max_leverage: "Leverage",
  weekend_holding: "Weekend holding",
  max_days: "Time limit",
  consistency: "Consistency",
  profitable_days: "Profitable days",
  min_trading_days: "Minimum trading days",
  max_open_risk: "Open risk",
  inactivity: "Inactivity",
  news_trading: "News trading",
};

export function PropResultView({ r, compact = false, order }: { r: PropResult; compact?: boolean; order?: string[] }) {
  const v = VERDICT[r.status];
  const pp = r.pass_probability;
  return (
    <div className="space-y-6">
      <div>
        <p className={`font-display text-4xl font-black ${v.cls}`} role="status">{v.text}</p>
        <p className="mt-1 text-sm text-ink-dim">
          {r.ruleset_display_name} · <span className="num">{money(r.account_size)}</span> account
        </p>
      </div>

      <ol className="grid gap-3 sm:grid-cols-2" aria-label="Phases">
        {r.phases.map((ph) => {
          const profit = ph.profit_pct?.value ?? null;
          const target = ph.target_pct ?? null;
          const progress = profit !== null && target ? Math.max(0, Math.min(1, profit / target)) : 0;
          return (
            <li key={ph.name} className="rounded-lg border border-line bg-surface-1 p-4">
              <div className="flex items-center justify-between text-sm">
                <span className="capitalize">{ph.name.replaceAll("_", " ")}</span>
                <span className="text-ink-dim">{ph.status.replace("_", " ")}</span>
              </div>
              {target !== null && (
                <div className="mt-3 h-2 rounded-full bg-line" role="img" aria-label={`Progress ${Math.round(progress * 100)}% of the ${target}% target`}>
                  <div className={`h-2 rounded-full bg-cyan`} style={{ width: `${progress * 100}%` }} />
                </div>
              )}
              <p className="num mt-2 text-xs text-ink-dim">
                {profit !== null ? `${profit >= 0 ? "+" : ""}${profit.toFixed(2)}%` : "not started"}
                {target !== null ? ` of ${target}% target` : " (no target)"} · {ph.n_trades} trades
                {ph.n_trading_days !== null && ph.n_trading_days !== undefined ? ` · ${ph.n_trading_days} days` : ""}
              </p>
            </li>
          );
        })}
      </ol>

      {r.breach && (
        <section className="rounded-2xl border border-line border-l-4 border-l-amber bg-surface-1 p-5" aria-label="Breach">
          <h3 className="text-sm font-medium text-amber">Breach: {RULE_TEXT[r.breach.rule] ?? r.breach.rule}</h3>
          <p className="num mt-2 text-sm">
            {r.breach.value.value !== null && r.breach.value.value !== undefined ? r.breach.value.value.toFixed(2) : "—"} vs limit{" "}
            {r.breach.limit} ({r.breach.unit}) on trade {r.breach.trade_id}
            {r.breach.at ? ` at ${new Date(r.breach.at).toISOString().slice(0, 16).replace("T", " ")} UTC` : ""}
          </p>
          {r.attribution && (
            <>
              <p className="mt-3 text-sm">{r.attribution.finding}</p>
              {order && order.length > 0 && (
                <div className="mt-4">
                  <TradeStrip
                    order={order}
                    lit={r.attribution.trades.filter((t) => t.flags.length > 0).map((t) => t.trade_id)}
                    breach={r.breach.trade_id}
                    label="flagged trades before the breach (white: the breach)"
                  />
                </div>
              )}
              {!compact && (
                <table className="num mt-3 w-full text-sm">
                  <caption className="sr-only">Trades in the window before the breach</caption>
                  <thead className="text-left text-xs text-ink-dim">
                    <tr>
                      <th className="py-1 font-normal">Trade</th>
                      <th className="py-1 text-right font-normal">P&amp;L on account</th>
                      <th className="py-1 pl-4 font-normal">Flags</th>
                    </tr>
                  </thead>
                  <tbody>
                    {r.attribution.trades.map((t) => (
                      <tr key={t.trade_id} className={`border-t border-line ${t.flags.length ? "bg-surface-2" : ""}`}>
                        <td className="py-1.5">{t.trade_id}</td>
                        <td className={`text-right ${(t.pnl.value ?? 0) < 0 ? "text-red" : ""}`}>{money(t.pnl.value ?? 0)}</td>
                        <td className="pl-4 font-sans text-xs text-amber">{t.flags.join(" · ")}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </>
          )}
        </section>
      )}

      {!compact && (
        <Suspense fallback={<p className="text-sm text-ink-dim">Loading chart…</p>}>
          <PropChart result={r} />
        </Suspense>
      )}

      {pp && (
        <section aria-label="Pass probability">
          <h3 className="text-sm text-ink-dim">If your trades came in a different order</h3>
          <div className="mt-2 grid gap-3 sm:grid-cols-3">
            <Measured label="Chance of passing" m={pp.p_pass} />
            <Measured label="Chance of no result" m={pp.p_incomplete} />
            {Object.entries(pp.p_fail_by_rule).slice(0, compact ? 1 : 4).map(([rule, m]) => (
              <Measured key={rule} label={`Chance of breaching: ${RULE_TEXT[rule] ?? rule}`} m={m} />
            ))}
          </div>
          {!compact && <p className="mt-2 text-xs text-ink-dim">{pp.method}</p>}
        </section>
      )}

      {!compact && r.conditions.length > 0 && (
        <section aria-label="Conditions">
          <h3 className="text-sm text-ink-dim">Conditions (not breaches)</h3>
          <ul className="mt-2 space-y-2 text-sm">
            {r.conditions.map((c) => (
              <li key={c.name} className="rounded-md border border-line bg-surface-1 px-4 py-2">
                <span className="font-medium">{RULE_TEXT[c.name] ?? c.name}</span>{" "}
                <span className="text-ink-dim">({c.kind === "pass_condition" ? "needed to pass" : "needed for a payout request"})</span>:{" "}
                {c.met === null || c.met === undefined ? "not measurable here" : c.met ? "met" : "not met"}
                {c.value?.value !== null && c.value?.value !== undefined ? ` · ${formatValue(c.value.value, c.value.unit)}` : ""}
                <span className="block text-xs text-ink-dim">{c.detail}</span>
              </li>
            ))}
          </ul>
        </section>
      )}

      {!compact && Object.keys(r.not_evaluable).length > 0 && (
        <section aria-label="Not checked">
          <h3 className="text-sm text-ink-dim">Not checked on this data</h3>
          <ul className="mt-2 space-y-1 text-sm">
            {Object.entries(r.not_evaluable).map(([rule, why]) => (
              <li key={rule}><span className="text-ink">{RULE_TEXT[rule] ?? rule}</span> <span className="text-ink-dim">· {why}</span></li>
            ))}
          </ul>
        </section>
      )}

      {!compact && (
        <section aria-label="Notes">
          <h3 className="text-sm text-ink-dim">Read this before relying on it</h3>
          <ul className="mt-2 list-disc space-y-1 pl-5 text-sm text-ink-dim">
            {r.notes.map((n) => <li key={n}>{n}</li>)}
          </ul>
        </section>
      )}
    </div>
  );
}
