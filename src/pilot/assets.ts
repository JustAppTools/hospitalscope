import { z } from "zod";
import pin from "./coverage-pin.json" with { type: "json" };
import type { NewState } from "./scopes";

const hash = z.string().regex(/^[a-f0-9]{64}$/);
export const stamp = z.strictObject({
  bytes: z.int().positive(),
  sha256: hash,
});
type Stamp = z.infer<typeof stamp>;
const coverage = z.strictObject({
  providers: z.int().positive(),
  observations: z.int().positive(),
  financial_providers: z.int().positive(),
  reports: z.int().positive(),
  counties: z.int().positive(),
  tracts: z.int().positive(),
  assets: z.int().positive(),
  bytes: z.int().positive(),
});
const pointer = z.strictObject({
  version: z.string().regex(/^(?:22|40)-[a-f0-9]{20}$/),
  manifest: stamp,
  coverage,
});
export const coverageSchema = z.strictObject({
  schema: z.literal(1),
  protocol: z.literal(pin.protocol),
  texas: pointer.extend({ version: z.literal("legacy") }),
  releases: z.strictObject({ "22": pointer, "40": pointer }),
});
const roots = z.enum([
  "providers.json",
  "search.json",
  "population/manifest.json",
  "population/state.json",
  "finance/manifest.json",
  "history/manifest.json",
]);
const stateManifestSchema = z.strictObject({
  schema: z.literal(1),
  state: z.enum(["22", "40"]),
  eligible: z.literal(true),
  geography_vintages: z.tuple([z.literal(2020), z.literal(2024)]),
  protocol: z.literal(pin.protocol),
  reproduction: z.literal("python -m data_pipeline.phase7a.publish --check"),
  coverage,
  assets: z.record(roots, stamp),
});
export const texasManifestSchema = stateManifestSchema.extend({
  state: z.literal("48"),
  assets: z.strictObject({
    "data/texas-cms-providers.v1.json": stamp,
    "population/manifest.json": stamp,
    "finance/manifest.json": stamp,
    "financial-history/manifest.json": stamp,
  }),
});
const safeAsset =
  /^(?:providers\.json|search\.json|population\/(?:manifest\.json|state\.json|counties\.(?:json|geojson)|tracts\/[0-9]{5}\.(?:json|geojson))|finance\/(?:manifest\.json|index\.json|overview\.json|reports\.json|providers\/[0-9]{2}[0-9A-Z]{4}\.json)|history\/(?:manifest\.json|evidence\.json|panels\.json|peer-values\.json))$/;

export function validateStateManifest(
  input: unknown,
  state: NewState,
  expected: z.infer<typeof pointer>,
) {
  const data = stateManifestSchema.parse(input);
  if (
    data.state !== state ||
    expected.version !== `${state}-${expected.manifest.sha256.slice(0, 20)}` ||
    Object.entries(expected.coverage).some(
      ([key, value]) =>
        data.coverage[key as keyof typeof data.coverage] !== value,
    )
  )
    throw new Error("The state manifest does not match its approved coverage.");
  return data;
}

async function verified(path: string, expected: Stamp, signal?: AbortSignal) {
  const response = await fetch(`${import.meta.env.BASE_URL}pilot/${path}`, {
    signal: signal ?? null,
  });
  if (!response.ok)
    throw new Error(`The pilot file is unavailable (HTTP ${response.status}).`);
  const body = await response.arrayBuffer();
  if (body.byteLength !== expected.bytes)
    throw new Error("The pilot file size differs from its approved manifest.");
  const result = await globalThis.crypto?.subtle?.digest("SHA-256", body);
  if (!result)
    throw new Error("State release verification needs HTTPS or localhost.");
  const actual = Array.from(new Uint8Array(result), (byte) =>
    byte.toString(16).padStart(2, "0"),
  ).join("");
  if (actual !== expected.sha256)
    throw new Error("The pilot file failed its SHA-256 integrity check.");
  return JSON.parse(
    new TextDecoder("utf-8", { fatal: true }).decode(body),
  ) as unknown;
}

type Release = { path: string; manifest: z.infer<typeof stateManifestSchema> };
const releases = new Map<NewState, Promise<Release>>();
let pointerRequest: Promise<z.infer<typeof coverageSchema>> | undefined;

export async function pilotState(state: NewState, signal?: AbortSignal) {
  signal?.throwIfAborted();
  pointerRequest ??= verified("coverage.json", pin.coverage)
    .then(coverageSchema.parse)
    .catch((error: unknown) => {
      pointerRequest = undefined;
      throw error;
    });
  let request = releases.get(state);
  if (!request) {
    request = pointerRequest
      .then(async ({ releases: allowed }) => {
        const expected = allowed[state];
        const path = `releases/${expected.version}`;
        return {
          path,
          manifest: validateStateManifest(
            await verified(`${path}/state-manifest.json`, expected.manifest),
            state,
            expected,
          ),
        };
      })
      .catch((error: unknown) => {
        releases.delete(state);
        throw error;
      });
    releases.set(state, request);
  }
  const release = await request;
  signal?.throwIfAborted();
  return release;
}

export async function pilotAsset(
  state: NewState,
  path: string,
  signal?: AbortSignal,
  inner?: Stamp,
) {
  if (!safeAsset.test(path)) throw new Error("Invalid pilot asset path.");
  const release = await pilotState(state, signal);
  const expected =
    release.manifest.assets[path as z.infer<typeof roots>] ?? inner;
  if (!expected)
    throw new Error("The pilot asset is absent from its approved manifest.");
  return verified(`${release.path}/${path}`, expected, signal);
}

const searchRecords = z.array(
  z.tuple([
    z.string().regex(/^[0-9]{2}[0-9A-Z]{4}$/),
    z.string().min(1).max(320),
    z.string().max(320).nullable(),
    z.enum(["cms-pos-qies", "cms-care-compare"]),
  ]),
);

export async function pilotSearch(state: NewState | "48", signal: AbortSignal) {
  const asset =
    state === "48"
      ? await verified("texas-search.json", pin.texasSearch, signal)
      : await pilotAsset(state, "search.json", signal);
  return searchRecords.parse(asset);
}
