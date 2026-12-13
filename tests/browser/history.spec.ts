import { readFileSync } from "node:fs";
import { expect, test } from "@playwright/test";
import AxeBuilder from "@axe-core/playwright";

const route = "./#financial-operational-explorer";
const axeTags = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"];

test("loads historical analysis on demand and exports actual fiscal comparisons", async ({
  page,
}) => {
  const requests: string[] = [];
  page.on("request", (request) =>
    requests.push(new URL(request.url()).pathname),
  );
  await page.goto(`${route}?ccn=450011`);
  await expect(
    page.getByRole("heading", { name: /Provider financial profile/ }),
  ).toBeVisible();
  expect(requests.some((path) => path.includes("/financial-history/"))).toBe(
    false,
  );
  await page.getByRole("button", { name: "Historical analysis" }).click();
  await expect(
    page.getByRole("heading", { name: "Historical financial analysis" }),
  ).toBeFocused();
  await expect(page.getByLabel("Reporting provider")).toHaveValue("450011");
  await page.getByLabel("Monetary basis").selectOption("real");
  await expect(
    page.getByRole("img", { name: /Fiscal observations/ }),
  ).toBeVisible();
  const pairs = page.getByRole("region", { name: "Historical pair decisions" });
  await expect(
    pairs.getByRole("row", { name: /2021-06-30 → 2022-06-30/ }),
  ).toContainText("Documented enrollment transaction");
  await expect(
    pairs.getByRole("row", { name: /2021-06-30 → 2022-06-30/ }),
  ).toContainText("Unavailable");
  await page
    .getByLabel("Reporting panel", { exact: true })
    .selectOption("balanced");
  await expect(
    page
      .getByRole("region", { name: "Historical panel results" })
      .getByRole("row", { name: /2024/ }),
  ).toContainText("213 / 216");
  const pending = page.waitForEvent("download");
  await page.getByRole("button", { name: "Export pairs JSON" }).click();
  const doc = JSON.parse(readFileSync(await (await pending).path(), "utf8"));
  expect(doc.sources.cpi.reference).toBe("313.689");
  expect(
    doc.rows.find(
      (row: { decision: string }) => row.decision === "documented_change",
    ),
  ).toMatchObject({
    absolute_nominal: null,
    absolute_real: null,
    earlier: { ccn: "450011", source_release: expect.any(String) },
  });
  expect(
    requests.some(
      (path) =>
        path.endsWith("peer-values.json") ||
        path.endsWith("/finance/reports.json"),
    ),
  ).toBe(false);
  const axe = await new AxeBuilder({ page }).withTags(axeTags).analyze();
  expect(axe.violations).toEqual([]);
});

test("calculates peer distributions, exports membership, and withholds small samples on mobile", async ({
  page,
}) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto(route);
  await page.getByRole("button", { name: "Peer benchmarks" }).click();
  await page.getByLabel("Reporting provider").selectOption("451323");
  await page
    .getByLabel("Benchmark subject report")
    .selectOption({ label: "2024-09-30 · 2024 cohort · report 832679" });
  await expect(page.getByText(/63 valid peers of 63 eligible/)).toBeVisible();
  await expect(page.getByRole("row", { name: /Peer median/ })).toContainText(
    "$13,848,077",
  );
  await page.getByText(/Inspect peer membership/).click();
  await expect(
    page.getByRole("region", { name: "Eligible peer membership" }),
  ).toBeVisible();
  const pending = page.waitForEvent("download");
  await page.getByRole("button", { name: "Export peers CSV" }).click();
  const csv = readFileSync(await (await pending).path(), "utf8");
  expect(csv.split("\r\n")).toHaveLength(64);
  expect(csv).toContain("observation_id");
  await page.getByLabel("Match reported rurality").check();
  await expect(page.getByText(/Benchmark unavailable/)).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Export benchmark JSON" }),
  ).toBeDisabled();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(
    390,
  );
  const axe = await new AxeBuilder({ page }).withTags(axeTags).analyze();
  expect(axe.violations).toEqual([]);
});

test("historical loading can recover after a same-size manifest tamper", async ({
  page,
}) => {
  await page.route(
    "**/financial-history/manifest.json",
    async (route) => {
      const response = await route.fetch();
      const bytes = await response.body();
      bytes[10] = bytes[10]! ^ 1;
      await route.fulfill({ response, body: bytes });
    },
    { times: 1 },
  );
  await page.goto(route);
  await page.getByRole("button", { name: "Historical analysis" }).click();
  await expect(page.getByRole("alert")).toContainText("SHA-256");
  await page.getByRole("button", { name: "Retry" }).click();
  await expect(
    page.getByRole("heading", { name: "Texas reporting panels" }),
  ).toBeVisible();
});
