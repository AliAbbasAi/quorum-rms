/**
 * Shared pieces for the expressive persona characters (D-043): the rig (ids, off-screen pause,
 * reduced motion), shaded fills, a glow, a ground shadow and eyes that track, dart and blink.
 * Every character draws in a 200 x 220 box with its feet near y = 200.
 */
import { motion, useInView } from "motion/react";
import { useId, useRef, type ReactNode, type RefObject } from "react";

import type { CharacterProps } from "./types";

export function useRig(reduced: boolean) {
  const id = useId().replace(/:/g, "");
  const box = useRef<SVGSVGElement>(null);
  const visible = useInView(box, { margin: "80px" }); // idle loops stop while off screen
  return { id, box, calm: reduced || !visible };
}

export const lerp = (a: number, b: number, t: number) => a + (b - a) * t;

/** A shaded "3D toy" fill: light top-left, dark bottom-right. */
export function Shade({ id, hi, mid, low, deep }: { id: string; hi: string; mid: string; low: string; deep: string }) {
  return (
    <radialGradient id={id} cx="38%" cy="30%" r="78%">
      <stop offset="0" stopColor={hi} />
      <stop offset="0.45" stopColor={mid} />
      <stop offset="0.85" stopColor={low} />
      <stop offset="1" stopColor={deep} />
    </radialGradient>
  );
}

export function Glow({ id, color, opacity = 0.24 }: { id: string; color: string; opacity?: number }) {
  return (
    <>
      <defs>
        <radialGradient id={`${id}-glow`} cx="50%" cy="50%" r="50%">
          <stop offset="0" stopColor={color} stopOpacity={opacity} />
          <stop offset="1" stopColor={color} stopOpacity="0" />
        </radialGradient>
      </defs>
      <ellipse cx="100" cy="120" rx="92" ry="88" fill={`url(#${id}-glow)`} />
    </>
  );
}

export function Ground({ hop = 0 }: { hop?: number }) {
  return <ellipse cx="100" cy="206" rx={40 - hop * 12} ry="6" fill="#000" opacity={0.42} />;
}

/** The character's frame: an svg 10% taller than wide, never clipping its own motion. */
export function Frame({ box, size, children }: { box: RefObject<SVGSVGElement | null>; size: number; children: ReactNode }) {
  return (
    <svg ref={box} viewBox="0 0 200 220" width={size} height={size * 1.1} aria-hidden="true" style={{ overflow: "visible" }}>
      {children}
    </svg>
  );
}

export type Gaze = "dart" | "quick" | "up" | "aside" | "still";

/**
 * Two eyes. They follow the pointer while hovered or reacting; otherwise they do the persona's
 * own idle gaze. `closed` draws happy closed arcs; `lid` (0-1) lowers a guarded upper lid.
 */
export function Eyes({
  p,
  calm,
  y,
  x = [84, 116],
  rx = 10.5,
  ry = 11.5,
  pupil = 5.8,
  iris,
  ink = "#1d1013",
  white = "#fffaf6",
  gaze = "dart",
  closed = false,
  lid = 0,
  lidColor,
}: {
  p: CharacterProps;
  calm: boolean;
  y: number;
  x?: number[];
  rx?: number;
  ry?: number;
  pupil?: number;
  iris?: string;
  ink?: string;
  white?: string;
  gaze?: Gaze;
  closed?: boolean;
  lid?: number;
  lidColor?: string;
}) {
  const track = calm || p.hovered || p.reacting;
  const lx = (p.look?.x ?? 0) * 4;
  const ly = (p.look?.y ?? 0) * 3;
  const idle: Record<Gaze, { x: number | number[]; y: number | number[] }> = {
    dart: { x: [0, -3.5, 3.5, 0], y: 0 },
    quick: { x: [0, 3, -3, 2, -2, 0], y: [0, -1, 1, 0, 0, 0] },
    up: { x: [0, 1, -1, 0], y: [-3, -4, -3, -3] },
    aside: { x: [0, -4, -4, 0], y: [0, 1, 1, 0] },
    still: { x: 0, y: 0 },
  };
  const idleT: Record<Gaze, object> = {
    dart: { duration: 1.1, repeat: Infinity, repeatDelay: 1.3, ease: "easeInOut" },
    quick: { duration: 0.7, repeat: Infinity, repeatDelay: 0.5, ease: "easeInOut" },
    up: { duration: 3, repeat: Infinity, ease: "easeInOut" },
    aside: { duration: 2.4, repeat: Infinity, repeatDelay: 1.6, ease: "easeInOut" },
    still: { duration: 0.3 },
  };
  return (
    <>
      {x.map((cx) => (
        <g key={cx}>
          {closed ? (
            <path d={`M${cx - rx} ${y + 2} Q${cx} ${y - ry} ${cx + rx} ${y + 2}`} stroke={ink} strokeWidth="4" strokeLinecap="round" fill="none" />
          ) : (
            <motion.g
              style={{ originX: 0.5, originY: 0.5 }}
              animate={calm ? { scaleY: 1 } : { scaleY: [1, 1, 0.1, 1] }}
              transition={calm ? { duration: 0.2 } : { duration: 0.22, times: [0, 0.4, 0.6, 1], repeat: Infinity, repeatDelay: 3.6 + (cx % 3) * 0.1 }}
            >
              <ellipse cx={cx} cy={y} rx={rx} ry={ry} fill={white} />
              <motion.g
                animate={track ? { x: lx, y: ly } : idle[gaze]}
                transition={track ? { type: "spring", stiffness: 260, damping: 20 } : idleT[gaze]}
              >
                {iris && <circle cx={cx + 1} cy={y + 1.5} r={pupil + 2.6} fill={iris} />}
                <circle cx={cx + 1} cy={y + 1.5} r={pupil} fill={ink} />
                <circle cx={cx + 2.8} cy={y - 1} r={pupil * 0.32} fill="#fff" />
              </motion.g>
              {lid > 0 && <rect x={cx - rx - 1} y={y - ry - 1} width={rx * 2 + 2} height={(ry * 2 + 2) * lid} fill={lidColor ?? ink} rx={2} />}
            </motion.g>
          )}
        </g>
      ))}
    </>
  );
}

/** Root-group motion helper: idle loop, a one-shot reaction, or still. */
export function rootMotion(
  calm: boolean,
  reacting: boolean,
  idle: Record<string, number | number[]>,
  idleT: object,
  react: Record<string, number | number[]>,
  reactT: object,
  still: Record<string, number> = {},
) {
  if (calm) return { animate: { x: 0, y: 0, rotate: 0, scale: 1, ...still }, transition: { duration: 0.3 } };
  if (reacting) return { animate: react, transition: reactT };
  return { animate: idle, transition: idleT };
}
