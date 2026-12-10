import { readFileSync } from "node:fs";
import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";

const route = "./#provider-explorer";
const release = "**/data/texas-cms-providers.v1.json";

test("loads only the approved directory on a static subpath and keeps synthetic requests separate", async ({
  page,
}) => {
  const isolated: string[] = [];
  await page.route("**/*", (request) => {
    const url = new URL(request.request().url());
    if (
      url.hostname !== "127.0.0.1" ||
      /synthetic-texas|SyntheticWorkspace-|\/geography\/|\.csv$/i.test(
        url.pathname,
      )
    ) {
      isolated.push(url.pathname);
      return request.abort();
    }
    return request.continue();
  });
  await page.goto(route);
  await expect(
    page.getByRole("heading", { level: 1, name: "Texas Provider Explorer" }),
  ).toBeVisible();
  await expect(page.getByText("Observed CMS data")).toBeVisible();
  await expect(page.getByText("1,133 matching observations")).toBeVisible();
  await expect(
    page.getByRole("region", { name: "Interactive Texas map" }),
  ).toHaveCount(0);
  await page
    .getByRole("link", { name: "Data and methodology", exact: true })
    .click();
  await expect(
    page.getByRole("heading", {
      name: "How provider observations are compared",
    }),
  ).toBeVisible();
  expect(isolated).toEqual([]);
});

test("searches across names and postal codes, compares independent source rows, and restores focus", async ({
  page,
}) => {
  await page.goto(route);
  const search = page.getByRole("searchbox", { name: "Provider search" });
  await search.fill("450024 El Paso 79905");
  await expect(page.getByText("2 matching observations")).toBeVisible();
  const open = page
    .getByRole("button", {
      name: "UNIVERSITY MEDICAL CENTER OF EL PASO",
      exact: true,
    })
    .first();
  await open.focus();
  await page.keyboard.press("Enter");
  const detail = page.getByRole("dialog");
  await expect(detail).toBeVisible();
  await detail.getByText("Field-level provenance").click();
  await expect(
    detail.getByText("Source file SHA-256", { exact: false }),
  ).toBeVisible();
  await detail.getByRole("button", { name: "Compare sources" }).click();
  await expect(
    detail.getByRole("row", {
      name: /Facility classification.*Source definitions differ/,
    }),
  ).toBeVisible();
  await expect(
    detail.getByRole("row", {
      name: /Reported emergency services.*Incomplete evidence/,
    }),
  ).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(detail).toHaveCount(0);
  await expect(open).toBeFocused();
});

test("supports historical filters, sorting, page changes, and an actionable empty state", async ({
  page,
}) => {
  await page.goto(route);
  await page.getByRole("button", { name: "Next page" }).click();
  await expect(page.getByText("Page 2 of 46")).toBeVisible();
  await page
    .getByRole("columnheader", { name: "Provider", exact: true })
    .getByRole("button")
    .click();
  await expect(
    page.getByRole("columnheader", { name: "Provider", exact: true }),
  ).toHaveAttribute("aria-sort", "descending");
  await expect(page.getByText("Page 1 of 46")).toBeVisible();
  await page.getByLabel("Observation history").selectOption("terminated");
  await expect(page.getByText("936 matching observations")).toBeVisible();
  await expect(
    page.getByText(/Physical closure requires separate evidence/),
  ).toBeVisible();
  await page.getByLabel("Reported emergency services").selectOption("yes");
  await expect(
    page.getByRole("heading", { name: "No matching observations" }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Clear search and filters" }).click();
  await expect(page.getByText("1,133 matching observations")).toBeVisible();
});

test("downloads matching observations as CSV and the complete release as attributable JSON", async ({
  page,
}) => {
  await page.goto(route);
  await page.getByRole("searchbox", { name: "Provider search" }).fill("450024");
  await expect(page.getByText("2 matching observations")).toBeVisible();
  await page.getByText("Export", { exact: true }).click();
  const csvPending = page.waitForEvent("download");
  await page.getByRole("button", { name: "Download CSV" }).click();
  const csv = await csvPending;
  expect(csv.suggestedFilename()).toBe(
    "hospitalscope-texas-providers-filtered.csv",
  );
  const csvText = readFileSync(await csv.path(), "utf8");
  expect(csvText.trim().split("\r\n")).toHaveLength(3);
  expect(csvText).toContain("reported_emergency_services_state");
  await page.getByLabel("Export scope").selectOption("all");
  const jsonPending = page.waitForEvent("download");
  await page.getByRole("button", { name: "Download JSON" }).click();
  const document = JSON.parse(
    readFileSync(await (await jsonPending).path(), "utf8"),
  );
  expect(document).toMatchObject({
    scope: "all",
    observation_count: 2070,
    distinct_provider_ids: 1602,
    unit: "provider_observation",
  });
  expect(document.observations[0].fields.provider_id).toMatchObject({
    value: expect.any(String),
    provenance: { source_id: "cms-pos-qies" },
  });
});

test("rejects a tampered same-size response and allows retry", async ({
  page,
}) => {
  await page.route(
    release,
    async (request) => {
      const original = await request.fetch();
      const bytes = Buffer.from(await original.body());
      bytes[30] = (bytes[30] ?? 0) ^ 1;
      await request.fulfill({ response: original, body: bytes });
    },
    { times: 1 },
  );
  await page.goto(route);
  await expect(page.getByRole("alert")).toContainText(
    "failed its SHA-256 integrity check",
  );
  await page.getByRole("button", { name: "Retry provider directory" }).click();
  await expect(page.getByText("1,133 matching observations")).toBeVisible();
});

test("fits a narrow screen and passes axe in browse, comparison and overview views", async ({
  page,
}) => {
  await page.setViewportSize({ width: 320, height: 810 });
  await page.goto(route);
  await expect(page.getByText("1,133 matching observations")).toBeVisible();
  const testAxe = async () => {
    const result = await new AxeBuilder({ page })
      .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"])
      .analyze();
    expect(
      result.violations.map(({ id, nodes }) => ({
        id,
        nodes: nodes.map(({ target }) => target),
      })),
    ).toEqual([]);
  };
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(
    320,
  );
  await expect(page.getByLabel("Sort results")).toBeVisible();
  await testAxe();
  await page.getByRole("searchbox", { name: "Provider search" }).fill("450024");
  await page
    .getByRole("button", {
      name: "UNIVERSITY MEDICAL CENTER OF EL PASO",
      exact: true,
    })
    .first()
    .click();
  await page.getByRole("button", { name: "Compare sources" }).click();
  await testAxe();
  await page.keyboard.press("Escape");
  await page.getByRole("button", { name: "Inventory overview" }).click();
  await expect(
    page.getByRole("heading", { name: "Emergency reporting · Care Compare" }),
  ).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(
    320,
  );
  await testAxe();
});
