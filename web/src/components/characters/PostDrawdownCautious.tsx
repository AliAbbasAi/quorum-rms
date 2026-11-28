/**
 * Post-Drawdown Cautious (D-043): a small creature in a dark hooded cloak behind a shield, guarded
 * eyes under a low lid. idle: small breaths, glances aside, now and then a step back · hover: a
 * wary look at you · select: raises the shield and shrinks, then peeks out · strength
 * (post-drawdown caution index): smaller and more guarded.
 */
import { motion } from "motion/react";

import { Eyes, Frame, Glow, Ground, Shade, lerp, rootMotion, useRig } from "./kit";
import type { CharacterProps } from "./types";

const C = { hi: "#646a78", mid: "#3c414c", low: "#24272f", deep: "#121419", face: "#7a7f8c", inner: "#e39a9a", shield: "#243447", rim: "#7a9cc4" };

export function PostDrawdownCautious(p: CharacterProps) {
  const { id, calm, box } = useRig(p.reduced);
  const s = p.strength ?? 0.35;
  const shrink = lerp(0.97, 0.84, s);
  const m = rootMotion(
    calm,
    p.reacting,
    { scale: [shrink, shrink * 1.015, shrink, shrink, shrink], x: [0, 0, 0, -7, 0] },
    { duration: 4.2, times: [0, 0.25, 0.5, 0.7, 1], repeat: Infinity, ease: "easeInOut" },
    { scale: [shrink, shrink * 0.9, shrink * 0.9, shrink], x: [0, -6, -6, 0] },
    { duration: 1.2, times: [0, 0.25, 0.75, 1], ease: "easeInOut" },
    { scale: shrink },
  );
  return (
    <Frame box={box} size={p.size}>
      <defs>
        <Shade id={`${id}-cloak`} hi={C.hi} mid={C.mid} low={C.low} deep={C.deep} />
        <Shade id={`${id}-fur`} hi="#a2a7b3" mid={C.face} low="#575c68" deep="#3a3e48" />
      </defs>
      <Glow id={id} color={C.rim} opacity={0.14} />
      <Ground />
      <motion.g style={{ originX: 0.5, originY: 1 }} {...m}>
        {/* small round ears poking through the hood */}
        <circle cx="66" cy="62" r="15" fill={`url(#${id}-fur)`} />
        <circle cx="134" cy="62" r="15" fill={`url(#${id}-fur)`} />
        <circle cx="66" cy="62" r="8" fill={C.inner} opacity="0.85" />
        <circle cx="134" cy="62" r="8" fill={C.inner} opacity="0.85" />
        {/* cloak */}
        <path d="M100 52 C142 52 156 90 158 124 C162 160 160 186 152 198 L48 198 C40 186 38 160 42 124 C44 90 58 52 100 52 Z" fill={`url(#${id}-cloak)`} />
        <path d="M100 150 L100 198" stroke={C.deep} strokeWidth="2" opacity="0.6" />
        {/* hood opening and face */}
        <ellipse cx="100" cy="110" rx="36" ry="33" fill={C.deep} />
        <motion.g animate={{ x: (p.look?.x ?? 0) * 2 }} transition={{ type: "spring", stiffness: 140, damping: 18 }}>
          <ellipse cx="100" cy="114" rx="29" ry="26" fill={`url(#${id}-fur)`} />
          <path d="M80 98 L94 102" stroke={C.deep} strokeWidth="3.5" strokeLinecap="round" />
          <path d="M120 98 L106 102" stroke={C.deep} strokeWidth="3.5" strokeLinecap="round" />
          <Eyes p={p} calm={calm} y={110} x={[88, 112]} rx={8} ry={8.5} pupil={4.4} gaze="aside" lid={lerp(0.25, 0.45, s)} lidColor={C.face} />
          <ellipse cx="100" cy="122" rx="3.2" ry="2.4" fill={C.inner} />
          <path d="M94 130 Q100 127 106 130" stroke={C.deep} strokeWidth="2.5" strokeLinecap="round" fill="none" />
        </motion.g>
        {/* paws holding the cloak shut */}
        <circle cx="92" cy="150" r="7" fill={`url(#${id}-fur)`} />
        <circle cx="106" cy="152" r="7" fill={`url(#${id}-fur)`} />
        {/* the shield: raised in front when selected */}
        <motion.g
          animate={calm ? { x: 0, y: 0 } : p.reacting ? { x: [0, -26, -26, 0], y: [0, -26, -26, 0] } : { x: 0, y: 0 }}
          transition={{ duration: 1.2, times: [0, 0.25, 0.75, 1] }}
        >
          <path d="M126 140 L156 132 L164 146 C164 170 152 184 140 190 C128 184 118 170 118 150 Z" fill={C.shield} stroke={C.rim} strokeWidth="3" strokeLinejoin="round" />
          <path d="M141 146 L141 178 M130 158 L152 154" stroke={C.rim} strokeWidth="2.5" strokeLinecap="round" opacity="0.8" />
        </motion.g>
      </motion.g>
    </Frame>
  );
}
