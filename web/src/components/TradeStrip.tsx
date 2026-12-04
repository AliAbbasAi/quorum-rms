/**
 * Signature detail: one tick per trade, in order. The trades behind a finding are lit amber;
 * a breach trade is white (calm, DESIGN.md §3). Used only under findings and breaches.
 */
interface Props {
  order: string[]; // trade ids in sequence
  lit?: Iterable<string>;
  breach?: string | null;
  label: string; // what the lit ticks are, for screen readers and the caption
  animate?: boolean; // B+: the strip fills trade by trade (the analytics screen's one moment)
}

export function TradeStrip({ order, lit = [], breach = null, label, animate = false }: Props) {
  const on = new Set(lit);
  const n = order.length;
  if (n === 0) return null;
  const count = order.filter((id) => on.has(id)).length;
  const gap = n > 120 ? 0 : 0.25;
  return (
    <figure className="w-full">
      <svg
        viewBox={`0 0 ${n} 10`}
        preserveAspectRatio="none"
        className="h-7 w-full"
        role="img"
        aria-label={`${count} of ${n} trades: ${label}`}
      >
        {order.map((id, i) => (
          <rect
            key={id}
            className={animate ? "strip-in" : undefined}
            style={animate ? { animationDelay: `${i * 14}ms` } : undefined}
            x={i + gap / 2}
            y={id === breach ? 0 : on.has(id) ? 1 : 3}
            width={1 - gap}
            height={id === breach ? 10 : on.has(id) ? 8 : 4}
            fill={id === breach ? "var(--color-ink)" : on.has(id) ? "var(--color-amber)" : "var(--color-line)"}
          />
        ))}
      </svg>
      <figcaption className="mt-2 flex justify-between text-xs text-ink-dim">
        <span>
          <span className="num text-ink">{count}</span> of <span className="num">{n}</span> trades · {label}
        </span>
        <span className="num" aria-hidden="true">#1 → #{n}</span>
      </figcaption>
    </figure>
  );
}
