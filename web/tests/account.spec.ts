import { expect, test } from "@playwright/test";

test("register, save filters and reopen an account on another browser", async ({ page, browser }) => {
  const username = `test_${crypto.randomUUID().slice(0, 8)}`;
  const password = crypto.randomUUID();

  await page.goto("/account/");
  await page.getByRole("button", { name: "New here? Create an account" }).click();
  await page.getByLabel("Username").fill(username);
  await page.getByLabel("Password", { exact: true }).fill(password);
  await page.getByRole("button", { name: "Create account", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Your workspace" })).toBeVisible();

  await page.getByRole("button", { name: "Edit preferences" }).click();
  await page.getByLabel("Graduation year").fill("2028");
  await page.getByRole("button", { name: "Save preferences", exact: true }).click();
  await expect(page.getByText("Class of 2028", { exact: true })).toBeVisible();

  await page.getByRole("link", { name: "New search" }).click();
  await expect(page.getByRole("button", { name: "Run keyword search" })).toBeEnabled();
  await expect(page.getByText("Class of 2028", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Backend internships in Delhi NCR" }).click();
  await page.getByRole("article", { name: "Backend Engineering Intern" }).getByRole("button", { name: "Save internship" }).click();
  await expect(page.getByText("Internship saved.", { exact: true })).toBeVisible();

  const secondDevice = await browser.newPage({ viewport: { width: 360, height: 760 } });
  try {
    await secondDevice.goto(new URL("/account/", page.url()).href);
    await secondDevice.getByLabel("Username").fill(username);
    await secondDevice.getByLabel("Password", { exact: true }).fill(password);
    await secondDevice.getByRole("button", { name: "Sign in", exact: true }).click();
    await expect(secondDevice.getByRole("heading", { name: "Backend Engineering Intern" })).toBeVisible();
    await expect(secondDevice.getByText("Class of 2028", { exact: true })).toBeVisible();
    expect(await secondDevice.evaluate(() => document.documentElement.scrollWidth)).toBe(360);
    await secondDevice.getByRole("button", { name: "Evidence", exact: true }).click();
    await expect(secondDevice.getByRole("dialog", { name: "Employer evidence" })).toBeVisible();
    await secondDevice.keyboard.press("Escape");
    await secondDevice.getByRole("button", { name: "Delete account", exact: true }).click();
    await secondDevice.getByRole("button", { name: "Delete my account", exact: true }).click();
    await expect(secondDevice.getByText("Account and CampusMatch data deleted.")).toBeVisible();
  } finally {
    await secondDevice.close();
  }
});
