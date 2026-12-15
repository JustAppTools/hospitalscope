import { createHash } from "node:crypto";
import { readFileSync, readdirSync } from "node:fs";
import { resolve } from "node:path";
import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";
import { releaseManifest, validateDirectory } from "./src/provider/dataset.ts";
import sourceLock from "./data_pipeline/sources.json" with { type: "json" };
import { verifyPopulationRelease } from "./src/population/build.ts";
import { verifyFinancialRelease } from "./src/finance/build.ts";
import { verifyHistoricalRelease } from "./src/finance/history/build.ts";
import { verifyCommunityProtocol } from "./src/community/build.ts";
import { verifyPilotRelease } from "./src/pilot/build.ts";

export default defineConfig({
  base: "./",
  plugins: [
    react(),
    tailwindcss(),
    {
      name: "verify-financial-release",
      apply: "build",
      buildStart() {
        verifyFinancialRelease();
        verifyHistoricalRelease();
      },
    },
    {
      name: "verify-population-release",
      apply: "build",
      buildStart() {
        verifyPopulationRelease();
        verifyCommunityProtocol();
        verifyPilotRelease();
      },
    },
    {
      name: "verify-provider-release",
      apply: "build",
      buildStart() {
        const folder = resolve("public", "data");
        const files = readdirSync(folder);
        if (files.length !== 1 || files[0] !== releaseManifest.artifact)
          this.error("Unexpected artifact in the public provider data folder.");
        const file = readFileSync(resolve(folder, releaseManifest.artifact));
        if (
          file.byteLength !== releaseManifest.bytes ||
          createHash("sha256").update(file).digest("hex") !==
            releaseManifest.sha256
        ) {
          this.error(
            "Static provider release differs from its approved manifest.",
          );
        }
        const directory = validateDirectory(JSON.parse(file.toString("utf-8")));
        for (const source of Object.values(directory.sources)) {
          const pin = sourceLock.sources.find(
            (entry) => entry.id === source.id,
          );
          if (
            !pin ||
            source.sha256 !== pin.data.sha256 ||
            source.data_url !== pin.data.url ||
            source.version_id !== pin.version_id ||
            source.catalog_url !== pin.catalog_url ||
            source.release !== pin.release ||
            source.national_record_count !== pin.record_count ||
            source.published_on !== pin.published_on ||
            source.reporting_period?.start !== pin.reporting_period?.start ||
            source.reporting_period?.end !== pin.reporting_period?.end
          ) {
            this.error(
              "Static provider evidence differs from the locked CMS release.",
            );
          }
        }
      },
    },
  ],
});
