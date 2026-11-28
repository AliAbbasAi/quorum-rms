/** Screen 1: Upload (DESIGN §5). Drop zone -> detected preset chip -> mapping only if needed. */
import { useId, useState } from "react";

import { ApiError, api, type ColumnMapping, type RowError, type UploadOut } from "../api/client";
import { Button } from "../components/Button";
import { useToast } from "../components/ToastFeedback";
import { UploadDropzone } from "../components/UploadDropzone";
import { Link, navigate, useTitle } from "../lib/router";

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
  const [decimal, setDecimal] = useState<"auto" | "point" | "comma">("auto");
  const [dateOrder, setDateOrder] = useState<"auto" | "ymd" | "dmy" | "mdy">("auto");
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
          decimal,
          date_order: dateOrder,
        };
      }
      const s = await api.ingest(upload.upload_id, {
        mapping,
        starting_balance: balanceValue,
        timezone: upload.needs_mapping ? undefined : timezone,
      });
      toast(`${s.ingestion.n_valid_rows} of ${s.ingestion.n_rows} rows imported`, "info");
      navigate(`/s/${s.session_id}/reveal?scan=1`); // drop -> scan -> levels (DESIGN.md §2)
    } catch (e) {
      const err = e as ApiError;
      setError({ message: err.message, rows: err.rowErrors ?? [] });
    } finally {
      setBusy(false);
    }
  };

  const mappedOptional = MAPPABLE.filter((f) => !required.includes(f) && columns[f] && !(noTimes && TIME_FIELDS.has(f)));
  const unmappedOptional = MAPPABLE.filter(
    (f) => !required.includes(f) && !columns[f] && !(noTimes && TIME_FIELDS.has(f)),
  );
  const fieldRow = (f: string) => {
    const isReq = required.includes(f);
    return (
      <label key={f} className="grid grid-cols-[1fr_1.2fr] items-center gap-4 py-2 text-sm">
        <span className="text-ink">
          {FIELD_LABELS[f]} {isReq && <span className="text-amber" aria-hidden="true">*</span>}
        </span>
        <select
          value={columns[f] ?? ""}
          onChange={(e) => setColumns((c) => ({ ...c, [f]: e.target.value }))}
          className="min-h-10 rounded-md border border-line bg-surface-2 px-3 text-ink"
          aria-required={isReq}
          aria-label={FIELD_LABELS[f]}
        >
          <option value="">Not in my file</option>
          {upload?.headers.map((h) => (
            <option key={h} value={h}>{h}</option>
          ))}
        </select>
      </label>
    );
  };

  return (
    <div className="grid gap-12 lg:grid-cols-[5fr_7fr] lg:items-start">
      <div className="lg:sticky lg:top-10">
        <h1 className="font-display text-5xl font-black leading-[1.02] tracking-tight">
          Drop your trades.
          <span className="block text-cyan">We find the habits.</span>
        </h1>
        <p className="mt-5 text-ink-dim">
          A trade history from any platform. Your results open one level at a time, and every one points back to the
          trades behind it.
        </p>
        <ol className="mt-10 space-y-6" aria-label="What you will see">
          {[
            ["Habits", "Which execution patterns show up in your trades, like re-entering fast after a loss or sizing up in a losing streak"],
            ["Edge", "Whether your results can be told apart from luck, and how your risk is spread"],
            ["Prop check", "Whether this history would pass practice models of FTMO, Breakout or FundingPips rules, and what caused a breach"],
          ].map(([title, text], i) => (
            <li key={title} className="grid grid-cols-[3.5rem_1fr] gap-3">
              <span className="num pt-0.5 text-xs text-cyan">Level {i + 1}</span>
              <span>
                <span className="block text-ink">{title}</span>
                <span className="mt-1 block text-sm text-ink-dim">{text}</span>
              </span>
            </li>
          ))}
        </ol>
        <p className="mt-10 text-sm">
          No history to upload?{" "}
          <Link href="/sim" className="text-cyan underline">Practice in the replay simulator</Link>
        </p>
        <p className="mt-2 text-sm">
          <Link href="/ensemble" className="text-cyan underline">See how eight trading personas react to a historical moment</Link>
        </p>
        <p className="mt-4 text-xs text-ink-dim">Files are stored on this computer only.</p>
      </div>

      <div>
        {!upload && <UploadDropzone onFile={onFile} busy={busy} />}

        {upload && (
          <section className="rounded-lg border border-line bg-surface-1" aria-labelledby={`${ids}-file`}>
            <header className="flex flex-wrap items-baseline justify-between gap-3 border-b border-line px-6 py-4">
              <h2 id={`${ids}-file`} className="font-medium">{upload.filename}</h2>
              <span className="text-sm text-ink-dim">
                <span className="num text-ink">{upload.n_rows.toLocaleString()}</span> rows found
              </span>
            </header>
            <div className="px-6 py-5">
              {upload.detected_preset ? (
                <p className="text-sm text-cyan">Detected: {PRESET_LABELS[upload.detected_preset] ?? upload.detected_preset}</p>
              ) : (
                <p className="text-sm text-amber">Format not recognised: match your columns below</p>
              )}

              {upload.needs_mapping && (
                <fieldset className="mt-5">
                  <legend className="sr-only">Which column holds each value?</legend>
                  <label className="flex items-center gap-3 text-sm">
                    <input type="checkbox" checked={noTimes} onChange={(e) => setNoTimes(e.target.checked)} className="h-4 w-4 accent-cyan" />
                    My export has no dates or times (trades are listed in order)
                  </label>
                  <div className="mt-4 divide-y divide-line border-y border-line">
                    {required.map(fieldRow)}
                    {mappedOptional.map(fieldRow)}
                  </div>
                  {unmappedOptional.length > 0 && (
                    <details className="mt-3 text-sm">
                      <summary className="cursor-pointer py-2 text-ink-dim">More columns ({unmappedOptional.length} not matched)</summary>
                      <div className="divide-y divide-line">{unmappedOptional.map(fieldRow)}</div>
                    </details>
                  )}
                  {columns.fees && (
                    <label className="mt-4 flex items-center gap-3 text-sm">
                      <input type="checkbox" checked={derivedFees} onChange={(e) => setDerivedFees(e.target.checked)} className="h-4 w-4 accent-cyan" />
                      The fees column was calculated, not reported by the platform
                    </label>
                  )}
                  <div className="mt-4 grid gap-4 sm:grid-cols-2">
                    <label className="flex flex-col gap-1 text-sm">
                      <span>Number format</span>
                      <select value={decimal} onChange={(e) => setDecimal(e.target.value as typeof decimal)} className="min-h-10 rounded-md border border-line bg-surface-2 px-3">
                        <option value="auto">Detect from the file</option>
                        <option value="point">1,234.56</option>
                        <option value="comma">1.234,56</option>
                      </select>
                    </label>
                    {!noTimes && (
                      <label className="flex flex-col gap-1 text-sm">
                        <span>Date order</span>
                        <select value={dateOrder} onChange={(e) => setDateOrder(e.target.value as typeof dateOrder)} className="min-h-10 rounded-md border border-line bg-surface-2 px-3">
                          <option value="auto">Detect from the file</option>
                          <option value="dmy">Day first (31/03/2024)</option>
                          <option value="mdy">Month first (03/31/2024)</option>
                          <option value="ymd">Year first (2024-03-31)</option>
                        </select>
                      </label>
                    )}
                  </div>
                  {upload.sample_rows.length > 0 && (
                    <details className="mt-3 text-sm">
                      <summary className="cursor-pointer py-2 text-ink-dim">See the first rows of your file</summary>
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
                    className="num min-h-10 rounded-md border border-line bg-surface-2 px-3"
                  />
                  <span id={`${ids}-balance-help`} className="text-xs text-ink-dim">
                    Enables drawdown %, risk of ruin and prop checks scaled to your account
                  </span>
                </label>
                {!noTimes && (
                  <label className="flex flex-col gap-1 text-sm">
                    <span>Timezone of the times in your file</span>
                    <input value={timezone} onChange={(e) => setTimezone(e.target.value)} className="min-h-10 rounded-md border border-line bg-surface-2 px-3" />
                    <span className="text-xs text-ink-dim">IANA name, like UTC or Asia/Karachi</span>
                  </label>
                )}
              </div>
            </div>
            <footer className="flex flex-wrap items-center justify-between gap-4 border-t border-line px-6 py-4">
              <span className="text-sm text-amber">
                {missing.length > 0 && upload.needs_mapping ? `Still needed: ${missing.map((f) => FIELD_LABELS[f] ?? f).join(", ")}` : ""}
              </span>
              <span className="flex gap-3">
                <Button variant="ghost" onClick={() => setUpload(null)} sound={null}>Choose another file</Button>
                <Button onClick={submit} disabled={busy || balanceInvalid || (upload.needs_mapping && missing.length > 0)} sound="confirm">
                  {busy ? "Importing…" : "Import trades"}
                </Button>
              </span>
            </footer>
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
    </div>
  );
}
