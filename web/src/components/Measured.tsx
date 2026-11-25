/**
 * <Measured/>: the only way a number is shown (DESIGN §1.3). Animated count-up,
 * provenance badge, strength dots, CI, and an evidence affordance. Insufficient or
 * not-computable values look intentional: the reason is the content.
 */
import { animate, useReducedMotion } from "motion/react";
import { useEffect, useRef, useState } from "react";

import type { Measured as M } from "../api/client";
import { formatValue } from "../lib/format";
import { ProvenanceBadge } from "./ProvenanceBadge";
import { StrengthDots } from "./StrengthDots";

export function useCountUp(target: number | null, ms = 600): number | null {
  const reduce = useReducedMotion();
  const [v, setV] = useState(0);
  const from = useRef(0);
  useEffect(() => {
    if (target === null || reduce) return;
    const controls = animate(from.current, target, {
      duration: ms / 1000,
      ease: "easeOut",
      onUpdate: (x) => setV(x),
    });
    from.current = target;
    return () => controls.stop();
  }, [target, ms, reduce]);
  if (target === null) return null;
  return reduce ? target : v; // reduced motion: show the value immediately
}

interface Props {
  label: string;
  m: M;
  hint?: string;
  onEvidence?: () => void;
  size?: "md" | "lg";
}

export function Measured({ label, m, hint, onEvidence, size = "md" }: Props) {
  const shown = useCountUp(m.value ?? null);
  const computed = m.status === "computed" && m.value !== null && m.value !== undefined;
  const ci = m.ci95;
  const clickable = Boolean(onEvidence);
  const body = (
    <>
      <div className="flex items-start justify-between gap-3">
        <span className="text-sm text-ink-dim">{label}</span>
        <StrengthDots strength={m.evidence_strength} />
      </div>
      {computed ? (
        <div className={`num mt-3 ${size === "lg" ? "text-4xl" : "text-2xl"} text-ink`} aria-label={`${label}: ${formatValue(m.value as number, m.unit)}`}>
          {formatValue(shown ?? 0, m.unit)}
        </div>
      ) : (
        <div className="mt-3 text-sm text-ink-dim">
          <span className="block text-base text-ink">
            {m.status === "insufficient_data" ? "Not enough data yet" : "Not measurable from this data"}
          </span>
          <span>{m.reason}</span>
        </div>
      )}
      {computed && ci && (
        <div className="num mt-1 text-xs text-ink-dim">
          95% range {formatValue(ci.low, m.unit)} to {formatValue(ci.high, m.unit)}
        </div>
      )}
      <div className="mt-3 flex flex-wrap items-center justify-between gap-2">
        <ProvenanceBadge m={m} />
        {clickable && (
          <span className="text-xs text-cyan">
            {m.evidence_refs.length > 0 ? `${m.evidence_refs.length} trades behind this →` : "Details →"}
          </span>
        )}
      </div>
      {hint && <p className="mt-2 text-xs text-ink-dim">{hint}</p>}
    </>
  );

  const cls = "block w-full rounded-lg border border-line bg-surface-1 p-4 text-left";
  return clickable ? (
    <button type="button" onClick={onEvidence} className={`${cls} transition-colors hover:border-ink-dim`}>
      {body}
    </button>
  ) : (
    <div className={cls}>{body}</div>
  );
}
