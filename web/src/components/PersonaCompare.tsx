/**
 * You vs personas (P6c, D-039). Scores say how much your decisions resemble each hypothesized
 * pattern; they never label you. Shown only when the session gate passes (METRICS.md §1).
 */
import type { Comparison, Measured } from "../api/client";
import { PersonaCharacter } from "./characters/PersonaCharacter";

const val = (m: Measured | null | undefined) => (m && m.status === "computed" && m.value != null ? m.value : null);

const LABEL_TEXT: Record<string, string> = {
  primary: "One pattern stands out",
  mixed: "Several patterns about equally",
  loss_holding_pattern: "A loss-holding pattern",
  none: "No pattern stands out",
};

export function PersonaCompare({ c, title, strengths }: { c: Comparison; title: string; strengths?: Record<string, number | null> }) {
  const shown = c.scores.filter((s) => s.shown);
  const max = Math.max(0.0001, ...shown.map((s) => val(s.similarity) ?? 0));
  const unit = c.method === "policy_fit" ? "typical probability of your actions" : "similarity 0-1";
  return (
    <div aria-label={title}>
      <p className="text-sm">{c.summary}</p>
      {c.label && <p className="mt-1 text-xs text-ink-dim">{LABEL_TEXT[c.label] ?? c.label}</p>}
      {shown.length > 0 && (
        <ol className="mt-4 space-y-2" aria-label={`${title}, highest first (${unit})`}>
          {shown.map((s, i) => {
            const v = val(s.similarity) ?? 0;
            return (
              <li key={s.persona} className="grid grid-cols-[minmax(0,14rem)_1fr_3rem] items-center gap-3 text-sm">
                <span className={`flex min-w-0 items-center gap-2 ${i === 0 ? "text-ink" : "text-ink-dim"}`}>
                  <PersonaCharacter persona={s.persona} size={i === 0 ? 44 : 32} strength={strengths?.[s.persona] ?? null} />
                  <span className="truncate">{s.display}</span>
                </span>
                <span className="relative h-2 rounded-full bg-surface-2" aria-hidden="true">
                  <span className={`absolute inset-y-0 left-0 rounded-full ${i === 0 ? "bg-cyan" : "bg-ink-dim"}`} style={{ width: `${Math.max(2, (v / max) * 100)}%` }} />
                </span>
                <span className="num justify-self-end">{v.toFixed(2)}</span>
              </li>
            );
          })}
        </ol>
      )}
      {c.benchmark && c.benchmark.shown && val(c.benchmark.similarity) != null && (
        <p className="mt-3 text-xs text-ink-dim">
          Closeness to the disciplined benchmark (low risk patterns, high patience): <span className="num text-ink">{val(c.benchmark.similarity)?.toFixed(2)}</span>
        </p>
      )}
      <p className="mt-3 text-xs text-ink-dim">
        {c.method === "policy_fit"
          ? `From ${c.n_scored} decisions in ${c.n_sessions} simulator sessions over ${c.n_scenarios} market windows. `
          : `From the patterns measured in this report (${c.n_scored} trades). `}
        Personas are hypothesized patterns with uncalibrated v0 parameters, not types of people.
      </p>
    </div>
  );
}
