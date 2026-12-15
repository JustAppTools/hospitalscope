import assert from "node:assert/strict";
import { mkdir, readFile, writeFile } from "node:fs/promises";
import path from "node:path";
import { chromium, devices } from "@playwright/test";

const base = process.argv[2] ?? "http://127.0.0.1:4174/hospitalscope/";
const work = ".hospital-data/phase7a";
const output = path.join(work, "browser");
const truth = JSON.parse(
  await readFile(path.join(work, "verification.json"), "utf8"),
);
const referenceNames = {
  22: "Louisiana",
  40: "Oklahoma",
  22071: "Orleans Parish, Louisiana",
  40109: "Oklahoma County, Oklahoma",
};
await mkdir(output, { recursive: true });
const browser = await chromium.launch();

async function download(page, name) {
  const [file] = await Promise.all([
    page.waitForEvent("download"),
    page.getByRole("button", { name, exact: true }).click(),
  ]);
  return readFile(await file.path());
}

function closeTo(actual, expected) {
  if (expected === null) assert.equal(typeof actual, "object");
  else
    assert.ok(
      Math.abs(actual - expected) < 1e-8,
      `${actual} differs from ${expected}`,
    );
}

async function capture(page, name) {
  await page.evaluate(() => globalThis.scrollTo(0, 0));
  await page.screenshot({ path: path.join(output, `${name}.png`) });
}

try {
  const page = await browser.newPage({
    viewport: { width: 1440, height: 1020 },
  });
  await page.goto(`${base}#community-reports?state=40`);
  await page.getByRole("article").waitFor();
  const config = JSON.parse(await download(page, "Export configuration"));
  assert.equal(config.protocolSha256, truth.protocol);
  for (const [i, item] of truth.cases.entries()) {
    const title = `${item.label} study`;
    const configuration = {
      ...config,
      title,
      date: "2026-12-13",
      study: item.study,
      references: [
        { label: referenceNames[item.reference], ids: [item.reference] },
      ],
    };
    await page.locator("input[type=file]").setInputFiles({
      name: "pilot.json",
      mimeType: "application/json",
      buffer: Buffer.from(JSON.stringify(configuration)),
    });
    await page.getByRole("article", { name: title, exact: true }).waitFor();
    const exportData = await download(page, "Report JSON");
    const { analysis } = JSON.parse(exportData);
    assert.deepEqual(analysis.study.ids, item.study);
    const row = analysis.study.measures.find(
      (entry) => entry.definition.key === "uninsured",
    );
    closeTo(row.numerator[0], item.n);
    closeTo(row.denominator[0], item.d);
    closeTo(row.value[0], item.estimate);
    closeTo(row.value[1], item.moe);
    const difference = analysis.references[0].comparisons.find(
      (entry) => entry.indicator === "uninsured",
    );
    closeTo(difference.difference, item.difference);
    assert.equal(difference.inference, "descriptive_only");
    assert.equal(analysis.population.value[0], item.population2024ACS);
    assert.equal(
      analysis.study.measures.find(
        (entry) => entry.definition.key === "census_population",
      ).value[0],
      item.population2020,
    );
    await writeFile(path.join(output, `case-${i + 1}.json`), exportData);
    await writeFile(
      path.join(output, `case-${i + 1}.csv`),
      await download(page, "Report CSV"),
    );
    if ([4, 5, 6].includes(i)) {
      const maps = page.getByRole("button", { name: "Load report maps" });
      if (await maps.isVisible()) await maps.click();
      const expected = new Set(item.study.map((id) => id.slice(0, 2))).size;
      await page.waitForFunction(
        (count) =>
          globalThis.document.querySelectorAll(".community-figure svg")
            .length === count,
        expected,
      );
      const names = {
        4: "oklahoma-comparison",
        5: "louisiana-comparison",
        6: "cross-state-custom",
      };
      await page.pdf({
        path: path.join(output, `${names[i]}.pdf`),
        preferCSSPageSize: true,
        printBackground: true,
      });
      await page.locator(".community-paper-header").scrollIntoViewIfNeeded();
      await page.screenshot({ path: path.join(output, `${names[i]}.png`) });
    }
  }

  for (const entry of truth.finance) {
    const name = entry.state === "40" ? "oklahoma" : "louisiana";
    await page.goto(
      `${base}#provider-explorer?state=${entry.state}&ccn=${entry.ccn}`,
    );
    await page
      .getByRole("cell", { name: entry.ccn, exact: true })
      .first()
      .waitFor();
    await capture(page, `${name}-providers`);
    await page.goto(
      `${base}#community-population-explorer?state=${entry.state}`,
    );
    await page
      .getByRole("region", { name: /choropleth/ })
      .first()
      .waitFor();
    await capture(page, `${name}-population`);
    await page.goto(
      `${base}#financial-operational-explorer?state=${entry.state}&ccn=${entry.ccn}`,
    );
    await page
      .getByRole("heading", {
        name: `Provider financial profile · ${entry.ccn}`,
      })
      .waitFor();
    await capture(page, `${name}-finance`);
    await page.getByRole("button", { name: "Peer benchmarks" }).click();
    const report = page.getByLabel("Benchmark subject report");
    await report.waitFor();
    const selected = await report
      .locator("option")
      .filter({ hasText: entry.exactReports[1].report })
      .getAttribute("value");
    assert(selected);
    await report.selectOption(selected);
    const [file] = await Promise.all([
      page.waitForEvent("download"),
      page
        .getByRole("button", { name: "Export benchmark JSON", exact: true })
        .click(),
    ]);
    const payload = JSON.parse(await readFile(await file.path(), "utf8"));
    assert.equal(payload.valid_peers, entry.peerExample.valid);
    const { p10, p25, median, p75, p90 } = payload.rows[0];
    assert.deepEqual([p10, p25, median, p75, p90], entry.peerExample.quantiles);
    await writeFile(
      path.join(output, `${name}-peer.json`),
      JSON.stringify(payload, null, 2),
    );
  }
  await page.close();

  const switching = {};
  for (const profile of ["desktop", "mobile", "constrainedMobile"]) {
    const samples = [];
    for (let trial = 0; trial < 3; trial++) {
      const context = await browser.newContext(
        profile === "desktop"
          ? { viewport: { width: 1440, height: 1000 } }
          : devices["Pixel 7"],
      );
      const page = await context.newPage();
      if (profile !== "desktop") {
        const session = await context.newCDPSession(page);
        await session.send("Network.enable");
        const constrained = profile === "constrainedMobile";
        await session.send("Network.emulateNetworkConditions", {
          offline: false,
          latency: constrained ? 150 : 60,
          downloadThroughput: constrained ? 200000 : 1250000,
          uploadThroughput: constrained ? 95000 : 1250000,
        });
        await session.send("Emulation.setCPUThrottlingRate", { rate: 4 });
      }
      const start = performance.now();
      await page.goto(`${base}#community-reports?state=40`, {
        waitUntil: "domcontentloaded",
      });
      await page
        .getByRole("article", { name: "Oklahoma community health profile" })
        .waitFor();
      const readyMs = performance.now() - start;
      const resources = await page.evaluate(() =>
        globalThis.performance
          .getEntriesByType("resource")
          .reduce((sum, item) => sum + item.transferSize, 0),
      );
      const change = performance.now();
      await page.getByLabel("Research state").selectOption("22");
      await page
        .getByRole("article", { name: "Louisiana community health profile" })
        .waitFor();
      const switchMs = performance.now() - change;
      samples.push({ readyMs, switchMs, transferBytes: resources });
      await context.close();
    }
    switching[profile] = samples;
  }
  await writeFile(
    path.join(output, "state-switching.json"),
    JSON.stringify(switching, null, 2),
  );
  console.log(
    `Production Chromium matched ${truth.cases.length} pilot cases and two financial peer samples.`,
  );
} finally {
  await browser.close();
}
