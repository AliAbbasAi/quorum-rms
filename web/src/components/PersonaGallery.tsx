/**
 * The persona collection (B+, D-045, DESIGN.md §1): one featured persona on the left, the eight as
 * rows on the right. Selecting a row features it; the featured emblem is the screen's one moving
 * moment. Presentation only: no score is invented here.
 */
import { AnimatePresence, motion, useReducedMotion } from "motion/react";
import { useState } from "react";

import { INDEX_TEXT } from "../lib/explain";
import { PERSONAS, PERSONA_BY_KEY } from "../lib/personas";
import { PERSONA_COLOR, PersonaMark } from "./PersonaMark";

export const INDEX_NAME: Record<string, string> = {
  revenge_tendency: "Post-loss re-entry",
  risk_escalation: "Size escalation",
  stop_discipline_deficit: "Stop discipline",
  loss_holding: "Loss-holding",
  overtrading: "Overtrading",
  chasing: "Chasing",
  hesitation: "Hesitation",
  patience: "Patience",
  post_drawdown_caution: "Post-drawdown caution",
  early_exit: "Early exits",
};

export function PersonaGallery() {
  const reduced = Boolean(useReducedMotion());
  const [selected, setSelected] = useState<string>(PERSONAS[0]!.key);
  const meta = PERSONA_BY_KEY[selected]!;
  const tint = PERSONA_COLOR[selected];

  return (
    <div className="grid overflow-hidden rounded-xl border border-line lg:grid-cols-[minmax(0,1fr)_minmax(0,1.15fr)]">
      <div id="persona-detail" aria-live="polite" className="relative border-b border-line lg:border-b-0 lg:border-r">
        <AnimatePresence mode="wait" initial={false}>
          <motion.section
            key={meta.key}
            aria-label={`${meta.name}, details`}
            initial={reduced ? { opacity: 0 } : { opacity: 0, y: 8 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, transition: { duration: 0.1 } }}
            transition={{ duration: 0.25, ease: [0.16, 1, 0.3, 1] }}
            className="grid h-full content-start gap-5 p-8 sm:p-10"
            style={{ background: `radial-gradient(120% 70% at 15% 0%, color-mix(in srgb, ${tint} 13%, transparent), transparent 60%)` }}
          >
            <PersonaMark persona={meta.key} size={168} />
            <div>
              <h3 className="font-display text-5xl leading-none sm:text-6xl">{meta.name}</h3>
              <p className="mt-3 max-w-[42ch] text-lg text-ink-dim">{meta.line}.</p>
            </div>
            <div className="border-t border-line pt-5">
              <h4 className="text-sm text-ink">In your data, Quorum looks for</h4>
              <dl className="mt-3 grid gap-3 text-sm">
                {meta.signals.map((sig) => (
                  <div key={sig}>
                    <dt className="text-ink">{INDEX_NAME[sig] ?? sig}</dt>
                    <dd className="text-ink-dim">{INDEX_TEXT[sig]}</dd>
                  </div>
                ))}
              </dl>
            </div>
            <p className="text-xs text-ink-dim">A hypothesized pattern, not a type of person. Grounded in {meta.refs}.</p>
          </motion.section>
        </AnimatePresence>
      </div>
      <ul className="divide-y divide-line" aria-label="The eight personas">
        {PERSONAS.map((p) => {
          const on = selected === p.key;
          const bench = p.key === "stable_professional";
          return (
            <li key={p.key}>
              <button
                type="button"
                aria-pressed={on}
                aria-controls="persona-detail"
                onClick={() => setSelected(p.key)}
                className={`grid w-full grid-cols-[48px_minmax(0,1fr)_auto] items-center gap-4 px-6 py-4 text-left transition-colors ${
                  on ? "bg-surface-2" : "hover:bg-surface-1"
                }`}
              >
                <PersonaMark persona={p.key} size={44} still />
                <span className="min-w-0">
                  <span className="block font-medium">{p.name}</span>
                  <span className="block truncate text-sm text-ink-dim">{p.line}</span>
                </span>
                <span className={`text-xs ${bench ? "text-teal" : "text-ink-dim"}`}>{bench ? "Benchmark" : on ? "Shown" : ""}</span>
              </button>
            </li>
          );
        })}
      </ul>
    </div>
  );
}
