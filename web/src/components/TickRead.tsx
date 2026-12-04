/**
 * B+ evidence motif (D-045): one tick per trade, read left to right. Used for the drop zone and the
 * scan in place of the PD particle swarm and brain. `read` is how many ticks are lit (0..n); the
 * drop zone uses `mode` instead. Decorative unless `label` is given.
 */
export function TickRead({
  n,
  read = 0,
  mode,
  label,
  className = "h-16",
}: {
  n: number;
  read?: number;
  mode?: "idle" | "over" | "busy";
  label?: string;
  className?: string;
}) {
  const ticks = Math.max(1, Math.min(n, 120));
  const lit = Math.round((Math.min(read, n) / Math.max(1, n)) * ticks);
  return (
    <svg
      viewBox={`0 0 ${ticks * 4} 40`}
      preserveAspectRatio="none"
      className={`w-full ${className}`}
      role={label ? "img" : undefined}
      aria-label={label}
      aria-hidden={label ? undefined : true}
    >
      {Array.from({ length: ticks }, (_, i) => {
        const on = mode ? mode === "over" : i < lit;
        const h = 14 + ((i * 7919) % 23);
        return (
          <rect
            key={i}
            className={mode === "busy" ? "tick-busy" : undefined}
            style={mode === "busy" ? { animationDelay: `${(i % 24) * 45}ms` } : undefined}
            x={i * 4 + 0.6}
            y={(40 - h) / 2}
            width={2.8}
            height={h}
            rx={1}
            fill={on ? "var(--color-lime)" : "var(--color-surface-3)"}
          />
        );
      })}
    </svg>
  );
}
