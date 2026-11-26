/** Number formatting driven by the Measured unit. Display only: values come from the backend. */

export function formatValue(value: number, unit: string): string {
  const u = unit.toLowerCase();
  if (u === "share" || u.startsWith("share ") || u === "probability") return pct(value * 100);
  if (u === "difference of shares") return `${value >= 0 ? "+" : ""}${(value * 100).toFixed(1)} pts`;
  // Ratios first: "ratio (% of notional)" is a ratio whose inputs were in % of notional.
  if (u.startsWith("ratio") || u === "coefficient of variation" || u.startsWith("fees /")) {
    return `${value.toFixed(2)}×`;
  }
  if (u === "x equity" || u === "x") return `${value.toFixed(2)}×`;
  if (u.startsWith("%") || u.includes("% of")) return pct(value);
  // Slope of rolling expectancy: a small signed change per trade, in the unit in brackets.
  if (u.startsWith("change in")) {
    const inner = /\(([^)]+)\)/.exec(u)?.[1] ?? "";
    const cur = inner.split(" ")[0] ?? "";
    return `${signed(value, 3)} ${cur === "r" ? "R" : cur.toUpperCase()} / trade`;
  }
  if (u === "usdt" || u === "usd") return money(value, unit);
  if (u === "spearman rho") return value.toFixed(2);
  if (u.startsWith("index") || u.startsWith("score") || u.startsWith("concentration")) {
    return value.toFixed(2);
  }
  if (u === "minutes") return minutes(value);
  if (u === "milliseconds") return value < 1000 ? `${value.toFixed(0)} ms` : `${(value / 1000).toFixed(1)} s`;
  if (u.startsWith("r per trade") || u.includes("(r)")) return `${signed(value, 2)} R`;
  if (u.includes("per trade")) return `${signed(value, 2)} ${u.split(" ")[0]?.toUpperCase()}`;
  if (u === "trades" || u === "count" || u === "trading days" || u === "qualifying days") {
    return Math.round(value).toLocaleString();
  }
  return compact(value);
}

export function pct(v: number, digits = 1): string {
  return `${v.toFixed(digits)}%`;
}

export function signed(v: number, digits = 2): string {
  return `${v > 0 ? "+" : ""}${v.toFixed(digits)}`;
}

export function money(v: number, currency = "USD"): string {
  const abs = Math.abs(v).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  const sign = v < 0 ? "−" : "";
  return `${sign}${currency === "USD" || currency === "USDT" ? "$" : ""}${abs}`;
}

export function compact(v: number): string {
  if (Math.abs(v) >= 1000) return v.toLocaleString(undefined, { maximumFractionDigits: 0 });
  if (Math.abs(v) >= 10) return v.toFixed(1);
  return v.toFixed(2);
}

export function minutes(v: number): string {
  if (v < 60) return `${v.toFixed(0)} min`;
  if (v < 60 * 48) return `${(v / 60).toFixed(1)} h`;
  return `${(v / 1440).toFixed(1)} d`;
}

export function profileFirm(id: string): string {
  const firm = id.split("_")[0] ?? "";
  return { ftmo: "FTMO", breakout: "Breakout", fundingpips: "FundingPips" }[firm] ?? "Generic";
}
