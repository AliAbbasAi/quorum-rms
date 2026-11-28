/**
 * Behavior pattern indices ranked as bars on one 0-1 scale. Only the strongest bar carries the
 * accent; the rest are neutral steps. Each row opens the evidence drawer.
 */
import type { MetricResult } from "../api/client";
import { StrengthDots } from "./StrengthDots";
import { useCountUp } from "./Measured";

interface Props {
  ranked: MetricResult[]; // computed indices, strongest first
  onOpen: (r: MetricResult) => void;
  explain?: Record<string, string>;
  emphasise?: number; // how many leading rows to show at full weight
}

function Bar({ r, lead, strong, onOpen, hint }: { r: MetricResult; lead: boolean; strong: boolean; onOpen: Props["onOpen"]; hint?: string }) {
  const v = r.measured.value ?? 0;
  const shown = useCountUp(v) ?? 0;
  const coverage = r.components.coverage?.value;
  const defined = r.components.coverage?.n_obs ?? 0;
  const used = coverage != null && defined ? Math.round(coverage * defined) : null;
  // D-035: an index built from part of its inputs says so, not only in a tooltip
  const partial = used !== null && used < defined ? `from ${used} of ${defined} inputs` : null;
  return (
    <li>
      <button
        type="button"
        onClick={() => onOpen(r)}
        className="grid w-full grid-cols-[minmax(0,14rem)_1fr_3rem_3rem] items-center gap-4 rounded-md px-3 py-3 text-left transition-colors hover:bg-surface-1"
      >
        <span className="min-w-0">
          <span className={`block truncate text-sm ${strong ? "text-ink" : "text-ink-dim"}`}>{r.label.replace(" index", "")}</span>
          {partial && <span className="mt-0.5 block text-xs text-amber">{partial}</span>}
          {hint && strong && <span className="mt-0.5 block text-xs text-ink-dim">{hint}</span>}
        </span>
        <span className="relative h-2 rounded-full bg-surface-2" aria-hidden="true">
          <span
            className={`absolute inset-y-0 left-0 rounded-full ${lead ? "bg-cyan" : strong ? "bg-ink-dim" : "bg-line"}`}
            style={{ width: `${Math.max(2, shown * 100)}%` }}
          />
        </span>
        <span className={`num justify-self-end text-sm ${strong ? "text-ink" : "text-ink-dim"}`}>
          {shown.toFixed(2)}
          {/* the visible text is the accessible name (WCAG 2.5.3); the scale is said, not shown */}
          <span className="sr-only"> on a 0 to 1 scale</span>
        </span>
        <span className="justify-self-end" title={coverage !== undefined && coverage !== null ? `${Math.round(coverage * 100)}% of its inputs measurable` : undefined}>
          <StrengthDots strength={r.measured.evidence_strength} />
        </span>
      </button>
    </li>
  );
}

export function PatternBars({ ranked, onOpen, explain, emphasise = 3 }: Props) {
  return (
    <ol className="space-y-1" aria-label="Behavior patterns, strongest first (0 = no sign in your data, 1 = strongest)">
      {ranked.map((r, i) => (
        <Bar key={r.id} r={r} lead={i === 0} strong={i < emphasise} onOpen={onOpen} hint={explain?.[r.id]} />
      ))}
    </ol>
  );
}
