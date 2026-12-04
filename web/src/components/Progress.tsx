/**
 * Progress layer UI (DESIGN.md §3, D-042): the card on the simulator start screen, the summary at
 * the end of a session and the level-up moment. XP is game state for discipline only: kept stops,
 * calm after a loss, standing aside without a setup, finishing inside prop limits. It never counts
 * wins, P&L, trades or size, and it is not a measurement of the person.
 */
import { AnimatePresence, motion, useReducedMotion } from "motion/react";
import { useEffect, useId, useRef, useState } from "react";

import { api, type ProgressOut, type RunProgressOut } from "../api/client";
import { useAsync } from "../lib/useAsync";
import { Button } from "./Button";
import { levelUpSeen, markLevelUpSeen, useProgress } from "./ProgressProvider";
import { useSound } from "./SoundProvider";

const HOW =
  "XP comes only from kept stops, calm after a loss, standing aside without a setup and finishing inside prop limits. Wins and trade count earn nothing.";

// D-042: level n starts at 50 * (n - 1)^2 XP (the server's own rule, used here only to draw the bar)
const levelStart = (n: number) => 50 * (n - 1) ** 2;

function XpBar({ xp, from, to, label, grow = false }: { xp: number; from: number; to: number; label: string; grow?: boolean }) {
  const pct = Math.max(0, Math.min(100, ((xp - from) / Math.max(1, to - from)) * 100));
  return (
    <div>
      <div
        role="progressbar"
        aria-label={label}
        aria-valuemin={from}
        aria-valuemax={to}
        aria-valuenow={xp}
        aria-valuetext={`${xp} of ${to} XP`}
        className="h-1.5 overflow-hidden rounded-full bg-surface-3"
      >
        <div className={`h-full rounded-full bg-lime ${grow ? "level-grow" : "transition-[width] duration-700"}`} style={{ width: `${pct}%` }} />
      </div>
      <p className="num mt-1.5 flex justify-between text-xs text-ink-dim">
        <span>{xp} XP</span>
        <span>next level at {to}</span>
      </p>
    </div>
  );
}

function BadgeMark({ earned }: { earned: boolean }) {
  return (
    <svg width="18" height="18" viewBox="0 0 18 18" aria-hidden="true" className="shrink-0">
      <circle cx="9" cy="9" r="7.5" fill="none" stroke={earned ? "var(--color-lime)" : "var(--color-line)"} strokeWidth="1.5" />
      {earned && <path d="M5.5 9.2 8 11.6 12.6 6.6" fill="none" stroke="var(--color-lime)" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" />}
    </svg>
  );
}

/** Level, XP bar, streaks and badges, for the simulator start screen. */
export function ProgressCard() {
  const { enabled } = useProgress();
  const p = useAsync<ProgressOut | null>(() => (enabled ? api.progress() : Promise.resolve(null)), [enabled]);
  if (!enabled || p.status !== "ready" || !p.data) return null;
  const d = p.data;
  return (
    <section aria-labelledby="progress-title" className="rounded-xl border border-line bg-surface-1 p-6">
      <h2 id="progress-title" className="flex items-baseline justify-between gap-4">
        <span className="text-sm font-normal text-ink-dim">Discipline level</span>
        <span className="font-display text-6xl leading-none">
          <span className="sr-only">Discipline level </span>
          {d.level}
        </span>
      </h2>
      {d.sessions === 0 ? (
        <p className="mt-3 text-sm text-ink-dim">Finish a session to start earning discipline XP.</p>
      ) : (
        <div className="mt-4">
          <XpBar xp={d.xp} from={d.level_start} to={d.next_level_at} label="Discipline XP" />
        </div>
      )}
      {d.sessions > 0 && (
        <dl className="mt-5 grid gap-2 border-t border-line pt-4 text-sm">
          {d.streaks.map((s) => (
            <div key={s.id} className="flex items-baseline justify-between gap-4">
              <dt className="text-ink-dim">{s.label}</dt>
              <dd className="num text-ink">
                {s.current} <span className="text-xs text-ink-dim">best {s.best}</span>
              </dd>
            </div>
          ))}
        </dl>
      )}
      <ul className="mt-5 grid gap-2 border-t border-line pt-4 sm:grid-cols-2" aria-label="Badges">
        {d.badges.map((b) => (
          <li key={b.id} className={`flex items-center gap-2 text-sm ${b.earned ? "text-ink" : "text-ink-dim"}`} title={b.detail}>
            <BadgeMark earned={b.earned} />
            <span>
              {b.label}
              <span className="sr-only">{b.earned ? ", earned" : `, not earned yet: ${b.detail}`}</span>
            </span>
          </li>
        ))}
      </ul>
      <p className="mt-4 text-xs text-ink-dim">{HOW}</p>
    </section>
  );
}

/** Full-screen level-up moment: under 2 s, closes itself, skippable with the button or Esc. */
export function LevelUp({ level, line, onClose }: { level: number; line: string; onClose: () => void }) {
  const reduce = Boolean(useReducedMotion());
  const { play } = useSound();
  const id = useId();
  const box = useRef<HTMLDivElement>(null);
  const close = useRef(onClose);
  useEffect(() => {
    close.current = onClose;
  }, [onClose]);
  useEffect(() => {
    play("reveal");
    const before = document.activeElement as HTMLElement | null;
    const btn = () => box.current?.querySelector("button");
    btn()?.focus();
    const key = (e: KeyboardEvent) => {
      if (e.key === "Escape") close.current();
      if (e.key === "Tab") {
        e.preventDefault(); // one control: focus stays on it
        btn()?.focus();
      }
    };
    document.addEventListener("keydown", key);
    const timer = window.setTimeout(() => close.current(), 1900);
    return () => {
      document.removeEventListener("keydown", key);
      window.clearTimeout(timer);
      before?.focus?.();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps -- once, when the moment opens
  }, []);
  return (
    <motion.div
      role="dialog"
      aria-modal="true"
      aria-labelledby={`${id}-t`}
      aria-describedby={`${id}-d`}
      className="fixed inset-0 z-50 grid place-items-center bg-bg/95 px-6"
      initial={{ opacity: 0 }}
      animate={{ opacity: 1 }}
      exit={{ opacity: 0, transition: { duration: 0.15 } }}
      transition={{ duration: reduce ? 0.12 : 0.2 }}
    >
      <div ref={box} className="relative grid w-full max-w-md justify-items-center text-center">
        <motion.h2
          id={`${id}-t`}
          className="font-display text-8xl leading-none"
          initial={reduce ? false : { y: 12, opacity: 0 }}
          animate={{ y: 0, opacity: 1 }}
          transition={{ duration: 0.5, ease: [0.16, 1, 0.3, 1] }}
        >
          Level <em className="sweep text-lime">{level}</em>
        </motion.h2>
        <div className="mt-6 h-1.5 w-full overflow-hidden rounded-full bg-surface-3" aria-hidden="true">
          <div className="level-grow h-full w-full rounded-full bg-lime" />
        </div>
        <p id={`${id}-d`} className="mt-5 max-w-sm text-ink-dim">
          {line}
        </p>
        <Button variant="secondary" sound={null} className="mt-6" onClick={onClose}>
          Continue
        </Button>
      </div>
    </motion.div>
  );
}

function levelLine(run: RunProgressOut, all: ProgressOut | null): string {
  const stops = all?.streaks.find((s) => s.id === "stops");
  if (stops && stops.current >= 2) return `${stops.current} stops respected in a row.`;
  const top = [...run.awards].sort((a, b) => b.points - a.points)[0];
  return top ? `${top.label} × ${top.count} this session.` : "Discipline level up.";
}

/** What this session earned, shown in the terminal's finished banner. */
export function SessionProgress({ runId }: { runId: string }) {
  const { enabled } = useProgress();
  // celebrated once per session: closing the moment marks it seen, so a reload stays quiet
  // (marking it in the loader would lose it when the loader runs twice)
  const run = useAsync<[RunProgressOut, ProgressOut, boolean] | null>(async () => {
    if (!enabled) return null;
    const [r, all] = await Promise.all([api.progressRun(runId), api.progress()]);
    return [r, all, r.level_after > r.level_before && !levelUpSeen(runId)];
  }, [enabled, runId]);
  const [closed, setClosed] = useState(false);
  const ready = run.status === "ready" && run.data ? run.data : null;
  if (!enabled || !ready) return null;
  const [r, all, fresh] = ready;
  return (
    <div className="mt-5 grid gap-6 border-t border-line pt-5 lg:grid-cols-[minmax(0,32rem)_1fr]">
      <div>
        {r.awards.length > 0 ? (
          <ul className="divide-y divide-line">
            {r.awards.map((a) => (
              <li key={a.kind} className="flex items-baseline justify-between gap-4 py-2.5">
                <span className="text-ink">
                  {a.label} <span className="num text-xs text-ink-dim">× {a.count}</span>
                </span>
                <span className="num text-lime">+{a.points}</span>
              </li>
            ))}
          </ul>
        ) : (
          <p className="text-sm text-ink-dim">No discipline XP this session. {HOW}</p>
        )}
        <p className="mt-3 flex items-baseline justify-between gap-4">
          <span className="font-display text-3xl">Discipline XP</span>
          <span className={`num text-2xl ${r.xp > 0 ? "text-lime" : "text-ink"}`}>+{r.xp}</span>
        </p>
      </div>
      <div className="grid content-start gap-3">
        <p className="text-sm text-ink-dim">
          Level <span className="num text-ink">{r.level_after}</span>, from <span className="num">{r.xp_before}</span> to{" "}
          <span className="num text-ink">{r.xp_after}</span> XP
        </p>
        <XpBar xp={r.xp_after} from={levelStart(r.level_after)} to={levelStart(r.level_after + 1)} label="Discipline level progress" grow />
        {r.notes.map((n) => (
          <p key={n} className="text-sm text-ink-dim">
            {n}
          </p>
        ))}
      </div>
      <AnimatePresence>
        {fresh && !closed && (
          <LevelUp
            level={r.level_after}
            line={levelLine(r, all)}
            onClose={() => {
              markLevelUpSeen(runId);
              setClosed(true);
            }}
          />
        )}
      </AnimatePresence>
    </div>
  );
}
