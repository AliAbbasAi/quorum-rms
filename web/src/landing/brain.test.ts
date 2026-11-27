import { describe, expect, it } from "vitest";

import { makeBrain, onOutline, rng, smooth } from "./brain";

describe("particle brain", () => {
  it("is seeded: same seed, same brain", () => {
    expect(makeBrain(200, 3)).toEqual(makeBrain(200, 3));
    expect(makeBrain(200, 3)).not.toEqual(makeBrain(200, 4));
  });

  it("stays inside the unit box and splits evenly between the doors", () => {
    const pts = makeBrain(4000);
    for (const p of pts) {
      expect(Math.abs(p.x)).toBeLessThan(1.1);
      expect(Math.abs(p.y)).toBeLessThan(1.1);
      expect(Math.abs(p.z)).toBeLessThan(1.1);
    }
    expect(pts.filter((p) => p.door === 0).length).toBe(2000);
  });

  it("keeps a visible gap between the hemispheres on top", () => {
    // only the few interior points may sit on the midline
    const top = makeBrain(4000).filter((p) => p.y > 0.45);
    const midline = top.filter((p) => Math.abs(p.x) < 0.03);
    expect(midline.length / top.length).toBeLessThan(0.03);
  });

  it("walks a rectangle's outline", () => {
    const at = (u: number) => onOutline(u, 10, 20, 100, 50);
    const close = ([x, y]: [number, number], [ex, ey]: [number, number]) => {
      expect(x).toBeCloseTo(ex, 6);
      expect(y).toBeCloseTo(ey, 6);
    };
    close(at(0), [10, 20]);
    close(at(50 / 300), [60, 20]); // along the top edge
    close(at(125 / 300), [110, 45]); // down the right edge
    close(at(200 / 300), [60, 70]); // back along the bottom
    close(at(1), [10, 20]);
  });

  it("smooth ramps from 0 to 1", () => {
    expect(smooth(0.2, 0.4, 0.1)).toBe(0);
    expect(smooth(0.2, 0.4, 0.5)).toBe(1);
    expect(smooth(0.2, 0.4, 0.3)).toBeCloseTo(0.5);
    const r = rng(1);
    expect(r()).toBeGreaterThanOrEqual(0);
  });
});
