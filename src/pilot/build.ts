import { createHash } from "node:crypto";
import { lstatSync, readFileSync, readdirSync } from "node:fs";
import { resolve } from "node:path";
import {
  coverageSchema,
  texasManifestSchema,
  validateStateManifest,
} from "./assets.ts";
import pin from "./coverage-pin.json" with { type: "json" };
import geographyIndex from "./geography-index.json" with { type: "json" };
import {
  validateManifest,
  validateStateProfile,
} from "../population/dataset.ts";
import { readManifest } from "../finance/dataset.ts";
import {
  scopedHistoryManifest,
  validateMeasures,
} from "../finance/history/schema.ts";
import { validateDirectory } from "../provider/dataset.ts";
import type { NewState } from "./scopes.ts";

const declarations = [
  "population/manifest.json",
  "finance/manifest.json",
  "history/manifest.json",
] as const;

function read(path: string, expected: { bytes: number; sha256: string }) {
  if (!lstatSync(path).isFile())
    throw new Error(`Unsafe pilot release file ${path}.`);
  const content = readFileSync(path);
  if (
    expected.bytes !== content.length ||
    createHash("sha256").update(content).digest("hex") !== expected.sha256
  )
    throw new Error(`Pilot release integrity failed for ${path}.`);
  return content;
}

export function verifyPilotRelease() {
  const root = resolve("public/pilot");
  const top = readdirSync(root).sort();
  if (
    top.join(",") !==
    "coverage.json,releases,texas-manifest.json,texas-search.json"
  )
    throw new Error("Unexpected asset in the public pilot folder.");
  const active = coverageSchema.parse(
    JSON.parse(
      read(resolve(root, "coverage.json"), pin.coverage).toString("utf8"),
    ),
  );
  if (
    readdirSync(resolve(root, "releases")).sort().join(",") !==
    Object.values(active.releases)
      .map((item) => item.version)
      .sort()
      .join(",")
  )
    throw new Error(
      "The public pilot contains an unapproved immutable release.",
    );
  const expectedProtocol = createHash("sha256")
    .update(readFileSync("data_pipeline/phase7a/protocol.json"))
    .digest("hex");
  if (active.protocol !== expectedProtocol)
    throw new Error("Pilot protocol does not match the published coverage.");
  const texas = texasManifestSchema.parse(
    JSON.parse(
      read(
        resolve(root, "texas-manifest.json"),
        active.texas.manifest,
      ).toString("utf8"),
    ),
  );
  if (
    Object.entries(active.texas.coverage).some(
      ([key, value]) =>
        texas.coverage[key as keyof typeof texas.coverage] !== value,
    )
  )
    throw new Error("The Texas manifest differs from the approved coverage.");
  for (const [name, stamp] of Object.entries(texas.assets))
    read(resolve("public", name), stamp);
  const legacy = JSON.parse(
    readFileSync("public/population/counties.json", "utf8"),
  ) as { records: [string, string, ...unknown[]][] };
  if (
    JSON.stringify(geographyIndex.texasProfile) !==
      JSON.stringify(legacy.records[0]) ||
    JSON.stringify(geographyIndex.counties["48"]) !==
      JSON.stringify(legacy.records.slice(1).map((row) => row.slice(0, 2)))
  )
    throw new Error(
      "The Texas quick-start index differs from the approved release.",
    );
  read(resolve(root, "texas-search.json"), pin.texasSearch);
  for (const state of Object.keys(active.releases) as NewState[]) {
    const entry = active.releases[state];
    const folder = resolve(root, "releases", entry.version);
    const manifest = validateStateManifest(
      JSON.parse(
        read(resolve(folder, "state-manifest.json"), entry.manifest).toString(
          "utf8",
        ),
      ),
      state,
      entry,
    );
    const initial = new Map(
      Object.entries(manifest.assets).map(([name, expected]) => [
        name,
        JSON.parse(
          read(resolve(folder, name), expected).toString("utf8"),
        ) as unknown,
      ]),
    );
    const population = validateManifest(initial.get(declarations[0]), state);
    const finance = readManifest(
      initial.get(declarations[1]),
      pin.scopes[state].postal,
    );
    const history = scopedHistoryManifest.parse(initial.get(declarations[2]));
    validateMeasures(history, finance);
    validateDirectory(
      initial.get("providers.json"),
      pin.scopes[state].postal as "OK" | "LA",
    );
    const profile = validateStateProfile(
      initial.get("population/state.json"),
      state,
    );
    const expectedNames = new Set([
      ...Object.keys(manifest.assets),
      "state-manifest.json",
    ]);
    if (
      history.financial_release_sha256 !==
        manifest.assets["finance/manifest.json"].sha256 ||
      history.report_count !== finance.reports ||
      history.provider_count !== finance.providers
    )
      throw new Error(
        "Pilot historical release does not match the cost report manifest.",
      );
    for (const [section, nested] of [
      ["population", population],
      ["finance", finance],
      ["history", history],
    ] as const) {
      for (const [name, stamp] of Object.entries(nested.artifacts)) {
        const path = `${section}/${name}`;
        if (expectedNames.has(path))
          throw new Error("Duplicate declaration in pilot assets.");
        expectedNames.add(path);
        const json = read(resolve(folder, path), stamp);
        if (path === "population/counties.json") {
          const { records } = JSON.parse(json.toString("utf8")) as {
            records: unknown[][];
          };
          if (
            JSON.stringify(records[0]) !== JSON.stringify(profile) ||
            JSON.stringify(records.slice(1).map((row) => row.slice(0, 2))) !==
              JSON.stringify(geographyIndex.counties[state])
          )
            throw new Error(
              "The compact geographic index differs from the state profiles.",
            );
        }
      }
    }
    const names = readdirSync(folder, {
      recursive: true,
      withFileTypes: true,
    }).filter((item) => !item.isDirectory());
    if (
      names.length !== expectedNames.size ||
      names.some(
        (item) =>
          item.isSymbolicLink() ||
          !expectedNames.has(
            resolve(item.parentPath, item.name)
              .slice(folder.length + 1)
              .replaceAll("\\", "/"),
          ),
      )
    )
      throw new Error("Unexpected file in the approved state release.");
  }
}
