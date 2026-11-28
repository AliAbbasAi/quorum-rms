/**
 * Narrative Maxi (D-043): a messy-haired kid in round glasses with an open book, finger raised to
 * make a point, a lightbulb idea above. idle: talks, wags the finger, the bulb flickers · hover:
 * looks at you, brows up · select: jumps as the bulb lights up with rays · strength (loss-holding
 * index, the conviction proxy): a brighter bulb.
 */
import { motion } from "motion/react";

import { Eyes, Frame, Glow, Ground, Shade, lerp, rootMotion, useRig } from "./kit";
import type { CharacterProps } from "./types";

const C = { skin: "#f4c7a1", skinLow: "#d99a6e", hair: "#4a2a1b", hairHi: "#6e4030", suit: "#6b52d6", suitLow: "#3f2d8f", bulb: "#ffd166", book: "#7a4a2a", page: "#f3ead8" };

export function NarrativeMaxi(p: CharacterProps) {
  const { id, calm, box } = useRig(p.reduced);
  const s = p.strength ?? 0.35;
  const bright = lerp(0.55, 1, s);
  const shut = "M92 128 Q100 132 108 128 Q100 136 92 128 Z";
  const open = "M90 126 Q100 124 110 126 Q100 144 90 126 Z";
  const m = rootMotion(
    calm,
    p.reacting,
    { y: [0, -3, 0] },
    { duration: 0.9, repeat: Infinity, repeatDelay: 0.5, ease: "easeInOut" },
    { y: [0, 8, -26, 0] },
    { duration: 0.8, times: [0, 0.2, 0.55, 1], ease: "easeOut" },
  );
  return (
    <Frame box={box} size={p.size}>
      <defs>
        <Shade id={`${id}-skin`} hi="#ffe3cc" mid={C.skin} low={C.skinLow} deep="#a8673f" />
        <Shade id={`${id}-suit`} hi="#a897ff" mid={C.suit} low={C.suitLow} deep="#241a5c" />
        <radialGradient id={`${id}-bulb`} cx="50%" cy="40%" r="60%">
          <stop offset="0" stopColor="#fff7d6" />
          <stop offset="1" stopColor={C.bulb} />
        </radialGradient>
      </defs>
      <Glow id={id} color={C.suit} opacity={0.18} />
      <Ground />
      {/* the idea */}
      <motion.g
        style={{ originX: 0.5, originY: 0.5 }}
        animate={calm ? { opacity: bright } : p.reacting ? { opacity: 1, scale: [1, 1.25, 1.1] } : { opacity: [bright, bright * 0.7, bright, bright] }}
        transition={p.reacting ? { duration: 0.6 } : { duration: 1.6, times: [0, 0.1, 0.2, 1], repeat: Infinity }}
      >
        <circle cx="156" cy="46" r="15" fill={`url(#${id}-bulb)`} />
        <rect x="150" y="59" width="12" height="9" rx="2" fill="#b9b3a3" />
        <path d="M151 46 Q156 38 161 46" stroke="#e0a400" strokeWidth="2" fill="none" />
        {(p.reacting || s >= 0.6) &&
          [0, 1, 2, 3, 4].map((i) => {
            const a = (-150 + i * 30) * (Math.PI / 180);
            return (
              <path
                key={i}
                d={`M${156 + Math.cos(a) * 21} ${46 + Math.sin(a) * 21} L${156 + Math.cos(a) * 28} ${46 + Math.sin(a) * 28}`}
                stroke={C.bulb}
                strokeWidth="3"
                strokeLinecap="round"
              />
            );
          })}
      </motion.g>
      <motion.g style={{ originX: 0.5, originY: 1 }} {...m}>
        <rect x="82" y="172" width="14" height="24" rx="7" fill={C.suitLow} />
        <rect x="104" y="172" width="14" height="24" rx="7" fill={C.suitLow} />
        <ellipse cx="88" cy="198" rx="12" ry="6" fill="#2b1d14" />
        <ellipse cx="112" cy="198" rx="12" ry="6" fill="#2b1d14" />
        <ellipse cx="100" cy="156" rx="32" ry="27" fill={`url(#${id}-suit)`} />
        <path d="M100 132 L92 146 L100 152 L108 146 Z" fill="#f3ead8" />
        {/* the open book */}
        <g transform="rotate(-12 70 160)">
          <path d="M50 150 Q62 146 72 152 L72 176 Q62 170 50 174 Z" fill={C.page} stroke={C.book} strokeWidth="2.5" />
          <path d="M94 150 Q82 146 72 152 L72 176 Q82 170 94 174 Z" fill={C.page} stroke={C.book} strokeWidth="2.5" />
          <path d="M56 156 L68 158 M56 162 L68 164 M78 158 L90 156 M78 164 L90 162" stroke={C.book} strokeWidth="1.4" opacity="0.6" />
        </g>
        {/* finger raised, wagging */}
        <motion.g
          style={{ originX: 0.1, originY: 0.9 }}
          animate={calm ? { rotate: 0 } : p.reacting ? { rotate: [0, -18, 0] } : { rotate: [0, -6, 4, 0] }}
          transition={p.reacting ? { duration: 0.8 } : { duration: 0.9, repeat: Infinity, repeatDelay: 0.6 }}
        >
          <path d="M128 148 Q142 136 142 120" stroke={C.suitLow} strokeWidth="11" strokeLinecap="round" fill="none" />
          <circle cx="142" cy="116" r="8" fill={`url(#${id}-skin)`} />
          <rect x="139" y="98" width="6" height="16" rx="3" fill={`url(#${id}-skin)`} />
        </motion.g>
        <motion.g style={{ originX: 0.5, originY: 0.9 }} animate={{ rotate: (p.look?.x ?? 0) * 7 }} transition={{ type: "spring", stiffness: 160, damping: 16 }}>
          <circle cx="100" cy="100" r="40" fill={`url(#${id}-skin)`} />
          <ellipse cx="60" cy="104" rx="6" ry="9" fill={C.skinLow} />
          <ellipse cx="140" cy="104" rx="6" ry="9" fill={C.skinLow} />
          {/* messy hair */}
          <path d="M58 98 C52 70 70 50 92 52 C90 42 104 38 112 46 C118 38 136 44 134 56 C148 60 150 80 142 96 C138 84 130 78 120 76 C116 84 104 80 100 74 C94 82 80 80 74 76 C66 82 62 90 58 98 Z" fill={C.hair} />
          <path d="M84 56 C90 50 100 48 106 52" stroke={C.hairHi} strokeWidth="3" strokeLinecap="round" fill="none" />
          <motion.path
            d={p.hovered || p.reacting ? "M76 84 Q86 78 94 84" : "M76 88 Q86 83 94 88"}
            animate={{ d: p.hovered || p.reacting ? "M76 84 Q86 78 94 84" : "M76 88 Q86 83 94 88" }}
            stroke={C.hair}
            strokeWidth="4"
            strokeLinecap="round"
            fill="none"
          />
          <motion.path
            d={p.hovered || p.reacting ? "M106 84 Q114 78 124 84" : "M106 88 Q114 83 124 88"}
            animate={{ d: p.hovered || p.reacting ? "M106 84 Q114 78 124 84" : "M106 88 Q114 83 124 88" }}
            stroke={C.hair}
            strokeWidth="4"
            strokeLinecap="round"
            fill="none"
          />
          <Eyes p={p} calm={calm} y={104} x={[85, 115]} rx={10} ry={11} pupil={5} iris="#3f7fd0" gaze="dart" />
          <circle cx="85" cy="104" r="14" fill="none" stroke="#2a1d18" strokeWidth="3" />
          <circle cx="115" cy="104" r="14" fill="none" stroke="#2a1d18" strokeWidth="3" />
          <path d="M99 103 L101 103" stroke="#2a1d18" strokeWidth="3" />
          <motion.path
            d={shut}
            fill="#5a1e1e"
            stroke="#5a1e1e"
            strokeWidth="2"
            strokeLinejoin="round"
            animate={calm ? { d: shut } : { d: p.reacting ? open : [shut, open, shut, open, shut] }}
            transition={calm || p.reacting ? { duration: 0.2 } : { duration: 0.9, repeat: Infinity, repeatDelay: 0.8 }}
          />
        </motion.g>
      </motion.g>
    </Frame>
  );
}
