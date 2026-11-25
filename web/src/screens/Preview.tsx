/** Screen 2: Preview (DESIGN §5). First 20 canonical trades with per-field provenance dots. */
import { api, type TradeOut } from "../api/client";
import { Button } from "../components/Button";
import { ErrorNote, Loading } from "../components/Shell";
import { money } from "../lib/format";
import { navigate, useTitle } from "../lib/router";
import { useAsync } from "../lib/useAsync";
import { PRESET_LABELS } from "./Upload";

const DOT: Record<string, { cls: string; label: string }> = {
  reported: { cls: "bg-cyan", label: "reported by your file" },
  derived: { cls: "bg-amber", label: "calculated by Quorum" },
  missing: { cls: "border border-ink-dim", label: "not in your file" },
};

function Dot({ prov }: { prov: string | undefined }) {
  const d = DOT[prov ?? "missing"] ?? DOT.missing!;
  return <span className={`mr-2 inline-block h-2 w-2 rounded-full align-middle ${d.cls}`} role="img" aria-label={d.label} title={d.label} />;
}

function Cell({ t, field, children, right = false }: { t: TradeOut; field: string; children: React.ReactNode; right?: boolean }) {
  return (
    <td className={`whitespace-nowrap px-3 py-2 ${right ? "text-right" : ""}`}>
      <Dot prov={t.field_provenance[field]} />
      {children}
    </td>
  );
}

const fmtTime = (s: string | null | undefined) => (s ? new Date(s).toISOString().slice(0, 16).replace("T", " ") : "—");

export function PreviewScreen({ id }: { id: string }) {
  useTitle("Preview");
  const state = useAsync(() => Promise.all([api.session(id), api.trades(id, { limit: 20 })]), [id]);
  if (state.status === "loading") return <Loading what="your trades" />;
  if (state.status === "error") return <ErrorNote error={state.error} />;
  const [session, trades] = state.data;
  const ing = session.ingestion;

  return (
    <div>
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-3xl font-medium">Check your trades</h1>
          <p className="mt-2 text-ink-dim">
            {session.filename} · {PRESET_LABELS[session.preset] ?? session.preset} ·{" "}
            <span className="num">{ing.n_valid_rows} of {ing.n_rows}</span> rows valid ·{" "}
            <span className="num">{session.n_trades}</span> closed trades
          </p>
        </div>
        <Button onClick={() => navigate(`/s/${id}/reveal`)} sound="confirm">Reveal my results →</Button>
      </div>

      {session.data_origin === "synthetic" && (
        <p role="note" className="mt-6 rounded-md border border-amber bg-surface-1 px-4 py-3 text-sm text-amber">
          Synthetic data: these trades were generated for testing, not recorded by a trader. Results describe the
          generator, not a person.
        </p>
      )}

      {session.warnings.length > 0 && (
        <ul className="mt-6 space-y-2" aria-label="Import notes">
          {session.warnings.map((w) => (
            <li key={w} className="rounded-md border border-line border-l-4 border-l-amber bg-surface-1 px-4 py-2 text-sm">{w}</li>
          ))}
        </ul>
      )}

      <div className="mt-6 flex flex-wrap gap-4 text-xs text-ink-dim" aria-label="Legend">
        {Object.entries(DOT).map(([k, d]) => (
          <span key={k} className="flex items-center"><span className={`mr-2 inline-block h-2 w-2 rounded-full ${d.cls}`} aria-hidden="true" />{d.label}</span>
        ))}
      </div>

      <div className="mt-4 overflow-x-auto rounded-lg border border-line" tabIndex={0} role="region" aria-label="Your first trades (scrolls sideways)">
        <table className="num w-full text-sm">
          <caption className="sr-only">First {trades.trades.length} of {trades.n_trades} trades</caption>
          <thead className="bg-surface-1 text-left text-xs text-ink-dim">
            <tr>
              {["Trade", "Symbol", "Side", "Opened", "Closed", "Entry", "Exit", "Qty", "Fees", "Net P&L", "Outcome"].map((h) => (
                <th key={h} scope="col" className="px-3 py-2 font-normal">{h}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {trades.trades.map((t) => (
              <tr key={t.trade_id} className="border-t border-line">
                <td className="px-3 py-2">{t.trade_id}</td>
                <Cell t={t} field="symbol">{t.symbol}</Cell>
                <Cell t={t} field="side">{t.side}</Cell>
                <Cell t={t} field="opened_at">{fmtTime(t.opened_at)}</Cell>
                <Cell t={t} field="closed_at">{fmtTime(t.closed_at)}</Cell>
                <Cell t={t} field="entry_price" right>{t.entry_price.toLocaleString()}</Cell>
                <Cell t={t} field="exit_price" right>{t.exit_price.toLocaleString()}</Cell>
                <Cell t={t} field="quantity" right>{t.quantity.toLocaleString()}</Cell>
                <Cell t={t} field="fees" right>{t.fees === null || t.fees === undefined ? "—" : money(t.fees)}</Cell>
                <Cell t={t} field="realized_pnl" right>
                  <span className={t.net_pnl < 0 ? "text-red" : ""}>{money(t.net_pnl)}</span>
                </Cell>
                <td className="px-3 py-2 text-ink-dim">{t.outcome}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="mt-3 text-xs text-ink-dim">Showing the first {trades.trades.length} of {trades.n_trades} trades.</p>
    </div>
  );
}
