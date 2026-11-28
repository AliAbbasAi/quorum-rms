/**
 * One result as an aligned row: name and what it measures on the left, the figure right-aligned
 * in mono, its range and evidence beside it. Still a <Measured/> in substance (DESIGN §1.3):
 * count-up, provenance, strength dots, evidence on click.
 */
import type { MetricResult } from "../api/client";
import { formatValue } from "../lib/format";
import { useCountUp } from "./Measured";
import { PROVENANCE_LABEL } from "./ProvenanceBadge";
import { StrengthDots } from "./StrengthDots";

interface Props {
  r: MetricResult;
  hint?: string;
  onOpen: (r: MetricResult) => void;
}

export function MetricRow({ r, hint, onOpen }: Props) {
  const m = r.measured;
  const shown = useCountUp(m.value ?? null);
  const computed = m.status === "computed" && m.value !== null && m.value !== undefined;
  const ci = m.ci95;
  const refs = m.evidence_refs.length;
  return (
    <li>
      <button
        type="button"
        onClick={() => onOpen(r)}
        className="grid w-full grid-cols-[1fr_auto] items-baseline gap-x-6 gap-y-1 px-4 py-4 text-left transition-colors hover:bg-surface-1 sm:grid-cols-[1fr_11rem_14rem_4rem]"
      >
        <span className="min-w-0">
          <span className="block text-sm text-ink">{r.label}</span>
          {hint && <span className="mt-0.5 block text-xs text-ink-dim">{hint}</span>}
          <span className="mt-1 block text-xs text-ink-dim">
            {PROVENANCE_LABEL[m.provenance]}
            {m.kind === "model_prediction" ? " · model estimate" : ""}
            {m.data_origin === "synthetic" ? <span className="text-amber"> · synthetic data</span> : null}
            {refs > 0 ? ` · ${refs} trade${refs === 1 ? "" : "s"} behind this` : ""}
          </span>
        </span>
        {/* the visible text is the accessible name (WCAG 2.5.3) */}
        <span className="num justify-self-end whitespace-nowrap text-lg text-ink">
          {computed ? formatValue(shown ?? 0, m.unit) : <span aria-label={m.reason ?? "not measurable"}>—</span>}
        </span>
        <span className="num hidden justify-self-end whitespace-nowrap text-xs text-ink-dim sm:block">
          {computed && ci ? `${formatValue(ci.low, m.unit)} to ${formatValue(ci.high, m.unit)}` : ""}
        </span>
        <span className="hidden justify-self-end sm:block">
          <StrengthDots strength={m.evidence_strength} />
        </span>
      </button>
    </li>
  );
}
