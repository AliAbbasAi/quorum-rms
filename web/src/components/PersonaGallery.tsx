/**
 * The persona gallery (landing "The cast", D-043): cards you can hover and select. Hovering makes an
 * expressive character look at the pointer; selecting plays its signature reaction and opens a
 * detail panel with what Quorum measures for that pattern. Characters are presentation only.
 */
import { AnimatePresence, motion, useReducedMotion } from "motion/react";
import { useRef, useState, type PointerEvent } from "react";

import { INDEX_TEXT } from "../lib/explain";
import { PERSONAS, PERSONA_BY_KEY } from "../lib/personas";
import { HAS_CHARACTER, PersonaCharacter } from "./characters/PersonaCharacter";

const INDEX_NAME: Record<string, string> = {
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

const clamp = (v: number) => Math.max(-1, Math.min(1, v));

export function PersonaGallery() {
  const reduced = Boolean(useReducedMotion());
  const [hover, setHover] = useState<string | null>(null);
  const [look, setLook] = useState<{ x: number; y: number } | null>(null);
  const [selected, setSelected] = useState<string | null>(null);
  const [reacting, setReacting] = useState<string | null>(null);
  const timer = useRef(0);

  const pick = (key: string) => {
    const next = selected === key ? null : key;
    setSelected(next);
    window.clearTimeout(timer.current);
    if (next) {
      setReacting(next);
      timer.current = window.setTimeout(() => setReacting(null), 800);
    }
  };

  const track = (key: string) => (e: PointerEvent<HTMLButtonElement>) => {
    const r = e.currentTarget.getBoundingClientRect();
    setHover(key);
    setLook({ x: clamp((e.clientX - (r.left + r.width / 2)) / (r.width / 2)), y: clamp((e.clientY - (r.top + 80)) / (r.height / 2)) });
  };

  const meta = selected ? PERSONA_BY_KEY[selected] : null;

  return (
    <div>
      <ul className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        {PERSONAS.map((p) => {
          const on = selected === p.key;
          const expressive = HAS_CHARACTER.has(p.key);
          return (
            <li key={p.key}>
              <button
                type="button"
                aria-pressed={on}
                aria-controls="persona-detail"
                onClick={() => pick(p.key)}
                onPointerMove={track(p.key)}
                onPointerLeave={() => {
                  setHover(null);
                  setLook(null);
                }}
                onFocus={() => setHover(p.key)}
                onBlur={() => setHover(null)}
                className={`flex h-full w-full flex-col rounded-2xl border bg-surface-1 p-4 text-left transition-colors sm:p-5 ${
                  on ? "border-ink-dim bg-surface-2" : "border-line hover:border-ink-faint"
                }`}
              >
                <span className="grid h-[112px] place-items-center sm:h-[128px]" aria-hidden="true">
                  <PersonaCharacter
                    persona={p.key}
                    size={expressive ? (on ? 120 : 104) : 96}
                    strength={null}
                    hovered={hover === p.key}
                    reacting={reacting === p.key}
                    look={hover === p.key ? look : null}
                    reduced={reduced}
                  />
                </span>
                <span className="mt-3 block font-medium">{p.name}</span>
                <span className="mt-1 block text-sm text-ink-dim">{p.line}</span>
              </button>
            </li>
          );
        })}
      </ul>

      <div id="persona-detail" aria-live="polite">
        <AnimatePresence mode="wait">
          {meta && (
            <motion.section
              key={meta.key}
              aria-label={`${meta.name}, details`}
              initial={reduced ? { opacity: 0 } : { opacity: 0, y: 12 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, transition: { duration: 0.12 } }}
              transition={{ duration: 0.22 }}
              className="mt-4 grid items-center gap-6 rounded-2xl border border-line bg-surface-1 p-6 sm:grid-cols-[200px_1fr]"
            >
              <div className="grid place-items-center" aria-hidden="true">
                <PersonaCharacter
                  persona={meta.key}
                  size={HAS_CHARACTER.has(meta.key) ? 180 : 140}
                  strength={null}
                  hovered={false}
                  reacting={reacting === meta.key}
                  look={null}
                  reduced={reduced}
                />
              </div>
              <div>
                <h3 className="font-display text-3xl font-black">{meta.name}</h3>
                <p className="mt-2 text-ink-dim">{meta.line}.</p>
                <h4 className="mt-5 text-sm text-ink">In your data, Quorum looks for</h4>
                <ul className="mt-2 grid gap-2 text-sm">
                  {meta.signals.map((sig) => (
                    <li key={sig}>
                      <span className="text-ink">{INDEX_NAME[sig] ?? sig}</span>
                      <span className="block text-ink-dim">{INDEX_TEXT[sig]}</span>
                    </li>
                  ))}
                </ul>
                <p className="mt-5 text-xs text-ink-dim">
                  A hypothesized pattern, not a type of person. Grounded in {meta.refs}.
                </p>
              </div>
            </motion.section>
          )}
        </AnimatePresence>
      </div>
    </div>
  );
}
