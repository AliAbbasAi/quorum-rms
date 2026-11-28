/**
 * Revenge Trader, the prototype expressive character (D-043). Layered SVG with soft 3D shading,
 * animated with Motion. Presentation only: it knows nothing about scores. `strength` (0-1, or null
 * when not measured) is the pattern's own measured index, mapped by the caller; it sets how far the
 * brows drop, how tall the flames burn and how impatient the bounce is. It is shown as pattern
 * strength in the data, never as an emotion.
 *
 * idle: leans forward, bounces impatiently, eyes dart · hover: looks at the pointer, brows lift ·
 * select: crouch, jump, fist pump, shout, flames flare · reduced motion: still poses only.
 */
import { motion, useInView } from "motion/react";
import { useId, useRef } from "react";

import type { CharacterProps } from "./types";

const C = {
  hi: "#ff8f6b",
  mid: "#ee3d24",
  low: "#b3200f",
  deep: "#6e1109",
  flameTip: "#ffd166",
  flameMid: "#ff8a3d",
  flameBase: "#ff3b1f",
  ink: "#3a0b06",
  eye: "#fff6f1",
};

const lerp = (a: number, b: number, t: number) => a + (b - a) * t;

export function RevengeTrader({ size, strength, hovered, reacting, look, reduced }: CharacterProps) {
  const id = useId().replace(/:/g, "");
  const box = useRef<SVGSVGElement>(null);
  const visible = useInView(box, { margin: "80px" }); // idle loops stop while off screen
  const s = strength ?? 0.35; // neutral pose when the pattern is not measured
  const calm = reduced || !visible;

  // brows: the inner ends drop with strength; they lift a little to acknowledge a hover
  const lift = hovered && !reacting ? -3 : 0;
  const inner = lerp(88, 97, s) + lift;
  const browL = `M70 ${84 + lift} L94 ${inner}`;
  const browR = `M130 ${84 + lift} L106 ${inner}`;

  // mouth: a thin crescent that deepens with strength, or an open shout while reacting
  const frown = `M86 ${121} Q100 ${lerp(116, 110, s)} 114 ${121} Q100 ${lerp(118, 113, s)} 86 ${121} Z`;
  const shout = "M84 117 Q100 106 116 117 Q100 138 84 117 Z";

  const flame = lerp(0.88, 1.12, s) * (reacting ? 1.22 : 1);
  const px = (look?.x ?? 0) * 4;
  const py = (look?.y ?? 0) * 3;
  const head = (look?.x ?? 0) * 6;
  const impatience = lerp(2.2, 0.9, s); // seconds between hops

  const root = calm
    ? { y: 0, rotate: 4, scaleY: 1 }
    : reacting
      ? { y: [0, 6, -24, 0], rotate: [4, 0, -2, 4], scaleY: [1, 0.9, 1.06, 1] }
      : { y: [0, -4, 0, -3, 0], rotate: 4, scaleY: [1, 0.98, 1, 0.99, 1] };
  const rootT = reacting
    ? { duration: 0.75, times: [0, 0.2, 0.55, 1], ease: "easeOut" as const }
    : { duration: 0.6, repeat: Infinity, repeatDelay: impatience, ease: "easeInOut" as const };

  return (
    <svg ref={box} viewBox="0 0 200 220" width={size} height={size * 1.1} aria-hidden="true" style={{ overflow: "visible" }}>
      <defs>
        <radialGradient id={`${id}-skin`} cx="38%" cy="30%" r="78%">
          <stop offset="0" stopColor={C.hi} />
          <stop offset="0.45" stopColor={C.mid} />
          <stop offset="0.85" stopColor={C.low} />
          <stop offset="1" stopColor={C.deep} />
        </radialGradient>
        <linearGradient id={`${id}-flame`} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor={C.flameTip} />
          <stop offset="0.45" stopColor={C.flameMid} />
          <stop offset="1" stopColor={C.flameBase} />
        </linearGradient>
        <radialGradient id={`${id}-glow`} cx="50%" cy="50%" r="50%">
          <stop offset="0" stopColor={C.flameBase} stopOpacity="0.28" />
          <stop offset="1" stopColor={C.flameBase} stopOpacity="0" />
        </radialGradient>
      </defs>

      <ellipse cx="100" cy="120" rx="92" ry="88" fill={`url(#${id}-glow)`} />
      <motion.ellipse
        cx="100"
        cy="206"
        rx="40"
        ry="6"
        fill="#000"
        opacity={0.45}
        animate={!calm && reacting ? { rx: [40, 44, 26, 40] } : { rx: 40 }}
        transition={{ duration: 0.75, times: [0, 0.2, 0.55, 1] }}
      />

      <motion.g style={{ originX: 0.5, originY: 1 }} animate={root} transition={rootT}>
        {/* legs */}
        <rect x="80" y="172" width="15" height="26" rx="7.5" fill={C.low} />
        <rect x="105" y="172" width="15" height="26" rx="7.5" fill={C.low} />
        <ellipse cx="86" cy="199" rx="12" ry="6" fill={C.deep} />
        <ellipse cx="114" cy="199" rx="12" ry="6" fill={C.deep} />

        {/* body, with a soft belly highlight and the head's shadow falling on it */}
        <ellipse cx="100" cy="152" rx="35" ry="30" fill={`url(#${id}-skin)`} />
        <ellipse cx="94" cy="156" rx="16" ry="12" fill="#fff" opacity="0.08" />
        <ellipse cx="100" cy="131" rx="30" ry="8" fill={C.deep} opacity="0.45" />

        {/* left arm, fist clenching */}
        <path d="M72 142 Q58 148 56 158" stroke={C.deep} strokeWidth="12" strokeLinecap="round" fill="none" />
        <motion.circle
          cx="55"
          cy="160"
          r="11"
          fill={`url(#${id}-skin)`}
          stroke={C.deep}
          strokeWidth="2"
          style={{ originX: 0.5, originY: 0.5 }}
          animate={calm ? { scale: 1 } : { scale: [1, 1.14, 1] }}
          transition={{ duration: 0.35, repeat: Infinity, repeatDelay: 2.4 }}
        />

        {/* right arm: fist pump while reacting */}
        <motion.g
          style={{ originX: 0.15, originY: 0.15 }}
          animate={reacting && !calm ? { rotate: [0, -125, -110, 0] } : { rotate: 0 }}
          transition={{ duration: 0.75, times: [0, 0.35, 0.7, 1] }}
        >
          <path d="M128 142 Q142 148 144 158" stroke={C.deep} strokeWidth="12" strokeLinecap="round" fill="none" />
          <circle cx="145" cy="160" r="11" fill={`url(#${id}-skin)`} stroke={C.deep} strokeWidth="2" />
          <path d="M140 157 Q145 155 150 157" stroke={C.deep} strokeWidth="1.6" fill="none" opacity="0.7" />
        </motion.g>

        {/* head turns toward the pointer */}
        <motion.g style={{ originX: 0.5, originY: 0.9 }} animate={{ rotate: head }} transition={{ type: "spring", stiffness: 160, damping: 18 }}>
          {/* flames behind the head */}
          <motion.path
            d="M56 96 C48 64 62 40 76 28 C74 44 80 52 86 54 C82 34 94 16 110 6 C104 26 112 38 120 42 C122 28 134 18 148 16 C138 32 142 48 148 60 C152 54 156 52 162 50 C158 70 152 84 144 96 Z"
            fill={`url(#${id}-flame)`}
            style={{ originX: 0.5, originY: 1 }}
            animate={calm ? { scaleY: flame } : { scaleY: [flame, flame * 1.06, flame * 0.97, flame] }}
            transition={calm ? { duration: 0.3 } : { duration: 0.9, repeat: Infinity, ease: "easeInOut" }}
          />
          <circle cx="100" cy="98" r="46" fill={`url(#${id}-skin)`} />
          {/* fringe over the forehead */}
          <path d="M62 82 C66 62 82 58 90 64 C92 52 106 48 114 58 C120 50 134 54 138 68 C142 66 144 74 140 84 C122 72 82 72 62 82 Z" fill={`url(#${id}-flame)`} opacity="0.95" />
          {/* the 3D read: a key highlight top left, a warm rim light bottom right */}
          <ellipse cx="80" cy="88" rx="13" ry="7" fill="#fff" opacity="0.2" transform="rotate(-25 80 88)" />
          <path d="M134 118 Q128 134 110 141" stroke="#ffb199" strokeWidth="3" strokeLinecap="round" fill="none" opacity="0.45" />

          {/* eyes */}
          {[84, 116].map((cx) => (
            <g key={cx}>
              <ellipse cx={cx} cy="101" rx="10.5" ry="11.5" fill={C.eye} />
              <motion.g
                animate={
                  calm || hovered || reacting
                    ? { x: px, y: py }
                    : { x: [0, -3.5, 3.5, 0], y: 0 } // restless: darting side to side
                }
                transition={
                  calm || hovered || reacting
                    ? { type: "spring", stiffness: 260, damping: 20 }
                    : { duration: 1.1, repeat: Infinity, repeatDelay: 1.3, ease: "easeInOut" }
                }
              >
                <circle cx={cx + 1.5} cy="103" r="5.8" fill={C.ink} />
                <circle cx={cx + 3.2} cy="100.6" r="1.8" fill="#fff" />
              </motion.g>
            </g>
          ))}

          {/* brows and mouth change shape smoothly between expressions */}
          <motion.path d={browL} animate={{ d: browL }} transition={{ duration: 0.25 }} stroke={C.deep} strokeWidth="6.5" strokeLinecap="round" />
          <motion.path d={browR} animate={{ d: browR }} transition={{ duration: 0.25 }} stroke={C.deep} strokeWidth="6.5" strokeLinecap="round" />
          <motion.path
            d={frown}
            animate={{ d: reacting ? shout : frown }}
            transition={{ duration: 0.18 }}
            fill={C.ink}
            stroke={C.ink}
            strokeWidth="3"
            strokeLinejoin="round"
          />
        </motion.g>

        {/* the pop mark: shown when the pattern is strong, or while reacting */}
        <motion.g
          style={{ originX: 0.5, originY: 0.5 }}
          initial={false}
          animate={{ opacity: reacting || s >= 0.6 ? 1 : 0, scale: reacting && !calm ? [0.6, 1.25, 1] : 1 }}
          transition={{ duration: 0.4 }}
        >
          {[
            "M150 40 Q156 46 162 40",
            "M150 56 Q156 50 162 56",
            "M148 42 Q154 48 148 54",
            "M164 42 Q158 48 164 54",
          ].map((d) => (
            <path key={d} d={d} stroke={C.flameBase} strokeWidth="3" strokeLinecap="round" fill="none" />
          ))}
        </motion.g>

        {/* sparks only during the reaction */}
        {!calm && (
          <motion.path
            d="M36 74 L48 66 L44 78 L56 72"
            stroke={C.flameMid}
            strokeWidth="3"
            strokeLinecap="round"
            strokeLinejoin="round"
            fill="none"
            initial={false}
            animate={{ opacity: reacting ? [0, 1, 0] : 0 }}
            transition={{ duration: 0.6 }}
          />
        )}
      </motion.g>
    </svg>
  );
}
