/**
 * End-to-end on the built app served by the API (same origin), isolated database.
 * BUILD_PLAN P3: upload sample -> reveal completes. Plus mapping flow, keyboard, reduced
 * motion and axe accessibility checks on every screen.
 */
import fs from "node:fs";
import os from "node:os";
import path from "node:path";

import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";

const SAMPLE = path.resolve(import.meta.dirname, "../../data/synthetic/fixtures/revenge_n60_s7.csv");

async function noAxeViolations(page: Page, where: string) {
  // Judge the resting state: wait until no element is mid-fade (0 < opacity < 1). Elements at 0 are
  // hidden on purpose (the landing's doors before you scroll) and are not waited for. Decorative
  // aria-hidden art (the persona characters' sparkles and flickers) loops forever and is skipped.
  await page.waitForFunction(() =>
    [...document.querySelectorAll<HTMLElement>("[style*='opacity']")].every((e) => {
      if (e.closest("[aria-hidden='true']")) return true;
      const o = parseFloat(getComputedStyle(e).opacity);
      return o >= 1 || o <= 0;
    }),
  );
  const results = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21aa"]).analyze();
  const summary = results.violations.map((v) => {
    const detail = v.nodes
      .slice(0, 2)
      .map((n) => `${n.target.join(" ")} → ${(n.failureSummary ?? "").split("\n").slice(-1)[0]}`)
      .join(" | ");
    return `${v.id}: ${v.nodes.length} node(s) – ${v.help} :: ${detail}`;
  });
  expect(summary, `axe violations on ${where}`).toEqual([]);
}

async function importSample(page: Page): Promise<string> {
  await page.goto("/upload");
  await page.getByLabel("Choose a trade history file").setInputFiles(SAMPLE);
  await expect(page.getByText("Detected: Standard columns")).toBeVisible();
  await expect(page.getByText("60 rows found")).toBeVisible();
  await page.getByLabel("Starting balance (recommended)").fill("10000");
  await page.getByRole("button", { name: "Import trades" }).click();
  await page.waitForURL(/\/s\/[^/]+\/reveal/); // drop -> scan -> levels (PD-3)
  return page.url().split("/s/")[1]!.split("/")[0]!;
}

test("upload sample -> scan -> levels -> report -> evidence", async ({ page }) => {
  await page.goto("/upload");
  await noAxeViolations(page, "upload");
  const id = await importSample(page);

  // the brain scans first, with the report's own counts; it can be skipped
  await expect(page.getByRole("heading", { name: "Scanning your trades" })).toBeVisible();
  await expect(page.getByText("Reading 60 trades")).toBeVisible();
  await noAxeViolations(page, "scan");
  await page.getByRole("button", { name: "Skip to the results" }).click();
  await expect(page).toHaveURL(new RegExp(`/s/${id}/reveal$`));
  await expect(page.getByText("Level 1 of 4", { exact: true })).toBeVisible();
  await expect(page.getByRole("heading", { level: 2 }).first()).toBeVisible();
  await noAxeViolations(page, "reveal level 1");

  // how the file was read stays one link away
  await page.getByRole("link", { name: "Check how your file was read" }).click();
  await expect(page.getByRole("heading", { name: "Check your trades" })).toBeVisible();
  await expect(page.getByText("60 of 60", { exact: true })).toBeVisible();
  await expect(page.getByText(/synthetic data/i).first()).toBeVisible();
  await noAxeViolations(page, "preview");
  await page.getByRole("button", { name: "Reveal my results →" }).click();
  await expect(page.getByText("Level 1 of 4", { exact: true })).toBeVisible();

  // keyboard: → advances
  await page.keyboard.press("ArrowRight");
  await expect(page.getByRole("heading", { name: "Your patterns, ranked" })).toBeVisible();
  await page.getByRole("button", { name: "Next level →" }).click();
  await expect(page.getByRole("heading", { name: "Is there an edge?" })).toBeVisible();
  await page.getByRole("button", { name: "Next level →" }).click();
  await expect(page.getByRole("heading", { name: "Would it pass an evaluation?" })).toBeVisible();
  await page.getByLabel("Account rules").selectOption("breakout_classic");
  await expect(page.getByText(/Not affiliated with or endorsed by Breakout/)).toBeVisible();
  await page.getByRole("button", { name: "Run check" }).click();
  await expect(page.getByRole("status").filter({ hasText: /Would have|Not resolved/ })).toBeVisible({ timeout: 60_000 });
  await noAxeViolations(page, "reveal prop step");

  await page.getByRole("button", { name: "See everything" }).click();
  await expect(page).toHaveURL(new RegExp(`/s/${id}/report$`));
  await expect(page.getByRole("heading", { name: "Your profile", level: 1 })).toBeVisible();
  await expect(page.getByRole("heading", { name: "You vs personas" })).toBeVisible();
  await expect(page.getByLabel("Resemblance from this report")).toContainText("Not enough data");
  // PD-5: the summary strip and the way back to other sessions
  await expect(page.getByRole("list", { name: "Summary" }).getByText("Strongest pattern")).toBeVisible();
  await expect(page.getByRole("heading", { name: "Your other sessions" })).toBeVisible();
  await noAxeViolations(page, "profile");

  await page.getByRole("button", { name: /Fast re-entry after losses vs after wins/ }).click();
  const drawer = page.getByRole("dialog", { name: "Fast re-entry after losses vs after wins" });
  await expect(drawer).toBeVisible();
  await expect(drawer.getByRole("table")).toBeVisible();
  await noAxeViolations(page, "evidence drawer");
  await page.keyboard.press("Escape");
  await expect(drawer).toBeHidden();

  // history lists the session and leads back to its profile
  await page.getByRole("link", { name: "All sessions" }).click();
  await expect(page.getByRole("heading", { name: "Your sessions" })).toBeVisible();
  await noAxeViolations(page, "history");
  await page.getByRole("link", { name: /revenge|sample|\.csv/i }).first().click();
  await expect(page.getByRole("heading", { name: "Your profile", level: 1 })).toBeVisible();
});

test("prop check screen shows verdict, chart and notes", async ({ page }) => {
  const id = await importSample(page);
  await page.goto(`/s/${id}/prop`);
  await page.getByLabel("Account rules").selectOption("fundingpips_zero");
  await page.getByLabel("Account size").fill("5000");
  await page.getByRole("button", { name: "Run check" }).click();
  await expect(page.getByRole("status").filter({ hasText: /Would have|Not resolved/ })).toBeVisible({ timeout: 60_000 });
  await expect(page.getByText("Read this before relying on it")).toBeVisible();
  await expect(page.getByText(/Account balance after each of/)).toBeVisible();
  await expect(page.getByText("Not checked on this data")).toBeVisible();
  await noAxeViolations(page, "prop check");
});

test("unknown CSV without dates goes through the mapping step", async ({ page }) => {
  const rows = ["#,Side,Asset,Size,Entry,Exit,Net P&L"];
  for (let i = 1; i <= 30; i++) rows.push(`${i},${i % 2 ? "Long" : "Short"},ZEC,1,100,${i % 3 ? 102 : 99},${i % 3 ? (i % 2 ? 2 : -2) : (i % 2 ? -1 : 1)}`);
  const file = path.join(os.tmpdir(), `quorum-e2e-nodates-${process.pid}.csv`);
  fs.writeFileSync(file, rows.join("\n"));

  await page.goto("/upload");
  await page.getByLabel("Choose a trade history file").setInputFiles(file);
  await expect(page.getByText("Format not recognised: match your columns below")).toBeVisible();
  await expect(page.getByLabel("My export has no dates or times (trades are listed in order)")).toBeChecked();
  await noAxeViolations(page, "mapping step");
  await page.getByRole("button", { name: "Import trades" }).click();
  await page.waitForURL(/\/reveal/);
  await page.getByRole("button", { name: "Skip to the results" }).click();
  await page.getByRole("link", { name: "Check how your file was read" }).click();
  await expect(page.getByText(/no timestamps/).first()).toBeVisible();
});

test("reduced motion shows values immediately; dev components page is accessible", async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.goto("/dev/components");
  await expect(page.getByLabel("Computed, strong evidence: 55.0%")).toHaveText("55.0%");
  await noAxeViolations(page, "dev components");
});

test("level-up moment: dialog, accessible, Esc closes and focus returns", async ({ page }) => {
  await page.goto("/dev/components");
  const open = page.getByRole("button", { name: "Show a level-up (sample)" });
  await open.click();
  const dialog = page.getByRole("dialog", { name: "Level 3" });
  await expect(dialog).toBeVisible();
  await expect(dialog.getByRole("button", { name: "Continue" })).toBeFocused();
  await noAxeViolations(page, "level up");
  await page.keyboard.press("Escape");
  await expect(dialog).toBeHidden();
  await expect(open).toBeFocused();
});

test("guided simulator: decide at decision points, end, open the report", async ({ page }) => {
  await page.goto("/upload");
  await page.getByRole("link", { name: "Practice in the replay simulator" }).click();
  // progress layer (PD-4): the start screen shows the discipline level
  await expect(page.getByRole("heading", { name: /Discipline level \d+/ })).toBeVisible();
  await page.getByText("Guided", { exact: true }).click();
  await page.getByRole("button", { name: "Start session" }).click();
  await expect(page.getByRole("region", { name: /Decision 1/ })).toBeVisible();
  await noAxeViolations(page, "simulator terminal");

  const panel = () => page.getByRole("region", { name: /Decision \d+/ });
  await expect(panel().getByRole("button", { name: "Submit" })).toBeDisabled();
  await panel().getByRole("button", { name: "Stand aside" }).click();
  await panel().getByRole("button", { name: "Submit" }).click();
  await expect(page.getByRole("region", { name: /Decision 2/ })).toBeVisible();

  await panel().getByRole("button", { name: "Buy / long" }).click();
  await expect(panel().getByText("Choose a size")).toBeVisible();
  await panel().getByRole("button", { name: "50%" }).click();
  await panel().getByRole("button", { name: "2×" }).click();
  await panel().getByRole("button", { name: "trend" }).click();
  await panel().getByRole("button", { name: "Submit" }).click();
  await expect(page.getByRole("region", { name: /Decision 3/ })).toBeVisible();

  await page.getByRole("button", { name: "End session" }).click();
  await expect(page.getByText("Session finished.")).toBeVisible();
  await expect(page.getByRole("tab", { name: /Closed trades · 1/ })).toBeVisible();
  await expect(page.getByText("Discipline XP", { exact: true })).toBeVisible(); // what this session earned
  await noAxeViolations(page, "simulator finished");
  // the progress layer can be switched off, and everything about XP goes with it
  await page.getByRole("switch", { name: "Progress" }).click();
  await expect(page.getByText("Discipline XP", { exact: true })).toBeHidden();
  await page.getByRole("switch", { name: "Progress" }).click();
  await page.getByRole("link", { name: "Open the report" }).click();
  await expect(page.getByRole("heading", { name: "Your profile", level: 1 })).toBeVisible();
  // 2 decisions: too few to measure, so it sits in the collapsed "not measurable" list
  await expect(page.getByText("Time taken to decide")).toBeAttached();
});

test("backtest: history, timeframes, buy, flip short, limit order, cancel, close, report", async ({ page }) => {
  await page.goto("/sim");
  await page.getByRole("button", { name: "Start session" }).click(); // Backtest is the default mode
  await expect(page.getByText(/0 h of \d+ h replayed/)).toBeVisible();
  await expect(page.getByText("2024-03-14 Thu 00:00 UTC")).toBeVisible(); // real dates shown
  await noAxeViolations(page, "backtest terminal");

  await page.getByRole("button", { name: "Next candle" }).click(); // one 15m candle
  await expect(page.getByText("2024-03-14 Thu 00:15 UTC")).toBeVisible();
  await page.getByRole("group", { name: "Timeframe" }).getByRole("button", { name: "1H" }).click();
  await expect(page.getByText(/Perp · 1H/)).toBeVisible();
  await page.getByRole("button", { name: "Next candle" }).click(); // to the next full hour
  await expect(page.getByText("2024-03-14 Thu 01:00 UTC")).toBeVisible();

  const order = page.getByRole("region", { name: "Order" });
  const position = page.getByRole("region", { name: "Position" });
  await expect(page.getByRole("table", { name: "Order review" })).toContainText("Margin"); // D-033
  await order.getByRole("button", { name: "Buy / Long" }).click(); // 1,000 USDT market
  await expect(position.getByText(/Long · 10×/)).toBeVisible();
  await page.getByRole("tab", { name: "History", exact: true }).click(); // history sits in the terminal's bottom tabs (PD-2)
  const history = page.getByRole("region", { name: "Session history" });
  await expect(history.getByRole("tabpanel")).toContainText("filled");
  await history.getByRole("tab", { name: "Fills" }).click();
  await expect(history.getByRole("tabpanel")).toContainText("open");
  await history.getByRole("tab", { name: "Events" }).click();
  await expect(history.getByRole("tabpanel")).toContainText("session started");
  await page.getByRole("tab", { name: "Positions & orders" }).click();

  // one-way mode: selling twice the size closes the long and opens a short
  await order.getByLabel("Size").fill("2000");
  await order.getByRole("button", { name: "Sell / Short" }).click();
  await expect(position.getByText(/Short · 10×/)).toBeVisible();
  await expect(page.getByRole("tab", { name: /Closed trades · 1/ })).toBeVisible();

  // a wrong-side stop is refused with the reason
  await position.getByLabel("Stop loss").fill("1");
  await position.getByRole("button", { name: "Update" }).click();
  await expect(page.getByRole("alert")).toContainText("stop loss must be above the price for a short");

  // resting limit: placed, listed, cancelled
  await order.getByRole("button", { name: "Limit" }).click();
  await order.getByLabel("Limit price").fill("999999");
  await order.getByLabel("Size").fill("2000"); // >= 0.001 BTC at the limit price (min qty)
  await order.getByRole("button", { name: "Sell / Short" }).click();
  const open = page.getByRole("region", { name: /Open orders · 1/ });
  await expect(open).toBeVisible();
  await open.getByRole("button", { name: /Cancel sell limit/ }).click();
  await expect(page.getByRole("region", { name: /Open orders · 0/ })).toBeVisible();

  await page.getByRole("button", { name: "Play" }).click();
  await expect(page.getByText(/([2-9]|\d\d+) h of \d+ h replayed/)).toBeVisible();
  await page.getByRole("button", { name: "Pause" }).click();

  await position.getByRole("button", { name: "All" }).click();
  await expect(page.getByRole("tab", { name: /Closed trades · 2/ })).toBeVisible();
  await expect(position.getByText("Flat")).toBeVisible();

  await page.getByRole("button", { name: "End session" }).click();
  await expect(page.getByText("Session finished.")).toBeVisible();
  await noAxeViolations(page, "replay finished");
  await page.getByRole("link", { name: "Analytics" }).click(); // STE-3
  await expect(page.getByRole("heading", { name: "Session analytics" })).toBeVisible();
  await expect(page.getByText("2 of 2 trades")).toBeVisible();
  await page.getByLabel("Side").selectOption("short");
  await expect(page.getByText("1 of 2 trades")).toBeVisible();
  await noAxeViolations(page, "analytics");
  await page.getByRole("link", { name: "Profile" }).click();
  await expect(page.getByRole("heading", { name: "Your profile", level: 1 })).toBeVisible();
});

test("backtest start can be picked by clicking a candle", async ({ page }) => {
  await page.goto("/sim");
  await page.getByLabel("Market").selectOption("BTCUSDT");
  await expect(page.getByText("Click a candle to start the replay there")).toBeVisible();
  const field = page.getByLabel(/Replay starts at/);
  await expect(field).toHaveValue("");
  const chart = page.locator("figure").filter({ hasText: "Click a candle" }).locator("div").first();
  const box = await chart.boundingBox();
  if (!box) throw new Error("picker chart not laid out");
  await page.mouse.click(box.x + box.width * 0.5, box.y + box.height * 0.5);
  await expect(field).toHaveValue(/^2024-03-1\dT00:00$/); // a day of the offline candle file
  await noAxeViolations(page, "start picker");
});

test("persona ensemble: fixture event, eight persona tiles, meta panel", async ({ page }) => {
  await page.goto("/ensemble");
  await expect(page.getByRole("heading", { name: "Persona ensemble" })).toBeVisible();
  await page.getByRole("combobox", { name: "Event", exact: true }).selectOption({ label: "Test window (fixture file)" });
  await page.getByRole("combobox", { name: "Persona starting state" }).selectOption("long_underwater");
  await expect(page.getByText(/candles up to the event time \(Test window/)).toBeVisible();
  await page.getByRole("button", { name: "Run the ensemble" }).click();
  for (const name of [
    "Revenge Trader",
    "Stable Professional",
    "Hopium Holder",
    "Hyper Scalper",
    "Momentum Chaser",
    "Hesitant Perfectionist",
    "Post-Drawdown Cautious",
    "Narrative Maxi",
  ]) {
    await expect(page.getByRole("article", { name })).toBeVisible();
  }
  await expect(page.getByRole("region", { name: "Meta agent" })).toContainText("personas answered");
  await expect(page.getByRole("article", { name: "Stable Professional" })).toContainText("Hold");
  await noAxeViolations(page, "ensemble");
});

test("landing: brain bursts on scroll into two doors that lead to upload and the simulator", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { name: /Your trades have habits/ })).toBeVisible();
  await noAxeViolations(page, "landing top");
  await page.mouse.wheel(0, 4000);
  const drop = page.getByRole("link", { name: /Drop your trades/ });
  await expect(drop).toBeVisible();
  await expect.poll(async () => Number(await page.locator("#doors").evaluate((el) => getComputedStyle(el).opacity))).toBeGreaterThan(0.9);
  await noAxeViolations(page, "landing doors");
  await drop.click();
  await expect(page).toHaveURL(/\/upload$/);
  await page.goto("/");
  await page.getByRole("link", { name: "Skip to the two choices" }).focus();
  await page.keyboard.press("Enter"); // jumps past the brain to the doors
  await page.keyboard.press("Tab");
  await expect(page.getByRole("link", { name: /Drop your trades/ })).toBeFocused();
});

test("persona gallery: select a character, detail panel, keyboard, accessible", async ({ page }) => {
  await page.goto("/");
  const card = page.getByRole("button", { name: /Revenge Trader/ });
  await card.scrollIntoViewIfNeeded();
  await card.click();
  await expect(card).toHaveAttribute("aria-pressed", "true");
  const detail = page.getByRole("region", { name: "Revenge Trader, details" });
  await expect(detail).toBeVisible();
  await expect(detail.getByText("Post-loss re-entry")).toBeVisible();
  await expect(detail.getByText(/not a type of person/)).toBeVisible();
  await noAxeViolations(page, "persona gallery");
  // keyboard: the next card is one Tab away and Enter switches the panel
  await page.keyboard.press("Tab");
  await page.keyboard.press("Enter");
  await expect(page.getByRole("region", { name: "Hopium Holder, details" })).toBeVisible();
  await expect(card).toHaveAttribute("aria-pressed", "false");
});

test("landing under reduced motion shows the doors without scrolling tricks", async ({ browser }) => {
  const context = await browser.newContext({ reducedMotion: "reduce" });
  const page = await context.newPage();
  await page.goto("/");
  // the character still opens its detail panel, without the jump
  await page.getByRole("button", { name: /Revenge Trader/ }).click();
  await expect(page.getByRole("region", { name: "Revenge Trader, details" })).toBeVisible();
  await page.getByRole("link", { name: /Trade the simulator/ }).click();
  await expect(page).toHaveURL(/\/sim$/);
  await context.close();
});

test("chart drawings: drag, click-click, into the future, magnet, move, delete, risk tool", async ({ page }) => {
  await page.goto("/sim");
  await page.getByRole("button", { name: "Start session" }).click();
  await expect(page.getByText(/0 h of \d+ h replayed/)).toBeVisible();
  const runId = page.url().split("/sim/")[1] as string;
  const saved = () =>
    page.evaluate((id) => JSON.parse(localStorage.getItem(`quorum.drawings.${id}`) ?? "[]") as { kind: string; pts: { time: number; price: number }[] }[], runId);
  const chart = page.locator("figure .touch-none");
  await chart.scrollIntoViewIfNeeded();
  const box = (await chart.boundingBox())!;
  const at = (fx: number, fy: number) => ({ x: box.x + box.width * fx, y: box.y + box.height * fy });
  const tools = page.getByRole("toolbar", { name: "Drawing tools" });

  // press-drag-release draws a rectangle; the tool returns to the cursor
  await tools.getByRole("button", { name: "Rectangle" }).click();
  let a = at(0.2, 0.3), b = at(0.35, 0.45);
  await page.mouse.move(a.x, a.y);
  await page.mouse.down();
  await page.mouse.move(b.x, b.y, { steps: 5 });
  await page.mouse.up();
  await expect.poll(async () => (await saved()).length).toBe(1);
  await expect(tools.getByRole("button", { name: "Cursor" })).toHaveAttribute("aria-pressed", "true");

  // click, then click: a trend line whose second point is right of the last candle
  await tools.getByRole("button", { name: "Trend line" }).click();
  a = at(0.5, 0.6);
  b = { x: box.x + box.width - 75, y: box.y + box.height * 0.3 };
  await page.mouse.click(a.x, a.y);
  expect((await saved()).length).toBe(1); // nothing until the second click
  await page.mouse.click(b.x, b.y);
  await expect.poll(async () => (await saved()).length).toBe(2);
  const trend = (await saved())[1]!;
  const lastTime = await page.evaluate(async (id) => {
    const v = await fetch(`/api/sim/${id}`).then((r) => r.json());
    return v.candles[v.candles.length - 1].time as number;
  }, runId);
  expect(trend.pts[1]!.time).toBeGreaterThan(lastTime);

  // Ctrl magnet: a horizontal line lands on the open, high, low or close of the candle under it
  await tools.getByRole("button", { name: "Horizontal line" }).click();
  a = at(0.45, 0.5);
  await page.keyboard.down("Control");
  await page.mouse.click(a.x, a.y);
  await page.keyboard.up("Control");
  await expect.poll(async () => (await saved()).length).toBe(3);
  const h = (await saved())[2]!.pts[0]!;
  const ohlc = await page.evaluate(
    async ([id, t]) => {
      const v = await fetch(`/api/sim/${id}`).then((r) => r.json());
      const c = v.candles.find((k: { time: number }) => k.time === t);
      return c ? [c.open, c.high, c.low, c.close] : [];
    },
    [runId, h.time] as const,
  );
  expect(ohlc).toContain(h.price);

  // select the rectangle by its body, drag it, then Delete removes it
  const before = (await saved())[0]!.pts[0]!;
  a = at(0.275, 0.375);
  b = at(0.33, 0.4);
  await page.mouse.move(a.x, a.y);
  await page.mouse.down();
  await page.mouse.move(b.x, b.y, { steps: 5 });
  await page.mouse.up();
  await expect.poll(async () => (await saved())[0]!.pts[0]!.time).toBeGreaterThan(before.time);
  await page.keyboard.press("Delete");
  await expect.poll(async () => (await saved()).length).toBe(2);

  // long position tool: target at 2R above the entry, stop below
  await tools.getByRole("button", { name: "Long position (risk-reward)" }).click();
  a = at(0.6, 0.45);
  b = at(0.7, 0.55);
  await page.mouse.move(a.x, a.y);
  await page.mouse.down();
  await page.mouse.move(b.x, b.y, { steps: 5 });
  await page.mouse.up();
  await expect.poll(async () => (await saved()).length).toBe(3);
  const [e, s, t] = (await saved())[2]!.pts as { time: number; price: number }[];
  expect(s!.price).toBeLessThan(e!.price);
  expect((t!.price - e!.price) / (e!.price - s!.price)).toBeCloseTo(2, 6);
  await noAxeViolations(page, "chart with drawings");
});

test("position box and positions panel: open, add, cut 50%, history", async ({ page }) => {
  await page.goto("/sim");
  await page.getByRole("button", { name: "Start session" }).click();
  await expect(page.getByText(/0 h of \d+ h replayed/)).toBeVisible();
  const order = page.getByRole("region", { name: "Order" });
  const position = page.getByRole("region", { name: "Position" });

  await order.getByLabel("Size").fill("1000");
  await order.getByRole("button", { name: "Buy / Long" }).click();
  await expect(position.getByText(/Long · 10×/)).toBeVisible();
  await page.getByRole("button", { name: "Next candle" }).click();
  await order.getByRole("button", { name: "Buy / Long" }).click(); // add
  await page.getByRole("button", { name: "Next candle" }).click();
  await position.getByRole("button", { name: "50%" }).click(); // cut half
  await expect(position.getByText(/Added 0\.\d+ · cut 0\.\d+/)).toBeVisible();

  await position.getByRole("button", { name: /History · 3/ }).click();
  const fills = page.getByRole("table", { name: "Fills of this position" });
  await expect(fills).toContainText("Open");
  await expect(fills).toContainText("Add");
  await expect(fills).toContainText("Cut");
  await expect(fills.getByRole("row")).toHaveCount(4); // header + 3 fills
  await noAxeViolations(page, "positions panel with history");
});

test("size by risk, size slider, positions bar and use-these-levels", async ({ page }) => {
  await page.goto("/sim");
  await page.getByRole("button", { name: "Start session" }).click();
  await expect(page.getByText(/0 h of \d+ h replayed/)).toBeVisible();
  const runId = page.url().split("/sim/")[1] as string;
  const order = page.getByRole("region", { name: "Order" });
  const bar = page.getByRole("status", { name: "Open position summary" });
  await expect(bar).toContainText("Flat");

  // slider: 50% of buying power
  const max = await page.evaluate(async (id) => {
    const v = await fetch(`/api/sim/${id}`).then((r) => r.json());
    return v.available * v.leverage;
  }, runId);
  await order.getByRole("button", { name: "50%" }).click();
  await expect(order.getByLabel("Size")).toHaveValue(String(Math.floor(max / 2)));

  // size by 1% risk with a stop 1% below the price: qty = 1% of equity / stop distance
  const { last, equity } = await page.evaluate(async (id) => {
    const v = await fetch(`/api/sim/${id}`).then((r) => r.json());
    return { last: v.candles[v.candles.length - 1].close as number, equity: v.account.equity as number };
  }, runId);
  await order.getByRole("group", { name: "Sizing method" }).getByRole("button", { name: "Risk" }).click();
  const stop = Number((last * 0.99).toFixed(2));
  await order.getByLabel("Stop loss").fill(stop.toFixed(2));
  const expected = Math.floor(((equity * 0.01) / (last - stop)) * last).toLocaleString("en-US");
  await expect(order.getByText(`Size $${expected}.00`, { exact: false })).toBeVisible();
  await order.getByRole("button", { name: "Buy / Long" }).click();
  await expect(bar).toContainText("LONG");
  await bar.getByRole("button", { name: "Close all at market" }).click();
  await expect(bar).toContainText("Flat");

  // long tool, then "Use these levels" fills the ticket, sized by risk
  const chart = page.locator("figure .touch-none");
  await chart.scrollIntoViewIfNeeded();
  const box = (await chart.boundingBox())!;
  await page.getByRole("toolbar", { name: "Drawing tools" }).getByRole("button", { name: "Long position (risk-reward)" }).click();
  await page.mouse.move(box.x + box.width * 0.5, box.y + box.height * 0.5);
  await page.mouse.down();
  await page.mouse.move(box.x + box.width * 0.62, box.y + box.height * 0.6, { steps: 5 });
  await page.mouse.up();
  await page.getByRole("button", { name: "Use these levels" }).click();
  await expect(order.getByLabel("Take profit")).not.toHaveValue("");
  await expect(order.getByLabel("Stop loss")).not.toHaveValue("");
  await expect(order.getByText(/Reward : risk 2\.00/)).toBeVisible();
  await noAxeViolations(page, "ticket in risk mode with a selected risk tool");
});

test("study mode: progress and sound switches hidden, no XP, until ?study=0", async ({ page }) => {
  await page.goto("/sim?study=1");
  await expect(page.getByText("Study mode")).toBeVisible();
  await expect(page.getByRole("switch", { name: "Progress" })).toHaveCount(0);
  await expect(page.getByRole("switch", { name: "Sound" })).toHaveCount(0);
  await expect(page.getByRole("heading", { name: /Discipline level/ })).toHaveCount(0);
  await page.goto("/sim"); // stays on in this browser
  await expect(page.getByText("Study mode")).toBeVisible();
  await noAxeViolations(page, "study mode");
  await page.goto("/sim?study=0");
  await expect(page.getByRole("switch", { name: "Progress" })).toBeVisible();
});

test("phone: the drawing tools fold into one menu button", async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 812 });
  await page.goto("/sim");
  await page.getByRole("button", { name: "Start session" }).click();
  await expect(page.getByText(/0 h of \d+ h replayed/)).toBeVisible();
  const menu = page.getByRole("button", { name: "Drawing tools: Cursor" });
  await menu.click();
  await expect(menu).toHaveAttribute("aria-expanded", "true");
  await page.getByRole("toolbar", { name: "Drawing tools" }).getByRole("button", { name: "Rectangle" }).click();
  await expect(page.getByRole("button", { name: "Drawing tools: Rectangle" })).toHaveAttribute("aria-expanded", "false");
  await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(375);
  await noAxeViolations(page, "phone terminal");
});
