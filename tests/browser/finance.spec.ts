import { readFileSync } from "node:fs";
import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";

const route = "./#financial-operational-explorer";

test("loads the browse index only and filters report observations before grouping", async ({
  page,
}) => {
  const requests: string[] = [];
  page.on("request", (request) =>
    requests.push(new URL(request.url()).pathname),
  );
  await page.goto(route);
  await expect(page.getByText("620 providers · 2,903 reports")).toBeVisible();
  expect(
    requests
      .filter((path) => path.includes("/finance/"))
      .map((path) => path.split("/").pop()),
  ).toEqual(["manifest.json", "index.json"]);
  expect(
    requests.some((path) =>
      /\/population\/|texas-cms-providers|synthetic-texas|SyntheticWorkspace|\/geography\//.test(
        path,
      ),
    ),
  ).toBe(false);
  await page.getByRole("button", { name: "Next", exact: true }).click();
  await expect(page.getByText("13–24 of 620 providers")).toBeVisible();
  await page.getByRole("button", { name: "CMS CCN", exact: true }).click();
  await expect(
    page.getByRole("columnheader", { name: "CMS CCN" }),
  ).toHaveAttribute("aria-sort", "ascending");
  await page.getByText("Report and provider filters", { exact: true }).click();
  await page.getByRole("searchbox").fill("450035 Houston");
  await page.getByLabel("CMS cohort", { exact: true }).selectOption("2024");
  await page
    .getByLabel("Fiscal period duration", { exact: true })
    .selectOption("short");
  await expect(page.getByText("1 provider · 1 report")).toBeVisible();
  await expect(
    page.getByRole("row", { name: /ST JOSEPH MEDICAL CENTER.*1 of 5/ }),
  ).toBeVisible();
  await page
    .getByLabel("Fiscal period duration", { exact: true })
    .selectOption("extended");
  await expect(page.getByText(/No providers match/)).toBeVisible();
  await page.getByRole("button", { name: "Reset filters" }).click();
  await expect(page.getByText("620 providers · 2,903 reports")).toBeVisible();
});

test("inspects report evidence, compares explicit selections and exports exact measurements", async ({
  page,
}) => {
  await page.goto(route);
  await page.getByRole("searchbox").fill("450024");
  const profile = page.getByRole("link", {
    name: "Open profile for CCN 450024",
  });
  await profile.focus();
  await page.keyboard.press("Enter");
  await expect(
    page.getByRole("heading", { name: /Provider financial profile/ }),
  ).toBeFocused();
  await page.getByRole("button", { name: "Inspect report 833656" }).click();
  await expect(
    page.getByRole("heading", { name: "Cost report 833656" }),
  ).toBeFocused();
  await page.getByText("CMS source provenance", { exact: true }).click();
  await expect(page.getByText("Source SHA-256", { exact: true })).toBeVisible();
  await page
    .getByRole("row", { name: /Historical bed occupancy proxy/ })
    .getByText("Formula and inputs", { exact: true })
    .click();
  await expect(
    page
      .getByRole("row", { name: /Historical bed occupancy proxy/ })
      .getByText(/Denominator must be positive/),
  ).toBeVisible();
  await page.getByRole("button", { name: "Add to comparison" }).click();
  await page.getByLabel("Fiscal report", { exact: true }).selectOption({
    label: "2023-09-30 · 2023 cohort · report 822108 · Annual length",
  });
  await page.getByRole("button", { name: "Add to comparison" }).click();
  await page.getByRole("button", { name: /Compare reports/ }).click();
  await expect(
    page.getByRole("heading", { name: "Compare cost reports" }),
  ).toBeFocused();
  await expect(
    page.getByText(/selected reports come from multiple CMS cohorts/),
  ).toBeVisible();
  await expect(
    page.getByRole("columnheader", { name: /833656/ }),
  ).toBeVisible();
  const jsonPending = page.waitForEvent("download");
  await page.getByRole("button", { name: "JSON", exact: true }).click();
  const json = JSON.parse(
    readFileSync(await (await jsonPending).path(), "utf8"),
  );
  expect(json.reports).toHaveLength(2);
  expect(json.indicator_definitions).toHaveLength(60);
  expect(json.reports[0]).toMatchObject({
    ccn: "450024",
    report_number: "833656",
    fiscal_start: "2023-10-01",
    duration_days: 366,
    measurements: { net_patient_revenue: { value: expect.any(String) } },
  });
  const csvPending = page.waitForEvent("download");
  await page.getByRole("button", { name: "CSV", exact: true }).click();
  const csv = readFileSync(await (await csvPending).path(), "utf8");
  expect(csv).toContain("net_patient_revenue value [nominal_USD;");
  expect(csv).toContain('"450024","833656"');
  await page
    .getByRole("navigation", { name: "Financial workspace views" })
    .getByRole("button", { name: "Browse providers" })
    .click();
  await profile.click();
  await page.getByRole("button", { name: "Inspect report 823115" }).click();
  await page.getByRole("button", { name: "Add to comparison" }).click();
  await page.getByRole("button", { name: "Inspect report 813351" }).click();
  await expect(
    page.getByRole("button", { name: "Add to comparison" }),
  ).toBeDisabled();
  await page.getByRole("button", { name: /Compare reports/ }).click();
  await expect(
    page.getByRole("columnheader", { name: /823115/ }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Remove 822108" }).click();
  await page.getByRole("button", { name: "Remove 823115" }).click();
  await expect(
    page.getByText(/1 selected\. Choose a fiscal report/),
  ).toBeVisible();
});

test("compares eligible denominators and exposes scope and quality on the production build", async ({
  page,
}) => {
  await page.goto(route);
  await page.getByRole("button", { name: "Financial overview" }).click();
  await expect(
    page
      .getByRole("table", { name: "" })
      .last()
      .getByRole("row", { name: /Patient-service margin/ }),
  ).toBeVisible();
  await expect(
    page.getByText(/eligible annual-length observations/),
  ).toBeVisible();
  await page.getByRole("button", { name: "Operational overview" }).click();
  await expect(
    page.getByRole("row", { name: /Historical bed occupancy proxy/ }),
  ).toBeVisible();
  await expect(
    page.getByText(/Occupancy uses reported bed days/),
  ).toBeVisible();
  const pending = page.waitForEvent("download");
  await page.getByRole("button", { name: "Summary JSON" }).click();
  const summary = JSON.parse(
    readFileSync(await (await pending).path(), "utf8"),
  );
  expect(summary).toMatchObject({
    selected_reports: 2903,
    selected_ccns: 620,
    eligible_reports: expect.any(Number),
  });
  expect(summary.indicators).toHaveLength(15);
  const axe = await new AxeBuilder({ page })
    .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"])
    .analyze();
  expect(axe.violations).toEqual([]);
  await page.getByRole("button", { name: "Data quality" }).click();
  await expect(
    page.getByRole("rowheader", { name: /balance sheet discrepancy/i }),
  ).toBeVisible();
  await expect(
    page.getByRole("heading", { name: "Measurement availability" }),
  ).toBeVisible();
});

test("downloads filtered and complete exports on request with distinct data loading", async ({
  page,
}) => {
  const requests: string[] = [];
  page.on("request", (request) =>
    requests.push(new URL(request.url()).pathname),
  );
  await page.goto(route);
  await page.getByRole("searchbox").fill("450024 El Paso");
  const download = async (label: string) => {
    const pending = page.waitForEvent("download");
    await page
      .getByText(label, { exact: false })
      .locator("..")
      .getByRole("button", { name: "JSON", exact: true })
      .click();
    return JSON.parse(readFileSync(await (await pending).path(), "utf8"));
  };
  const filtered = await download("Filtered selection");
  expect(filtered.reports).toHaveLength(5);
  expect(
    requests
      .filter((path) => path.includes(".json") && path.includes("/finance/"))
      .some((path) => path.endsWith("/reports.json")),
  ).toBe(false);
  const complete = await download("Complete approved release");
  expect(complete.reports).toHaveLength(2903);
  expect(
    new Set(complete.reports.map((report: { ccn: string }) => report.ccn)).size,
  ).toBe(620);
  expect(
    requests.filter((path) => path.endsWith("/finance/reports.json")),
  ).toHaveLength(1);
});

test("rejects tampered index and retries a failed provider history request", async ({
  page,
}) => {
  await page.route(
    "**/finance/index.json",
    async (request) => {
      const response = await request.fetch();
      const bytes = await response.body();
      bytes[30] = bytes[30]! ^ 1;
      await request.fulfill({ response, body: bytes });
    },
    { times: 1 },
  );
  await page.route(
    "**/finance/providers/450024.json",
    (request) => request.fulfill({ status: 503 }),
    { times: 1 },
  );
  await page.goto(`${route}?ccn=450024`);
  await expect(page.getByRole("alert")).toHaveText(/SHA-256 integrity/);
  await page.getByRole("button", { name: "Retry" }).click();
  await expect(page.getByRole("alert")).toHaveText(/HTTP 503/);
  await page.getByRole("button", { name: "Retry" }).click();
  await expect(page.getByLabel("Fiscal report", { exact: true })).toBeVisible();
});

test("links exact identifiers from Provider Explorer and explains unavailable histories", async ({
  page,
}) => {
  const requests: string[] = [];
  page.on("request", (request) => requests.push(request.url()));
  await page.goto("./#provider-explorer");
  const search = page.getByRole("searchbox", { name: "Provider search" });
  await search.fill("45035E");
  await page
    .getByRole("button", { name: "TEXAS GULF SULPHUR CO HOSP", exact: true })
    .first()
    .click();
  await expect(
    page.getByRole("dialog").getByText(/Cost report history unavailable/),
  ).toBeVisible();
  await page.keyboard.press("Escape");
  await search.fill("450024");
  await page
    .getByRole("button", {
      name: "UNIVERSITY MEDICAL CENTER OF EL PASO",
      exact: true,
    })
    .first()
    .click();
  expect(requests.some((url) => url.includes("/finance/"))).toBe(false);
  await page
    .getByRole("link", { name: "View CMS cost report history" })
    .click();
  await expect(
    page.getByRole("heading", { name: "Provider financial profile · 450024" }),
  ).toBeVisible();
  await expect(page.getByLabel("Fiscal report", { exact: true })).toBeVisible();
});

test("reviews mobile overflow, keyboard controls and axe results for browse and profile", async ({
  page,
}) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto(route);
  const search = page.getByRole("searchbox");
  await search.focus();
  await page.keyboard.type("450024");
  await expect(search).toHaveValue("450024");
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(
    390,
  );
  const analyze = () =>
    new AxeBuilder({ page })
      .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"])
      .analyze();
  expect((await analyze()).violations).toEqual([]);
  await page.getByRole("link", { name: "Open profile for CCN 450024" }).click();
  await page.getByRole("button", { name: "Inspect report 833656" }).click();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(
    390,
  );
  expect((await analyze()).violations).toEqual([]);
});
