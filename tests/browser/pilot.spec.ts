import { readFile } from "node:fs/promises";
import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";

test("switches state-scoped provider releases and keeps discovery lazy", async ({
  page,
}) => {
  const requests: string[] = [];
  page.on("request", (request) =>
    requests.push(new URL(request.url()).pathname),
  );
  await page.goto("./#overview");
  await expect(
    page.getByRole("heading", { name: "Search the pilot" }),
  ).toBeVisible();
  expect(requests.filter((path) => path.includes("/pilot/"))).toEqual([]);
  await page.getByLabel("Search for").selectOption("provider");
  await page.getByLabel("Provider search coverage").selectOption("pilot");
  await page.getByLabel("Name or exact identifier").fill("190002");
  await page.getByRole("button", { name: "Load provider search" }).click();
  await expect(page.getByText(/190002.*Louisiana/).first()).toBeVisible();
  await page.locator(".research-search-results a").first().click();
  await expect(page).toHaveURL(/provider-explorer\?ccn=190002&state=22/);
  await expect(
    page.getByRole("heading", { name: "Louisiana Provider Explorer" }),
  ).toBeVisible();
  await expect(page.getByText("713", { exact: true }).first()).toBeVisible();
  expect(
    requests.some((path) =>
      /\/finance\/|\/population\/|\/history\//.test(path),
    ),
  ).toBe(false);
  await page.getByLabel("Research state").selectOption("40");
  await expect(
    page.getByRole("heading", { name: "Oklahoma Provider Explorer" }),
  ).toBeVisible();
  await expect(page.getByText("469", { exact: true }).first()).toBeVisible();
});

test("loads a Louisiana parish and its requested tract partition with responsive controls", async ({
  page,
}) => {
  const paths: string[] = [];
  page.on("request", (request) => paths.push(new URL(request.url()).pathname));
  await page.setViewportSize({ width: 390, height: 900 });
  await page.goto(
    "./#community-population-explorer?state=22&geoid=22071000100",
  );
  await expect(page.getByText("64 parishes")).toBeVisible();
  await expect(page.getByText("4,657,757").first()).toBeVisible();
  await expect(page.getByText("Tract, parish, and Louisiana")).toBeVisible();
  expect(
    paths
      .filter((name) => name.includes("/tracts/"))
      .every((name) => /22071\.(?:json|geojson)$/.test(name)),
  ).toBe(true);
  expect(paths.some((name) => name.includes("/releases/40-"))).toBe(false);
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(
    390,
  );
  const audit = await new AxeBuilder({ page })
    .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"])
    .analyze();
  expect(audit.violations).toEqual([]);
});

test("matches the independently calculated mixed study, defers maps and imports its versioned settings", async ({
  page,
}) => {
  const paths: string[] = [];
  page.on("request", (request) => paths.push(new URL(request.url()).pathname));
  await page.goto("./#community-reports?state=40");
  await expect(
    page.getByRole("article", { name: "Oklahoma community health profile" }),
  ).toBeVisible();
  expect(
    paths.some(
      (path) =>
        /counties\.(?:json|geojson)$/.test(path) ||
        path.includes("/releases/22-"),
    ),
  ).toBe(false);
  await page.getByLabel("Study GEOIDs").fill("40109, 22071");
  await page.getByLabel("Other statewide reference").selectOption("22");
  await page.getByLabel("Report title").fill("Cross-state report");
  await page.getByRole("button", { name: "Update preview" }).click();
  const report = page.getByRole("article", { name: "Cross-state report" });
  await expect(report.getByText("138,098 / 1,160,091")).toBeVisible();
  await expect(report.getByText(/Study and reference overlap/)).toBeVisible();
  const [exported] = await Promise.all([
    page.waitForEvent("download"),
    page.getByRole("button", { name: "Report JSON" }).click(),
  ]);
  const result = JSON.parse(await readFile((await exported.path())!, "utf8"));
  expect(result.configuration.schemaVersion).toBe(2);
  expect(
    result.stateSources.map((entry: { state: string }) => entry.state).sort(),
  ).toEqual(["22", "40"]);
  const observation = result.analysis.study.measures.find(
    (item: { definition: { key: string } }) =>
      item.definition.key === "uninsured",
  );
  expect(observation.value[0]).toBeCloseTo(11.904066146535056, 10);
  expect(observation.value[1]).toBeCloseTo(0.27242904696243847, 10);
  await page.getByRole("button", { name: "Load report maps" }).click();
  await expect(report.locator(".community-figure svg")).toHaveCount(2);
  await page.reload();
  await page.locator('input[type="file"]').setInputFiles({
    name: "reproduce.json",
    mimeType: "application/json",
    buffer: Buffer.from(JSON.stringify(result.configuration)),
  });
  await expect(report).toBeVisible();
  await page.getByLabel("Study GEOIDs").fill("22, 22071");
  await page.getByRole("button", { name: "Update preview" }).click();
  await expect(page.getByRole("alert")).toContainText("nested");
});

test("keeps a failed state manifest scoped and recovers through retry", async ({
  page,
}) => {
  await page.route("**/releases/22-*/state-manifest.json", async (route) =>
    route.fulfill({ status: 503 }),
  );
  await page.goto("./#provider-explorer?state=22");
  await expect(page.getByRole("alert")).toContainText("HTTP 503");
  await page.unroute("**/releases/22-*/state-manifest.json");
  await page.getByRole("button", { name: "Retry provider directory" }).click();
  await expect(page.getByText("713", { exact: true }).first()).toBeVisible();
  await page.goto("./#provider-explorer?state=02");
  await expect(page.getByRole("alert")).toContainText(
    "no approved pilot release",
  );
});

test("uses exact Louisiana financial identity and expands the peer pool only on request", async ({
  page,
}) => {
  const paths: string[] = [];
  page.on("request", (request) => paths.push(new URL(request.url()).pathname));
  await page.goto("./#financial-operational-explorer?state=22&ccn=190002");
  await expect(
    page.getByRole("heading", { name: "Provider financial profile · 190002" }),
  ).toBeVisible();
  await expect(page.getByText("1,033", { exact: true }).first()).toBeVisible();
  expect(paths.some((path) => path.includes("/releases/40-"))).toBe(false);
  await page.getByRole("button", { name: "Peer benchmarks" }).click();
  await expect(page.getByLabel("Peer geography")).toHaveValue("state");
  await page.getByLabel("Peer geography").selectOption("pilot");
  await expect(page.getByLabel("Benchmark subject report")).toBeVisible();
  expect(
    paths.some(
      (path) =>
        path.includes("/releases/40-") &&
        path.endsWith("/history/peer-values.json"),
    ),
  ).toBe(true);
  expect(
    paths.some((path) => path.endsWith("/financial-history/peer-values.json")),
  ).toBe(true);
});

test("reproduces the prespecified historical pairs in both new states", async ({
  page,
}) => {
  for (const scenario of [
    {
      state: "22",
      name: "Louisiana",
      ccn: "190002",
      delta: "-17705632",
      earlier: "836876",
      later: "839285",
    },
    {
      state: "40",
      name: "Oklahoma",
      ccn: "370001",
      delta: "46787030",
      earlier: "767089",
      later: "797410",
    },
  ]) {
    await page.goto(
      `./#financial-operational-explorer?state=${scenario.state}&ccn=${scenario.ccn}`,
    );
    await expect(
      page.getByRole("heading", {
        name: `Provider financial profile · ${scenario.ccn}`,
      }),
    ).toBeVisible();
    await page.getByRole("button", { name: "Historical analysis" }).click();
    await expect(
      page.getByRole("heading", { name: `${scenario.name} reporting panels` }),
    ).toBeVisible();
    await expect(
      page.getByRole("img", { name: /Fiscal observations/ }),
    ).toBeVisible();
    const pending = page.waitForEvent("download");
    await page.getByRole("button", { name: "Export pairs JSON" }).click();
    const artifact = JSON.parse(
      await readFile((await (await pending).path())!, "utf8"),
    );
    const pair = artifact.rows.find(
      (row: {
        earlier: { report_number: string };
        later: { report_number: string };
      }) =>
        row.earlier.report_number === scenario.earlier &&
        row.later.report_number === scenario.later,
    );
    expect(pair).toMatchObject({
      decision: "structural_only",
      absolute_nominal: scenario.delta,
      earlier: { ccn: scenario.ccn },
      later: { ccn: scenario.ccn },
    });
  }
});
