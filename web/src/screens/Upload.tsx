/** Screen 1: Upload (DESIGN §5). Drop zone -> detected preset chip -> mapping only if needed. */
import { useId, useState } from "react";

import { ApiError, api, type ColumnMapping, type RowError, type UploadOut } from "../api/client";
import { Button } from "../components/Button";
import { useToast } from "../components/ToastFeedback";
import { UploadDropzone } from "../components/UploadDropzone";
import { navigate, useTitle } from "../lib/router";

export const PRESET_LABELS: Record<string, string> = {
  binance_futures_trade_history: "Binance futures trade history",
  bybit_closed_pnl: "Bybit closed P&L",
  mt5_history: "MetaTrader 5 positions",
  generic_roundtrip: "Standard columns",
};

const FIELD_LABELS: Record<string, string> = {
  trade_id: "Trade id",
  symbol: "Symbol",
  side: "Side (long / short, buy / sell)",
  opened_at: "Open time",
  closed_at: "Close time",
  entry_price: "Entry price",
  exit_price: "Exit price",
  quantity: "Quantity / size",
  realized_pnl: "Net P&L (after fees)",
  fees: "Fees",
  notional: "Notional",
  stop_price: "Stop price",
  target_price: "Target price",
  leverage: "Leverage",
  setup_tag: "Setup / strategy tag",
};
const MAPPABLE = Object.keys(FIELD_LABELS);
const TIME_FIELDS = new Set(["opened_at", "closed_at"]);

// Words that suggest a header belongs to a field (first match wins).
const HINTS: Record<string, string[]> = {
  trade_id: ["#", "id", "position", "ticket"],
  symbol: ["symbol", "asset", "pair", "instrument", "contract", "ticker", "market"],
  side: ["side", "direction", "type"],
  opened_at: ["open time", "opened", "entry time", "open"],
  closed_at: ["close time", "closed", "exit time", "close"],
  entry_price: ["entry", "open price", "price in"],
  exit_price: ["exit", "close price", "price out"],
  quantity: ["size", "qty", "quantity", "volume", "amount", "lots"],
  realized_pnl: ["net p&l", "net pnl", "realized", "p&l", "pnl", "profit"],
  fees: ["fee", "commission"],
  notional: ["notional"],
  stop_price: ["stop", "s / l", "sl"],
  target_price: ["target", "t / p", "tp"],
  leverage: ["leverage"],
  setup_tag: ["setup", "strategy", "tag"],
};

export function guessMapping(headers: string[]): Record<string, string> {
  const used = new Set<string>();
  const out: Record<string, string> = {};
  for (const field of MAPPABLE) {
    const exact = headers.find((h) => h === field && !used.has(h));
    const hinted = (HINTS[field] ?? []).map((w) => headers.find((h) => !used.has(h) && (h === w || h.includes(w)))).find(Boolean);
    const pick = exact ?? hinted;
    if (pick) {
      out[field] = pick;
      used.add(pick);
    }
  }
  return out;
}

export function UploadScreen() {
  useTitle("Upload");
  const { toast } = useToast();
  const [busy, setBusy] = useState(false);
  const [upload, setUpload] = useState<UploadOut | null>(null);
  const [error, setError] = useState<{ message: string; rows: RowError[] } | null>(null);
  const [balance, setBalance] = useState("");
  const [columns, setColumns] = useState<Record<string, string>>({});
  const [noTimes, setNoTimes] = useState(false);
  const [timezone, setTimezone] = useState("UTC");
  const [derivedFees, setDerivedFees] = useState(false);
  const ids = useId();

  const onFile = async (file: File) => {
    setBusy(true);
    setError(null);
    try {
      const up = await api.upload(file);
      setUpload(up);
      const guess = guessMapping(up.headers);
      setColumns(guess);
      setNoTimes(!guess.opened_at && !guess.closed_at);
    } catch (e) {
      setError({ message: (e as Error).message, rows: [] });
    } finally {
      setBusy(false);
    }
  };

  const balanceValue = balance.trim() === "" ? null : Number(balance);
  const balanceInvalid = balanceValue !== null && !(balanceValue > 0);
  const required = (upload?.required_fields ?? []).filter((f) => !(noTimes && TIME_FIELDS.has(f)));
  const missing = required.filter((f) => !columns[f]);

  const submit = async () => {
    if (!upload) return;
    setBusy(true);
    setError(null);
    try {
      let mapping: ColumnMapping | undefined;
      if (upload.needs_mapping) {
        const cols = Object.fromEntries(
          Object.entries(columns).filter(([f, h]) => h && !(noTimes && TIME_FIELDS.has(f))),
        );
        mapping = {
          preset: "generic_roundtrip",
          columns: cols,
          timezone,
          time_mode: noTimes ? "sequence" : "timestamps",
          derived_fields: derivedFees && cols.fees ? ["fees"] : [],
        };
      }
      const s = await api.ingest(upload.upload_id, {
        mapping,
        starting_balance: balanceValue,
        timezone: upload.needs_mapping ? undefined : timezone,
      });
      toast(`${s.ingestion.n_valid_rows} of ${s.ingestion.n_rows} rows imported`, "info");
      navigate(`/s/${s.session_id}/preview`);
    } catch (e) {
      const err = e as ApiError;
      setError({ message: err.message, rows: err.rowErrors ?? [] });
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="mx-auto max-w-3xl">
      <h1 className="text-3xl font-medium">Find the execution leaks in your trading</h1>
      <p className="mt-3 text-ink-dim">
        Upload a trade history. You get three answers: which behavior patterns show up in your data, whether your
        results show an edge, and whether this history would pass prop-style evaluation rules.
      </p>

      <div className="mt-8">
        <UploadDropzone onFile={onFile} busy={busy && !upload} />
      </div>

      {upload && (
        <section className="mt-8 rounded-lg border border-line bg-surface-1 p-6" aria-labelledby={`${ids}-file`}>
          <div className="flex flex-wrap items-center justify-between gap-3">
            <h2 id={`${ids}-file`} className="text-lg font-medium">{upload.filename}</h2>
            <span className="num text-sm text-ink-dim">{upload.n_rows.toLocaleString()} rows found</span>
          </div>
          <p className="mt-3">
            {upload.detected_preset ? (
              <span className="rounded-full border border-cyan px-3 py-1 text-sm text-cyan">
                Detected: {PRESET_LABELS[upload.detected_preset] ?? upload.detected_preset}
              </span>
            ) : (
              <span className="rounded-full border border-amber px-3 py-1 text-sm text-amber">
                Format not recognised: match your columns below
              </span>
            )}
          </p>

          {upload.needs_mapping && (
            <fieldset className="mt-6">
              <legend className="text-sm text-ink-dim">Which column holds each value?</legend>
              <label className="mt-4 flex items-center gap-3 text-sm">
                <input type="checkbox" checked={noTimes} onChange={(e) => setNoTimes(e.target.checked)} className="h-4 w-4 accent-cyan" />
                My export has no dates or times (trades are listed in order)
              </label>
              <div className="mt-4 grid gap-3 sm:grid-cols-2">
                {MAPPABLE.filter((f) => !(noTimes && TIME_FIELDS.has(f))).map((f) => {
                  const isReq = required.includes(f);
                  return (
                    <label key={f} className="flex flex-col gap-1 text-sm">
                      <span>
                        {FIELD_LABELS[f]} {isReq && <span className="text-amber">*</span>}
                      </span>
                      <select
                        value={columns[f] ?? ""}
                        onChange={(e) => setColumns((c) => ({ ...c, [f]: e.target.value }))}
                        className="min-h-11 rounded-md border border-line bg-surface-2 px-3"
                        aria-required={isReq}
                      >
                        <option value="">Not in my file</option>
                        {upload.headers.map((h) => (
                          <option key={h} value={h}>{h}</option>
                        ))}
                      </select>
                    </label>
                  );
                })}
              </div>
              {columns.fees && (
                <label className="mt-4 flex items-center gap-3 text-sm">
                  <input type="checkbox" checked={derivedFees} onChange={(e) => setDerivedFees(e.target.checked)} className="h-4 w-4 accent-cyan" />
                  The fees column was calculated, not reported by the platform
                </label>
              )}
              {upload.sample_rows.length > 0 && (
                <details className="mt-4 text-sm">
                  <summary className="cursor-pointer text-ink-dim">See the first rows of your file</summary>
                  <div className="mt-2 overflow-x-auto" tabIndex={0} role="region" aria-label="First rows of your file">
                    <table className="num text-xs">
                      <thead>
                        <tr>{upload.headers.map((h) => <th key={h} className="px-2 py-1 text-left font-normal text-ink-dim">{h}</th>)}</tr>
                      </thead>
                      <tbody>
                        {upload.sample_rows.map((r, i) => (
                          <tr key={i} className="border-t border-line">
                            {upload.headers.map((h) => <td key={h} className="px-2 py-1">{r[h]}</td>)}
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </details>
              )}
            </fieldset>
          )}

          <div className="mt-6 grid gap-4 sm:grid-cols-2">
            <label className="flex flex-col gap-1 text-sm">
              <span>Starting balance (recommended)</span>
              <input
                inputMode="decimal"
                value={balance}
                onChange={(e) => setBalance(e.target.value)}
                placeholder="e.g. 5000"
                aria-invalid={balanceInvalid}
                aria-describedby={`${ids}-balance-help`}
                className="num min-h-11 rounded-md border border-line bg-surface-2 px-3"
              />
              <span id={`${ids}-balance-help`} className="text-xs text-ink-dim">
                Enables drawdown %, risk of ruin and prop checks scaled to your account.
              </span>
            </label>
            {!noTimes && (
              <label className="flex flex-col gap-1 text-sm">
                <span>Timezone of the times in your file</span>
                <input
                  value={timezone}
                  onChange={(e) => setTimezone(e.target.value)}
                  className="min-h-11 rounded-md border border-line bg-surface-2 px-3"
                />
                <span className="text-xs text-ink-dim">IANA name, e.g. UTC, Asia/Karachi, Europe/London.</span>
              </label>
            )}
          </div>

          {missing.length > 0 && upload.needs_mapping && (
            <p className="mt-4 text-sm text-amber">Still needed: {missing.map((f) => FIELD_LABELS[f] ?? f).join(", ")}</p>
          )}
          <div className="mt-6 flex justify-end">
            <Button onClick={submit} disabled={busy || balanceInvalid || (upload.needs_mapping && missing.length > 0)} sound="confirm">
              {busy ? "Importing…" : "Import trades"}
            </Button>
          </div>
        </section>
      )}

      {error && (
        <div role="alert" className="mt-6 rounded-lg border border-red bg-surface-1 p-4 text-sm">
          <p>{error.message}</p>
          {error.rows.length > 0 && (
            <ul className="num mt-3 space-y-1 text-xs text-ink-dim">
              {error.rows.slice(0, 10).map((r, i) => (
                <li key={i}>Row {r.row} · {r.field} · {r.message}</li>
              ))}
            </ul>
          )}
        </div>
      )}
    </div>
  );
}
