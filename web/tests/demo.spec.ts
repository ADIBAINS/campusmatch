import { test, expect, type Page } from "@playwright/test";

async function openRefine(page: Page) {
  const toggle = page.getByRole("button", { name: "Refine in chat" });
  if (await toggle.getAttribute("aria-expanded") === "false") await toggle.click();
}

async function say(page: Page, message: string) {
  await openRefine(page);
  const ready = page.getByRole("button", { name: "Run keyword search" });
  await expect(ready).toBeEnabled();
  const input = page.getByRole("textbox", { name: "Refine your role search" });
  await input.fill(message);
  const response = page.waitForResponse((res) => res.url().endsWith("/turns") && res.request().method() === "POST");
  await input.press("Enter");
  expect((await response).status()).toBe(200);
  await expect(ready).toBeEnabled();
}

async function expectLatestResponse(page: Page, text: string) {
  await expect(page.locator(".latest-response")).toHaveText(text);
}

test("chat, evidence, refresh, comparison and owner decisions", async ({ page }) => {
  await page.goto("/search/");
  await expect(page.getByText("Fixture demo")).toBeVisible();
  await expect(page.getByText("These listings are fictional.")).toBeVisible();
  await expect(page.getByText("Guest data is kept for 7 days.")).toBeVisible();
  await openRefine(page);
  await page.getByRole("button", { name: "Backend internships in Delhi NCR" }).click();
  await expectLatestResponse(page, "Found 3 matching internships.");
  const pebble = page.getByRole("article", { name: "Backend Engineering Intern" });
  await expect(pebble.locator(".job-verification")).toContainText("Unverified");
  await pebble.getByRole("button", { name: "Backend Engineering Intern" }).click();
  const evidence = page.getByRole("region", { name: "Employer evidence" });
  await expect(evidence.locator(".detail-facts").getByText("₹20,000", { exact: false })).toBeVisible();
  await expect(evidence.getByRole("heading", { name: "Employer description" })).toBeVisible();
  await expect(evidence.locator(".employer-description")).toContainText("₹20,000 per month");
  await expect(evidence.getByText("Build internal APIs and improve PostgreSQL queries", { exact: false })).toBeVisible();
  await expect(evidence.getByRole("link", { name: "Apply" })).toHaveAttribute("href", /example.org/);
  await expect(evidence.getByText("No conclusive link check in the last seven days.")).toBeVisible();
  await page.keyboard.press("Escape");
  await page.reload();
  await expectLatestResponse(page, "Found 3 matching internships.");
  await say(page, "Remote within India works too. Only show confirmed paid roles.");
  await expect(page.getByText("Confirmed paid", { exact: true })).toBeVisible();
  const orbit = page.getByRole("article", { name: "Platform API Intern" });
  await expect(orbit.getByText("Eligibility not stated")).toBeVisible();
  await say(page, "Why is the second one here? Am I eligible?");
  await expect(evidence).toBeVisible();
  await page.keyboard.press("Escape");
  await pebble.getByRole("button", { name: "Save internship" }).click();
  await expect(page.getByText("Internship saved.")).toBeVisible();
  await pebble.getByRole("button", { name: "Add to comparison" }).click();
  await orbit.getByRole("button", { name: "Add to comparison" }).click();
  await page.getByRole("button", { name: "Compare 2" }).click();
  await expect(page.getByRole("dialog", { name: "Compare roles" })).toBeVisible();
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
  await page.goto("/search/");
  await expect(page.getByText("Fixture demo")).toBeVisible();
  const keyword = page.getByRole("textbox", { name: "Direct keyword search" });
  await expect(page.getByRole("button", { name: "Run keyword search" })).toBeEnabled();
  await keyword.fill("golang");
  await page.getByRole("button", { name: "Run keyword search" }).click();
  await openRefine(page);
  await expectLatestResponse(page, "Found 1 matching internship.");
  await page.getByRole("button", { name: "Filters", exact: true }).click();
  await page.getByRole("textbox", { name: "Office cities" }).fill("Delhi NCR");
  await page.getByRole("button", { name: "Apply", exact: true }).click();
  await expect(page.getByText("No roles match", { exact: true })).toBeVisible();
  for (const width of [320, 360, 375, 390, 414, 768, 1024, 1440]) {
    await page.setViewportSize({ width, height: 850 });
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width);
  }
});

test("filter dialog traps focus, returns it to the opener, and reflows at zoom-equivalent widths", async ({ page }) => {
  await page.goto("/search/");
  const filters = page.getByRole("button", { name: "Filters", exact: true });
  await expect(filters).toBeEnabled();
  await filters.focus();
  await page.keyboard.press("Enter");
  const dialog = page.getByRole("dialog", { name: "Edit search filters" });
  await expect(dialog).toBeVisible();
  const close = dialog.getByRole("button", { name: "Close dialog" });
  await expect(close).toBeFocused();
  await page.keyboard.press("Shift+Tab");
  await expect(dialog.getByRole("button", { name: "Save preferences" })).toBeFocused();
  await page.keyboard.press("Escape");
  await expect(dialog).toBeHidden();
  await expect(filters).toBeFocused();

  for (const width of [720, 512]) {
    await page.setViewportSize({ width, height: 900 });
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width);
  }
});

test("alerts opt-in uses the current session's saved preferences", async ({ page }) => {
  await page.goto("/search/");
  await expect(page.getByText("Fixture demo")).toBeVisible();
  const filters = page.getByRole("button", { name: "Filters", exact: true });
  await expect(filters).toBeEnabled();
  await filters.click();
  await page.getByRole("button", { name: "Save preferences" }).click();
  await expect(page.getByText("Preferences saved for new searches.")).toBeVisible();
  await page.getByRole("link", { name: "Alerts" }).click();
  await expect(page.getByRole("heading", { name: "Alerts" })).toBeVisible();
  await page.getByRole("button", { name: "Turn on daily digest" }).click();
  await expect(page.getByRole("button", { name: "Turn off daily digest" })).toBeVisible();
  await page.reload();
  await expect(page.getByRole("button", { name: "Turn off daily digest" })).toBeVisible();
});

test("an empty search explains an earlier exclusion and offers a one-click recovery", async ({ page }) => {
  await page.goto("/search/");
  await openRefine(page);
  await page.getByRole("button", { name: "Backend internships in Delhi NCR" }).click();
  await expectLatestResponse(page, "Found 3 matching internships.");
  await say(page, "Remote within India works too. Only show confirmed paid roles.");
  await say(page, "Only roles that explicitly accept my batch.");
  await say(page, "Actually, remote only.");
  await expect(page.getByText("No roles match", { exact: true })).toBeVisible();
  await page.getByText("Check an earlier result", { exact: true }).click();
  await page.getByRole("button", { name: "Backend Engineering Intern", exact: true }).click();
  const evidence = page.getByRole("region", { name: "Employer evidence" });
  await expect(evidence.getByText("No employer-confirmed location matches the search.")).toBeVisible();
  await page.keyboard.press("Escape");
  await page.getByRole("button", { name: "Include unspecified graduation rules 1 match" }).click();
  await expect(page.getByRole("article", { name: "Platform API Intern" })).toBeVisible();
  await expect(page.getByText("Confirmed paid", { exact: true })).toBeVisible();
});

test("a shared role URL selects the detail and browser Back closes the mobile view", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/search/");
  await expect(page.getByRole("button", { name: "Run keyword search" })).toBeEnabled();
  const first = page.getByRole("article").first();
  const id = await first.getAttribute("data-job-id");
  const title = await first.getAttribute("aria-label");
  expect(id).not.toBeNull();
  expect(title).not.toBeNull();
  if (!id || !title) throw new Error("The first result is missing its title or identifier.");
  await first.getByRole("button", { name: title }).click();
  await expect(page).toHaveURL(new RegExp(`[?&]job=${id}`));
  await expect(page.getByRole("region", { name: "Employer evidence" })).toBeVisible();
  await page.goBack();
  await expect(page).not.toHaveURL(/[?&]job=/);
  await expect(page.getByRole("region", { name: "Employer evidence" })).not.toBeVisible();
});

test("open role details detect a changed revision", async ({ page }) => {
  let detailReads = 0;
  let releaseOlder: () => void = () => {};
  const newerDelivered = new Promise<void>((resolve) => { releaseOlder = resolve; });
  await page.route("**/v1/jobs/**", async (route) => {
    const details = !route.request().url().includes("/why-not");
    const first = details && detailReads++ === 0;
    const response = await route.fetch();
    const data = await response.json();
    if (first) await newerDelivered;
    else if (details) data.revision += 1;
    await route.fulfill({ response, json: data });
    if (details && !first) releaseOlder();
  });
  await page.goto("/search/");
  await openRefine(page);
  await page.getByText("Service diagnostics").click();
  await expect(page.getByText(/API build: .*Normalizer:/)).toBeVisible();
  await expect(page.getByText(/Worker: (unknown|healthy|stale)/)).toBeVisible();
  await page.getByRole("button", { name: "Backend internships in Delhi NCR" }).click();
  await expectLatestResponse(page, "Found 3 matching internships.");
  const older = page.waitForResponse((response) => response.url().includes("/v1/jobs/A") &&
    !response.url().includes("/why-not") && !response.url().includes("/traces"));
  await page.getByRole("article", { name: "Backend Engineering Intern" })
    .getByRole("button", { name: "Backend Engineering Intern" }).click();
  await older;
  const evidence = page.getByRole("region", { name: "Employer evidence" });
  await expect(evidence.getByText("Loading source details…")).toBeHidden();
  await expect(evidence.getByText("This posting changed after these results", { exact: false })).toBeVisible();
  await expect(evidence.locator(".detail-status")).toContainText("Revision 2");
});


test("home opens the board, applies quick filters and saves its criteria for alerts", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "Find your next engineering role" })).toBeVisible();
  await expect(page.getByRole("region", { name: "Refine search" })).toBeHidden();
  expect(await page.evaluate(() => getComputedStyle(document.body).fontFamily)).toContain("instrument");
  const remote = page.getByRole("button", { name: "Remote from India" });
  const paid = page.getByRole("button", { name: "Paid only" });
  await remote.click();
  await expect(remote).toHaveAttribute("aria-pressed", "true");
  await paid.click();
  await expect(paid).toHaveAttribute("aria-pressed", "true");
  await page.getByRole("button", { name: "Get alerts" }).click();
  const saved = page.waitForResponse((response) => response.url().endsWith("/me/profile") && response.request().method() === "PUT");
  await page.getByRole("button", { name: "Save and open alerts" }).click();
  expect((await saved).request().postDataJSON().preferences).toMatchObject({
    locations: [{ mode: "remote", country: "IN" }],
    pay_policy: "confirmed_paid",
  });
  await expect(page.getByRole("button", { name: "Turn on daily digest" })).toBeVisible();
});

test("removing a batch also clears its dependent explicit eligibility filter", async ({ page }) => {
  await page.goto("/search/");
  await say(page, "I graduate in 2028. Only roles that explicitly accept my batch.");
  await expect(page.getByRole("button", { name: "Remove Explicit eligibility filter" })).toBeVisible();
  await page.getByRole("button", { name: "Remove Class of 2028 filter" }).click();
  await expect(page.getByRole("button", { name: "Remove Class of 2028 filter" })).toBeHidden();
  await expect(page.getByRole("button", { name: "Remove Explicit eligibility filter" })).toBeHidden();
});


test("larger boards reveal more results without reordering the visible roles", async ({ page }) => {
  await page.route("**/v1/search", async (route) => {
    const response = await route.fetch();
    const result = await response.json();
    result.cards = Array.from({ length: 25 }, (_, index) => ({
      ...result.cards[0], id: `synthetic-${index}`, title: `Synthetic internship ${index + 1}`,
    }));
    await route.fulfill({ response, json: result });
  });
  await page.goto("/");
  const roles = page.getByRole("region", { name: "Search results" }).getByRole("article");
  await expect(roles).toHaveCount(20);
  await page.getByRole("button", { name: "Load more" }).click();
  await expect(roles).toHaveCount(25);
  await expect(roles.first()).toHaveAttribute("aria-label", "Synthetic internship 1");
  await expect(roles.last()).toHaveAttribute("aria-label", "Synthetic internship 25");
});


test("global remote browse preserves country restrictions and offers worldwide-only search", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("button", { name: "Global remote jobs" }).click();
  await expect(page.getByRole("heading", { name: "Find your next remote job" })).toBeVisible();
  await expect(page.getByRole("region", { name: "Search results" }).getByText(/US only/).first()).toBeVisible();
  const turn = page.waitForResponse((response) =>
    response.url().endsWith("/turns") && response.request().method() === "POST");
  await page.getByRole("button", { name: "Worldwide only" }).click();
  expect((await turn).request().postDataJSON().criteria).toMatchObject({
    career_stage: "any", placement: "remote", locations: [{ mode: "remote", country: "WORLD" }],
  });
  await expect(page.getByRole("button", { name: "Worldwide only" })).toHaveAttribute("aria-pressed", "true");
});
