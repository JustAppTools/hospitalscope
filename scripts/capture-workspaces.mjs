import { mkdirSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { chromium } from "@playwright/test";

const base = process.argv[2] ?? "http://127.0.0.1:4174/hospitalscope/";
const folder = process.argv[3] ?? ".hospital-data/phase5c/after";
const widths = [1920, 1440, 1024, 768, 390, 320];
const routes = {
  overview: ["Overview", ".research-catalog"],
  "provider-explorer": ["Texas Provider Explorer", ".provider-directory-panel"],
  "community-population-explorer": [
    "Community Population Explorer",
    ".pop-map",
  ],
  "financial-operational-explorer": [
    "Hospital Financial and Operational Explorer",
    ".fin-inventory",
  ],
  "hospital-explorer": ["Hospital Explorer", ".map-field"],
  "impact-simulator": ["Impact Simulator", ".map-field"],
  "data-sources": ["Data Sources", ".info-section"],
  methodology: ["Methodology", ".info-section"],
  about: ["About", ".info-section"],
};
mkdirSync(folder, { recursive: true });
const browser = await chromium.launch();
const layout = [];
try {
  for (const width of widths) {
    const context = await browser.newContext({
      viewport: { width, height: width < 500 ? 844 : 1050 },
    });
    const page = await context.newPage();
    async function capture(name) {
      await page.evaluate(() => globalThis.document.fonts.ready);
      const actual = await page.evaluate(
        () => globalThis.document.documentElement.scrollWidth,
      );
      layout.push({ name, width, document_width: actual });
      await page.screenshot({
        path: join(folder, `${name}-${width}.png`),
        animations: "disabled",
      });
    }
    for (const [route, [heading, ready]] of Object.entries(routes)) {
      await page.goto(new URL(`#${route}`, base).href);
      await page
        .getByRole("heading", { level: 1, name: heading, exact: true })
        .waitFor();
      await page.locator(ready).first().waitFor();
      await capture(route);
    }
    await page.goto(
      new URL("#financial-operational-explorer?ccn=450011", base).href,
    );
    await page.getByRole("button", { name: "Historical analysis" }).click();
    const chart = page.getByRole("img", { name: /Fiscal observations/ });
    await chart.waitFor();
    await chart.scrollIntoViewIfNeeded();
    await capture("historical-series");
    await page.getByRole("button", { name: "Peer benchmarks" }).click();
    await page.getByLabel("Reporting provider").selectOption("450024");
    await page
      .getByLabel("Benchmark subject report")
      .selectOption({ label: "2024-09-30 · 2024 cohort · report 833656" });
    const peer = page.getByRole("img", { name: /Peer interval from/ });
    await peer.waitFor();
    await peer.scrollIntoViewIfNeeded();
    await capture("peer-benchmark");
    await context.close();
  }
} finally {
  await browser.close();
}
writeFileSync(join(folder, "layout.json"), JSON.stringify(layout, null, 2));
const overflow = layout.filter(
  ({ width, document_width }) => width < document_width,
);
console.log(JSON.stringify({ screenshots: layout.length, overflow }));
if (overflow.length) process.exitCode = 1;
