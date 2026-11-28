/**
 * Quo, the mascot (DESIGN.md §4): a small creature made of the product's particles. A soft
 * rounded body, two eyes that blink, and one spark that orbits its head. Drawn from scratch,
 * no likeness to any existing mascot.
 *
 * idle: breathes and bobs · jump: squash, leap, land · burst: flies apart and gathers again.
 * Under reduced motion it draws one still frame.
 */
import { useRef } from "react";

import { rng } from "../landing/brain";
import { rgba, useCanvas, type Tone } from "../landing/particles";

export type QuoMood = "idle" | "jump" | "burst";

interface Pt {
  x: number;
  y: number;
  s: number;
  a: number; // burst direction
  v: number; // burst speed
}

function body(n: number, seed: number): Pt[] {
  const r = rng(seed);
  const out: Pt[] = [];
  // a third of the points trace the outline so the silhouette reads at small sizes
  for (let i = 0; i < Math.round(n * 0.32); i++) {
    const t = r() * Math.PI * 2;
    const y = Math.sin(t) * 0.98;
    if (y > 0.86) continue;
    const x = Math.cos(t) * 0.98 * (0.86 + 0.14 * y);
    out.push({
      x,
      y,
      s: 1.2 + r() * 0.9,
      a: t + (r() - 0.5) * 0.4,
      v: 1 + r() * 1.2,
    });
  }
  while (out.length < n) {
    const x = r() * 2 - 1;
    const y = r() * 2 - 1;
    // a rounded droplet: wider at the bottom, a little flat under it
    const w = 0.86 + 0.14 * y;
    if ((x / w) ** 2 + y ** 2 > 1 || y > 0.86) continue;
    // leave the eyes empty so they read as eyes
    if ((x - 0.34) ** 2 + (y + 0.08) ** 2 < 0.03 || (x + 0.34) ** 2 + (y + 0.08) ** 2 < 0.03) continue;
    out.push({
      x,
      y,
      s: 1 + r() * 1.4,
      a: Math.atan2(y, x) + (r() - 0.5) * 0.8,
      v: 0.8 + r() * 1.6,
    });
  }
  return out;
}

export function Quo({
  size = 96,
  mood = "idle",
  tone = "cyan",
  reduced,
  label,
}: {
  size?: number;
  mood?: QuoMood;
  tone?: Tone;
  reduced: boolean;
  label?: string;
}) {
  const pts = useRef(body(size > 120 ? 520 : 300, 31));
  const ref = useCanvas(
    (ctx, w, h, t) => {
      const R = Math.min(w, h) * 0.32;
      const cx = w / 2;
      let cy = h * 0.6;
      let sx = 1;
      let sy = 1;
      let spread = 0;
      const breathe = 1 + 0.025 * Math.sin(t * 2.2);
      cy += Math.sin(t * 1.6) * R * 0.04;
      if (mood === "jump") {
        const k = t % 1.1;
        if (k < 0.15) {
          sy = 1 - 0.18 * Math.sin((k / 0.15) * Math.PI); // crouch
          sx = 1 + 0.12 * Math.sin((k / 0.15) * Math.PI);
        } else if (k < 0.75) {
          const u = (k - 0.15) / 0.6;
          cy -= Math.sin(u * Math.PI) * R * 0.42;
          sy = 1 + 0.1 * Math.sin(u * Math.PI);
          sx = 1 - 0.06 * Math.sin(u * Math.PI);
        } else if (k < 0.9) {
          const u = (k - 0.75) / 0.15;
          sy = 1 - 0.12 * Math.sin(u * Math.PI); // land
          sx = 1 + 0.08 * Math.sin(u * Math.PI);
        }
      } else if (mood === "burst") {
        const k = Math.min(1, t / 1.2);
        spread = k < 0.4 ? 1 - (1 - k / 0.4) ** 3 : 1 - ((k - 0.4) / 0.6) ** 2 * (3 - 2 * ((k - 0.4) / 0.6));
      }
      const blink = t % 3.7 > 3.55;
      for (const p of pts.current) {
        const bx = p.x * R * sx * breathe;
        const by = p.y * R * sy * breathe;
        const x = cx + bx + Math.cos(p.a) * p.v * R * spread;
        const y = cy + by + Math.sin(p.a) * p.v * R * spread;
        // brighter toward a core just above the middle, twinkling a little
        const core = 1 - Math.min(1, Math.hypot(p.x, p.y + 0.25) / 1.1);
        const shade = 0.28 + 0.62 * core * (0.75 + 0.25 * Math.sin(t * 3 + p.s * 4));
        ctx.fillStyle = rgba(tone, shade);
        ctx.fillRect(x - p.s / 2, y - p.s / 2, p.s, p.s);
      }
      // eyes
      if (spread < 0.3) {
        for (const ex of [-0.34, 0.34]) {
          const x = cx + ex * R * sx;
          const y = cy - 0.08 * R * sy;
          const ew = R * 0.11;
          const eh = blink ? R * 0.02 : R * 0.16;
          ctx.fillStyle = rgba("ink", 0.95);
          ctx.beginPath();
          ctx.ellipse(x, y, ew / 2, eh / 2, 0, 0, Math.PI * 2);
          ctx.fill();
        }
      }
      // the spark that orbits its head
      const oa = t * 2.4;
      for (let i = 0; i < 6; i++) {
        const a = oa - i * 0.16;
        const x = cx + Math.cos(a) * R * 0.95;
        const y = cy - R * 1.05 + Math.sin(a) * R * 0.22;
        const s = 2.6 - i * 0.35;
        ctx.fillStyle = rgba(tone === "cyan" ? "lime" : "cyan", 0.9 - i * 0.14);
        ctx.fillRect(x - s / 2, y - s / 2, s, s);
      }
      return true;
    },
    reduced,
    [mood, tone],
  );
  return (
    <canvas
      ref={ref}
      style={{ width: size, height: size }}
      className="shrink-0"
      role={label ? "img" : undefined}
      aria-label={label}
      aria-hidden={label ? undefined : true}
    />
  );
}
