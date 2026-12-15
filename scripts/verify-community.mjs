import assert from "node:assert/strict";
import { mkdir, readFile, readdir, writeFile } from "node:fs/promises";
import path from "node:path";
import { performance } from "node:perf_hooks";
import { gzipSync } from "node:zlib";
import { chromium, devices } from "@playwright/test";

const base = process.argv[2] ?? "http://127.0.0.1:4174/hospitalscope/";
const output = ".hospital-data/phase6";
const examples = path.join(output, "examples");
const verification = JSON.parse(
  await readFile(path.join(output, "reference-cases.json")),
);
await mkdir(examples, { recursive: true });
const browser = await chromium.launch();
const selected = [
  "population",
  "age_under_18",
  "age_65_plus",
  "below_poverty",
  "median_household_income",
  "uninsured",
  "any_disability",
  "households_no_vehicle",
  "households_limited_english",
  "group_quarters",
  "census_population",
  "density",
  "land",
];

async function download(page, name) {
  const [result] = await Promise.all([
    page.waitForEvent("download"),
    page.getByRole("button", { name, exact: true }).click(),
  ]);
  return readFile(await result.path());
}

async function loadReportMaps(page) {
  const button = page.getByRole("button", {
    name: "Load report maps",
    exact: true,
  });
  if (await button.isVisible()) await button.click();
  await page.locator(".community-figure svg").first().waitFor();
}

async function importConfig(page, configuration) {
  const start = performance.now();
  await page.locator("input[type=file]").setInputFiles({
    name: "configuration.json",
    mimeType: "application/json",
    buffer: Buffer.from(JSON.stringify(configuration)),
  });
  await page
    .getByRole("article", { name: configuration.title, exact: true })
    .waitFor();
  await page
    .getByText("Configuration restored and preview reproduced.", {
      exact: true,
    })
    .waitFor();
  return performance.now() - start;
}

async function updatePreview(page, configuration) {
  await page.getByLabel("Report title").fill(configuration.title);
  await page.getByLabel("Study GEOIDs").fill(configuration.study.join(", "));
  const start = performance.now();
  await page.getByRole("button", { name: "Update preview" }).click();
  await page
    .getByRole("article", { name: configuration.title, exact: true })
    .waitFor();
  return performance.now() - start;
}

function checkEstimate(actual, expected) {
  if (expected === null) assert.equal(typeof actual, "object");
  else
    assert.ok(
      Math.abs(actual - expected) <= 1e-8,
      `Expected ${expected}; got ${actual}`,
    );
}

function checkReport(report, expected) {
  const { analysis } = report;
  assert.deepEqual(analysis.study.ids, expected.study);
  assert.deepEqual(analysis.references[0].ids, [expected.reference]);
  assert(analysis.references[0].overlaps);
  assert.equal(analysis.population.value[0], expected.population[0]);
  checkEstimate(analysis.population.value[1], expected.population[1]);
  const value = (key) =>
    analysis.study.measures.find((row) => row.definition.key === key);
  assert.equal(value("census_population").value[0], expected.censusPopulation);
  assert.equal(value("group_quarters").value[0], expected.groupQuarters);
  assert.equal(value("land").value[0], expected.landKm2);
  const uninsured = value("uninsured");
  for (const [actual, independent] of [
    [uninsured.value[0], expected.uninsured.estimate],
    [uninsured.value[1], expected.uninsured.margin],
    [uninsured.numerator[0], expected.uninsured.numerator],
    [uninsured.denominator[0], expected.uninsured.denominator],
  ])
    checkEstimate(actual, independent);
  const difference = analysis.references[0].comparisons.find(
    (row) => row.indicator === "uninsured",
  );
  checkEstimate(difference.difference, expected.differencePoints);
  assert.equal(difference.inference, "descriptive_only");
  if (expected.study.length > 1)
    assert.equal(
      value("median_household_income").method,
      "median_not_additive",
    );
}

function config(baseConfig, entry, i = "") {
  return {
    ...baseConfig,
    title: `${entry.members.join(" and ")} community research${i}`,
    date: "2026-12-13",
    template: entry.name === "brewster" ? "chna" : "community",
    study: entry.study,
    references: [{ ids: [entry.reference], label: entry.referenceName }],
    indicators: selected,
  };
}

async function distSizes() {
  const files = await readdir("dist", { recursive: true, withFileTypes: true });
  const totals = {
    all: 0,
    public: 0,
    js: 0,
    css: 0,
    workspaceJs: 0,
    workspaceJsGzip: 0,
    mainJs: 0,
    mainJsGzip: 0,
  };
  for (const file of files.filter((entry) => entry.isFile())) {
    const bytes = await readFile(path.join(file.parentPath, file.name));
    totals.all += bytes.length;
    if (!file.parentPath.startsWith(path.join("dist", "assets")))
      totals.public += bytes.length;
    if (file.name.endsWith(".js")) totals.js += bytes.length;
    if (file.name.endsWith(".css")) totals.css += bytes.length;
    if (/^CommunityReports-.*\.js$/.test(file.name)) {
      totals.workspaceJs = bytes.length;
      totals.workspaceJsGzip = gzipSync(bytes).length;
    }
    if (/^index-.*\.js$/.test(file.name)) {
      totals.mainJs = bytes.length;
      totals.mainJsGzip = gzipSync(bytes).length;
    }
  }
  return totals;
}

const performanceSamples = {};
const limit = 3;
try {
  const sampleContext = await browser.newContext({
    viewport: { width: 1440, height: 1050 },
  });
  const app = await sampleContext.newPage();
  await app.goto(`${base}#community-reports`);
  await app.getByRole("article").waitFor();
  const baseConfig = JSON.parse(await download(app, "Export configuration"));
  assert.equal(baseConfig.protocolSha256, verification.protocolSha256);
  for (const entry of verification.cases) {
    const configuration = config(baseConfig, entry);
    await importConfig(app, configuration);
    const exported = await download(app, "Report JSON");
    checkReport(JSON.parse(exported), entry);
    await writeFile(
      path.join(examples, `${entry.name}.configuration.json`),
      JSON.stringify(configuration, null, 2),
    );
    await writeFile(path.join(examples, `${entry.name}.report.json`), exported);
    await writeFile(
      path.join(examples, `${entry.name}.csv`),
      await download(app, "Report CSV"),
    );
    await loadReportMaps(app);
    const pdf = await app.pdf({
      preferCSSPageSize: true,
      printBackground: true,
      path: path.join(examples, `${entry.name}.pdf`),
    });
    assert(pdf.length > 20000);
    if (entry.name === "harris-montgomery") {
      await app.evaluate(() => globalThis.scrollTo(0, 0));
      await app.screenshot({ path: path.join(output, "atlas-desktop.png") });
      await app.locator(".community-paper-header").scrollIntoViewIfNeeded();
      await app.evaluate(() =>
        globalThis.scrollTo(
          0,
          globalThis.document
            .querySelector(".community-paper")
            .getBoundingClientRect().top +
            globalThis.scrollY -
            18,
        ),
      );
      await app.screenshot({ path: path.join(output, "report-desktop.png") });
    }
  }
  await sampleContext.close();

  for (const profile of ["desktop", "mobile", "constrainedMobile"]) {
    const mobile = profile !== "desktop";
    const samples = [];
    for (let i = 0; i < limit; i++) {
      const context = await browser.newContext(
        mobile
          ? devices["Pixel 7"]
          : { viewport: { width: 1440, height: 1000 } },
      );
      const page = await context.newPage();
      if (mobile) {
        const session = await context.newCDPSession(page);
        await session.send("Network.enable");
        await session.send(
          "Network.emulateNetworkConditions",
          profile === "mobile"
            ? {
                offline: false,
                latency: 60,
                downloadThroughput: 1250000,
                uploadThroughput: 1250000,
              }
            : {
                offline: false,
                latency: 150,
                downloadThroughput: 200000,
                uploadThroughput: 95000,
              },
        );
        await session.send("Emulation.setCPUThrottlingRate", { rate: 4 });
      }
      const start = performance.now();
      await page.goto(`${base}#community-reports`, {
        waitUntil: "domcontentloaded",
      });
      await page
        .getByRole("article", { name: "Texas community health profile" })
        .waitFor();
      const countyReadyMs = performance.now() - start;
      const resources = await page.evaluate(() =>
        performance.getEntriesByType("resource").map((entry) => ({
          name: new URL(entry.name).pathname,
          transfer: entry.transferSize,
          decoded: entry.decodedBodySize,
        })),
      );
      const mapStart = performance.now();
      await page.getByRole("button", { name: "Load atlas map" }).click();
      await loadReportMaps(page);
      await page
        .getByRole("region", { name: /Study area choropleth/ })
        .waitFor();
      const mapReadyMs = performance.now() - start;
      const mapsOnRequestMs = performance.now() - mapStart;
      const county = verification.cases[0];
      const tract = verification.cases.find(
        ({ name }) => name === "harris-uncertain-tract",
      );
      const multi = verification.cases.find(
        ({ name }) => name === "harris-montgomery",
      );
      await page
        .getByRole("button", { name: "Add Texas reference", exact: true })
        .click();
      const countyMs = await updatePreview(
        page,
        config(baseConfig, county, " warm"),
      );
      const tractColdMs = await updatePreview(
        page,
        config(baseConfig, tract, " cold"),
      );
      await loadReportMaps(page);
      const tractWarmMs = await updatePreview(
        page,
        config(baseConfig, tract, " warm"),
      );
      const multiMs = await updatePreview(
        page,
        config(baseConfig, multi, " warm"),
      );
      const exportStart = performance.now();
      const json = await download(page, "Report JSON");
      const exportMs = performance.now() - exportStart;
      await loadReportMaps(page);
      const printStart = performance.now();
      await page.pdf({ preferCSSPageSize: true, printBackground: true });
      const printMs = performance.now() - printStart;
      if (profile === "mobile" && i === 0) {
        await page.evaluate(() => globalThis.scrollTo(0, 0));
        await page.screenshot({
          path: path.join(output, "workspace-mobile.png"),
        });
      }
      samples.push({
        countyReadyMs,
        mapReadyMs,
        mapsOnRequestMs,
        countyMs,
        tractColdMs,
        tractWarmMs,
        multiMs,
        exportMs,
        exportBytes: json.length,
        printMs,
        resources,
      });
      await context.close();
    }
    performanceSamples[profile] = samples;
  }
  await writeFile(
    path.join(output, "performance.json"),
    JSON.stringify(
      { build: await distSizes(), runs: performanceSamples },
      null,
      2,
    ),
  );
  console.log(
    `Verified ${verification.cases.length} reports including CSV, JSON and Letter PDF. ${examples}`,
  );
} finally {
  await browser.close();
}
