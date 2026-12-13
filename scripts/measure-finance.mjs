import { createHash } from "node:crypto";
import { mkdirSync, readFileSync, readdirSync, writeFileSync } from "node:fs";
import { join, basename } from "node:path";
import { gzipSync } from "node:zlib";
import { chromium } from "@playwright/test";

const baseUrl = process.argv[2] ?? "http://127.0.0.1:4174/hospitalscope/";
const out = process.argv[3] ?? ".hospital-data/phase5b";
const screenshots = join(out, "screenshots");
mkdirSync(screenshots, { recursive: true });
const url = new URL("#financial-operational-explorer", baseUrl).href;
const dist = "dist";
const finance = join(dist, "finance");
const runs = 5;

function sizes(path) {
  const bytes = readFileSync(path);
  return { raw: bytes.length, gzip: gzipSync(bytes, { level: 9 }).length };
}

function files(folder) {
  return readdirSync(folder, { recursive: true, withFileTypes: true })
    .filter((entry) => entry.isFile())
    .map((entry) => join(entry.parentPath, entry.name));
}

function total(paths) {
  return paths.map(sizes).reduce(
    (sum, file) => ({
      raw: sum.raw + file.raw,
      gzip: sum.gzip + file.gzip,
    }),
    { raw: 0, gzip: 0 },
  );
}

function stats(list) {
  const ordered = [...list].sort((a, b) => a - b);
  return {
    median: ordered[Math.floor(ordered.length / 2)],
    minimum: ordered[0],
    maximum: ordered.at(-1),
  };
}

function verifyCopy(folder) {
  const paths = files(join("public", folder));
  for (const path of paths) {
    if (!readFileSync(path).equals(readFileSync(join(dist, path.slice(7)))))
      throw new Error(`Production output differs from ${path}`);
  }
  return paths.length;
}

async function time(action) {
  const start = performance.now();
  await action();
  return Math.round(performance.now() - start);
}

const build = files(dist);
const code = build.filter((file) =>
  /(?:^|[\\/])(?:index|FinancialExplorer|iso|links)-.*\.(js|css)$/.test(file),
);
const histories = files(join(finance, "providers"))
  .map((path) => ({ file: basename(path), ...sizes(path) }))
  .sort((a, b) => a.raw - b.raw);
const manifest = readFileSync(join(finance, "manifest.json"));
const result = {
  chromium: "",
  load_profiles: {},
  chunks: Object.fromEntries(code.map((path) => [basename(path), sizes(path)])),
  manifest: {
    ...sizes(join(finance, "manifest.json")),
    sha256: createHash("sha256").update(manifest).digest("hex"),
  },
  dictionary: (() => {
    const { identity_columns, indicators } = JSON.parse(manifest);
    const encoded = Buffer.from(
      JSON.stringify({ identity_columns, indicators }),
    );
    return {
      raw: encoded.length,
      gzip: gzipSync(encoded, { level: 9 }).length,
    };
  })(),
  index: sizes(join(finance, "index.json")),
  overview: sizes(join(finance, "overview.json")),
  complete: sizes(join(finance, "reports.json")),
  history_median: histories[Math.floor(histories.length / 2)],
  history_largest: histories.at(-1),
  published_total: total(files(finance)),
  build_total: total(build),
  existing_assets_byte_verified: {
    provider: verifyCopy("data"),
    population: verifyCopy("population"),
  },
};

const browser = await chromium.launch();
try {
  result.chromium = browser.version();
  for (const [name, settings] of Object.entries({
    desktop: {
      viewport: { width: 1440, height: 1180 },
      cpu: 1,
      mbps: 25,
      latency: 15,
      mobile: false,
    },
    mobile: {
      viewport: { width: 390, height: 844 },
      cpu: 4,
      mbps: 10,
      latency: 60,
      mobile: true,
    },
  })) {
    const trials = [];
    for (let trial = 0; trial < runs; trial += 1) {
      const context = await browser.newContext({
        viewport: settings.viewport,
        isMobile: settings.mobile,
        hasTouch: settings.mobile,
      });
      try {
        const page = await context.newPage();
        const cdp = await context.newCDPSession(page);
        await cdp.send("Network.enable");
        await cdp.send("Network.emulateNetworkConditions", {
          offline: false,
          latency: settings.latency,
          downloadThroughput: (settings.mbps * 1_000_000) / 8,
          uploadThroughput: (settings.mbps * 1_000_000) / 8,
        });
        await cdp.send("Emulation.setCPUThrottlingRate", {
          rate: settings.cpu,
        });
        const browse = await time(async () => {
          await page.goto(url, { waitUntil: "commit" });
          await page.getByText("620 providers · 2,903 reports").waitFor();
        });
        const transfer = await page.evaluate(() => {
          const resources = [
            ...performance.getEntriesByType("navigation"),
            ...performance.getEntriesByType("resource"),
          ];
          return {
            initial: resources.reduce(
              (total, entry) => total + entry.transferSize,
              0,
            ),
            finance: resources
              .filter((entry) =>
                new URL(entry.name).pathname.includes("/finance/"),
              )
              .reduce((total, entry) => total + entry.transferSize, 0),
          };
        });
        const capture = async (view) => {
          if (trial !== 0) return;
          await page.evaluate(() => globalThis.scrollTo(0, 0));
          await page.screenshot({
            path: join(screenshots, `${view}.png`),
            animations: "disabled",
          });
        };
        await capture(name === "desktop" ? "browse" : "mobile-browse");
        const filter = await time(async () => {
          await page.getByRole("searchbox").fill("450024");
          await page.getByText("1 provider · 5 reports").waitFor();
        });
        const profile = await time(async () => {
          await page
            .getByRole("link", {
              name: "Open profile for CCN 450024",
            })
            .click();
          await page.getByLabel("Fiscal report", { exact: true }).waitFor();
        });
        const report = page.getByLabel("Fiscal report", { exact: true });
        await page
          .getByRole("button", { name: "Inspect report 833656" })
          .click();
        if (trial === 0 && name === "desktop") {
          await page.evaluate(() =>
            globalThis.document
              .getElementById("finance-report-detail")
              .scrollIntoView({ block: "start" }),
          );
          await page.screenshot({
            path: join(screenshots, "financial-profile.png"),
            animations: "disabled",
          });
        }
        await page.getByRole("button", { name: "Add to comparison" }).click();
        await report.selectOption({
          label: "2023-09-30 · 2023 cohort · report 822108 · Annual length",
        });
        await page.getByRole("button", { name: "Add to comparison" }).click();
        const comparison = await time(async () => {
          await page.getByRole("button", { name: /Compare reports/ }).click();
          await page.getByRole("columnheader", { name: /833656/ }).waitFor();
        });
        const comparisonExport = await time(async () => {
          const download = page.waitForEvent("download");
          await page.getByRole("button", { name: "JSON", exact: true }).click();
          await (await download).path();
        });
        if (name === "desktop") await capture("comparison");
        await page
          .getByRole("button", { name: "Browse providers" })
          .first()
          .click();
        const complete = page
          .getByText("Complete approved release", { exact: false })
          .locator("..");
        const fullExport = await time(async () => {
          const download = page.waitForEvent("download");
          await complete
            .getByRole("button", { name: "JSON", exact: true })
            .click();
          await (await download).path();
        });
        if (trial === 0 && name === "desktop") {
          await page.getByRole("button", { name: "Reset filters" }).click();
          for (const [title, file, ready] of [
            [
              "Financial overview",
              "financial-overview",
              "Descriptive indicator distributions",
            ],
            [
              "Operational overview",
              "operational-overview",
              "Descriptive indicator distributions",
            ],
          ]) {
            await page.getByRole("button", { name: title }).click();
            await page.getByRole("region", { name: ready }).waitFor();
            await capture(file);
          }
          await page.getByRole("button", { name: "Data quality" }).click();
          await page
            .getByRole("heading", { name: "Measurement availability" })
            .waitFor();
          await capture("data-quality");
        }
        trials.push({
          browse,
          filter,
          profile,
          comparison,
          comparisonExport,
          fullExport,
          initial_transfer: transfer.initial,
          finance_transfer: transfer.finance,
        });
      } finally {
        await context.close();
      }
    }
    result.load_profiles[name] = {
      settings,
      trials,
      statistics: Object.fromEntries(
        Object.keys(trials[0]).map((key) => [
          key,
          stats(trials.map((trial) => trial[key])),
        ]),
      ),
    };
  }
} finally {
  await browser.close();
}
const output = JSON.stringify(result, null, 2);
writeFileSync(join(out, "performance.json"), output);
console.log(output);
