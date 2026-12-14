import { readFileSync } from "node:fs";
import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";

const route = "./#community-reports";

test("builds a custom county report with exact weighted results and no institutional or tract downloads", async ({
  page,
}) => {
  const requests: string[] = [];
  page.on("request", (request) =>
    requests.push(new URL(request.url()).pathname),
  );
  await page.goto(route);
  await expect(
    page.getByRole("heading", { name: "Texas community health profile" }),
  ).toBeVisible();
  await page
    .getByRole("searchbox", { name: "Find a geography" })
    .fill("Harris");
  await page
    .getByRole("button", { name: "Add Harris County to study area" })
    .click();
  await page
    .getByRole("searchbox", { name: "Find a geography" })
    .fill("Montgomery");
  await page
    .getByRole("button", { name: "Add Montgomery County to study area" })
    .click();
  await page.getByRole("button", { name: "Add Texas reference" }).click();
  await page.getByLabel("Report title").fill("Harris and Montgomery profile");
  await page.getByRole("button", { name: "Update preview" }).click();
  const report = page.getByRole("article", {
    name: "Harris and Montgomery profile",
  });
  await expect(report.getByText(/5,522,735/).first()).toBeVisible();
  await expect(report.getByText("1,108,219 / 5,491,751")).toBeVisible();
  await expect(
    report.getByText("20.2%", { exact: true }).first(),
  ).toBeVisible();
  await expect(
    report.getByText(/combined median cannot be calculated/),
  ).toBeVisible();
  await expect(report.getByText(/Study and reference overlap/)).toBeVisible();
  await expect(report.getByText("Sources and methods")).toBeVisible();
  const [download] = await Promise.all([
    page.waitForEvent("download"),
    page.getByRole("button", { name: "Report JSON" }).click(),
  ]);
  const rows = JSON.parse(readFileSync((await download.path())!, "utf8"));
  expect(rows.analysis.study.ids).toEqual(["48201", "48339"]);
  expect(rows.analysis.references[0].overlaps).toBe(true);
  const [csv] = await Promise.all([
    page.waitForEvent("download"),
    page.getByRole("button", { name: "Report CSV" }).click(),
  ]);
  expect(readFileSync((await csv.path())!, "utf8")).toContain(
    "ratio_of_sums_approximate_subset",
  );
  expect(
    requests.some(
      (path) =>
        path.includes("/tracts/") ||
        path.includes("/finance/") ||
        path.includes("/data/") ||
        path.includes("/financial-history/"),
    ),
  ).toBe(false);
});

test("loads one requested tract partition, reproduces it from a local configuration, and keeps notes as text", async ({
  page,
}) => {
  const requests: string[] = [];
  page.on("request", (request) =>
    requests.push(new URL(request.url()).pathname),
  );
  await page.goto(route);
  await page.getByLabel("Map geography").selectOption("48201");
  await page
    .getByRole("searchbox", { name: "Find a geography" })
    .fill("48201250901");
  await page
    .getByRole("button", { name: /Add Census Tract .* to study area/ })
    .click();
  await page.getByRole("button", { name: "Add containing county" }).click();
  await page.getByLabel("Report title").fill("A Harris tract");
  await page.getByLabel("Report date").fill("2026-12-13");
  await page.getByLabel("Template").selectOption("chna");
  await page.getByText("Report sections and notes", { exact: true }).click();
  await page.getByLabel("Researcher notes", { exact: true }).check();
  await page
    .getByLabel("Non-sensitive research notes")
    .fill("Review the estimates with the project team.");
  await page.getByRole("button", { name: "Update preview" }).click();
  const report = page.getByRole("article", { name: "A Harris tract" });
  await expect(report.getByText("CHNA planning prompts")).toBeVisible();
  await expect(
    report.getByText("Review the estimates with the project team."),
  ).toBeVisible();
  await expect(report.getByText("2026-12-13")).toBeVisible();
  await expect(report.getByText("2.2%", { exact: true }).first()).toBeVisible();
  await expect(
    report.getByText(/2020–2024 ACS five-year/).first(),
  ).toBeVisible();
  const tracts = requests.filter((path) => path.includes("/tracts/"));
  expect(tracts.some((path) => path.endsWith("48201.json"))).toBe(true);
  expect(tracts.every((path) => /48201\.(json|geojson)$/.test(path))).toBe(
    true,
  );
  await page.getByRole("button", { name: "Save locally" }).click();
  const [download] = await Promise.all([
    page.waitForEvent("download"),
    page.getByRole("button", { name: "Export configuration" }).click(),
  ]);
  const payload = readFileSync((await download.path())!);
  await page.reload();
  await page
    .getByRole("button", { name: "Restore local configuration" })
    .click();
  await expect(report).toBeVisible();
  await page.getByRole("button", { name: "Clear local configuration" }).click();
  await page.locator('input[type="file"]').setInputFiles({
    name: "report.json",
    mimeType: "application/json",
    buffer: payload,
  });
  await expect(
    page.getByText("Configuration restored and preview reproduced."),
  ).toBeVisible();
  const tampered = {
    ...JSON.parse(payload.toString("utf8")),
    notes: "<script>alert(1)</script>",
  };
  await page.locator('input[type="file"]').setInputFiles({
    name: "bad.json",
    mimeType: "application/json",
    buffer: Buffer.from(JSON.stringify(tampered)),
  });
  await expect(page.getByRole("alert")).toContainText("plain text");
  await expect(report).toBeVisible();
});

test("rejects unavailable geography and restores a failed boundary while the table remains usable", async ({
  page,
}) => {
  let failed = false;
  await page.route("**/population/tracts/48339.geojson", async (route) => {
    if (!failed) {
      failed = true;
      await route.fulfill({ status: 503, body: "unavailable" });
    } else await route.continue();
  });
  await page.goto(route);
  await page.getByLabel("Map geography").selectOption("48339");
  await expect(
    page.getByRole("button", { name: "Retry map", exact: true }),
  ).toBeVisible();
  await expect(
    page.getByRole("region", { name: "Geographic selection table" }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Retry map", exact: true }).click();
  await expect(
    page.getByRole("region", { name: /Study area choropleth/ }),
  ).toBeVisible();
  await page.getByLabel("Study GEOIDs").fill("48339, 48339690101");
  await page.getByRole("button", { name: "Update preview" }).click();
  await expect(page.getByRole("alert")).toContainText(
    "nested geographic identifiers",
  );
  await page.getByLabel("Study GEOIDs").fill("48339000000");
  await page.getByRole("button", { name: "Update preview" }).click();
  await expect(page.getByRole("alert")).toContainText(
    "absent from the approved population release",
  );
});

test("only loads explicitly selected institutional evidence and prints the report without editing controls", async ({
  page,
}) => {
  await page.goto(route);
  await page
    .getByText("Optional CMS reporting evidence", { exact: true })
    .click();
  await page.getByLabel("CMS Certification Number").fill("450024");
  await page
    .getByRole("button", { name: "Find provider observations" })
    .click();
  const observation = page.getByRole("combobox", {
    name: "Provider observation",
    exact: true,
  });
  await expect(observation).toBeVisible();
  await observation.selectOption({ index: 1 });
  await page.getByRole("button", { name: "Find cost reports" }).click();
  const financial = page.getByRole("combobox", {
    name: "Financial report observation",
  });
  await expect(financial).toBeVisible();
  await financial.selectOption({ index: 1 });
  await page.getByRole("button", { name: "Update preview" }).click();
  const article = page.getByRole("article");
  await expect(article.getByText("Institutional context")).toBeVisible();
  await expect(article.getByText(/fiscal period/).first()).toBeVisible();
  await expect(
    article.getByText(/does not establish its campus locations/),
  ).toBeVisible();
  await page.evaluate(() => {
    window.print = () => {
      document.body.dataset.printRequested = "true";
    };
  });
  await page.getByRole("button", { name: "Print / save PDF" }).click();
  await expect(page.locator("body")).toHaveAttribute(
    "data-print-requested",
    "true",
  );
  await page.emulateMedia({ media: "print" });
  await expect(article).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Update preview" }),
  ).toBeHidden();
  expect(
    (await page.pdf({ preferCSSPageSize: true, printBackground: true }))
      .subarray(0, 5)
      .toString(),
  ).toBe("%PDF-");
});

test("supports keyboard focus and fits the 320 to 1920 pixel viewports with no tested axe violations", async ({
  page,
}) => {
  await page.setViewportSize({ width: 320, height: 900 });
  await page.goto(route);
  await page.keyboard.press("Tab");
  await expect(
    page.getByRole("link", { name: "Skip to main content" }),
  ).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("main")).toBeFocused();
  await expect(
    page.getByRole("heading", { name: "Texas community health profile" }),
  ).toBeVisible();
  for (const width of [320, 390, 768, 1024, 1920]) {
    await page.setViewportSize({ width, height: 900 });
    expect(
      await page.evaluate(() => document.documentElement.scrollWidth),
    ).toBe(width);
  }
  await page.setViewportSize({ width: 390, height: 900 });
  const results = await new AxeBuilder({ page })
    .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"])
    .analyze();
  expect(results.violations).toEqual([]);
});
