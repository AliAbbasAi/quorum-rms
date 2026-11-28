/**
 * A persona as a small particle character (DESIGN.md §4, PD-5): the same particle language as Quo,
 * with a motion that is the persona's habit (lib/personas.ts). One still frame under reduced motion.
 */
import { useReducedMotion } from "motion/react";
import { useRef } from "react";

import { rng } from "../landing/brain";
import { rgba, useCanvas } from "../landing/particles";
import { PERSONA_BY_KEY, type PersonaKey } from "../lib/personas";

interface Pt {
  x: number;
  y: number;
  s: number;
  ph: number;
}

const SEEDS: Record<PersonaKey, number> = {
  revenge_trader: 3,
  hopium_holder: 5,
  hyper_scalper: 7,
  momentum_chaser: 11,
  hesitant_perfectionist: 13,
  post_drawdown_cautious: 17,
  narrative_maxi: 19,
  stable_professional: 23,
};

function blob(key: PersonaKey, n: number): Pt[] {
  const r = rng(SEEDS[key]);
  if (key === "stable_professional") {
    // neat concentric rings: the orderly one
    const out: Pt[] = [];
    for (const [rad, k] of [
      [0.22, 9],
      [0.5, 20],
      [0.78, 30],
      [0.97, 40],
    ] as const) {
      for (let i = 0; i < k; i++) {
        const a = (i / k) * Math.PI * 2;
        out.push({ x: Math.cos(a) * rad, y: Math.sin(a) * rad, s: 2, ph: i / k });
      }
    }
    return out;
  }
  const out: Pt[] = [];
  // a traced outline, like Quo's, so the silhouette reads at small sizes
  for (let i = 0; i < Math.round(n * 0.3); i++) {
    const a = r() * Math.PI * 2;
    out.push({ x: Math.cos(a) * 0.97, y: Math.sin(a) * 0.97, s: 1.2 + r() * 0.8, ph: r() });
  }
  while (out.length < n) {
    const x = r() * 2 - 1;
    const y = r() * 2 - 1;
    if (x * x + y * y > 1) continue;
    out.push({ x, y, s: 1 + r() * 1.4, ph: r() });
  }
  return out;
}

export function PersonaAvatar({ persona, size = 48 }: { persona: string; size?: number }) {
  const meta = PERSONA_BY_KEY[persona];
  const key = (meta?.key ?? "stable_professional") as PersonaKey;
  const tone = meta?.tone ?? "cyan";
  const reduced = Boolean(useReducedMotion());
  const pts = useRef(blob(key, size > 80 ? 220 : 150));
  const ref = useCanvas(
    (ctx, w, h, t) => {
      const R = Math.min(w, h) * 0.3;
      let cx = w / 2;
      let cy = h / 2;
      let scale = 1 + 0.03 * Math.sin(t * 2);
      let alpha = 1;
      let jitter = 0;
      let eyeDx = 0;
      if (key === "revenge_trader") {
        const k = t % 2.2;
        if (k < 0.6) scale *= 1 - 0.15 * Math.sin((k / 0.6) * Math.PI * 0.5);
        else if (k < 0.9) {
          const u = (k - 0.6) / 0.3;
          scale *= 0.85 + 0.35 * u;
          cx += R * 0.35 * u;
          jitter = 1.2;
        } else if (k < 1.4) {
          const u = (k - 0.9) / 0.5;
          scale *= 1.2 - 0.2 * u;
          cx += R * 0.35 * (1 - u);
        }
      } else if (key === "hopium_holder") {
        cy -= R * 0.15 + Math.sin(t * 1.2) * R * 0.08;
      } else if (key === "hyper_scalper") {
        jitter = 1.4;
        cx += Math.sin(t * 17) * R * 0.08;
      } else if (key === "momentum_chaser") {
        const u = (t * 0.35) % 1;
        cx = w * (0.25 + 0.4 * u);
        const lead = w * (0.25 + 0.4 * u) + R * 1.1;
        ctx.fillStyle = rgba("ink", 0.9);
        ctx.fillRect(lead - 1.5, cy - R * 0.6 - 1.5, 3, 3);
        for (let i = 1; i < 6; i++) {
          ctx.fillStyle = rgba(tone, 0.25 - i * 0.04);
          ctx.fillRect(cx - R - i * 4, cy + ((i * 7) % 5) - 2, 2, 2);
        }
        eyeDx = 0.12;
      } else if (key === "hesitant_perfectionist") {
        const lineX = w * 0.86;
        ctx.fillStyle = rgba("ink", 0.18);
        ctx.fillRect(lineX, h * 0.2, 1, h * 0.6);
        cx = w * 0.42 + Math.sin(t * 1.4) * R * 0.45; // approaches, never crosses
        eyeDx = 0.12;
      } else if (key === "post_drawdown_cautious") {
        scale *= 0.78 - (Math.sin(t * 0.9) > 0.85 ? 0.08 : 0);
        cy += R * 0.35;
        alpha = 0.75;
      }
      const cos = Math.cos(t * 0.4);
      const sin = Math.sin(t * 0.4);
      for (const p of pts.current) {
        let x = p.x;
        let y = p.y;
        if (key === "stable_professional") {
          x = p.x * cos - p.y * sin; // the rings turn slowly and evenly
          y = p.x * sin + p.y * cos;
        }
        let px = cx + x * R * scale + (jitter ? Math.sin(t * 40 + p.ph * 50) * jitter : 0);
        let py = cy + y * R * scale + (jitter ? Math.cos(t * 37 + p.ph * 40) * jitter : 0);
        let a = (0.45 + 0.5 * (1 - Math.hypot(x, y + 0.2) / 1.2)) * alpha;
        if (key === "hopium_holder" && p.ph < 0.22) {
          const fall = (t * 0.5 + p.ph * 4) % 1; // the losers it holds, dripping away
          py += fall * R * 1.4;
          px += Math.sin(p.ph * 30) * 2;
          a *= 1 - fall;
        }
        ctx.fillStyle = rgba(tone, Math.max(0, a));
        ctx.fillRect(px - p.s / 2, py - p.s / 2, p.s, p.s);
      }
      if (key === "narrative_maxi") {
        for (let i = 0; i < 14; i++) {
          const ang = t * 1.1 + (i / 14) * Math.PI * 2;
          const x = cx + Math.cos(ang) * R * 1.45;
          const y = cy + Math.sin(ang) * R * 0.5;
          ctx.fillStyle = rgba("ink", Math.sin(ang) > 0 ? 0.7 : 0.25);
          ctx.fillRect(x - 1, y - 1, 2, 2);
        }
      }
      const blink = t % 4.1 > 3.95;
      for (const ex of [-0.32, 0.32]) {
        ctx.fillStyle = rgba("ink", 0.95 * alpha);
        ctx.beginPath();
        ctx.ellipse(cx + (ex + eyeDx) * R * scale, cy - 0.1 * R * scale, R * 0.08, blink ? R * 0.02 : R * 0.12, 0, 0, Math.PI * 2);
        ctx.fill();
      }
      return true;
    },
    reduced,
    [key],
  );
  return <canvas ref={ref} style={{ width: size, height: size }} className="shrink-0" aria-hidden="true" />;
}
