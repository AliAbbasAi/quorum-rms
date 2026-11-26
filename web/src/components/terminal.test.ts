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
