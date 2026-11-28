/// <reference types="vite/client" />
import { describe, expect, it } from "vitest";

import { guessMapping } from "../screens/Upload";
import { formatValue, minutes, money } from "./format";
import { match } from "./router";

describe("formatValue", () => {
  it.each([
    [0.571, "share", "57.1%"],
    [0.236, "difference of shares", "+23.6 pts"],
    [-0.05, "difference of shares", "-5.0 pts"],
    [1.856, "coefficient of variation", "1.86×"],
    [3.387, "% from peak", "3.4%"],
    [-2.206, "USDT per trade", "-2.21 USDT"],
    [0.289, "R per trade", "+0.29 R"],
    [7, "trades", "7"],
    [0.229, "probability", "22.9%"],
    // regressions from the design audit (Ali's report showed "0.5%" and "-0.05 CHANGE")
    [0.478, "ratio (% of notional)", "0.48×"],
    [1.699, "ratio (R)", "1.70×"],
    [-0.0548, "change in rolling-20 expectancy (USDT per trade) per trade", "-0.055 USDT / trade"],
    [0.0012, "change in rolling-20 expectancy (R per trade) per trade", "+0.001 R / trade"],
    [0.278, "x equity", "0.28×"],
    [25, "milliseconds", "25 ms"],
    [58.891, "USDT", "$58.89"],
    [-261.5, "USDT", "−$261.50"],
    [11500, "milliseconds", "11.5 s"],
  ])("%s %s -> %s", (v, unit, out) => {
    expect(formatValue(v, unit)).toBe(out);
  });

  it("formats money and durations", () => {
    expect(money(-57.12)).toBe("−$57.12");
    expect(minutes(45)).toBe("45 min");
    expect(minutes(150)).toBe("2.5 h");
  });
});

describe("router.match", () => {
  it("extracts params and rejects other paths", () => {
    expect(match("/s/:id/report", "/s/abc/report")).toEqual({ id: "abc" });
    expect(match("/s/:id/report", "/s/abc/prop")).toBeNull();
    expect(match("/s/:id/report", "/s/abc")).toBeNull();
  });
});

describe("guessMapping", () => {
  it("maps Ali's transcribed workbook headers", () => {
    const headers = ["#", "app row", "side", "asset", "size", "entry", "exit", "roe % (app)", "net p&l $ (app)", "notional $", "implied fees $"];
    const m = guessMapping(headers);
    expect(m).toMatchObject({
      trade_id: "#",
      side: "side",
      symbol: "asset",
      quantity: "size",
      entry_price: "entry",
      exit_price: "exit",
      realized_pnl: "net p&l $ (app)",
      fees: "implied fees $",
      notional: "notional $",
    });
    expect(m.opened_at).toBeUndefined();
  });

  it("prefers canonical names when present", () => {
    const m = guessMapping(["symbol", "side", "opened_at", "closed_at", "entry_price", "exit_price", "quantity"]);
    expect(m.opened_at).toBe("opened_at");
    expect(m.entry_price).toBe("entry_price");
  });
});

describe("ema (B11: only from candles on screen)", () => {
  it("seeds with the simple average, then smooths", async () => {
    const { ema, snap } = await import("./indicators");
    // n = 3, k = 0.5: seed (1+2+3)/3 = 2; then 4*0.5 + 2*0.5 = 3; 5*0.5 + 3*0.5 = 4
    expect(ema([1, 2, 3, 4, 5], 3)).toEqual([null, null, 2, 3, 4]);
    expect(ema([1, 2], 3)).toEqual([null, null]);
    expect(snap(3_725, "1h")).toBe(3_600);
  });
});

describe("persona characters", () => {
  it("cover exactly the backend persona files, each with its own character", async () => {
    const { PERSONAS } = await import("./personas");
    const files = Object.keys(import.meta.glob("../../../backend/src/quorum/ensemble/personas/*.yaml"))
      .map((f) => f.split("/").pop()!.replace(".yaml", ""))
      .sort();
    expect(PERSONAS.map((p) => p.key).sort()).toEqual(files);
    const { CHARACTERS } = await import("../components/characters/PersonaCharacter");
    expect(Object.keys(CHARACTERS).sort()).toEqual(files); // every persona has its own character
  });
});
