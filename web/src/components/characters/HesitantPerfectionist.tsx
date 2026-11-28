/**
 * Hesitant Perfectionist (D-043): a white cat in round glasses holding a tablet, paw at its chin,
 * a question mark nearby. idle: tilts its head, glances aside, pauses · hover: straightens and
 * looks at you · select: steps forward, stops, steps back, then nods · strength (hesitation index):
 * a deeper tilt and a longer pause.
 */
import { motion } from "motion/react";

import { Eyes, Frame, Glow, Ground, Shade, lerp, rootMotion, useRig } from "./kit";
import type { CharacterProps } from "./types";

const C = { hi: "#ffffff", mid: "#eceef3", low: "#c3c7d1", deep: "#7d8290", ear: "#f6b7c4", frame: "#1b1d23", iris: "#5aa9d6", q: "#9db4ff" };

export function HesitantPerfectionist(p: CharacterProps) {
  const { id, calm, box } = useRig(p.reduced);
  const s = p.strength ?? 0.35;
  const tilt = lerp(6, 14, s);
  const pause = lerp(1.2, 2.8, s);
  const m = rootMotion(
    calm,
    p.reacting,
    { y: [0, -1.5, 0] },
    { duration: 2.6, repeat: Infinity, ease: "easeInOut" },
    { x: [0, 12, 12, -5, 0] },
    { duration: 1.3, times: [0, 0.25, 0.55, 0.8, 1], ease: "easeInOut" },
  );
  const head = calm
    ? { rotate: 0 }
    : p.hovered
      ? { rotate: (p.look?.x ?? 0) * 6 }
      : p.reacting
        ? { rotate: [0, 0, 0, 6, -4, 0] }
        : { rotate: [0, -tilt, -tilt, 0] };
  const headT = p.hovered
    ? { type: "spring" as const, stiffness: 160, damping: 18 }
    : p.reacting
      ? { duration: 1.3, times: [0, 0.25, 0.55, 0.7, 0.85, 1] }
      : { duration: 2.4, times: [0, 0.25, 0.7, 1], repeat: Infinity, repeatDelay: pause, ease: "easeInOut" as const };
  return (
    <Frame box={box} size={p.size}>
      <defs>
        <Shade id={`${id}-skin`} {...C} />
      </defs>
      <Glow id={id} color={C.q} opacity={0.16} />
      <Ground />
      <motion.text
        x="150"
        y="70"
        fontSize="34"
        fontWeight="900"
        fontFamily="Nunito, sans-serif"
        fill={C.q}
        animate={calm ? { opacity: 0.8 } : p.reacting ? { opacity: [0, 1, 1, 0.8], y: [0, -6, -6, 0] } : { opacity: [0, 0.9, 0.9, 0] }}
        transition={p.reacting ? { duration: 1.3 } : { duration: 2.4, times: [0, 0.3, 0.7, 1], repeat: Infinity, repeatDelay: pause }}
      >
        ?
      </motion.text>
      <motion.g style={{ originX: 0.5, originY: 1 }} {...m}>
        {/* tail */}
        <path d="M70 186 C40 184 34 156 50 148" stroke={C.low} strokeWidth="9" strokeLinecap="round" fill="none" />
        <rect x="82" y="174" width="14" height="22" rx="7" fill={C.low} />
        <rect x="104" y="174" width="14" height="22" rx="7" fill={C.low} />
        <ellipse cx="100" cy="156" rx="33" ry="28" fill={`url(#${id}-skin)`} />
        {/* the tablet it is studying */}
        <rect x="60" y="138" width="40" height="50" rx="6" fill="#2a2d36" transform="rotate(-10 80 163)" />
        <rect x="64" y="143" width="32" height="38" rx="3" fill="#3b4c6e" opacity="0.8" transform="rotate(-10 80 163)" />
        <circle cx="70" cy="170" r="9" fill={`url(#${id}-skin)`} stroke={C.deep} strokeWidth="1.5" />
        {/* paw to chin */}
        <path d="M126 150 Q130 138 120 132" stroke={C.low} strokeWidth="10" strokeLinecap="round" fill="none" />
        <motion.g style={{ originX: 0.5, originY: 0.9 }} animate={head} transition={headT}>
          <path d="M62 82 L66 44 L92 66 Z" fill={`url(#${id}-skin)`} stroke={C.low} strokeWidth="2" strokeLinejoin="round" />
          <path d="M138 82 L134 44 L108 66 Z" fill={`url(#${id}-skin)`} stroke={C.low} strokeWidth="2" strokeLinejoin="round" />
          <path d="M68 74 L70 54 L84 66 Z" fill={C.ear} />
          <path d="M132 74 L130 54 L116 66 Z" fill={C.ear} />
          <circle cx="100" cy="100" r="43" fill={`url(#${id}-skin)`} />
          <ellipse cx="82" cy="84" rx="12" ry="6" fill="#fff" opacity="0.6" transform="rotate(-25 82 84)" />
          {/* skeptical brows: one up, one flat */}
          <path d="M74 80 Q84 74 94 80" stroke={C.deep} strokeWidth="3.5" strokeLinecap="round" fill="none" />
          <path d="M106 84 L126 84" stroke={C.deep} strokeWidth="3.5" strokeLinecap="round" />
          <Eyes p={p} calm={calm} y={102} rx={9.5} ry={10} pupil={4.6} iris={C.iris} gaze="aside" lid={0.18} lidColor={C.mid} />
          {/* round glasses */}
          <circle cx="84" cy="102" r="15" fill="none" stroke={C.frame} strokeWidth="3" />
          <circle cx="116" cy="102" r="15" fill="none" stroke={C.frame} strokeWidth="3" />
          <path d="M99 101 L101 101" stroke={C.frame} strokeWidth="3" />
          <path d="M98 118 L100 121 L102 118 Z" fill={C.ear} />
          <path d="M92 128 Q96 125 100 128 Q104 131 108 128" stroke={C.deep} strokeWidth="2.5" strokeLinecap="round" fill="none" />
          <path d="M62 118 L44 114 M62 124 L44 126 M138 118 L156 114 M138 124 L156 126" stroke={C.low} strokeWidth="1.6" strokeLinecap="round" />
          <circle cx="120" cy="134" r="9" fill={`url(#${id}-skin)`} stroke={C.deep} strokeWidth="1.5" />
        </motion.g>
      </motion.g>
    </Frame>
  );
}
