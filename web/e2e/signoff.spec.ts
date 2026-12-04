/**
 * Sign-off walkthrough (B+, R-5): captures every screen for Ali's review into docs/design/signoff-bplus/.
 * Runs only on request (`SIGNOFF=1 npx playwright test e2e/signoff.spec.ts`), on the same isolated
 * database as e2e, with the synthetic sample file and the offline candle fixture, so no private
 * data appears in any screenshot.
 */
import path from "node:path";

import { expect, test, type Page } from "@playwright/test";

test.skip(!process.env.SIGNOFF, "sign-off screenshots run only with SIGNOFF=1");

const OUT = path.resolve(import.meta.dirname, "../../docs/design/signoff-bplus");
const SAMPLE = path.resolve(import.meta.dirname, "../../data/synthetic/fixtures/revenge_n60_s7.csv");

async function shot(page: Page, name: string, fullPage = false) {
  await page.waitForTimeout(700); // let entrances finish
  await page.screenshot({ path: path.join(OUT, `${name}.jpg`), type: "jpeg", quality: 82, fullPage });
}

test.describe.configure({ mode: "serial" });

test("desktop walkthrough", async ({ page }) => {
  test.setTimeout(300_000);
  await page.setViewportSize({ width: 1440, height: 900 });

  // landing: headline and the replay after it breaks the floor, how it works, the cast
  await page.goto("/");
  await expect(page.getByRole("heading", { name: /Your challenge didn.t fail on edge/ })).toBeVisible();
  await page.waitForTimeout(2600);
  await shot(page, "01-landing-hero");
  await page.locator("#how").scrollIntoViewIfNeeded();
  await shot(page, "02-landing-how");
  const revenge = page.getByRole("button", { name: /Revenge Trader/ });
  await revenge.scrollIntoViewIfNeeded();
  await revenge.click();
  await page.waitForTimeout(900);
  await page.getByRole("region", { name: "Revenge Trader, details" }).scrollIntoViewIfNeeded();
  await shot(page, "03-landing-cast-selected");

  // door A: drop -> scan -> levels -> profile -> prop -> history
  await page.goto("/upload");
  await shot(page, "04-upload");
  await page.getByLabel("Choose a trade history file").setInputFiles(SAMPLE);
  await page.getByLabel("Starting balance (recommended)").fill("10000");
  await page.getByRole("button", { name: "Import trades" }).click();
  await expect(page.getByRole("heading", { name: "Scanning your trades" })).toBeVisible();
  await page.waitForTimeout(600);
  await shot(page, "05-scan");
  await page.getByRole("button", { name: "Skip to the results" }).click();
  await expect(page.getByText("Level 1 of 4", { exact: true }).first()).toBeVisible();
  await shot(page, "06-reveal-level");
  const id = page.url().split("/s/")[1]!.split("/")[0]!;
  await page.goto(`/s/${id}/report`);
  await expect(page.getByRole("heading", { name: /What your trades say/, level: 1 })).toBeVisible();
  await shot(page, "07-profile");
  await page.getByRole("heading", { name: "You vs personas" }).scrollIntoViewIfNeeded();
  await shot(page, "08-profile-personas");
  await page.goto(`/s/${id}/prop`);
  await page.getByLabel("Account rules").selectOption("fundingpips_zero");
  await page.getByLabel("Account size").fill("5000");
  await page.getByRole("button", { name: "Run check" }).click();
  await expect(page.getByRole("status").filter({ hasText: /Would have|Not resolved/ })).toBeVisible({ timeout: 60_000 });
  await shot(page, "09-prop-check");
  await page.goto(`/s/${id}/analytics`);
  await expect(page.getByRole("heading", { name: "Session analytics" })).toBeVisible();
  await shot(page, "10-analytics");

  // door B: simulator start, guided session to the end, backtest terminal
  await page.goto("/sim");
  await expect(page.getByRole("heading", { name: /Discipline level/ })).toBeVisible();
  await shot(page, "11-sim-start");
  await page.getByText("Guided", { exact: true }).click();
  await page.getByRole("button", { name: "Start session" }).click();
  const panel = () => page.getByRole("region", { name: /Decision \d+/ });
  await expect(panel()).toBeVisible();
  await panel().getByRole("button", { name: "Buy / long" }).click();
  await panel().getByRole("button", { name: "50%" }).click();
  await panel().getByRole("button", { name: "2×" }).click();
  await panel().getByRole("button", { name: "trend" }).click();
  await shot(page, "12-guided-terminal");
  await panel().getByRole("button", { name: "Submit" }).click();
  await expect(page.getByRole("region", { name: /Decision 2/ })).toBeVisible();
  await page.getByRole("button", { name: "End session" }).click();
  await expect(page.getByText("Session complete.")).toBeVisible();
  await shot(page, "13-session-finished");
  await page.goto("/sim");
  await page.getByRole("button", { name: "Start session" }).click();
  await expect(page.getByText(/0 h of \d+ h replayed/)).toBeVisible();
  await shot(page, "14-backtest-terminal");

  // personas, history, the component sheet
  await page.goto("/ensemble");
  await page.getByRole("combobox", { name: "Event", exact: true }).selectOption({ label: "Test window (fixture file)" });
  await page.getByRole("button", { name: "Run the ensemble" }).click();
  await expect(page.getByRole("article", { name: "Revenge Trader" })).toBeVisible({ timeout: 60_000 });
  await page.getByRole("article", { name: "Revenge Trader" }).scrollIntoViewIfNeeded();
  await shot(page, "15-ensemble");
  await page.goto("/sessions");
  await shot(page, "16-history");
  await page.goto("/dev/components");
  await page.getByRole("heading", { name: "Persona emblems (D-045)" }).scrollIntoViewIfNeeded();
  await shot(page, "17-characters");
  await page.goto("/sim?study=1");
  await expect(page.getByText("Study mode")).toBeVisible();
  await shot(page, "18-study-mode");
});

test("phone walkthrough", async ({ page }) => {
  test.setTimeout(180_000);
  await page.setViewportSize({ width: 375, height: 812 });
  await page.goto("/?study=0");
  await expect(page.getByRole("link", { name: "Replay my challenge" })).toBeVisible();
  await shot(page, "20-phone-landing");
  await page.getByRole("button", { name: /Revenge Trader/ }).scrollIntoViewIfNeeded();
  await shot(page, "21-phone-cast");
  await page.goto("/sessions");
  await page.getByRole("link").filter({ hasText: /revenge_n60_s7/ }).first().click();
  await expect(page.getByRole("heading", { name: /What your trades say/, level: 1 })).toBeVisible();
  await shot(page, "22-phone-profile");
  await page.goto("/sim");
  await page.getByRole("button", { name: "Start session" }).click();
  await expect(page.getByText(/0 h of \d+ h replayed/)).toBeVisible();
  await page.getByRole("button", { name: /Drawing tools/ }).click();
  await shot(page, "23-phone-terminal-tools");
});
