/**
 * The account's path: closed-trade balance after each trade (values from the API).
 * Drawn in SVG with one accent; the start level is a hairline; optional amber marks.
 */
import type { EquityOut } from "../api/client";
import { money } from "../lib/format";

interface Props {
  data: EquityOut;
  marks?: Iterable<string>; // trade ids to mark on the line
  height?: number;
}

const W = 1000;

export function EquityLine({ data, marks = [], height = 160 }: Props) {
  const pts = data.points;
  if (pts.length < 2) return null;
  const start = data.start_balance ?? 0;
  const values = [start, ...pts.map((p) => p.balance)];
  const lo = Math.min(...values);
  const hi = Math.max(...values);
  const pad = (hi - lo) * 0.08 || 1;
  const y = (v: number) => ((hi + pad - v) / (hi - lo + 2 * pad)) * height;
  const x = (i: number) => (i / pts.length) * W;
  const path = values.map((v, i) => `${i === 0 ? "M" : "L"}${x(i).toFixed(1)},${y(v).toFixed(1)}`).join(" ");
  const markSet = new Set(marks);
  const last = pts[pts.length - 1]!;
  const delta = last.balance - start;
  const cur = data.currency;

  return (
    <figure className="w-full">
      <svg
        viewBox={`0 0 ${W} ${height}`}
        preserveAspectRatio="none"
        className="w-full"
        style={{ height }}
        role="img"
        aria-label={`Account balance after each of ${pts.length} closed trades, from ${money(start, cur)} to ${money(last.balance, cur)}`}
      >
        <line x1={0} x2={W} y1={y(start)} y2={y(start)} stroke="var(--color-line)" strokeWidth={1} vectorEffect="non-scaling-stroke" strokeDasharray="4 4" />
        <path d={path} fill="none" stroke="var(--color-cyan)" strokeWidth={1.75} vectorEffect="non-scaling-stroke" strokeLinejoin="round" />
        {pts.map((p, i) =>
          markSet.has(p.trade_id) ? (
            <circle key={p.trade_id} cx={x(i + 1)} cy={y(p.balance)} r={3.5} fill="var(--color-amber)" vectorEffect="non-scaling-stroke" />
          ) : null,
        )}
      </svg>
      <figcaption className="mt-2 flex flex-wrap justify-between gap-2 text-xs text-ink-dim">
        <span>
          Start <span className="num text-ink">{money(start, cur)}</span>
          {data.start_balance === null ? " (no starting balance given)" : ""}
        </span>
        <span>
          After {pts.length} trades <span className="num text-ink">{money(last.balance, cur)}</span>{" "}
          <span className={`num ${delta < 0 ? "text-red" : "text-ink-dim"}`}>({delta >= 0 ? "+" : ""}{money(delta, cur)})</span>
        </span>
      </figcaption>
    </figure>
  );
}
