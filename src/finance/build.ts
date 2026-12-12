import { createHash } from "node:crypto";
import { readFileSync, readdirSync } from "node:fs";
import { relative, resolve } from "node:path";
import { isDeepStrictEqual } from "node:util";
import lock from "../../data_pipeline/phase5a/pins.json" with { type: "json" };
import pin from "./release-pin.json" with { type: "json" };
import providerKeys from "./provider-ccns.json" with { type: "json" };
import {
  readHistory,
  readIndex,
  readManifest,
  readOverview,
} from "./dataset.ts";

export function verifyFinancialRelease() {
  const folder = resolve("public", "finance");
  function read(name: string, expected: typeof pin): unknown {
    const bytes = readFileSync(resolve(folder, name));
    if (
      bytes.length !== expected.bytes ||
      createHash("sha256").update(bytes).digest("hex") !== expected.sha256
    )
      throw new Error(
        `Financial release failed its approved digest for ${name}.`,
      );
    return JSON.parse(bytes.toString("utf8"));
  }
  const manifest = readManifest(read("manifest.json", pin));
  const pending = new Set([
    "manifest.json",
    ...Object.keys(manifest.artifacts),
  ]);
  for (const entry of readdirSync(folder, {
    recursive: true,
    withFileTypes: true,
  })) {
    const path = relative(
      folder,
      resolve(entry.parentPath, entry.name),
    ).replaceAll("\\", "/");
    if (entry.isDirectory() && path === "providers") continue;
    if (!entry.isFile() || !pending.delete(path))
      throw new Error(`Unexpected static financial asset ${path}.`);
  }
  if (pending.size) throw new Error("Static financial release is incomplete.");
  if (
    manifest.catalog_url !== lock.source_catalog ||
    manifest.terms_url !== lock.terms_url ||
    manifest.dictionary_url !== lock.dictionary.url ||
    manifest.methodology_url !== lock.methodology.url ||
    manifest.source_extract !== lock.methodology_extract_date ||
    !isDeepStrictEqual(
      manifest.sources,
      lock.releases.map((entry) => ({
        cohort: entry.cohort,
        edition: entry.version,
        sha256: entry.data.sha256,
        url: entry.data.url,
        updated: entry.catalog_modified_on,
        retrieved: entry.retrieved_at_utc,
        period: entry.catalog_temporal,
        records: entry.rows,
      })),
    )
  )
    throw new Error(
      "Financial release contains evidence outside the pinned CMS sources.",
    );
  const index = readIndex(
    read("index.json", manifest.artifacts["index.json"]!),
    manifest,
  );
  if (
    !isDeepStrictEqual(
      index.providers.map((provider) => provider.ccn),
      providerKeys,
    )
  )
    throw new Error(
      "Financial provider links differ from the published index.",
    );
  const overview = readOverview(
    read("overview.json", manifest.artifacts["overview.json"]!),
    manifest,
    index,
  );
  const complete = read("reports.json", manifest.artifacts["reports.json"]!);
  if (!Array.isArray(complete) || complete.length !== index.providers.length)
    throw new Error("Complete financial export has the wrong provider count.");
  const indicators = [
    ...manifest.financial_overview,
    ...manifest.operational_overview,
  ].map((key) => manifest.indicators.findIndex((item) => item.id === key));
  index.providers.forEach((provider, i) => {
    const path = `providers/${provider.ccn}.json`;
    const history = read(path, manifest.artifacts[path]!);
    if (!isDeepStrictEqual(history, complete[i]))
      throw new Error(`Complete financial export differs from ${path}.`);
    for (const row of readHistory(history, provider, manifest)) {
      if (
        !isDeepStrictEqual(
          indicators.map((j) => row.values[j]!.value),
          overview[row.report.index],
        )
      )
        throw new Error(
          `Descriptive indicator projection differs from ${path}.`,
        );
    }
  });
}
