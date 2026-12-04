/**
 * A persona as a refined animated emblem (B+, D-045, DESIGN.md §3): a thin ring in the persona's own
 * colour and a mark whose motion is the habit. Presentation only. Reduced motion shows the still.
 */
import { useReducedMotion } from "motion/react";
import type { ReactNode } from "react";

export const PERSONA_COLOR: Record<string, string> = {
  revenge_trader: "#e0584d",
  hopium_holder: "#a594f9",
  hyper_scalper: "#e8c547",
  momentum_chaser: "#4fbf7a",
  hesitant_perfectionist: "#c9ced8",
  post_drawdown_cautious: "#7f8aa3",
  narrative_maxi: "#d9a16b",
  stable_professional: "#6cc3b4",
};

const loop = { repeatCount: "indefinite" } as const;

function glyph(key: string, c: string, still: boolean): ReactNode {
  const A = (p: Record<string, string>) => (still ? null : <animate {...loop} {...p} />);
  switch (key) {
    case "revenge_trader":
      return (
        <>
          <path d="M24 66 L44 46 L54 56 L72 34" fill="none" stroke={c} strokeWidth={4} strokeLinecap="round" strokeLinejoin="round" pathLength={100} strokeDasharray={still ? undefined : 100}>
            {A({ attributeName: "stroke-dashoffset", values: "100;0;0;100", keyTimes: "0;.35;.8;1", dur: "2.6s" })}
          </path>
          <path d="M62 32 L74 32 L74 44" fill="none" stroke={c} strokeWidth={4} strokeLinecap="round" strokeLinejoin="round" />
        </>
      );
    case "hopium_holder":
      return (
        <>
          <path d="M22 72 C40 70 52 58 76 30" fill="none" stroke={c} strokeWidth={3} strokeLinecap="round" strokeOpacity={0.5} />
          <circle cx={58} cy={42} r={6} fill={c}>
            {A({ attributeName: "cy", values: "56;34;56", dur: "3.4s" })}
          </circle>
          <circle cx={58} cy={64} r={2.5} fill={c} opacity={0.6}>
            {A({ attributeName: "cy", values: "60;80", dur: "1.7s" })}
            {A({ attributeName: "opacity", values: ".7;0", dur: "1.7s" })}
          </circle>
        </>
      );
    case "hyper_scalper":
      return [26, 34, 42, 50, 58, 66, 74].map((x, i) => {
        const dur = `${(0.5 + i * 0.07).toFixed(2)}s`;
        return (
          <rect key={x} x={x - 2} y={34 + (i % 3) * 4} width={4} height={32 - (i % 3) * 8} rx={2} fill={c}>
            {A({ attributeName: "height", values: "10;32;14;28;10", dur })}
            {A({ attributeName: "y", values: "45;34;43;36;45", dur })}
          </rect>
        );
      });
    case "momentum_chaser":
      return (
        <>
          <path d="M22 62 L72 38" fill="none" stroke={c} strokeWidth={3} strokeLinecap="round" strokeOpacity={0.45} />
          <path d="M66 32 L78 36 L72 47" fill="none" stroke={c} strokeWidth={3.5} strokeLinecap="round" strokeLinejoin="round" />
          <circle cx={44} cy={52} r={5.5} fill={c}>
            {A({ attributeName: "cx", values: "30;56;30", dur: "2.4s" })}
            {A({ attributeName: "cy", values: "58;46;58", dur: "2.4s" })}
          </circle>
        </>
      );
    case "hesitant_perfectionist":
      return (
        <>
          <path d="M70 26 V74" stroke={c} strokeWidth={2.5} strokeDasharray="3 4" />
          <circle cx={50} cy={50} r={7} fill="none" stroke={c} strokeWidth={3}>
            {A({ attributeName: "cx", values: "30;58;58;30", keyTimes: "0;.45;.6;1", dur: "3.2s" })}
          </circle>
        </>
      );
    case "post_drawdown_cautious":
      return (
        <path d="M50 24 L72 32 V50 C72 64 62 72 50 77 C38 72 28 64 28 50 V32 Z" fill="none" stroke={c} strokeWidth={3} strokeLinejoin="round">
          {still ? null : <animateTransform attributeName="transform" type="scale" values="1;.9;1" additive="sum" dur="3.6s" repeatCount="indefinite" />}
        </path>
      );
    case "narrative_maxi":
      return (
        <>
          <circle cx={50} cy={50} r={6} fill={c} />
          <g>
            <ellipse cx={50} cy={50} rx={28} ry={11} fill="none" stroke={c} strokeWidth={2.5} strokeOpacity={0.7} />
            <circle cx={78} cy={50} r={3.5} fill={c} />
            {still ? null : <animateTransform attributeName="transform" type="rotate" from="0 50 50" to="360 50 50" dur="6s" repeatCount="indefinite" />}
          </g>
        </>
      );
    default:
      return (
        <path d="M20 50 C30 38 40 38 50 50 S70 62 80 50" fill="none" stroke={c} strokeWidth={3.5} strokeLinecap="round" pathLength={100} strokeDasharray={still ? undefined : 100}>
          {A({ attributeName: "stroke-dashoffset", values: "100;0", dur: "4s" })}
        </path>
      );
  }
}

export function PersonaMark({ persona, size = 48, still }: { persona: string; size?: number; still?: boolean }) {
  const reduce = Boolean(useReducedMotion());
  const c = PERSONA_COLOR[persona] ?? PERSONA_COLOR.stable_professional!;
  return (
    <svg width={size} height={size} viewBox="0 0 100 100" aria-hidden="true" className="shrink-0">
      <circle cx={50} cy={50} r={46} fill={c} fillOpacity={0.06} stroke={c} strokeOpacity={0.35} strokeWidth={1.5} />
      {glyph(persona, c, still ?? reduce)}
    </svg>
  );
}
