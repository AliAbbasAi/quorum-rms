/**
 * Hyper Scalper (D-043): a yellow sprinter with swept-back spikes and see-through shades, mid-stride
 * with speed lines. idle: rapid small bounces, legs pumping, eyes flicking · hover: snaps a look at
 * you · select: zips forward and back with a spark · strength (overtrading index): a faster rhythm.
 */
import { motion } from "motion/react";

import { Eyes, Frame, Glow, Ground, Shade, lerp, rootMotion, useRig } from "./kit";
import type { CharacterProps } from "./types";

const C = { hi: "#fff3b0", mid: "#ffd23f", low: "#e0a400", deep: "#8a6100", spike: "#f2b705", lens: "#12141b" };

export function HyperScalper(p: CharacterProps) {
  const { id, calm, box } = useRig(p.reduced);
  const s = p.strength ?? 0.35;
  const beat = lerp(0.5, 0.26, s);
  const grin = p.reacting ? "M98 124 Q114 142 132 122 Q114 128 98 124 Z" : "M100 124 Q115 134 130 122 Q115 127 100 124 Z";
  const m = rootMotion(
    calm,
    p.reacting,
    { y: [0, -3, 0, -1.5, 0], rotate: 6 },
    { duration: beat, repeat: Infinity, ease: "easeInOut" },
    { x: [0, 34, -10, 0], rotate: [6, 12, 2, 6] },
    { duration: 0.7, times: [0, 0.35, 0.75, 1], ease: "easeInOut" },
    { rotate: 6 },
  );
  const leg = (front: boolean) =>
    calm
      ? { rotate: front ? -20 : 25 }
      : { rotate: front ? [-30, 25, -30] : [25, -30, 25] };
  return (
    <Frame box={box} size={p.size}>
      <defs>
        <Shade id={`${id}-skin`} {...C} />
      </defs>
      <Glow id={id} color={C.mid} opacity={0.2} />
      <Ground />
      {/* speed lines */}
      {[118, 138, 158].map((y, i) => (
        <motion.path
          key={y}
          d={`M${18 + i * 6} ${y} L${58 + i * 4} ${y}`}
          stroke={C.mid}
          strokeWidth="4"
          strokeLinecap="round"
          animate={calm ? { opacity: 0.5 } : { opacity: p.reacting ? [0.4, 1, 0.4] : [0.15, 0.7, 0.15], x: [0, -6, 0] }}
          transition={calm ? { duration: 0.2 } : { duration: beat * 1.6, repeat: Infinity, delay: i * 0.08 }}
        />
      ))}
      <motion.g style={{ originX: 0.5, originY: 1 }} {...m}>
        {/* legs pumping */}
        {[true, false].map((front) => (
          <motion.g
            key={String(front)}
            style={{ originX: 0.5, originY: 0 }}
            animate={leg(front)}
            transition={calm ? { duration: 0.2 } : { duration: beat * 2, repeat: Infinity, ease: "easeInOut" }}
          >
            <rect x={front ? 106 : 88} y="166" width="14" height="28" rx="7" fill={C.low} />
            <ellipse cx={front ? 116 : 92} cy="196" rx="12" ry="6" fill="#2b2f3a" />
          </motion.g>
        ))}
        <ellipse cx="104" cy="152" rx="32" ry="27" fill={`url(#${id}-skin)`} />
        {/* arms: one punching forward, one swung back */}
        <path d="M128 142 Q142 138 152 132" stroke={C.deep} strokeWidth="11" strokeLinecap="round" fill="none" />
        <circle cx="154" cy="131" r="10" fill={`url(#${id}-skin)`} stroke={C.deep} strokeWidth="2" />
        <path d="M80 146 Q68 152 62 160" stroke={C.deep} strokeWidth="11" strokeLinecap="round" fill="none" />
        <circle cx="60" cy="162" r="10" fill={`url(#${id}-skin)`} stroke={C.deep} strokeWidth="2" />
        {/* head with swept-back spikes */}
        <motion.g style={{ originX: 0.5, originY: 0.9 }} animate={{ rotate: (p.look?.x ?? 0) * 6 }} transition={{ type: "spring", stiffness: 200, damping: 16 }}>
          <path d="M74 98 L40 72 L76 80 L60 46 L94 64 L96 30 L114 60 L134 40 L132 70 Z" fill={C.spike} stroke={C.low} strokeWidth="2" strokeLinejoin="round" />
          <circle cx="110" cy="102" r="43" fill={`url(#${id}-skin)`} />
          <ellipse cx="92" cy="86" rx="13" ry="7" fill="#fff" opacity="0.25" transform="rotate(-25 92 86)" />
          <Eyes p={p} calm={calm} y={101} x={[93, 128]} rx={10} ry={10.5} pupil={5.4} gaze="quick" />
          {/* shades: dark but see-through, so the eyes still read */}
          <path d="M76 92 Q76 88 80 88 L106 88 Q109 88 109 92 L107 106 Q106 112 100 112 L84 112 Q78 112 77 106 Z" fill={C.lens} opacity="0.55" />
          <path d="M112 92 Q112 88 116 88 L142 88 Q145 88 145 92 L143 106 Q142 112 136 112 L120 112 Q114 112 113 106 Z" fill={C.lens} opacity="0.55" />
          <path d="M109 93 L112 93 M76 92 L66 88" stroke={C.lens} strokeWidth="3" strokeLinecap="round" />
          <path d="M82 104 L92 92 M118 104 L128 92" stroke="#fff" strokeWidth="2" opacity="0.35" strokeLinecap="round" />
          <motion.path d={grin} animate={{ d: grin }} transition={{ duration: 0.15 }} fill="#3d2400" stroke="#3d2400" strokeWidth="2.5" strokeLinejoin="round" />
        </motion.g>
        <motion.path
          d="M166 110 L176 100 L172 112 L184 104"
          stroke={C.mid}
          strokeWidth="3"
          strokeLinecap="round"
          strokeLinejoin="round"
          fill="none"
          initial={false}
          animate={{ opacity: p.reacting && !calm ? [0, 1, 0] : 0 }}
          transition={{ duration: 0.6 }}
        />
      </motion.g>
    </Frame>
  );
}
