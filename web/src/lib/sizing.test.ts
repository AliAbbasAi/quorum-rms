import { describe, expect, it } from "vitest";

import { entryType, notionalAt, rewardRisk, riskCash, sizeFromRisk, sliderPct } from "./sizing";

describe("sizing by risk", () => {
  it("risks 1% of a 10,000 wallet = 100", () => {
    expect(riskCash(10_000, 1, "%")).toBe(100);
    expect(riskCash(10_000, 250, "$")).toBe(250);
    expect(riskCash(10_000, 0, "%")).toBeNull();
    expect(riskCash(0, 1, "%")).toBeNull();
  });

  it("sizes so the stop loses exactly the cash at risk", () => {
    const s = sizeFromRisk(2000, 1980, 100); // 20 away
    expect(s?.qty).toBe(5);
    expect(s?.notional).toBe(10_000);
    expect(sizeFromRisk(2000, 2020, 100)?.qty).toBe(5); // short side: same distance
    expect(sizeFromRisk(2000, 2000, 100)).toBeNull();
  });

  it("reward to risk", () => {
    expect(rewardRisk(100, 95, 110)).toBe(2);
    expect(rewardRisk(100, 105, 90)).toBe(2); // short
    expect(rewardRisk(100, 95, 90)).toBeNull(); // target on the stop's side
    expect(rewardRisk(100, null, 110)).toBeNull();
  });

  it("picks the order type that enters at a level", () => {
    expect(entryType("long", 100, 100.02)).toBe("market");
    expect(entryType("long", 95, 100)).toBe("limit");
    expect(entryType("long", 105, 100)).toBe("stop_market");
    expect(entryType("short", 105, 100)).toBe("limit");
    expect(entryType("short", 95, 100)).toBe("stop_market");
  });

  it("maps the slider", () => {
    expect(sliderPct(500, 1000)).toBe(50);
    expect(sliderPct(5000, 1000)).toBe(100);
    expect(notionalAt(25, 1000)).toBe(250);
  });
});
