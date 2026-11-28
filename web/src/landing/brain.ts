/**
 * Procedural brain made of particles (DESIGN.md §6): two folded hemispheres with a midline gap,
 * a striped cerebellum and a short stem. Seeded, so every visit draws the same brain.
 * Coordinates: x = left/right, y = up, z = front; roughly within [-1, 1].
 */

export interface Particle {
  x: number;
  y: number;
  z: number;
  spark: boolean; // a brighter point that twinkles
  phase: number; // twinkle phase and burst stagger, 0..1
  angle: number; // burst direction (radians, screen plane)
  reach: number; // burst distance factor, 0.55..1.45
  door: 0 | 1; // which door outline it joins
  along: number; // position along that outline, 0..1
}

/** Small seeded PRNG (mulberry32). */
export function rng(seed: number): () => number {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

function gauss(r: () => number): number {
  const u = Math.max(r(), 1e-9);
  return Math.sqrt(-2 * Math.log(u)) * Math.cos(2 * Math.PI * r());
}

function unit(r: () => number): [number, number, number] {
  const x = gauss(r), y = gauss(r), z = gauss(r);
  const n = Math.hypot(x, y, z) || 1;
  return [x / n, y / n, z / n];
}

function ripple(theta: number, phi: number): number {
  return Math.sin(9 * theta + 3 * Math.sin(4 * phi)) * Math.sin(7 * phi + 2 * theta);
}

function cortex(r: () => number): [number, number, number] {
  const side = r() < 0.5 ? -1 : 1;
  // gyri: folds as a radial ripple; particles gather on the ridges so the folds read
  let dx = 0, dy = 0, dz = 0, theta = 0, phi = 0;
  for (let tries = 0; tries < 6; tries++) {
    [dx, dy, dz] = unit(r);
    theta = Math.atan2(dz, dx);
    phi = Math.acos(Math.max(-1, Math.min(1, dy)));
    if (r() < 0.35 + 0.65 * (0.5 + 0.5 * ripple(theta, phi))) break;
  }
  const fold = 1 + 0.1 * ripple(theta, phi);
  let x = side * 0.36 + dx * 0.42 * fold;
  let y = dy * 0.6 * fold;
  const z = dz * 0.86 * fold;
  // medial wall: keep a visible gap between the hemispheres
  if (side * x < 0.035) x = side * (0.035 + r() * 0.02);
  // flatter underside, temporal lobes a little lower at the sides
  if (y < -0.3) y = -0.3 + (y + 0.3) * 0.45 - 0.05 * Math.abs(dx);
  return [x, y + 0.08, z];
}

function cerebellum(r: () => number): [number, number, number] {
  const [dx, dy, dz] = unit(r);
  const y = -0.4 + dy * 0.2;
  const stripe = 0.012 * Math.sin(70 * y);
  return [dx * 0.44, y + stripe, -0.55 + dz * 0.26];
}

function stem(r: () => number): [number, number, number] {
  const t = r();
  const a = r() * 2 * Math.PI;
  return [Math.cos(a) * 0.09, -0.45 - t * 0.45, -0.32 + Math.sin(a) * 0.09 - t * 0.05];
}

function interior(r: () => number): [number, number, number] {
  const [dx, dy, dz] = unit(r);
  const k = Math.cbrt(r()) * 0.7;
  return [dx * 0.75 * k, dy * 0.55 * k + 0.05, dz * 0.8 * k];
}

export function makeBrain(count: number, seed = 7): Particle[] {
  const r = rng(seed);
  const out: Particle[] = [];
  for (let i = 0; i < count; i++) {
    const roll = r();
    const [x, y, z] = roll < 0.8 ? cortex(r) : roll < 0.9 ? cerebellum(r) : roll < 0.93 ? stem(r) : interior(r);
    out.push({
      x,
      y,
      z,
      spark: r() < 0.07,
      phase: r(),
      angle: r() * 2 * Math.PI,
      reach: 0.55 + r() * 0.9,
      door: i % 2 === 0 ? 0 : 1,
      along: r(),
    });
  }
  return out;
}

/** A point on the outline of a rounded rectangle, `u` in [0, 1) going around it. */
export function onOutline(u: number, x: number, y: number, w: number, h: number): [number, number] {
  const per = 2 * (w + h);
  let d = (((u % 1) + 1) % 1) * per;
  if (d < w) return [x + d, y];
  d -= w;
  if (d < h) return [x + w, y + d];
  d -= h;
  if (d < w) return [x + w - d, y + h];
  d -= w;
  return [x, y + h - d];
}

/** Smooth 0..1 ramp between edges a and b. */
export function smooth(a: number, b: number, x: number): number {
  const t = Math.min(1, Math.max(0, (x - a) / (b - a)));
  return t * t * (3 - 2 * t);
}
