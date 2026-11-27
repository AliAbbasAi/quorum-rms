/**
 * Reveal, don't dump (DESIGN.md §1, §2.3, PD-3): the results open like levels — a path of nodes,
 * "Level 2 of 4", a particle pop as each level opens (amber for a habit found, cyan for a neutral
 * finding, lime only for a strength). Keyboard-driven (→ / Enter next, ← back); opacity only and
 * no particles under reduced motion.
 */
import { AnimatePresence, motion, useReducedMotion } from "motion/react";
import { useCallback, useEffect, useRef, useState, type ReactNode } from "react";

import { Burst, type Tone } from "../landing/particles";
import { Button } from "./Button";
import { useSound } from "./SoundProvider";

export interface RevealStep {
  key: string;
  title: string;
  content: ReactNode;
  tone?: Tone;
}

interface Props {
  steps: RevealStep[];
  onFinish: () => void;
  finishLabel?: string;
}

const RING: Record<Tone, string> = {
  cyan: "border-cyan text-cyan",
  amber: "border-amber text-amber",
  lime: "border-lime text-lime",
  ink: "border-ink text-ink",
};

export function RevealSequence({ steps, onFinish, finishLabel = "See everything" }: Props) {
  const [i, setI] = useState(0);
  const reduce = Boolean(useReducedMotion());
  const { play } = useSound();
  const headingRef = useRef<HTMLHeadingElement>(null);
  const last = i === steps.length - 1;
  const step = steps[i];

  const next = useCallback(() => {
    if (last) onFinish();
    else {
      setI((x) => x + 1);
      play("reveal");
    }
  }, [last, onFinish, play]);
  const back = useCallback(() => setI((x) => Math.max(0, x - 1)), []);

  useEffect(() => {
    headingRef.current?.focus();
  }, [i]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const tag = (e.target as HTMLElement | null)?.tagName;
      if (tag === "INPUT" || tag === "SELECT" || tag === "TEXTAREA" || tag === "BUTTON") return;
      if (e.key === "ArrowRight" || e.key === "Enter") next();
      if (e.key === "ArrowLeft") back();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [next, back]);

  if (!step) return null;
  const tone = step.tone ?? "cyan";
  return (
    <section aria-roledescription="step sequence" aria-label="Your results, step by step">
      <ol className="flex items-center" aria-label="Progress">
        {steps.map((s, k) => {
          const doneStep = k < i;
          const here = k === i;
          return (
            <li key={s.key} aria-current={here ? "step" : undefined} className="flex flex-1 items-center last:flex-none">
              <span
                className={`num relative grid h-9 w-9 shrink-0 place-items-center rounded-full border-2 text-sm ${
                  doneStep ? "border-cyan bg-cyan text-black" : here ? `${RING[s.tone ?? "cyan"]} bg-surface-1` : "border-line text-ink-dim"
                }`}
              >
                {here && !reduce && (
                  <span className={`absolute inset-0 animate-ping rounded-full border-2 opacity-40 ${RING[s.tone ?? "cyan"]}`} aria-hidden="true" />
                )}
                {doneStep ? "✓" : k + 1}
                <span className="sr-only">{`Level ${k + 1} of ${steps.length}: ${s.title}`}</span>
              </span>
              {k < steps.length - 1 && <span className={`mx-1 h-0.5 flex-1 rounded-full ${k < i ? "bg-cyan" : "bg-line"}`} aria-hidden="true" />}
            </li>
          );
        })}
      </ol>
      <AnimatePresence mode="wait">
        <motion.div
          key={step.key}
          initial={reduce ? { opacity: 0 } : { opacity: 0, y: 18, scale: 0.97 }}
          animate={{ opacity: 1, y: 0, scale: 1 }}
          exit={reduce ? { opacity: 0 } : { opacity: 0, y: -10 }}
          transition={reduce ? { duration: 0.15 } : { type: "spring", stiffness: 260, damping: 24 }}
          className="relative mt-10"
        >
          <div className="relative">
            <div className="absolute -left-10 -top-16 h-40 w-72">
              <Burst key={step.key} tone={tone} reduced={reduce} seed={i + 1} />
            </div>
            <p className="relative text-xs text-ink-dim">{`Level ${i + 1} of ${steps.length}`}</p>
            <h2 ref={headingRef} tabIndex={-1} className="relative mt-2 font-display text-4xl font-black tracking-tight outline-none">
              {step.title}
            </h2>
          </div>
          <div className="mt-8">{step.content}</div>
        </motion.div>
      </AnimatePresence>
      <div className="mt-12 flex items-center justify-between gap-4">
        <Button variant="ghost" onClick={back} disabled={i === 0} sound={null}>
          ← Back
        </Button>
        <Button onClick={next} sound={last ? "confirm" : null} className="px-8 text-base">
          {last ? finishLabel : "Next level →"}
        </Button>
      </div>
    </section>
  );
}
