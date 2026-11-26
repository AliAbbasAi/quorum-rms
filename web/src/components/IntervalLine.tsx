/**
 * An estimate drawn against zero: the 95% range as a segment, the estimate as a dot and a
 * fixed zero mark. Makes "the interval includes zero" visible instead of only stated.
 */
import type { Measured } from "../api/client";
import { formatValue } from "../lib/format";

export function IntervalLine({ m, label }: { m: Measured; label: string }) {
  if (m.value === null || m.value === undefined || !m.ci95) return null;
  const { low, high } = m.ci95;
  const v = m.value;
  const lo = Math.min(low, 0, v);
  const hi = Math.max(high, 0, v);
  const span = hi - lo || 1;
  const pos = (t: number) => `${(((t - lo) / span) * 90 + 5).toFixed(2)}%`;
  const crossesZero = low <= 0 && high >= 0;
  const f = (t: number) => formatValue(t, m.unit);

  return (
    <figure className="w-full">
      <div
        className="relative h-16"
        role="img"
        aria-label={`${label}: ${f(v)}, 95% range ${f(low)} to ${f(high)}; the range ${crossesZero ? "includes" : "excludes"} zero`}
      >
        <div className="absolute inset-x-0 top-8 h-px bg-line" />
        <div className="absolute top-3 h-10 w-px bg-ink-dim" style={{ left: pos(0) }} />
        <span className="num absolute top-0 -translate-x-1/2 text-xs text-ink-dim" style={{ left: pos(0) }}>0</span>
        <div
          className={`absolute top-[30px] h-1 rounded-full ${crossesZero ? "bg-ink-dim" : "bg-cyan"}`}
          style={{ left: pos(low), width: `calc(${pos(high)} - ${pos(low)})` }}
        />
        <div className="absolute top-[26px] h-3 w-3 -translate-x-1/2 rounded-full border-2 border-bg bg-cyan" style={{ left: pos(v) }} />
        <span className="num absolute top-11 -translate-x-1/2 text-xs text-ink-dim" style={{ left: pos(low) }}>{f(low)}</span>
        <span className="num absolute top-11 -translate-x-1/2 text-xs text-ink-dim" style={{ left: pos(high) }}>{f(high)}</span>
      </div>
    </figure>
  );
}
