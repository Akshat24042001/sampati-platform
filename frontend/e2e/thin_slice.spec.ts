import { readFileSync } from "node:fs";
import path from "node:path";
import { expect, test } from "@playwright/test";

const ROOT = path.resolve(import.meta.dirname, "..", "..");
const SCREENSHOT = path.join(ROOT, "docs", "benchmarks", "phase2-today.png");

interface Login {
  username: string;
  password: string;
}

function readLogin(): Login {
  return JSON.parse(readFileSync(path.join(ROOT, "local", "e2e.json"), "utf-8")) as Login;
}

test("a person leaves the zone, the incident is explained on Today and can be acknowledged", async ({ page }) => {
  const login = readLogin();
  await page.goto("/login/");
  await page.getByLabel("Username").fill(login.username);
  await page.getByLabel("Password").fill(login.password);
  await page.getByRole("button", { name: "Sign in" }).click();

  await expect(page.getByRole("heading", { name: "Today", exact: true })).toBeVisible();
  await expect(page.getByText("1 thing needs you now")).toBeVisible();
  const row = page.getByRole("listitem").filter({ hasText: "Whole view: people count is off" });
  await expect(row).toBeVisible();
  await expect(row).toContainText("Needs at least 1. 0 seen.");
  await expect(row).toContainText(/Since \d{2}:\d{2}/);

  await row.getByRole("button", { name: "Acknowledge" }).click();
  await expect(row.getByText("Acknowledged", { exact: true })).toBeVisible();
  await expect(row).toContainText("Acknowledged by");

  // vision has finished playing the clip, so nobody is watching now: the zone must say Can't see, never Empty.
  const strip = page.getByRole("region", { name: "Today, zone by zone" });
  await expect(strip.getByText("Can't see", { exact: true }).first()).toBeVisible();
  await expect(strip.getByText("Empty", { exact: true })).toHaveCount(0);

  await page.screenshot({ path: SCREENSHOT, fullPage: true });

  // A reload drops the in-memory token; the refresh cookie must bring the page back, not leave it on Loading.
  await page.reload();
  await expect(page.getByText("1 thing needs you now")).toBeVisible();
});

test("the Cameras page opens from the menu and offers the wizard to an Owner", async ({ page }) => {
  const login = readLogin();
  await page.goto("/login/");
  await page.getByLabel("Username").fill(login.username);
  await page.getByLabel("Password").fill(login.password);
  await page.getByRole("button", { name: "Sign in" }).click();
  await page.getByRole("link", { name: "Cameras" }).click();
  await expect(page.getByRole("heading", { name: "Cameras", exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Add a camera" }).click();
  await expect(page.getByLabel("Address", { exact: true })).toBeVisible();
  await expect(page.getByRole("button", { name: "Next" })).toBeDisabled();
});
