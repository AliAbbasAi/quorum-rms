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
export type SimStartIn = S["SimStartIn"];
export type DecisionIn = S["DecisionIn"];
export type OrderIn = S["OrderIn"];
export type TpSlIn = S["TpSlIn"];
export type ModifyIn = S["ModifyIn"];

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
  simStart(body: Partial<SimStartIn>): Promise<SimView> {
    return request("/sim", json(body));
  },
  simView(id: string): Promise<SimView> {
    return request(`/sim/${id}`);
  },
  simDecide(id: string, body: Partial<DecisionIn> & Pick<DecisionIn, "action">): Promise<SimView> {
    return request(`/sim/${id}/decide`, json(body));
  },
  simEnd(id: string, from = 0): Promise<SimView> {
    return request(`/sim/${id}/end?from_bar=${from}`, { method: "POST" });
  },
  simAdvance(id: string, bars = 1, from = 0): Promise<SimView> {
    return request(`/sim/${id}/advance?from_bar=${from}`, json({ bars }));
  },
  simOrder(id: string, body: Partial<OrderIn> & Pick<OrderIn, "side">, from = 0): Promise<SimView> {
    return request(`/sim/${id}/order?from_bar=${from}`, json(body));
  },
  simTpsl(id: string, body: TpSlIn, from = 0): Promise<SimView> {
    return request(`/sim/${id}/tpsl?from_bar=${from}`, json(body));
  },
  simClose(id: string, pct: 25 | 50 | 75 | 100, from = 0): Promise<SimView> {
    return request(`/sim/${id}/close?from_bar=${from}`, json({ pct }));
  },
  simCancel(id: string, orderId: string, from = 0): Promise<SimView> {
    return request(`/sim/${id}/orders/${orderId}?from_bar=${from}`, { method: "DELETE" });
  },
  simModify(id: string, orderId: string, body: ModifyIn, from = 0): Promise<SimView> {
    return request(`/sim/${id}/orders/${orderId}?from_bar=${from}`, { ...json(body), method: "PATCH" });
  },
  simLeverage(id: string, leverage: number, from = 0): Promise<SimView> {
    return request(`/sim/${id}/leverage?from_bar=${from}`, json({ leverage }));
  },
};
