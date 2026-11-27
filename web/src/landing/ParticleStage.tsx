/**
 * The landing moment (DESIGN.md §2.1, §6): a particle brain that bursts across the screen as you
 * scroll and gathers into the outlines of the two doors. Canvas 2D, no dependency. Driven by a
 * progress ref (0 = brain, 1 = doors) so scrolling never re-renders React. Pauses off-screen and
 * when the tab is hidden; under reduced motion it draws one still frame.
 */
import { useEffect, useRef, type RefObject } from "react";

import { makeBrain, onOutline, smooth } from "./brain";

interface Props {
  progress: RefObject<number>;
  doors: RefObject<(HTMLElement | null)[]>;
  reduced: boolean;
}

const LEVELS = 16;
const CYAN = Array.from({ length: LEVELS }, (_, i) => `rgba(34, 211, 238, ${((i + 1) / LEVELS).toFixed(3)})`);
const WHITE = Array.from({ length: LEVELS }, (_, i) => `rgba(244, 244, 241, ${((i + 1) / LEVELS).toFixed(3)})`);
const TRAIL = "rgba(7, 8, 10, 0.38)";
const CAMERA = 3.2;

export function ParticleStage({ progress, doors, reduced }: Props) {
  const ref = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    const canvas = ref.current;
    const ctx = canvas?.getContext("2d");
    if (!canvas || !ctx) return;
    const small = window.matchMedia("(max-width: 768px)").matches;
    const pts = makeBrain(small ? 1600 : 5200);
    let w = 0;
    let h = 0;
    let raf = 0;
    let visible = true;
    let mx = 0;
    let my = 0;
    let tx = 0;
    let ty = 0;
    const start = performance.now();

    const resize = () => {
      const dpr = Math.min(2, window.devicePixelRatio || 1);
      const r = canvas.getBoundingClientRect();
      w = r.width;
      h = r.height;
      canvas.width = Math.max(1, Math.round(w * dpr));
      canvas.height = Math.max(1, Math.round(h * dpr));
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      if (reduced) draw(start + 4000);
    };

    const draw = (now: number) => {
      const t = (now - start) / 1000;
      const p = reduced ? 0 : (progress.current ?? 0);
      tx += (mx - tx) * 0.05;
      ty += (my - ty) * 0.05;
      const rotY = 0.9 + (reduced ? 0 : t * 0.16) + tx * 0.7;
      const rotX = -0.2 + ty * 0.35;
      const cyr = Math.cos(rotY);
      const syr = Math.sin(rotY);
      const cxr = Math.cos(rotX);
      const sxr = Math.sin(rotX);
      const wide = w >= 900;
      const breathe = reduced ? 1 : 1 + 0.015 * Math.sin(t * 1.4);
      const centerX = wide ? w * 0.68 : w * 0.5;
      const centerY = h * (wide ? 0.5 : 0.27); // phones: the brain above the headline
      const scale = Math.min(w, h) * (wide ? 0.44 : 0.52) * breathe;
      const reach = Math.hypot(w, h) * 0.55;
      const cr = canvas.getBoundingClientRect();
      const rects = (doors.current ?? []).map((el) => {
        if (!el) return null;
        const b = el.getBoundingClientRect();
        return { x: b.left - cr.left, y: b.top - cr.top, w: b.width, h: b.height };
      });

      if (reduced || p <= 0.001) ctx.clearRect(0, 0, w, h);
      else {
        ctx.fillStyle = TRAIL;
        ctx.fillRect(0, 0, w, h);
      }
      for (const pt of pts) {
        // rotate the brain, then perspective-project it
        const x1 = pt.x * cyr + pt.z * syr;
        const z1 = -pt.x * syr + pt.z * cyr;
        const y1 = pt.y * cxr - z1 * sxr;
        const z2 = pt.y * sxr + z1 * cxr;
        const persp = CAMERA / (CAMERA - z2);
        const bx = centerX + x1 * scale * persp;
        const by = centerY - y1 * scale * persp;
        const depth = Math.min(1, Math.max(0, (z2 + 1) / 2));

        // brain -> burst -> door outlines, each particle a little out of step
        const lag = pt.phase * 0.12;
        const tb = smooth(0.1 + lag, 0.45 + lag, p);
        const td = smooth(0.5 + lag * 0.8, 0.86 + lag * 0.5, p);
        // the burst fills the whole screen, from its centre
        let X = bx + (w / 2 + Math.cos(pt.angle) * pt.reach * reach - bx) * tb;
        let Y = by + (h / 2 + Math.sin(pt.angle) * pt.reach * reach * 0.62 - by) * tb;
        const r = rects[pt.door];
        if (td > 0 && r) {
          const [ox, oy] = onOutline(pt.along, r.x, r.y, r.w, r.h);
          X += (ox - X) * td;
          Y += (oy - Y) * td;
        }

        let a = (0.3 + 0.7 * depth) * (1 - 0.25 * tb * (1 - td));
        if (pt.spark && !reduced) a *= 0.55 + 0.45 * Math.sin(t * 3 + pt.phase * 6.283);
        const size = (1.1 + 1.5 * depth) * (1 - 0.2 * tb * (1 - td));
        const level = Math.max(0, Math.min(LEVELS - 1, Math.round(a * (LEVELS - 1))));
        ctx.fillStyle = pt.spark ? (WHITE[level] as string) : (CYAN[level] as string);
        ctx.fillRect(X - size / 2, Y - size / 2, size, size);
      }
    };

    const frame = (now: number) => {
      raf = 0;
      draw(now);
      schedule();
    };
    const schedule = () => {
      if (!raf && visible && !document.hidden && !reduced) raf = requestAnimationFrame(frame);
    };
    const onMove = (e: PointerEvent) => {
      mx = e.clientX / window.innerWidth - 0.5;
      my = e.clientY / window.innerHeight - 0.5;
    };
    const io = new IntersectionObserver(([entry]) => {
      visible = Boolean(entry?.isIntersecting);
      schedule();
    });
    const ro = new ResizeObserver(resize);
    resize();
    io.observe(canvas);
    ro.observe(canvas);
    window.addEventListener("pointermove", onMove, { passive: true });
    document.addEventListener("visibilitychange", schedule);
    schedule();
    return () => {
      cancelAnimationFrame(raf);
      io.disconnect();
      ro.disconnect();
      window.removeEventListener("pointermove", onMove);
      document.removeEventListener("visibilitychange", schedule);
    };
  }, [doors, progress, reduced]);

  return <canvas ref={ref} className="absolute inset-0 h-full w-full" aria-hidden="true" />;
}
