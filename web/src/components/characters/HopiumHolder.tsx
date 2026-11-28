/**
 * Hopium Holder (D-043): a lavender marshmallow sprite sitting on a cloud under a halo, hands clasped,
 * big eyes looking up. Not a bird or an owl (DESIGN.md §4). idle: floats slowly, eyes up, sparkles ·
 * hover: looks at you and smiles wider · select: drifts up, eyes close happily, halo turns · strength
 * (loss-holding index): a higher float and a brighter halo.
 */
import { motion } from "motion/react";

import { Eyes, Frame, Glow, Ground, Shade, lerp, rootMotion, useRig } from "./kit";
import type { CharacterProps } from "./types";

const C = { hi: "#efe6ff", mid: "#b49cff", low: "#7e63e0", deep: "#4a3496", iris: "#4b2f9e", halo: "#fff3b8", blush: "#ff9ec7" };

function Sparkle({ x, y, s, delay, calm }: { x: number; y: number; s: number; delay: number; calm: boolean }) {
  return (
    <motion.path
      d={`M${x} ${y - s} L${x + s * 0.28} ${y - s * 0.28} L${x + s} ${y} L${x + s * 0.28} ${y + s * 0.28} L${x} ${y + s} L${x - s * 0.28} ${y + s * 0.28} L${x - s} ${y} L${x - s * 0.28} ${y - s * 0.28} Z`}
      fill="#fff"
      style={{ originX: 0.5, originY: 0.5 }}
      animate={calm ? { opacity: 0.7, scale: 1 } : { opacity: [0.2, 1, 0.2], scale: [0.7, 1.1, 0.7] }}
      transition={calm ? { duration: 0.2 } : { duration: 2.2, repeat: Infinity, delay }}
    />
  );
}

export function HopiumHolder(p: CharacterProps) {
  const { id, calm, box } = useRig(p.reduced);
  const s = p.strength ?? 0.35;
  const amp = lerp(4, 11, s);
  const smile = p.reacting ? "M90 146 Q100 158 110 146 Q100 150 90 146 Z" : p.hovered ? "M88 144 Q100 156 112 144 Q100 148 88 144 Z" : "M92 145 Q100 151 108 145 Q100 147 92 145 Z";
  const m = rootMotion(
    calm,
    p.reacting,
    { y: [0, -amp, 0] },
    { duration: 3.2, repeat: Infinity, ease: "easeInOut" },
    { y: [0, -34, -28, 0] },
    { duration: 1.1, times: [0, 0.4, 0.7, 1], ease: "easeInOut" },
  );
  return (
    <Frame box={box} size={p.size}>
      <defs>
        <Shade id={`${id}-skin`} {...C} />
        <Shade id={`${id}-cloud`} hi="#ffffff" mid="#f1ecff" low="#cfc2f5" deep="#9c8ad6" />
      </defs>
      <Glow id={id} color={C.mid} />
      <Ground />
      <motion.g {...m}>
        {/* halo, bobbing a beat behind the body */}
        <motion.ellipse
          cx="100"
          cy="66"
          rx="26"
          ry="6.5"
          fill="none"
          stroke={C.halo}
          strokeWidth="4.5"
          opacity={lerp(0.6, 1, s)}
          style={{ originX: 0.5, originY: 0.5 }}
          animate={calm ? { y: 0, scaleX: 1 } : p.reacting ? { scaleX: [1, -1, 1], y: -4 } : { y: [0, -3, 0] }}
          transition={p.reacting ? { duration: 0.9 } : { duration: 3.2, repeat: Infinity, delay: 0.4, ease: "easeInOut" }}
        />
        {/* body */}
        <ellipse cx="100" cy="128" rx="44" ry="42" fill={`url(#${id}-skin)`} />
        <path d="M96 88 C92 76 102 70 108 76 C104 76 102 82 106 86" stroke={C.low} strokeWidth="5" strokeLinecap="round" fill="none" />
        <ellipse cx="82" cy="108" rx="13" ry="7" fill="#fff" opacity="0.22" transform="rotate(-25 82 108)" />
        <ellipse cx="72" cy="138" rx="7" ry="4.5" fill={C.blush} opacity="0.5" />
        <ellipse cx="128" cy="138" rx="7" ry="4.5" fill={C.blush} opacity="0.5" />
        <Eyes p={p} calm={calm} y={122} rx={13} ry={14} pupil={7} iris={C.iris} gaze="up" closed={p.reacting && !calm} />
        <motion.path d={smile} animate={{ d: smile }} transition={{ duration: 0.2 }} fill="#3a1f6e" stroke="#3a1f6e" strokeWidth="2.5" strokeLinejoin="round" />
        {/* hands clasped in hope */}
        <ellipse cx="92" cy="162" rx="10" ry="8" fill={`url(#${id}-skin)`} stroke={C.deep} strokeWidth="1.5" />
        <ellipse cx="108" cy="162" rx="10" ry="8" fill={`url(#${id}-skin)`} stroke={C.deep} strokeWidth="1.5" />
        {/* the cloud it sits on */}
        {[
          [68, 182, 22],
          [100, 176, 28],
          [134, 182, 22],
          [84, 192, 20],
          [118, 192, 20],
        ].map(([cx, cy, r]) => (
          <circle key={`${cx}-${cy}`} cx={cx} cy={cy} r={r} fill={`url(#${id}-cloud)`} />
        ))}
      </motion.g>
      <Sparkle x={48} y={86} s={6} delay={0} calm={calm} />
      <Sparkle x={154} y={98} s={5} delay={0.8} calm={calm} />
      <Sparkle x={146} y={56} s={4} delay={1.5} calm={calm} />
    </Frame>
  );
}
