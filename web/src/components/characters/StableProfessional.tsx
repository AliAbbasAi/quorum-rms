/**
 * Stable Professional, the benchmark (D-043): a small white robot meditating inside a slow cyan
 * ring, a dark visor with calm closed eyes and a small smile. idle: floats and breathes, the ring
 * turns, a subtle nod · hover: opens its eyes and looks at you · select: two composed nods, the
 * ring brightens · strength (patience index): slower and steadier.
 */
import { motion } from "motion/react";

import { Frame, Glow, Ground, Shade, lerp, rootMotion, useRig } from "./kit";
import type { CharacterProps } from "./types";

const C = { hi: "#ffffff", mid: "#eef1f7", low: "#c5cbd8", deep: "#8790a3", visor: "#0b0f17", cyan: "#22d3ee" };

export function StableProfessional(p: CharacterProps) {
  const { id, calm, box } = useRig(p.reduced);
  const s = p.strength ?? 0.5;
  const pace = lerp(3.4, 5, s);
  const open = p.hovered || p.reacting;
  const lx = (p.look?.x ?? 0) * 4;
  const ly = (p.look?.y ?? 0) * 2;
  const m = rootMotion(calm, p.reacting, { y: [0, -5, 0] }, { duration: pace, repeat: Infinity, ease: "easeInOut" }, { y: [0, -6, 0] }, { duration: 1, ease: "easeInOut" });
  const ring = (front: boolean) => (
    <motion.ellipse
      cx="100"
      cy="150"
      rx="74"
      ry="17"
      fill="none"
      stroke={C.cyan}
      strokeWidth="2.5"
      strokeDasharray="70 18"
      clipPath={`url(#${id}-${front ? "front" : "back"})`}
      animate={calm ? { strokeDashoffset: 0, opacity: 0.7 } : { strokeDashoffset: [0, -176], opacity: p.reacting ? [0.7, 1, 0.7] : 0.7 }}
      transition={calm ? { duration: 0.2 } : { duration: pace * 2, repeat: Infinity, ease: "linear" }}
    />
  );
  return (
    <Frame box={box} size={p.size}>
      <defs>
        <Shade id={`${id}-skin`} {...C} />
        <clipPath id={`${id}-back`}>
          <rect x="0" y="0" width="200" height="150" />
        </clipPath>
        <clipPath id={`${id}-front`}>
          <rect x="0" y="150" width="200" height="70" />
        </clipPath>
      </defs>
      <Glow id={id} color={C.cyan} opacity={0.2} />
      <Ground />
      <motion.g {...m}>
        {ring(false)}
        {/* crossed legs */}
        <ellipse cx="100" cy="184" rx="46" ry="14" fill={`url(#${id}-skin)`} />
        <ellipse cx="100" cy="150" rx="31" ry="30" fill={`url(#${id}-skin)`} />
        <circle cx="100" cy="150" r="5" fill={C.cyan} opacity="0.85" />
        {/* arms resting, hands in the lap */}
        <path d="M72 142 Q58 160 70 176" stroke={C.low} strokeWidth="11" strokeLinecap="round" fill="none" />
        <path d="M128 142 Q142 160 130 176" stroke={C.low} strokeWidth="11" strokeLinecap="round" fill="none" />
        <circle cx="72" cy="178" r="8" fill={`url(#${id}-skin)`} stroke={C.deep} strokeWidth="1.5" />
        <circle cx="128" cy="178" r="8" fill={`url(#${id}-skin)`} stroke={C.deep} strokeWidth="1.5" />
        <motion.g
          style={{ originX: 0.5, originY: 0.9 }}
          animate={calm ? { rotate: 0 } : p.hovered ? { rotate: (p.look?.x ?? 0) * 5 } : p.reacting ? { rotate: [0, 0, 0], y: [0, 4, 0, 4, 0] } : { y: [0, 1.5, 0] }}
          transition={p.hovered ? { type: "spring", stiffness: 120, damping: 18 } : p.reacting ? { duration: 1 } : { duration: pace, repeat: Infinity, ease: "easeInOut" }}
        >
          {/* ear pods */}
          <rect x="54" y="80" width="12" height="26" rx="6" fill={C.low} />
          <rect x="134" y="80" width="12" height="26" rx="6" fill={C.low} />
          <rect x="55" y="86" width="4" height="14" rx="2" fill={C.cyan} opacity="0.8" />
          <rect x="141" y="86" width="4" height="14" rx="2" fill={C.cyan} opacity="0.8" />
          <circle cx="100" cy="92" r="40" fill={`url(#${id}-skin)`} />
          <ellipse cx="84" cy="70" rx="12" ry="6" fill="#fff" opacity="0.8" transform="rotate(-25 84 70)" />
          <rect x="70" y="74" width="60" height="40" rx="18" fill={C.visor} />
          <rect x="74" y="77" width="22" height="6" rx="3" fill="#fff" opacity="0.08" />
          {open ? (
            <motion.g animate={{ x: lx, y: ly }} transition={{ type: "spring", stiffness: 220, damping: 20 }}>
              <rect x="82" y="88" width="10" height="13" rx="5" fill={C.cyan} />
              <rect x="108" y="88" width="10" height="13" rx="5" fill={C.cyan} />
            </motion.g>
          ) : (
            <>
              <path d="M81 96 Q87 101 93 96" stroke={C.cyan} strokeWidth="3" strokeLinecap="round" fill="none" />
              <path d="M107 96 Q113 101 119 96" stroke={C.cyan} strokeWidth="3" strokeLinecap="round" fill="none" />
            </>
          )}
          <path d="M94 105 Q100 109 106 105" stroke={C.cyan} strokeWidth="2.5" strokeLinecap="round" fill="none" />
        </motion.g>
        {ring(true)}
      </motion.g>
    </Frame>
  );
}
