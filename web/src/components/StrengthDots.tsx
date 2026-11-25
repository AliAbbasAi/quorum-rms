import type { Measured } from "../api/client";

const LEVEL: Record<Measured["evidence_strength"], number> = { insufficient: 0, weak: 1, moderate: 2, strong: 3 };

/** Evidence strength as 3 dots (DESIGN §1.3). Text label for screen readers. */
export function StrengthDots({ strength }: { strength: Measured["evidence_strength"] }) {
  const n = LEVEL[strength];
  return (
    <span className="inline-flex items-center gap-1" role="img" aria-label={`Evidence: ${strength}`} title={`Evidence: ${strength}`}>
      {[0, 1, 2].map((i) => (
        <span
          key={i}
          className={`h-1.5 w-1.5 rounded-full ${i < n ? "bg-cyan" : "border border-ink-dim bg-transparent"}`}
        />
      ))}
    </span>
  );
}
