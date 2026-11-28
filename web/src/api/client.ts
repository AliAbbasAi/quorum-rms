/** Typed API client. Types come from the backend's OpenAPI schema (src/api/schema.d.ts). */
import type { components } from "./schema";

type S = components["schemas"];
export type Measured = S["Measured"];
export type MetricResult = S["MetricResult"];
export type Report = S["Report"];
export type PropResult = S["PropResult"];
export type SessionOut = S["SessionOut"];
export type UploadOut = S["UploadOut"];
export type TradeOut = S["TradeOut"];
export type TradesOut = S["TradesOut"];
export type RuleSet = S["RuleSet"];
export type ColumnMapping = S["ColumnMapping"];
export type IngestIn = S["IngestIn"];
export type PropIn = S["PropIn"];
export type RowError = S["RowError"];
export type EquityOut = S["EquityOut"];
export type SimView = S["SimView"];
export type Candle = S["Candle"];
export type TradingAccountOut = S["TradingAccountOut"];
export type OrderPreview = S["OrderPreview"];
export type OrderRecordOut = S["OrderRecordOut"];
export type SessionEventOut = S["SessionEventOut"];
export type LedgerLineOut = S["LedgerLineOut"];
export type RiskLimits = S["RiskLimits"];
export type AnalyticsOut = S["AnalyticsOut"];
export type SimStartIn = S["SimStartIn"];
export type DecisionIn = S["DecisionIn"];
export type OrderIn = S["OrderIn"];
export type TpSlIn = S["TpSlIn"];
export type ModifyIn = S["ModifyIn"];
export type EnsembleConfigOut = S["EnsembleConfigOut"];
export type EnsembleRunIn = S["EnsembleRunIn"];
export type EnsembleRunOut = S["EnsembleRunOut"];
export type Comparison = S["Comparison"];
export type ProgressOut = S["ProgressOut"];
export type SessionListItem = S["SessionListItem"];
export type RunProgressOut = S["RunProgressOut"];

export class ApiError extends Error {
  readonly status: number;
  readonly rowErrors: RowError[];

  constructor(status: number, message: string, rowErrors: RowError[] = []) {
    super(message);
    this.status = status;
    this.rowErrors = rowErrors;
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`/api${path}`, init);
  if (!res.ok) {
    let message = `${res.status} ${res.statusText}`;
    let rowErrors: RowError[] = [];
    try {
      const body = (await res.json()) as { detail?: unknown; error?: string; row_errors?: RowError[] };
      if (typeof body.error === "string") message = body.error;
      else if (typeof body.detail === "string") message = body.detail;
      rowErrors = body.row_errors ?? [];
    } catch {
      /* non-JSON error body */
    }
    throw new ApiError(res.status, message, rowErrors);
  }
  return (await res.json()) as T;
}

const json = (body: unknown): RequestInit => ({
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(body),
});

export const api = {
  upload(file: File): Promise<UploadOut> {
    const form = new FormData();
    form.append("file", file);
    return request("/uploads", { method: "POST", body: form });
  },
  ingest(uploadId: string, body: IngestIn): Promise<SessionOut> {
    return request(`/uploads/${uploadId}/ingest`, json(body));
  },
  sessions(limit = 50): Promise<SessionListItem[]> {
    return request(`/sessions?limit=${limit}`);
  },
  session(id: string): Promise<SessionOut> {
    return request(`/sessions/${id}`);
  },
  report(id: string): Promise<Report> {
    return request(`/sessions/${id}/report`);
  },
  trades(id: string, opts: { ids?: string[]; limit?: number } = {}): Promise<TradesOut> {
    const q = new URLSearchParams();
    if (opts.ids?.length) q.set("ids", opts.ids.join(","));
    q.set("limit", String(opts.limit ?? 20));
    return request(`/sessions/${id}/trades?${q.toString()}`);
  },
  equity(id: string): Promise<EquityOut> {
    return request(`/sessions/${id}/equity`);
  },
  prop(id: string, body: PropIn): Promise<PropResult> {
    return request(`/sessions/${id}/prop`, json(body));
  },
  profiles(): Promise<RuleSet[]> {
    return request("/profiles");
  },
  // Simulator: `q` is the view query, e.g. "tf=1h&tail=3" (replay) or "from_bar=96" (guided)
  simStart(body: Partial<SimStartIn>, q = ""): Promise<SimView> {
    return request(`/sim?${q}`, json(body));
  },
  compare(sessionId: string): Promise<Comparison> {
    return request(`/sessions/${sessionId}/compare`);
  },
  compareSimulator(): Promise<Comparison> {
    return request("/ensemble/compare/simulator");
  },
  // Progress layer (D-042): game state from finished simulator sessions, never a measurement
  progress(): Promise<ProgressOut> {
    return request("/progress");
  },
  progressRun(runId: string): Promise<RunProgressOut> {
    return request(`/progress/runs/${runId}`);
  },
  ensembleConfig(): Promise<EnsembleConfigOut> {
    return request("/ensemble/config");
  },
  ensembleCandles(eventId: string): Promise<Candle[]> {
    return request(`/ensemble/events/${eventId}/candles`);
  },
  ensembleRun(body: EnsembleRunIn): Promise<EnsembleRunOut> {
    return request("/ensemble/runs", json(body));
  },
  sessionAnalytics(id: string): Promise<AnalyticsOut> {
    return request(`/sessions/${id}/analytics`);
  },
  accountAnalytics(id: string): Promise<AnalyticsOut> {
    return request(`/accounts/${id}/analytics`);
  },
  account(id: string): Promise<TradingAccountOut> {
    return request(`/accounts/${id}`);
  },
  accounts(): Promise<TradingAccountOut[]> {
    return request("/accounts");
  },
  createAccount(name: string, startingBalance: number): Promise<TradingAccountOut> {
    return request("/accounts", json({ name, starting_balance: startingBalance }));
  },
  resetAccount(id: string): Promise<TradingAccountOut> {
    return request(`/accounts/${id}/reset`, { method: "POST" });
  },
  simUiEvent(id: string, type: "replay_played" | "replay_paused" | "timeframe_changed", detail?: string): void {
    // research event (D-032); best effort, never blocks the screen
    void fetch(`/api/sim/${id}/ui-event`, json({ type, detail: detail ?? null })).catch(() => undefined);
  },
  simOrderPreview(id: string, body: Partial<OrderIn> & Pick<OrderIn, "side">): Promise<OrderPreview> {
    return request(`/sim/${id}/order/preview`, json(body));
  },
  simOrders(id: string): Promise<OrderRecordOut[]> {
    return request(`/sim/${id}/orders`);
  },
  simEvents(id: string): Promise<SessionEventOut[]> {
    return request(`/sim/${id}/events`);
  },
  simLedger(id: string): Promise<LedgerLineOut[]> {
    return request(`/sim/${id}/ledger`);
  },
  simPreview(symbol: string, tf: "4h" | "1d", windowDays: number): Promise<Candle[]> {
    return request(`/sim/preview?symbol=${symbol}&tf=${tf}&window_days=${windowDays}`);
  },
  simView(id: string, q = ""): Promise<SimView> {
    return request(`/sim/${id}?${q}`);
  },
  simCandles(id: string, tf: string, before: number, limit = 500): Promise<Candle[]> {
    return request(`/sim/${id}/candles?tf=${tf}&before=${before}&limit=${limit}`);
  },
  simDecide(id: string, body: Partial<DecisionIn> & Pick<DecisionIn, "action">, q = ""): Promise<SimView> {
    return request(`/sim/${id}/decide?${q}`, json(body));
  },
  simEnd(id: string, q = ""): Promise<SimView> {
    return request(`/sim/${id}/end?${q}`, { method: "POST" });
  },
  simAdvance(id: string, bars = 1, q = ""): Promise<SimView> {
    return request(`/sim/${id}/advance?${q}`, json({ bars }));
  },
  simJump(id: string, to: "day" | "asia" | "london" | "new_york", q = ""): Promise<SimView> {
    return request(`/sim/${id}/jump?${q}`, json({ to }));
  },
  simOrder(id: string, body: Partial<OrderIn> & Pick<OrderIn, "side">, q = ""): Promise<SimView> {
    return request(`/sim/${id}/order?${q}`, json(body));
  },
  simTpsl(id: string, body: TpSlIn, q = ""): Promise<SimView> {
    return request(`/sim/${id}/tpsl?${q}`, json(body));
  },
  simClose(id: string, pct: 25 | 50 | 75 | 100, q = ""): Promise<SimView> {
    return request(`/sim/${id}/close?${q}`, json({ pct }));
  },
  simCancel(id: string, orderId: string, q = ""): Promise<SimView> {
    return request(`/sim/${id}/orders/${orderId}?${q}`, { method: "DELETE" });
  },
  simModify(id: string, orderId: string, body: ModifyIn, q = ""): Promise<SimView> {
    return request(`/sim/${id}/orders/${orderId}?${q}`, { ...json(body), method: "PATCH" });
  },
  simLeverage(id: string, leverage: number, q = ""): Promise<SimView> {
    return request(`/sim/${id}/leverage?${q}`, json({ leverage }));
  },
};
