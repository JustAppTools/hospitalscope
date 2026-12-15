import pin from "./release-pin.json" with { type: "json" };
import {
  validateDisplay,
  validateManifest,
  validateProfiles,
  validateStateProfile,
} from "./dataset";
import type { Level, PopulationManifest, Profile, Signature } from "./dataset";
import { pilotAsset } from "../pilot/assets";
import { isState, texas, type StateCode } from "../pilot/scopes";

async function fetchAsset(
  name: string,
  signature: Signature,
  signal: AbortSignal,
) {
  const response = await fetch(
    `${import.meta.env.BASE_URL}population/${name}`,
    {
      signal,
      cache: "no-cache",
    },
  );
  if (!response.ok)
    throw new Error(
      `Population data could not be downloaded (HTTP ${response.status}).`,
    );
  const bytes = await response.arrayBuffer();
  if (bytes.byteLength !== signature.bytes)
    throw new Error("Population download has an unexpected size.");
  if (globalThis.crypto?.subtle) {
    const digest = await crypto.subtle.digest("SHA-256", bytes);
    const checksum = Array.from(new Uint8Array(digest), (byte) =>
      byte.toString(16).padStart(2, "0"),
    ).join("");
    if (checksum !== signature.sha256)
      throw new Error("Population download failed its integrity check.");
  }
  return JSON.parse(
    new TextDecoder("utf-8", { fatal: true }).decode(bytes),
  ) as unknown;
}

function signature(manifest: PopulationManifest, name: string) {
  const asset = manifest.artifacts[name];
  if (!asset)
    throw new Error(
      "This geography is absent from the approved population release.",
    );
  return asset;
}

export async function loadManifest(
  signal: AbortSignal,
  state: StateCode = texas,
) {
  const raw =
    state === texas
      ? await fetchAsset("manifest.json", pin, signal)
      : await pilotAsset(state, "population/manifest.json", signal);
  return validateManifest(raw, state);
}

export async function loadPilotStateProfile(
  state: Exclude<StateCode, "48">,
  signal: AbortSignal,
) {
  return validateStateProfile(
    await pilotAsset(state, "population/state.json", signal),
    state,
  );
}

function stateFor(parent: string) {
  const state = parent.slice(0, 2);
  if (!isState(state))
    throw new Error("The geography has no approved state release.");
  return state;
}

export async function loadProfiles(
  manifest: PopulationManifest,
  level: Level,
  parent: string,
  signal: AbortSignal,
) {
  const name = level === "county" ? "counties.json" : `tracts/${parent}.json`;
  const state = stateFor(parent);
  const expected = signature(manifest, name);
  return validateProfiles(
    await (state === texas
      ? fetchAsset(name, expected, signal)
      : pilotAsset(state, `population/${name}`, signal, expected)),
    manifest,
    level,
    parent,
  );
}

export async function loadDisplay(
  manifest: PopulationManifest,
  level: Level,
  parent: string,
  profiles: Profile[],
  signal: AbortSignal,
) {
  const name =
    level === "county" ? "counties.geojson" : `tracts/${parent}.geojson`;
  const state = stateFor(parent);
  const expected = signature(manifest, name);
  return validateDisplay(
    await (state === texas
      ? fetchAsset(name, expected, signal)
      : pilotAsset(state, `population/${name}`, signal, expected)),
    profiles,
    state,
  );
}
