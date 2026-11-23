import { expect, test } from "@playwright/test";
import { guardCsp } from "./csp";

guardCsp();

test("mobile: responsive nav, no horizontal scroll, login and dashboard", async ({ page }) => {
  await page.goto("/");
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  expect(overflow).toBeLessThanOrEqual(1);
  await page.getByRole("button", { name: "Menu" }).click();
  await page.getByRole("navigation", { name: "Mobile" }).getByRole("link", { name: "College Finder" }).click();
  await expect(page).toHaveURL(/\/colleges/);
  await page.goto("/login");
  await page.getByLabel("Email or mobile number").fill("student@e2e.example.com");
  await page.getByLabel("Password").fill(process.env.E2E_PASSWORD ?? "E2e-Passw0rd!");
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByText("Recommended next steps")).toBeVisible();
  const overflow2 = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  expect(overflow2).toBeLessThanOrEqual(1);
  await page.getByRole("button", { name: "Open menu" }).click();
  await page.getByRole("link", { name: "Documents", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Document centre" })).toBeVisible();
});
