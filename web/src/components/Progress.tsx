/**
 * Progress layer UI (DESIGN.md §3, D-042): the card on the simulator start screen, the summary at
 * the end of a session and the level-up moment. XP is game state for discipline only: kept stops,
 * calm after a loss, standing aside without a setup, finishing inside prop limits. It never counts
 * wins, P&L, trades or size, and it is not a measurement of the person.
 */
import { AnimatePresence, motion, useReducedMotion } from "motion/react";
import { useEffect, useId, useRef, useState } from "react";

import { api, type ProgressOut, type RunProgressOut } from "../api/client";
import { Burst } from "../landing/particles";
import { useAsync } from "../lib/useAsync";
import { Button } from "./Button";
import { levelUpSeen, markLevelUpSeen, useProgress } from "./ProgressProvider";
import { Quo } from "./Quo";
import { useSound } from "./SoundProvider";

const HOW =
  "XP comes only from kept stops, calm after a loss, standing aside without a setup and finishing inside prop limits. Wins and trade count earn nothing.";

function XpBar({ xp, from, to, label }: { xp: number; from: number; to: number; label: string }) {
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
        className="h-2 overflow-hidden rounded-full bg-surface-3"
      >
        <div className="h-full rounded-full bg-lime transition-[width] duration-700" style={{ width: `${pct}%` }} />
      </div>
      <p className="num mt-1.5 flex justify-between text-xs text-ink-dim">
        <span>{xp} XP</span>
        <span>next level at {to}</span>
      </p>
    </div>
  );
}

function BadgeMark({ earned }: { earned: boolean }) {
  const c = earned ? "var(--color-lime)" : "var(--color-ink-faint)";
  return (
    <svg width="20" height="20" viewBox="0 0 20 20" aria-hidden="true" className="shrink-0">
      {[
        [10, 4, 2],
        [5, 9, 1.6],
        [15, 9, 1.6],
        [7, 15, 1.8],
        [13, 15, 1.8],
      ].map(([x, y, r], i) => (
        <circle key={i} cx={x} cy={y} r={r} fill={c} opacity={earned ? 0.6 + (i % 2) * 0.4 : 0.6} />
      ))}
    </svg>
  );
}

/** Level, XP bar, streaks and badges, for the simulator start screen. */
export function ProgressCard() {
  const { enabled } = useProgress();
  const reduce = Boolean(useReducedMotion());
  const p = useAsync<ProgressOut | null>(() => (enabled ? api.progress() : Promise.resolve(null)), [enabled]);
  if (!enabled || p.status !== "ready" || !p.data) return null;
  const d = p.data;
  return (
    <section aria-labelledby="progress-title" className="rounded-2xl border border-line bg-surface-1 p-5">
      <div className="flex items-center gap-4">
        <Quo size={72} reduced={reduce} label="Quo, the Quorum mascot" />
        <div className="min-w-0 flex-1">
          <h2 id="progress-title" className="font-display text-xl font-black">
            Discipline level {d.level}
          </h2>
          {d.sessions === 0 ? (
            <p className="mt-1 text-sm text-ink-dim">Finish a session to start earning discipline XP.</p>
          ) : (
            <div className="mt-2">
              <XpBar xp={d.xp} from={d.level_start} to={d.next_level_at} label="Discipline XP" />
            </div>
          )}
        </div>
      </div>
      {d.sessions > 0 && (
        <dl className="mt-4 grid grid-cols-2 gap-3">
          {d.streaks.map((s) => (
            <div key={s.id} className="rounded-xl bg-surface-2 p-3">
              <dt className="text-xs text-ink-dim">{s.label}</dt>
              <dd className="num mt-1 text-lg text-ink">
                {s.current} <span className="text-xs text-ink-dim">best {s.best}</span>
              </dd>
            </div>
          ))}
        </dl>
      )}
      <ul className="mt-4 grid gap-2 sm:grid-cols-2" aria-label="Badges">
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
      <div ref={box} className="relative grid justify-items-center text-center">
        <div className="relative">
          {!reduce && <Burst tone="lime" reduced={false} seed={level} />}
          <Quo size={180} mood={reduce ? "idle" : "jump"} tone="lime" reduced={reduce} />
        </div>
        <motion.h2
          id={`${id}-t`}
          className="mt-4 font-display text-6xl font-black text-lime"
          initial={reduce ? false : { scale: 0.6, opacity: 0 }}
          animate={{ scale: 1, opacity: 1 }}
          transition={{ type: "spring", stiffness: 420, damping: 18 }}
        >
          Level {level}
        </motion.h2>
        <p id={`${id}-d`} className="mt-3 max-w-sm text-ink-dim">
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
    <div className="mt-3 border-t border-line pt-3">
      <p className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
        <span className="text-sm text-ink-dim">Discipline XP</span>
        <span className={`num text-lg ${r.xp > 0 ? "text-lime" : "text-ink"}`}>+{r.xp}</span>
        <span className="num text-xs text-ink-dim">
          {r.xp_before} → {r.xp_after} · level {r.level_after}
        </span>
      </p>
      {r.awards.length > 0 ? (
        <ul className="mt-2 grid gap-1 text-sm">
          {r.awards.map((a) => (
            <li key={a.kind} className="flex justify-between gap-4 sm:max-w-md">
              <span className="text-ink">
                {a.label} <span className="num text-ink-dim">× {a.count}</span>
              </span>
              <span className="num text-ink-dim">+{a.points}</span>
            </li>
          ))}
        </ul>
      ) : (
        <p className="mt-2 text-sm text-ink-dim">No discipline XP this session. {HOW}</p>
      )}
      {r.notes.map((n) => (
        <p key={n} className="mt-2 text-sm text-ink-dim">
          {n}
        </p>
      ))}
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
