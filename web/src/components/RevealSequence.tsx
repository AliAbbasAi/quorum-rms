/**
 * Reveal, don't dump (DESIGN §1.2): one finding at a time, keyboard-driven (→ / Enter next,
 * ← back), with progress. Gentle spring between steps; opacity-only with reduced motion.
 */
import { AnimatePresence, motion, useReducedMotion } from "motion/react";
import { useCallback, useEffect, useRef, useState, type ReactNode } from "react";

import { Button } from "./Button";
import { useSound } from "./SoundProvider";

export interface RevealStep {
  key: string;
  title: string;
  content: ReactNode;
}

interface Props {
  steps: RevealStep[];
  onFinish: () => void;
  finishLabel?: string;
}

export function RevealSequence({ steps, onFinish, finishLabel = "See everything" }: Props) {
  const [i, setI] = useState(0);
  const reduce = useReducedMotion();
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
  return (
    <section aria-roledescription="step sequence" aria-label="Your results, step by step">
      <ol className="flex gap-2" aria-label="Progress">
        {steps.map((s, k) => (
          <li
            key={s.key}
            aria-current={k === i ? "step" : undefined}
            className={`h-1 flex-1 rounded-full ${k <= i ? "bg-cyan" : "bg-line"}`}
          >
            <span className="sr-only">{`Step ${k + 1} of ${steps.length}: ${s.title}`}</span>
          </li>
        ))}
      </ol>
      <AnimatePresence mode="wait">
        <motion.div
          key={step.key}
          initial={reduce ? { opacity: 0 } : { opacity: 0, y: 16 }}
          animate={{ opacity: 1, y: 0 }}
          exit={reduce ? { opacity: 0 } : { opacity: 0, y: -8 }}
          transition={reduce ? { duration: 0.15 } : { type: "spring", stiffness: 180, damping: 24 }}
          className="mt-10"
        >
          <p className="text-xs text-ink-dim">{`${i + 1} / ${steps.length}`}</p>
          <h2 ref={headingRef} tabIndex={-1} className="mt-2 text-2xl font-medium outline-none">
            {step.title}
          </h2>
          <div className="mt-6">{step.content}</div>
        </motion.div>
      </AnimatePresence>
      <div className="mt-10 flex items-center justify-between gap-4">
        <Button variant="ghost" onClick={back} disabled={i === 0} sound={null}>
          ← Back
        </Button>
        <Button onClick={next} sound={last ? "confirm" : null}>
          {last ? finishLabel : "Next →"}
        </Button>
      </div>
    </section>
  );
}
