import { test, expect, type Page } from "@playwright/test";

async function say(page: Page, message: string) {
  const ready = page.getByRole("button", { name: "Run keyword search" });
  await expect(ready).toBeEnabled();
  const input = page.getByRole("textbox", { name: "Message the search assistant" });
  await input.fill(message);
  const response = page.waitForResponse((res) => res.url().endsWith("/turns") && res.request().method() === "POST");
  await input.press("Enter");
  expect((await response).status()).toBe(200);
  await expect(ready).toBeEnabled();
}

test("chat, evidence, refresh, comparison and owner decisions", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByText("Fixture demo")).toBeVisible();
  await page.getByRole("button", { name: "Backend internships in Delhi NCR" }).click();
  await expect(page.getByText("Found 3 matching internships.")).toBeVisible();
  const pebble = page.getByRole("article", { name: "Backend Engineering Intern" });
  await expect(pebble.getByText("Unverified", { exact: true })).toBeVisible();
  await pebble.getByRole("button", { name: "View evidence" }).click();
  const evidence = page.getByRole("dialog", { name: "Employer evidence" });
  await expect(evidence.getByRole("heading", { name: "Employer description" })).toBeVisible();
  await expect(evidence.locator(".employer-description")).toContainText("₹20,000 per month");
  await expect(evidence.locator("blockquote").filter({ hasText: "₹20,000 per month" })).toBeVisible();
  await expect(evidence.getByText("Build internal APIs and improve PostgreSQL queries", { exact: false })).toBeVisible();
  await expect(evidence.getByRole("link", { name: "Employer listing" })).toHaveAttribute("href", /example.org/);
  await evidence.getByText("Listing verification", { exact: true }).click();
  await expect(evidence.getByText("No conclusive link check in the last seven days.")).toBeVisible();
  await page.keyboard.press("Escape");
  await page.reload();
  await expect(page.getByText("Found 3 matching internships.")).toBeVisible();
  await say(page, "Remote within India works too. Only show confirmed paid roles.");
  await expect(page.getByText("Confirmed paid", { exact: true })).toBeVisible();
  const orbit = page.getByRole("article", { name: "Platform API Intern" });
  await expect(orbit.getByText("Graduation rule unspecified")).toBeVisible();
  await say(page, "Why is the second one here? Am I eligible?");
  await expect(evidence).toBeVisible();
  await page.keyboard.press("Escape");
  await pebble.getByRole("button", { name: "Save internship" }).click();
  await expect(page.getByText("Internship saved.")).toBeVisible();
  await pebble.getByRole("button", { name: "Add to comparison" }).click();
  await orbit.getByRole("button", { name: "Add to comparison" }).click();
  await page.getByRole("button", { name: "Compare 2" }).click();
  await expect(page.getByRole("dialog", { name: "Compare internships" })).toBeVisible();
  await page.keyboard.press("Escape");
  await orbit.getByRole("button", { name: "Hide internship" }).click();
  await page.getByRole("combobox", { name: "Reason (optional)" }).selectOption("too_senior");
  await page.getByRole("dialog").getByRole("button", { name: "Hide internship" }).click();
  await expect(orbit).toHaveCount(0);
  await say(page, "Search again");
  await expect(orbit).toHaveCount(0);
  await page.getByText("Tool trace", { exact: true }).click();
  await expect(page.locator("pre")).toContainText("search_jobs");
  await expect(page.locator("pre")).not.toContainText("Search again");
});

test("keyword search, filter controls, and mobile widths", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByText("Fixture demo")).toBeVisible();
  const keyword = page.getByRole("textbox", { name: "Direct keyword search" });
  await expect(page.getByRole("button", { name: "Run keyword search" })).toBeEnabled();
  await keyword.fill("golang");
  await page.getByRole("button", { name: "Run keyword search" }).click();
  await expect(page.getByText("Found 1 matching internship.")).toBeVisible();
  await page.getByRole("button", { name: "Filters", exact: true }).click();
  await page.getByRole("textbox", { name: "Office cities" }).fill("Delhi NCR");
  await page.getByRole("button", { name: "Apply filters" }).click();
  await expect(page.getByText("No internships match", { exact: true })).toBeVisible();
  for (const width of [320, 375, 414, 768, 1440]) {
    await page.setViewportSize({ width, height: 850 });
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width);
  }
});

test("inbox opt-in uses the current session's saved preferences", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByText("Fixture demo")).toBeVisible();
  const filters = page.getByRole("button", { name: "Filters", exact: true });
  await expect(filters).toBeEnabled();
  await filters.click();
  await page.getByRole("button", { name: "Save preferences" }).click();
  await expect(page.getByText("Preferences saved for new conversations.")).toBeVisible();
  await page.getByRole("link", { name: "Inbox" }).click();
  await expect(page.getByRole("heading", { name: "Internship inbox" })).toBeVisible();
  await page.getByRole("button", { name: "Turn on daily digest" }).click();
  await expect(page.getByRole("button", { name: "Turn off daily digest" })).toBeVisible();
  await page.reload();
  await expect(page.getByRole("button", { name: "Turn off daily digest" })).toBeVisible();
});

test("an empty search explains an earlier exclusion and offers a one-click recovery", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("button", { name: "Backend internships in Delhi NCR" }).click();
  await expect(page.getByText("Found 3 matching internships.")).toBeVisible();
  await say(page, "Remote within India works too. Only show confirmed paid roles.");
  await say(page, "Only roles that explicitly accept my batch.");
  await say(page, "Actually, remote only.");
  await expect(page.getByText("No internships match", { exact: true })).toBeVisible();
  await page.getByText("Check an earlier result", { exact: true }).click();
  await page.getByRole("button", { name: "Backend Engineering Intern", exact: true }).click();
  const evidence = page.getByRole("dialog", { name: "Employer evidence" });
  await expect(evidence.getByText("No employer-confirmed location matches the search.")).toBeVisible();
  await page.keyboard.press("Escape");
  await page.getByRole("button", { name: "Include unspecified graduation rules 1 match" }).click();
  await expect(page.getByRole("article", { name: "Platform API Intern" })).toBeVisible();
  await expect(page.getByText("Confirmed paid", { exact: true })).toBeVisible();
});

test("open job details detect a changed revision", async ({ page }) => {
  let detailReads = 0;
  await page.route("**/v1/jobs/**", async (route) => {
    const response = await route.fetch();
    const data = await response.json();
    if (!route.request().url().includes("/why-not") && detailReads++ > 0) {
      data.revision += 1;
    }
    await route.fulfill({ response, json: data });
  });
  await page.goto("/");
  await page.getByText("Service diagnostics").click();
  await expect(page.getByText(/API build: .*Normalizer:/)).toBeVisible();
  await expect(page.getByText(/Worker: (unknown|healthy|stale)/)).toBeVisible();
  await page.getByRole("button", { name: "Backend internships in Delhi NCR" }).click();
  await page.getByRole("article", { name: "Backend Engineering Intern" })
    .getByRole("button", { name: "View evidence" }).click();
  const evidence = page.getByRole("dialog", { name: "Employer evidence" });
  await expect(evidence.getByText("This posting changed after these results", { exact: false })).toBeVisible();
  await expect(evidence.getByText(/Revision 2/)).toBeVisible();
});
