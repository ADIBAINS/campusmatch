import { expect, test } from "@playwright/test";

test("legacy account preferences and saved roles reopen on another browser", async ({ page, browser }) => {
  const username = `test_${crypto.randomUUID().slice(0, 8)}`;
  const password = crypto.randomUUID();

  await page.goto("/signup/");
  await expect(page.getByText("Guest data is kept for 7 days.", { exact: false })).toBeVisible();
  await expect(page.getByText("Email delivery is not configured in this deployment.")).toBeVisible();
  await expect(page.getByRole("button", { name: "Create an account" })).toBeDisabled();
  const registered = await page.evaluate(async ({ username, password }) => {
    await fetch("/v1/sessions", { method: "POST", headers: { "X-CampusMatch": "1" } });
    const response = await fetch("/v1/account/register", {
      method: "POST",
      headers: { "X-CampusMatch": "1", "Content-Type": "application/json" },
      body: JSON.stringify({ username, password }),
    });
    return response.status;
  }, { username, password });
  expect(registered).toBe(201);
  await page.goto("/settings/");
  await page.getByRole("button", { name: "Next" }).click();
  await page.getByRole("button", { name: "Next" }).click();
  await page.getByRole("button", { name: "Finish and save preferences" }).click();
  await expect(page.getByText("Preferences saved for new searches.")).toBeVisible();
  await expect(page.getByRole("heading", { name: "Your workspace" })).toBeVisible();

  await page.getByRole("button", { name: "Edit preferences" }).click();
  await page.getByLabel("Graduation year").fill("2028");
  await page.getByRole("button", { name: "Save preferences", exact: true }).click();
  await expect(page.getByText("Class of 2028", { exact: true })).toBeVisible();

  await page.getByRole("link", { name: "New search" }).click();
  await expect(page.getByRole("button", { name: "Run keyword search" })).toBeEnabled();
  await expect(page.getByText("Class of 2028", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Refine this search" }).click();
  await page.getByRole("button", { name: "Backend internships in Delhi NCR" }).click();
  await page.getByRole("article", { name: "Backend Engineering Intern" }).getByRole("button", { name: "Save internship" }).click();
  await expect(page.getByText("Internship saved.", { exact: true })).toBeVisible();

  const secondDevice = await browser.newPage({ viewport: { width: 360, height: 760 } });
  try {
    await secondDevice.goto(new URL("/signin/", page.url()).href);
    await secondDevice.getByLabel("Email or username").fill(username);
    await secondDevice.getByLabel("Password", { exact: true }).fill(password);
    await secondDevice.getByRole("button", { name: "Sign in", exact: true }).click();
    await expect(secondDevice.getByRole("article", { name: "Backend Engineering Intern" })).toBeVisible();
    await expect(secondDevice.getByText("Class of 2028", { exact: true })).toBeVisible();
    expect(await secondDevice.evaluate(() => document.documentElement.scrollWidth)).toBe(360);
    await secondDevice.getByRole("button", { name: "Backend Engineering Intern", exact: true }).click();
    await expect(secondDevice.getByRole("region", { name: "Employer evidence" })).toBeVisible();
    await secondDevice.keyboard.press("Escape");
    await secondDevice.getByRole("link", { name: "Account" }).click();
    await secondDevice.getByRole("button", { name: "Delete account", exact: true }).click();
    await secondDevice.getByLabel("Type DELETE to confirm").fill("DELETE");
    await secondDevice.getByRole("button", { name: "Delete my account", exact: true }).click();
    await expect(secondDevice).toHaveURL(/\/signin\/?$/);
  } finally {
    await secondDevice.close();
  }
});
