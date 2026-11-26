import { describe, expect, it } from "vitest";

import type { SimView } from "../api/client";
import { mergeView } from "./TerminalParts";

const candle = (time: number) => ({ time, open: 1, high: 1, low: 1, close: 1 });
const view = (first: number, times: number[]) => ({ first_index: first, candles: times.map(candle) }) as unknown as SimView;

describe("mergeView", () => {
  it("keeps candles already on screen and appends the new ones", () => {
    const merged = mergeView(view(0, [1, 2, 3]), view(3, [4]));
    expect(merged.candles.map((c) => c.time)).toEqual([1, 2, 3, 4]);
    expect(merged.first_index).toBe(0);
  });

  it("replaces from the server's index when it resends", () => {
    const merged = mergeView(view(0, [1, 2, 3]), view(2, [3, 4]));
    expect(merged.candles.map((c) => c.time)).toEqual([1, 2, 3, 4]);
  });

  it("takes a full view as is", () => {
    expect(mergeView(view(0, [1, 2]), view(0, [9])).candles.map((c) => c.time)).toEqual([9]);
  });
});

describe("mergeTail (backtest candles)", () => {
  const c = (time: number, close = 1) => ({ time, open: 1, high: 1, low: 1, close, volume: 0 });
  it("replaces the forming candle and appends new ones", async () => {
    const { mergeTail } = await import("../screens/Replay");
    const merged = mergeTail([c(0), c(60), c(120, 1)], [c(120, 2), c(180)], 60);
    expect(merged?.map((k) => [k.time, k.close])).toEqual([[0, 1], [60, 1], [120, 2], [180, 1]]);
  });
  it("asks for a reload when a jump left a gap", async () => {
    const { mergeTail } = await import("../screens/Replay");
    expect(mergeTail([c(0), c(60)], [c(600)], 60)).toBeNull();
  });
});
