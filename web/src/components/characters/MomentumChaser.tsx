/**
 * Momentum Chaser (D-043): a green horned brawler leaning forward toward a rising arrow that is
 * always a step ahead. idle: leans in, bobs with anticipation, the arrow pulses away · hover: grins
 * at you · select: leaps after the arrow, which jumps further · strength (chasing index): a deeper
 * lean and a bigger grin.
 */
import { motion } from "motion/react";

import { Eyes, Frame, Glow, Ground, Shade, lerp, rootMotion, useRig } from "./kit";
import type { CharacterProps } from "./types";

const C = { hi: "#b6f5b0", mid: "#45c66b", low: "#218b46", deep: "#0f4d27", horn: "#efe5cc", hornDeep: "#b9a77d", snout: "#cfe9b8", arrow: "#5ee07d" };

export function MomentumChaser(p: CharacterProps) {
  const { id, calm, box } = useRig(p.reduced);
  const s = p.strength ?? 0.35;
  const lean = lerp(5, 14, s);
  const mouth = p.reacting || p.hovered ? "M90 136 Q104 152 120 134 Q104 140 90 136 Z" : `M92 136 Q104 ${lerp(142, 148, s)} 118 135 Q104 139 92 136 Z`;
  const m = rootMotion(
    calm,
    p.reacting,
    { rotate: lean, y: [0, -3, 0], x: [0, 2, 0] },
    { duration: 1.1, repeat: Infinity, ease: "easeInOut" },
    { rotate: [lean, lean + 8, lean], x: [0, 22, 0], y: [0, -22, 0] },
    { duration: 0.8, times: [0, 0.45, 1], ease: "easeOut" },
    { rotate: lean },
  );
  return (
    <Frame box={box} size={p.size}>
      <defs>
        <Shade id={`${id}-skin`} {...C} />
      </defs>
      <Glow id={id} color={C.mid} opacity={0.2} />
      <Ground />
      {/* the arrow it chases: always ahead */}
      <motion.g
        animate={calm ? { x: 0, y: 0, opacity: 0.9 } : p.reacting ? { x: [0, 18, 10], y: [0, -14, -8] } : { x: [0, 5, 0], y: [0, -4, 0], opacity: [0.7, 1, 0.7] }}
        transition={p.reacting ? { duration: 0.8 } : { duration: 1.1, repeat: Infinity, ease: "easeInOut", delay: 0.15 }}
      >
        <path d="M150 112 L178 62" stroke={C.arrow} strokeWidth="6" strokeLinecap="round" />
        <path d="M164 58 L182 54 L180 74 Z" fill={C.arrow} />
      </motion.g>
      <motion.g style={{ originX: 0.5, originY: 1 }} {...m}>
        <rect x="80" y="170" width="16" height="26" rx="8" fill={C.low} />
        <rect x="106" y="170" width="16" height="26" rx="8" fill={C.low} />
        <ellipse cx="87" cy="198" rx="12" ry="6" fill={C.deep} />
        <ellipse cx="114" cy="198" rx="12" ry="6" fill={C.deep} />
        <ellipse cx="100" cy="152" rx="36" ry="30" fill={`url(#${id}-skin)`} />
        <ellipse cx="96" cy="158" rx="18" ry="13" fill={C.snout} opacity="0.35" />
        {/* arms: one fist raised toward the arrow */}
        <path d="M70 146 Q58 154 58 164" stroke={C.deep} strokeWidth="12" strokeLinecap="round" fill="none" />
        <circle cx="57" cy="166" r="11" fill={`url(#${id}-skin)`} stroke={C.deep} strokeWidth="2" />
        <motion.g style={{ originX: 0.1, originY: 0.9 }} animate={calm ? { rotate: 0 } : { rotate: p.reacting ? [0, -20, 0] : [0, -8, 0] }} transition={{ duration: p.reacting ? 0.8 : 1.1, repeat: p.reacting ? 0 : Infinity }}>
          <path d="M128 140 Q142 128 146 116" stroke={C.deep} strokeWidth="12" strokeLinecap="round" fill="none" />
          <circle cx="147" cy="113" r="11" fill={`url(#${id}-skin)`} stroke={C.deep} strokeWidth="2" />
        </motion.g>
        <motion.g style={{ originX: 0.5, originY: 0.9 }} animate={{ rotate: (p.look?.x ?? 0) * 6 }} transition={{ type: "spring", stiffness: 160, damping: 18 }}>
          {/* horns */}
          <path d="M66 82 C50 70 50 50 60 38 C62 54 70 64 80 70 Z" fill={C.horn} stroke={C.hornDeep} strokeWidth="2" />
          <path d="M134 82 C150 70 150 50 140 38 C138 54 130 64 120 70 Z" fill={C.horn} stroke={C.hornDeep} strokeWidth="2" />
          <ellipse cx="60" cy="96" rx="10" ry="7" fill={C.low} transform="rotate(-20 60 96)" />
          <ellipse cx="140" cy="96" rx="10" ry="7" fill={C.low} transform="rotate(20 140 96)" />
          <circle cx="100" cy="102" r="44" fill={`url(#${id}-skin)`} />
          <ellipse cx="82" cy="86" rx="13" ry="7" fill="#fff" opacity="0.22" transform="rotate(-25 82 86)" />
          {/* snout */}
          <ellipse cx="104" cy="130" rx="24" ry="16" fill={C.snout} />
          <ellipse cx="96" cy="126" rx="3" ry="2.2" fill={C.deep} />
          <ellipse cx="112" cy="126" rx="3" ry="2.2" fill={C.deep} />
          {/* eager brows */}
          <path d="M74 86 L94 82" stroke={C.deep} strokeWidth="5.5" strokeLinecap="round" />
          <path d="M126 86 L106 82" stroke={C.deep} strokeWidth="5.5" strokeLinecap="round" />
          <Eyes p={p} calm={calm} y={100} rx={10.5} ry={11.5} gaze="aside" iris="#2f6b3a" />
          <motion.path d={mouth} animate={{ d: mouth }} transition={{ duration: 0.2 }} fill="#123b1f" stroke="#123b1f" strokeWidth="2.5" strokeLinejoin="round" />
        </motion.g>
      </motion.g>
    </Frame>
  );
}
