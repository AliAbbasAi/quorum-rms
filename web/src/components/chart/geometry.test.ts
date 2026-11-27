import { describe, expect, it } from "vitest";

import {
  TimeMap,
  distToLine,
  distToSegment,
  fibPrice,
  hitTest,
  migrate,
  moved,
  reshaped,
  riskNumbers,
  riskTool,
  snapToCandle,
  type Drawing,
} from "./geometry";

const map = new TimeMap([1000, 1900, 2800, 3700], 900); // four 15-minute bars

describe("time map", () => {
  it("maps bar times to their index and back", () => {
    expect(map.toLogical(2800)).toBe(2);
    expect(map.toTime(2)).toBe(2800);
  });

  it("extrapolates right of the last candle (into the future)", () => {
    expect(map.toLogical(3700 + 900 * 5)).toBe(8);
    expect(map.toTime(8)).toBe(3700 + 900 * 5);
  });

  it("extrapolates left of the first candle and rounds to a bar", () => {
    expect(map.toLogical(100)).toBe(-1);
    expect(map.toTime(-2.4)).toBe(1000 - 1800);
    expect(map.toTime(1.4)).toBe(1900);
  });

  it("handles an empty chart", () => {
    expect(new TimeMap([], 900).toLogical(5)).toBeNull();
  });
});

describe("magnet", () => {
  const c = { time: 0, open: 100, high: 110, low: 95, close: 104 };
  it("snaps to the nearest of open, high, low, close", () => {
    expect(snapToCandle(c, 108)).toBe(110);
    expect(snapToCandle(c, 96)).toBe(95);
    expect(snapToCandle(c, 103)).toBe(104);
    expect(snapToCandle(undefined, 103)).toBe(103);
  });
});

describe("tools", () => {
  it("fib levels run from level 1 at the start to 0 at the end", () => {
    const a = { time: 0, price: 200 };
    const b = { time: 1, price: 100 };
    expect(fibPrice(a, b, 0)).toBe(100);
    expect(fibPrice(a, b, 1)).toBe(200);
    expect(fibPrice(a, b, 0.618)).toBeCloseTo(161.8);
  });

  it("a long tool puts the target at 2R above the entry", () => {
    const pts = riskTool({ time: 0, price: 100 }, { time: 9, price: 95 });
    expect(pts[2]).toEqual({ time: 9, price: 110 });
    const n = riskNumbers("long", pts, 50);
    expect(n.rr).toBe(2);
    expect(n.stopPct).toBeCloseTo(5);
    expect(n.qty).toBe(10); // 50 at risk / 5 stop distance
    expect(n.wrongSide).toBe(false);
    expect(riskNumbers("short", pts, 50).wrongSide).toBe(true);
  });

  it("moves and reshapes; long/short handles share the end time", () => {
    const d: Drawing = { id: "1", kind: "long", pts: riskTool({ time: 0, price: 100 }, { time: 9, price: 95 }) };
    expect(moved(d, 10, 1).pts[0]).toEqual({ time: 10, price: 101 });
    const r = reshaped(d, 2, { time: 20, price: 120 });
    expect(r.pts[2]).toEqual({ time: 20, price: 120 });
    expect(r.pts[1]).toEqual({ time: 20, price: 95 });
    expect(r.pts[0]).toEqual({ time: 0, price: 100 });
  });
});

describe("hit testing", () => {
  it("measures distance to segments and lines", () => {
    expect(distToSegment({ x: 5, y: 3 }, { x: 0, y: 0 }, { x: 10, y: 0 })).toBe(3);
    expect(distToSegment({ x: 15, y: 0 }, { x: 0, y: 0 }, { x: 10, y: 0 })).toBe(5);
    expect(distToLine({ x: 15, y: 2 }, { x: 0, y: 0 }, { x: 10, y: 0 }, false)).toBe(2);
    expect(distToLine({ x: -5, y: 0 }, { x: 0, y: 0 }, { x: 10, y: 0 }, true)).toBe(5);
  });

  it("finds handles before the body, and misses empty space", () => {
    const d: Drawing = { id: "t", kind: "trend", pts: [{ time: 0, price: 0 }, { time: 1, price: 1 }] };
    const screen = [{ x: 10, y: 10 }, { x: 110, y: 10 }];
    expect(hitTest(d, { x: 12, y: 11 }, screen, 500, 300)).toEqual({ kind: "handle", index: 0 });
    expect(hitTest(d, { x: 60, y: 13 }, screen, 500, 300)).toEqual({ kind: "body" });
    expect(hitTest(d, { x: 60, y: 40 }, screen, 500, 300)).toBeNull();
    const h: Drawing = { id: "h", kind: "hline", pts: [{ time: 0, price: 1 }] };
    expect(hitTest(h, { x: 400, y: 52 }, [{ x: 10, y: 50 }], 500, 300)).toEqual({ kind: "body" });
  });
});

describe("saved drawings", () => {
  it("reads the old a/b format and the new one, dropping junk", () => {
    const out = migrate([
      { id: "1", kind: "trend", a: { time: 1, price: 2 }, b: { time: 3, price: 4 } },
      { id: "2", kind: "hline", pts: [{ time: 1, price: 5 }] },
      { nope: true },
    ]);
    expect(out).toEqual([
      { id: "1", kind: "trend", pts: [{ time: 1, price: 2 }, { time: 3, price: 4 }] },
      { id: "2", kind: "hline", pts: [{ time: 1, price: 5 }] },
    ]);
    expect(migrate("bad")).toEqual([]);
  });
});
