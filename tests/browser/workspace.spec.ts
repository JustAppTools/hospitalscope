import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";

const open = "./";
const demoData = "**/assets/synthetic-texas-*.json";
const regionAsset = "**/geography/region.geojson";

test("static subpath starts offline from third-party hosts with an initialized Texas map", async ({
  page,
}) => {
  const outside: string[] = [];
  const errors: string[] = [];
  page.on("pageerror", (error) => errors.push(error.message));
  await page.route("**/*", (route) => {
    const url = new URL(route.request().url());
    if (url.hostname !== "127.0.0.1") {
      outside.push(url.href);
      return route.abort();
    }
    return route.continue();
  });
  await page.goto(open);
  const map = page.getByRole("region", { name: "Interactive Texas map" });
  await expect(
    page.getByRole("heading", { name: "Impact Simulator", exact: true }),
  ).toBeVisible();
  await expect(page.getByText("Synthetic demonstration data.")).toBeVisible();
  await expect(
    map.getByRole("button", { name: /Select Bluebonnet Crossing/ }),
  ).toBeVisible();
  await expect(map.locator(".leaflet-geography-pane path")).toHaveCount(262);
  const marker = map.getByRole("button", { name: /Select Pinewake/ });
  const before = await marker.boundingBox();
  await page.getByRole("button", { name: "Zoom in", exact: true }).click();
  await expect.poll(() => marker.boundingBox()).not.toEqual(before);
  await page.getByRole("button", { name: "Reset map view" }).click();
  await expect.poll(() => marker.boundingBox()).toEqual(before);
  await map.focus();
  await page.keyboard.press("ArrowLeft");
  await expect.poll(() => marker.boundingBox()).not.toEqual(before);
  expect(outside).toEqual([]);
  expect(errors).toEqual([]);
});

test("explorer search, class and availability filters synchronize map selection", async ({
  page,
}) => {
  await page.goto("./#hospital-explorer");
  const search = page.getByRole("searchbox", { name: "Facility search" });
  await search.fill("Piney");
  await expect(page.getByText("1 facility found")).toBeVisible();
  await page
    .getByRole("checkbox", { name: "Available facilities only" })
    .check();
  await expect(
    page.getByText("No facilities match your search and filters."),
  ).toBeVisible();
  await page.getByRole("button", { name: "Clear search and filters" }).click();
  await page.getByLabel("Classification").selectOption("critical-access");
  await search.fill("Copper");
  const marker = page.getByRole("button", { name: /Select Copper Mesa/ });
  await marker.click();
  await expect(marker).toHaveAttribute("aria-pressed", "true");
  await expect(page.getByText("Licensed beds", { exact: true })).toBeVisible();
  await expect(page.getByText("23", { exact: true })).toBeVisible();
});

test("closure updates map, distances and population assignments, and reset restores baseline", async ({
  page,
}) => {
  await page.goto(open);
  const mean = page.getByRole("row", { name: /Weighted mean distance/ });
  const baseline = await mean.getByRole("cell").first().innerText();
  await page.getByLabel("Distance threshold").fill("35");
  await page.getByRole("button", { name: "Run closure simulation" }).click();
  await expect(
    page.getByRole("status").filter({ hasText: "Hypothetical closure" }),
  ).toContainText("Bluebonnet Crossing Hospital");
  await expect(
    page.getByRole("button", {
      name: /Select Bluebonnet Crossing Hospital on map \(hypothetical closure\)/i,
    }),
  ).toBeVisible();
  await expect(mean.getByRole("cell").first()).toHaveText(baseline);
  await expect(mean.getByRole("cell").last()).not.toHaveText(baseline);
  await expect(mean.getByRole("cell").last()).toHaveText(/\d+\.\d mi/);
  await expect(
    page.getByRole("row", { name: /Residents beyond 35 mi/ }),
  ).toBeVisible();
  await page.getByText("Population assignments (32 locations)").click();
  await expect(page.getByRole("row", { name: /Primrose Ridge/ })).toContainText(
    "Farther away",
  );
  await page.getByRole("button", { name: "Reset scenario" }).click();
  await expect(
    page.getByText("Baseline network", { exact: true }),
  ).toBeVisible();
  await expect(mean.getByRole("cell").last()).toHaveText("—");
  await expect(page.getByLabel("Distance threshold")).toHaveValue("50");
});

test("unavailable targets and invalid thresholds disable closure", async ({
  page,
}) => {
  await page.goto(open);
  const target = page.getByLabel("Hospital to close");
  const run = page.getByRole("button", { name: "Run closure simulation" });
  await target.selectOption("cedar-veil");
  await expect(run).toBeDisabled();
  await expect(
    page.getByText("Choose an available hospital to run a closure."),
  ).toBeVisible();
  await target.selectOption("bluebonnet-crossing");
  await page.getByLabel("Distance threshold").fill("-1");
  await expect(run).toBeDisabled();
  await expect(
    page.getByText("Enter a finite, nonnegative distance in miles."),
  ).toBeVisible();
  await page.getByLabel("Distance threshold").fill("0");
  await expect(run).toBeEnabled();
});

test("dataset validation error is actionable and a retry can recover", async ({
  page,
}) => {
  await page.route(
    demoData,
    (route) => route.fulfill({ json: { facilities: [] } }),
    { times: 1 },
  );
  await page.goto(open);
  await expect(page.getByRole("alert")).toContainText("Dataset unavailable");
  await expect(page.getByRole("alert")).toContainText("metadata");
  await page.getByRole("button", { name: "Retry loading" }).click();
  await expect(
    page.getByRole("heading", { name: "Accessibility map" }),
  ).toBeVisible();
});

test("a background boundary error leaves analytical controls and markers available", async ({
  page,
}) => {
  await page.route(regionAsset, (route) => route.fulfill({ status: 503 }));
  await page.goto(open);
  await expect(
    page.getByText("Some boundaries are unavailable.", { exact: false }),
  ).toBeVisible();
  await expect(
    page.getByRole("button", {
      name: /Select Bluebonnet Crossing on map|Select Bluebonnet Crossing Hospital on map/,
    }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Run closure simulation" }).click();
  await expect(
    page.getByRole("status").filter({ hasText: "Hypothetical closure" }),
  ).toBeVisible();
});

test("keyboard users can skip, choose map facilities and navigate reference pages", async ({
  page,
}) => {
  await page.goto(open);
  await page.keyboard.press("Tab");
  await expect(
    page.getByRole("link", { name: "Skip to main content" }),
  ).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("main")).toBeFocused();
  const marker = page.getByRole("button", { name: /Select Copper Mesa/ });
  await marker.focus();
  await page.keyboard.press("Space");
  await expect(page.getByLabel("Hospital to close")).toHaveValue("copper-mesa");
  const nav = page.getByRole("navigation", { name: "Main navigation" });
  for (const title of [
    "Overview",
    "Hospital Explorer",
    "Data Sources",
    "Methodology",
    "About",
  ]) {
    if (title !== "Overview") {
      const summary = nav.getByText(
        title === "Hospital Explorer" ? "Simulations" : "Research & Methods",
        { exact: true },
      );
      await summary.focus();
      await page.keyboard.press("Enter");
    }
    await nav.getByRole("link", { name: title }).focus();
    await page.keyboard.press("Enter");
    await expect(
      page.getByRole("heading", { level: 1, name: title }),
    ).toBeFocused();
  }
});

test("mobile and tablet layouts fit without page-wide scrolling and navigation works", async ({
  page,
}) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto(open);
  await expect(
    page.getByRole("heading", { name: "Accessibility comparison" }),
  ).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(
    390,
  );
  const navToggle = page.getByRole("button", { name: "Open navigation" });
  await navToggle.focus();
  await page.keyboard.press("Enter");
  await page.keyboard.press("Tab");
  await expect(
    page
      .getByRole("navigation", { name: "Main navigation" })
      .getByRole("link", { name: "Overview" }),
  ).toBeFocused();
  await page
    .getByRole("navigation", { name: "Main navigation" })
    .getByText("Simulations", { exact: true })
    .click();
  await page
    .getByRole("navigation")
    .getByRole("link", { name: "Hospital Explorer" })
    .click();
  await expect(
    page.getByRole("heading", { level: 1, name: "Hospital Explorer" }),
  ).toBeVisible();
  await expect(navToggle).toBeVisible();
  await expect(page.getByRole("searchbox")).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(
    390,
  );
  await page.setViewportSize({ width: 768, height: 1024 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(
    768,
  );
});

test("axe finds no WCAG A or AA violations in the baseline and applied simulator", async ({
  page,
}) => {
  await page.goto(open);
  await expect(
    page.getByRole("button", { name: "Run closure simulation" }),
  ).toBeEnabled();
  const violations = async () =>
    (
      await new AxeBuilder({ page })
        .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"])
        .analyze()
    ).violations;
  expect(await violations()).toEqual([]);
  await page.getByRole("button", { name: "Run closure simulation" }).click();
  await expect(
    page.getByRole("status").filter({ hasText: "Hypothetical closure" }),
  ).toBeVisible();
  expect(await violations()).toEqual([]);
});
