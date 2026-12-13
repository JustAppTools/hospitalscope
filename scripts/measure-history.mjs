import { mkdirSync, readFileSync, readdirSync, writeFileSync } from "node:fs";
import { basename, join } from "node:path";
import { gzipSync } from "node:zlib";
import { chromium } from "@playwright/test";

const base = process.argv[2] ?? "http://127.0.0.1:4174/hospitalscope/";
const folder = ".hospital-data/phase5c/after";
const route = new URL("#financial-operational-explorer", base).href;
const chromiumProfiles = {
  desktop: {
    width: 1440,
    height: 1180,
    cpu: 1,
    mbps: 25,
    latency: 15,
    mobile: false,
  },
  mobile: {
    width: 390,
    height: 844,
    cpu: 4,
    mbps: 10,
    latency: 60,
    mobile: true,
  },
};

async function time(action) {
  const start = performance.now();
  await action();
  return Math.round(performance.now() - start);
}

function summarize(trials) {
  return Object.fromEntries(
    Object.keys(trials[0]).map((key) => {
      const values = trials.map((row) => row[key]).sort((a, b) => a - b);
      return [key, { low: values[0], median: values[2], high: values[4] }];
    }),
  );
}

function files(folder) {
  return readdirSync(folder, { recursive: true, withFileTypes: true })
    .filter((file) => file.isFile())
    .map((file) => join(file.parentPath, file.name));
}

function sizes(path) {
  const raw = readFileSync(path);
  return { raw: raw.length, gzip: gzipSync(raw, { level: 9 }).length };
}

const build = files("dist");
const artifacts = files(join("dist", "financial-history"));
const chunks = build.filter((path) =>
  /^(?:index-|HistoryWorkspace-|FinancialExplorer-)/.test(basename(path)),
);
const sourceFiles = ["data", "population", "finance"].flatMap((name) =>
  files(join("public", name)),
);
for (const path of sourceFiles) {
  if (!readFileSync(path).equals(readFileSync(join("dist", path.slice(7)))))
    throw new Error(`Approved asset changed at ${path}`);
}
const result = {
  browser: "",
  checks: { approved_assets_byte_verified: sourceFiles.length },
  profiles: {},
  sizes: {
    files: Object.fromEntries(
      [...artifacts, ...chunks, "dist/hospitalscope.svg"].map((path) => [
        basename(path),
        sizes(path),
      ]),
    ),
    total: build.map(sizes).reduce(
      (sum, file) => ({
        raw: sum.raw + file.raw,
        gzip: sum.gzip + file.gzip,
      }),
      { raw: 0, gzip: 0 },
    ),
    font_raw_total: build
      .filter((path) => path.endsWith(".woff2"))
      .reduce((sum, path) => sum + sizes(path).raw, 0),
  },
};
const browser = await chromium.launch();
try {
  result.browser = browser.version();
  for (const [name, profile] of Object.entries(chromiumProfiles)) {
    const trials = [];
    for (let i = 0; i < 5; i += 1) {
      const context = await browser.newContext({
        viewport: { width: profile.width, height: profile.height },
        isMobile: profile.mobile,
        hasTouch: profile.mobile,
      });
      const page = await context.newPage();
      try {
        const cdp = await context.newCDPSession(page);
        await cdp.send("Network.enable");
        await cdp.send("Network.emulateNetworkConditions", {
          offline: false,
          latency: profile.latency,
          downloadThroughput: (profile.mbps * 1_000_000) / 8,
          uploadThroughput: (profile.mbps * 1_000_000) / 8,
        });
        await cdp.send("Emulation.setCPUThrottlingRate", { rate: profile.cpu });
        const browse = await time(async () => {
          await page.goto(route, { waitUntil: "commit" });
          await page.getByText("620 providers · 2,903 reports").waitFor();
        });
        const transfer = async () =>
          page.evaluate(() => {
            const records = [
              ...performance.getEntriesByType("navigation"),
              ...performance.getEntriesByType("resource"),
            ];
            return {
              total: records.reduce((n, entry) => n + entry.transferSize, 0),
              historical: records
                .filter((entry) =>
                  new URL(entry.name).pathname.includes("/financial-history/"),
                )
                .reduce((n, entry) => n + entry.transferSize, 0),
            };
          });
        const initial = await transfer();
        const filter = await time(async () => {
          await page.getByRole("searchbox").fill("450024");
          await page.getByText("1 provider · 5 reports").waitFor();
        });
        const historyInitial = await time(async () => {
          await page
            .getByRole("button", { name: "Historical analysis" })
            .click();
          await page
            .getByRole("heading", { name: "Texas reporting panels" })
            .waitFor();
        });
        const provider = page.getByLabel("Reporting provider");
        const historyProfile = await time(async () => {
          await provider.selectOption("450024");
          await page
            .getByRole("img", { name: /Fiscal observations/ })
            .waitFor();
        });
        const historyTransfer = await transfer();
        const chart = await time(async () => {
          await page.getByLabel("Historical indicator").selectOption("assets");
          await page
            .getByRole("heading", { name: /Total Assets · 450024/ })
            .waitFor();
        });
        const peerInitial = await time(async () => {
          await page.getByRole("button", { name: "Peer benchmarks" }).click();
          await page.getByLabel("Benchmark subject report").waitFor();
        });
        const peer = await time(async () => {
          await page.getByLabel("Benchmark subject report").selectOption({
            label: "2024-09-30 · 2024 cohort · report 833656",
          });
          await page.getByRole("img", { name: /Peer interval from/ }).waitFor();
        });
        const benchmarkExport = await time(async () => {
          const pending = page.waitForEvent("download");
          await page
            .getByRole("button", { name: "Export benchmark JSON" })
            .click();
          await (await pending).path();
        });
        const peerTransfer = await transfer();
        trials.push({
          browse,
          filter,
          historyInitial,
          historyProfile,
          chart,
          peerInitial,
          peer,
          benchmarkExport,
          initial_transfer: initial.total,
          through_history_transfer: historyTransfer.total,
          history_asset_transfer: historyTransfer.historical,
          peer_asset_transfer:
            peerTransfer.historical - historyTransfer.historical,
        });
      } finally {
        await context.close();
      }
    }
    result.profiles[name] = {
      settings: profile,
      trials,
      statistics: summarize(trials),
    };
  }
} finally {
  await browser.close();
}
mkdirSync(folder, { recursive: true });
const output = JSON.stringify(result, null, 2);
writeFileSync(join(folder, "performance.json"), output);
console.log(output);
