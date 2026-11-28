/**
 * Small particle moments for the upload flow (DESIGN.md §1 signature, PD-3): the swarm inside the
 * drop zone, the scanning brain and the one-shot burst when a level opens. Canvas 2D, paused when
 * hidden; under reduced motion each draws one still frame (the burst draws nothing).
 */
import { useEffect, useRef } from "react";

import { makeBrain, rng } from "./brain";

const COLORS = {
  cyan: [34, 211, 238],
  amber: [245, 165, 36],
  lime: [163, 230, 53],
  ink: [244, 244, 241],
} as const;
export type Tone = keyof typeof COLORS;

export const rgba = (tone: Tone, a: number) => `rgba(${COLORS[tone].join(", ")}, ${a.toFixed(3)})`;

export function useCanvas(draw: (ctx: CanvasRenderingContext2D, w: number, h: number, t: number) => boolean, reduced: boolean, deps: unknown[]) {
  const ref = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    const canvas = ref.current;
    const ctx = canvas?.getContext("2d");
    if (!canvas || !ctx) return;
    let raf = 0;
    let w = 0;
    let h = 0;
    const start = performance.now();
    const size = () => {
      const dpr = Math.min(2, window.devicePixelRatio || 1);
      const r = canvas.getBoundingClientRect();
      w = r.width;
      h = r.height;
      canvas.width = Math.max(1, Math.round(w * dpr));
      canvas.height = Math.max(1, Math.round(h * dpr));
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    };
    const frame = (now: number) => {
      ctx.clearRect(0, 0, w, h);
      const more = draw(ctx, w, h, (now - start) / 1000);
      raf = more && !reduced && !document.hidden ? requestAnimationFrame(frame) : 0;
    };
    const wake = () => {
      if (!raf && !document.hidden) raf = requestAnimationFrame(frame);
    };
    size();
    const ro = new ResizeObserver(() => {
      size();
      wake();
    });
    ro.observe(canvas);
    document.addEventListener("visibilitychange", wake);
    frame(start + (reduced ? 1500 : 0));
    return () => {
      cancelAnimationFrame(raf);
      ro.disconnect();
      document.removeEventListener("visibilitychange", wake);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps -- `draw` is rebuilt from `deps`
  }, [reduced, ...deps]);
  return ref;
}

/** The drop zone's swarm: a slow ring that gathers when a file hovers and spins while reading. */
export function Swarm({ mode, reduced }: { mode: "idle" | "over" | "busy"; reduced: boolean }) {
  const pts = useRef(
    (() => {
      const r = rng(11);
      return Array.from({ length: 320 }, () => ({ a: r() * Math.PI * 2, rad: 0.55 + r() * 0.45, sp: 0.15 + r() * 0.35, ph: r() }));
    })(),
  );
  const pull = useRef(0);
  const ref = useCanvas(
    (ctx, w, h, t) => {
      const target = mode === "over" ? 1 : mode === "busy" ? 0.6 : 0;
      pull.current += (target - pull.current) * 0.08;
      const R = Math.min(w, h) * 0.42 * (1 - 0.45 * pull.current);
      const spin = mode === "busy" ? 2.4 : 1;
      for (const p of pts.current) {
        const a = p.a + t * p.sp * spin;
        const r = R * p.rad * (1 + 0.04 * Math.sin(t * 2 + p.ph * 6));
        const x = w / 2 + Math.cos(a) * r;
        const y = h / 2 + Math.sin(a) * r * 0.62;
        const alpha = 0.25 + 0.6 * p.ph * (0.6 + 0.4 * pull.current);
        ctx.fillStyle = rgba(mode === "over" ? "lime" : "cyan", alpha);
        ctx.fillRect(x - 1, y - 1, 2, 2);
      }
      return true;
    },
    reduced,
    [mode],
  );
  return <canvas ref={ref} className="pointer-events-none absolute inset-0 h-full w-full" aria-hidden="true" />;
}

/** The brain read top to bottom by a scan line; `progress` (0..1) comes from the parent. */
export function ScanBrain({ progress, reduced }: { progress: number; reduced: boolean }) {
  const pts = useRef(makeBrain(2600, 7));
  const prog = useRef(progress);
  useEffect(() => {
    prog.current = progress; // read by the canvas loop, no re-render needed
  }, [progress]);
  const ref = useCanvas(
    (ctx, w, h, t) => {
      const rotY = 0.9 + (reduced ? 0 : t * 0.25);
      const cy = Math.cos(rotY);
      const sy = Math.sin(rotY);
      const scale = Math.min(w, h) * 0.42;
      const lineY = h * (0.12 + 0.78 * prog.current);
      for (const p of pts.current) {
        const x1 = p.x * cy + p.z * sy;
        const z1 = -p.x * sy + p.z * cy;
        const persp = 3.2 / (3.2 - z1);
        const x = w / 2 + x1 * scale * persp;
        const y = h / 2 - p.y * scale * persp;
        const read = y < lineY;
        const depth = (z1 + 1) / 2;
        ctx.fillStyle = read ? rgba("cyan", 0.35 + 0.6 * depth) : rgba("ink", 0.08 + 0.15 * depth);
        const s = read ? 1.6 + depth : 1.1;
        ctx.fillRect(x - s / 2, y - s / 2, s, s);
      }
      if (prog.current < 1) {
        const g = ctx.createLinearGradient(0, lineY - 14, 0, lineY + 2);
        g.addColorStop(0, rgba("cyan", 0));
        g.addColorStop(1, rgba("cyan", 0.55));
        ctx.fillStyle = g;
        ctx.fillRect(w * 0.1, lineY - 14, w * 0.8, 16);
      }
      return true;
    },
    reduced,
    [],
  );
  return <canvas ref={ref} className="h-full w-full" aria-hidden="true" />;
}

/** One-shot burst when a level opens (nothing under reduced motion). Re-mount with a new key to replay. */
export function Burst({ tone, reduced, seed }: { tone: Tone; reduced: boolean; seed: number }) {
  const parts = useRef(
    (() => {
      const r = rng(seed * 7919 + 13);
      return Array.from({ length: 70 }, () => ({ a: r() * Math.PI * 2, v: 60 + r() * 190, s: 1.5 + r() * 2.5 }));
    })(),
  );
  const ref = useCanvas(
    (ctx, w, h, t) => {
      if (reduced) return false;
      const life = 0.9;
      const k = Math.min(1, t / life);
      const ease = 1 - (1 - k) ** 3;
      for (const p of parts.current) {
        const d = p.v * ease;
        ctx.fillStyle = rgba(tone, (1 - k) * 0.9);
        ctx.fillRect(w / 2 + Math.cos(p.a) * d, h / 2 + Math.sin(p.a) * d * 0.7 + 30 * k * k, p.s, p.s);
      }
      return k < 1;
    },
    reduced,
    [tone],
  );
  return <canvas ref={ref} className="pointer-events-none absolute inset-0 h-full w-full" aria-hidden="true" />;
}
