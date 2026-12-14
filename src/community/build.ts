import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";
import { protocol, protocolDigest } from "./protocol.ts";
import { validateManifest } from "../population/dataset.ts";

function hash(path: string) {
  return createHash("sha256").update(readFileSync(path)).digest("hex");
}

export function verifyCommunityProtocol() {
  const population = validateManifest(
    JSON.parse(readFileSync("public/population/manifest.json", "utf8")),
  );
  const pinned = [
    ["data_pipeline/phase6/protocol.json", protocolDigest],
    ["public/population/manifest.json", protocol.releases.population],
    ["public/data/texas-cms-providers.v1.json", protocol.releases.provider],
    ["public/finance/manifest.json", protocol.releases.finance],
    [
      "public/financial-history/manifest.json",
      protocol.releases.historicalFinance,
    ],
  ] as const;
  if (
    pinned.some(([path, sha256]) => hash(path) !== sha256) ||
    population.snapshot_sha256 !== protocol.releases.populationSnapshot ||
    protocol.indicators.length !== population.indicators.length ||
    population.indicators.some((item) => {
      const entry = protocol.indicators.find(
        (indicator) => item.key === indicator.key,
      );
      if (!entry) return true;
      const { domain, kind, ...definition } = entry;
      return (
        !domain ||
        !kind ||
        Object.entries(item).some(
          ([key, value]) =>
            JSON.stringify(value) !==
            JSON.stringify(definition[key as keyof typeof definition]),
        )
      );
    })
  ) {
    throw new Error(
      "Community reporting inputs do not match the frozen Phase 6 protocol.",
    );
  }
}
