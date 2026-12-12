import { readFileSync } from "node:fs";
import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";

const route = "./#community-population-explorer";

test("loads county geography and profiles without unrelated workspaces, selects geography, and keeps fixed breaks", async ({
  page,
}) => {
  const requests: string[] = [];
  page.on("request", (request) =>
    requests.push(new URL(request.url()).pathname),
  );
  await page.goto(route);
  const map = page.getByRole("region", { name: "Texas county choropleth" });
  await expect(map).toBeVisible();
  await expect(map.locator("path")).toHaveCount(254);
  await map.locator("path").first().dispatchEvent("click");
  await expect(
    page.getByRole("heading", { name: "Anderson County", exact: true }),
  ).toBeVisible();
  const search = page.getByRole("searchbox", { name: "County search" });
  await search.fill("48453");
  await page.getByRole("button", { name: /Travis County/ }).click();
  await expect(
    page.getByRole("heading", { name: "Travis County", exact: true }),
  ).toBeVisible();
  await page
    .getByRole("combobox", { name: "Demographic indicator" })
    .selectOption("below_poverty");
  const legend = page.getByRole("region", { name: "Map legend" });
  const before = await legend.innerText();
  await search.fill("Harris");
  await page.getByRole("button", { name: /Harris County/ }).click();
  await page.getByRole("button", { name: "Reset map" }).click();
  await expect(legend).toHaveText(before, { useInnerText: true });
  await expect(
    page.getByRole("heading", { name: "Harris County", exact: true }),
  ).toBeVisible();
  expect(
    requests.filter((path) => path.includes("/population/")).sort(),
  ).toEqual([
    "/hospitalscope/population/counties.geojson",
    "/hospitalscope/population/counties.json",
    "/hospitalscope/population/manifest.json",
  ]);
  expect(
    requests.some(
      (path) =>
        path.includes("/tracts/") ||
        /SyntheticWorkspace|ProviderExplorer|synthetic-texas|texas-cms-providers/.test(
          path,
        ),
    ),
  ).toBe(false);
});

test("loads only the requested tract partition and compares a selected tract with county and Texas", async ({
  page,
}) => {
  const requests: string[] = [];
  page.on("request", (request) =>
    requests.push(new URL(request.url()).pathname),
  );
  await page.goto(route);
  const search = page.getByRole("searchbox", { name: "County search" });
  await search.fill("Anderson");
  await page.getByRole("button", { name: /Anderson County/ }).click();
  await page.getByRole("button", { name: "Explore tracts" }).click();
  const tractSearch = page.getByRole("searchbox", {
    name: "Census tract search",
  });
  await tractSearch.fill("48001950100");
  await page.getByRole("button", { name: /48001950100/ }).click();
  await expect(
    page.getByRole("region", { name: "County census tract choropleth" }),
  ).toBeVisible();
  await expect(
    page
      .getByRole("region", { name: "Tract, county, and Texas" })
      .getByRole("rowheader", { name: /^Texas/ }),
  ).toBeVisible();
  expect(requests.filter((url) => url.includes("/tracts/")).sort()).toEqual([
    "/hospitalscope/population/tracts/48001.geojson",
    "/hospitalscope/population/tracts/48001.json",
  ]);
  const pending = page.waitForEvent("download");
  await page
    .getByRole("combobox", { name: "Dataset", exact: true })
    .selectOption("loaded-tracts");
  await page.getByRole("button", { name: "Download" }).click();
  const download = await pending;
  expect(readFileSync(await download.path(), "utf8")).toContain(
    '"48001950100"',
  );
  await page.getByRole("button", { name: "Counties", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: "Texas counties" }),
  ).toBeVisible();
});

test("compares county estimates with Texas and exports the selected comparison with provenance", async ({
  page,
}) => {
  await page.goto(route);
  await page.getByRole("button", { name: "Compare counties" }).click();
  await page
    .getByRole("combobox", { name: "County 1", exact: true })
    .selectOption("48201");
  await page
    .getByRole("combobox", { name: "County 2", exact: true })
    .selectOption("48113");
  await page
    .getByRole("combobox", { name: "Demographic indicator" })
    .selectOption("uninsured");
  const results = page.getByRole("region", {
    name: "County comparison",
    exact: true,
  });
  await expect(
    results.getByRole("rowheader", { name: /^Harris County/ }),
  ).toBeVisible();
  await expect(
    results.getByRole("rowheader", { name: /^Texas/ }),
  ).toBeVisible();
  await expect(
    results.getByRole("columnheader", { name: "90% interval" }),
  ).toBeVisible();
  await page
    .getByRole("combobox", { name: "Dataset", exact: true })
    .selectOption("county-comparison");
  await page
    .getByRole("combobox", { name: "Format", exact: true })
    .selectOption("json");
  const pending = page.waitForEvent("download");
  await page.getByRole("button", { name: "Download" }).click();
  const output = JSON.parse(readFileSync(await (await pending).path(), "utf8"));
  expect(
    output.observations.map((item: { geoid: string }) => item.geoid),
  ).toEqual(["48201", "48113", "48"]);
  expect(output.attribution).toContain("U.S. Census Bureau");
  expect(output.sources.acs2024.geography_vintage).toBe(2024);
  await page
    .getByRole("checkbox", { name: "Include the Texas statewide estimate" })
    .uncheck();
  await expect(results.getByRole("rowheader", { name: /^Texas/ })).toHaveCount(
    0,
  );
});

test("rejects a same-size tampered boundary and keeps the directory available for retry", async ({
  page,
}) => {
  await page.route(
    "**/population/counties.geojson",
    async (route) => {
      const response = await route.fetch();
      const bytes = Buffer.from(await response.body());
      bytes[12] = (bytes[12] ?? 0) ^ 1;
      await route.fulfill({ response, body: bytes });
    },
    { times: 1 },
  );
  await page.goto(route);
  await expect(page.getByRole("alert")).toContainText("integrity check");
  await expect(
    page.getByRole("searchbox", { name: "County search" }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Retry", exact: true }).click();
  await expect(
    page.getByRole("region", { name: "Texas county choropleth" }),
  ).toBeVisible();
});

test("recovers from an unavailable initial profile download", async ({
  page,
}) => {
  await page.route(
    "**/population/counties.json",
    (route) => route.fulfill({ status: 503 }),
    { times: 1 },
  );
  await page.goto(route);
  await expect(page.getByRole("alert")).toContainText("HTTP 503");
  await page.getByRole("button", { name: "Retry", exact: true }).click();
  await expect(
    page.getByRole("searchbox", { name: "County search" }),
  ).toBeVisible();
});

test("supports keyboard geography and narrow screens without automated accessibility violations", async ({
  page,
}) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto(route);
  const search = page.getByRole("searchbox", { name: "County search" });
  await search.focus();
  await page.keyboard.type("48201");
  const harris = page.getByRole("button", { name: /Harris County/ });
  await harris.focus();
  await page.keyboard.press("Enter");
  await expect(harris).toHaveAttribute("aria-pressed", "true");
  await page.getByRole("link", { name: "View profile" }).focus();
  await page.keyboard.press("Enter");
  await expect(
    page.getByRole("heading", { name: "Harris County", exact: true }),
  ).toBeFocused();
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth),
  ).toBeLessThanOrEqual(390);
  const audit = async () =>
    expect(
      (
        await new AxeBuilder({ page })
          .withTags(["wcag2a", "wcag2aa", "wcag21aa", "wcag22aa"])
          .analyze()
      ).violations,
    ).toEqual([]);
  await audit();
  await page.getByRole("button", { name: "Compare counties" }).click();
  await page
    .getByRole("combobox", { name: "County 1", exact: true })
    .selectOption("48201");
  await page
    .getByRole("combobox", { name: "County 2", exact: true })
    .selectOption("48113");
  await expect(
    page.getByRole("region", { name: "County comparison", exact: true }),
  ).toBeVisible();
  await audit();
});
