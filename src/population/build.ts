import { createHash } from "node:crypto";
import { readFileSync, readdirSync } from "node:fs";
import { relative, resolve } from "node:path";
import { isDeepStrictEqual } from "node:util";
import lock from "../../data_pipeline/phase3a/sources.json" with { type: "json" };
import manifestPin from "./release-pin.json" with { type: "json" };
import {
  validateDisplay,
  validateManifest,
  validateProfiles,
} from "./dataset.ts";
import type { Signature } from "./dataset.ts";

export function verifyPopulationRelease() {
  const folder = resolve("public", "population");
  function read(path: string, signature: Signature) {
    const bytes = readFileSync(resolve(folder, path));
    if (
      bytes.length !== signature.bytes ||
      createHash("sha256").update(bytes).digest("hex") !== signature.sha256
    )
      throw new Error(
        `Population release differs from the approved digest for ${path}.`,
      );
    return JSON.parse(bytes.toString("utf8")) as unknown;
  }
  const manifest = validateManifest(read("manifest.json", manifestPin));
  const paths = new Set([...Object.keys(manifest.artifacts), "manifest.json"]);
  for (const entry of readdirSync(folder, {
    recursive: true,
    withFileTypes: true,
  })) {
    const path = relative(
      folder,
      resolve(entry.parentPath, entry.name),
    ).replaceAll("\\", "/");
    if (entry.isDirectory() && path === "tracts") continue;
    if (!entry.isFile() || !paths.delete(path))
      throw new Error(`Unexpected static population asset ${path}.`);
  }
  if (paths.size)
    throw new Error("A static population release asset is missing.");
  for (const key of Object.keys(
    manifest.sources,
  ) as (keyof typeof lock.sources)[]) {
    const selected = manifest.sources[key];
    for (const field of Object.keys(selected) as (keyof typeof selected)[]) {
      if (!isDeepStrictEqual(selected[field], lock.sources[key][field]))
        throw new Error(
          `Population release source ${key} differs from the Census lock.`,
        );
    }
  }
  const asset = (path: string) => {
    const signature = manifest.artifacts[path];
    if (!signature) throw new Error(`Population manifest lacks ${path}.`);
    return read(path, signature);
  };
  const counties = validateProfiles(
    asset("counties.json"),
    manifest,
    "county",
    "48",
  );
  validateDisplay(asset("counties.geojson"), counties);
  for (const parent of Object.keys(manifest.coverage.partitions)) {
    const profiles = validateProfiles(
      asset(`tracts/${parent}.json`),
      manifest,
      "tract",
      parent,
    );
    validateDisplay(asset(`tracts/${parent}.geojson`), profiles);
  }
}
