import { readHistory, readIndex, readManifest, readOverview } from "./dataset";
import type { BrowseIndex, Manifest, Provider } from "./dataset";
import pin from "./release-pin.json";
import { pilotAsset } from "../pilot/assets";
import { scopes, stateForPostal, texas, type StateCode } from "../pilot/scopes";

export async function fetchVerifiedAsset(
  directory: "finance" | "financial-history",
  path: string,
  expected: typeof pin,
  signal?: AbortSignal,
): Promise<unknown> {
  const response = await fetch(
    `${import.meta.env.BASE_URL}${directory}/${path}`,
    {
      signal: signal ?? null,
      cache: "no-cache",
    },
  );
  if (!response.ok)
    throw new Error(
      `The financial file could not be downloaded (HTTP ${response.status}).`,
    );
  const bytes = await response.arrayBuffer();
  if (bytes.byteLength !== expected.bytes)
    throw new Error(
      "The financial file differs from the approved release size.",
    );
  const digest = await globalThis.crypto?.subtle?.digest("SHA-256", bytes);
  if (!digest)
    throw new Error("Financial file verification needs HTTPS or localhost.");
  const checksum = Array.from(new Uint8Array(digest), (byte) =>
    byte.toString(16).padStart(2, "0"),
  ).join("");
  if (checksum !== expected.sha256)
    throw new Error("The financial file failed its SHA-256 integrity check.");
  return JSON.parse(
    new TextDecoder("utf-8", { fatal: true }).decode(bytes),
  ) as unknown;
}

function asset(manifest: Manifest, path: string, signal?: AbortSignal) {
  const expected = manifest.artifacts[path];
  if (!expected)
    throw new Error("This financial file is not in the approved manifest.");
  const state = stateForPostal(manifest.scope);
  return state === texas
    ? fetchVerifiedAsset("finance", path, expected, signal)
    : pilotAsset(state, `finance/${path}`, signal, expected);
}

export async function loadFinancialIndex(
  signal: AbortSignal,
  state: StateCode = texas,
) {
  const manifest = readManifest(
    await (state === texas
      ? fetchVerifiedAsset("finance", "manifest.json", pin, signal)
      : pilotAsset(state, "finance/manifest.json", signal)),
    scopes[state].postal,
  );
  return {
    manifest,
    index: readIndex(await asset(manifest, "index.json", signal), manifest),
  };
}

export function loadHistory(
  manifest: Manifest,
  provider: Provider,
  signal: AbortSignal,
) {
  return asset(manifest, `providers/${provider.ccn}.json`, signal).then((raw) =>
    readHistory(raw, provider, manifest),
  );
}

export function loadOverview(
  manifest: Manifest,
  index: BrowseIndex,
  signal: AbortSignal,
) {
  return asset(manifest, "overview.json", signal).then((raw) =>
    readOverview(raw, manifest, index),
  );
}

export async function loadCompleteRelease(
  manifest: Manifest,
  index: BrowseIndex,
  signal?: AbortSignal,
) {
  const raw = await asset(manifest, "reports.json", signal);
  if (!Array.isArray(raw) || raw.length !== index.providers.length)
    throw new Error(
      "Complete financial export differs from the approved provider count.",
    );
  return index.providers.flatMap((provider, i) =>
    readHistory(raw[i], provider, manifest),
  );
}
