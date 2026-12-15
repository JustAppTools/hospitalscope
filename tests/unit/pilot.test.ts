import { expect, it } from "vitest";
import {
  defaultConfiguration,
  parseConfiguration,
  withPilotCoverage,
} from "../../src/community/configuration";
import { SharedRequests } from "../../src/community/sharedRequests";
import { coverageSchema, validateStateManifest } from "../../src/pilot/assets";
import { isState, scopedRoute } from "../../src/pilot/scopes";
import coverage from "../../public/pilot/coverage.json";

it("binds pilot coverage, validates FIPS as text, and preserves unmarked Texas fragments", () => {
  expect(isState("22")).toBe(true);
  expect(isState("02")).toBe(false);
  expect(isState("../22")).toBe(false);
  expect(scopedRoute("provider-explorer", "48")).toBe("#provider-explorer");
  expect(
    scopedRoute(
      "provider-explorer",
      "22",
      new URLSearchParams({ ccn: "190002" }),
    ),
  ).toBe("#provider-explorer?ccn=190002&state=22");
  const approved = coverageSchema.parse(coverage);
  expect(approved.texas).toMatchObject({
    version: "legacy",
    coverage: { counties: 254, reports: 2903 },
  });
  expect(approved.releases["22"].coverage.counties).toBe(64);
  expect(() =>
    coverageSchema.parse({
      ...coverage,
      releases: {
        ...coverage.releases,
        "22": { ...coverage.releases["22"], version: "../../raw" },
      },
    }),
  ).toThrow();
  expect(() =>
    validateStateManifest({}, "22", approved.releases["22"]),
  ).toThrow();
});

it("replays Phase 6 and requires an explicit version for pilot geography", () => {
  const legacy = defaultConfiguration("2026-12-13");
  expect(parseConfiguration(JSON.parse(JSON.stringify(legacy)))).toEqual(
    legacy,
  );
  const proposal = { ...legacy, study: ["40109", "22071"] };
  expect(() => parseConfiguration(proposal)).toThrow(/Texas release/);
  const pilot = withPilotCoverage(proposal, "40");
  expect(pilot).toMatchObject({
    schemaVersion: 2,
    institutionState: "40",
    study: ["40109", "22071"],
  });
  expect(() =>
    parseConfiguration({ ...pilot, pilotCoverageSha256: "0".repeat(64) }),
  ).toThrow(/different schema/);
  expect(() =>
    parseConfiguration({ ...pilot, study: ["22", "22071"] }),
  ).toThrow(/nested/);
  expect(() =>
    parseConfiguration({
      ...pilot,
      references: [{ label: "United States", ids: ["00"] }],
    }),
  ).toThrow(/pilot state/);
});

it("deduplicates geographic requests and cancels a request only after all consumers leave", async () => {
  const requests = new SharedRequests<string>();
  const first = new AbortController();
  const second = new AbortController();
  let count = 0;
  let operation: AbortSignal | undefined;
  const load = (signal: AbortSignal) => {
    operation = signal;
    count += 1;
    return new Promise<string>((_resolve, reject) =>
      signal.addEventListener("abort", () => reject(signal.reason), {
        once: true,
      }),
    );
  };
  const one = requests
    .read("22071", first.signal, load)
    .catch((error: Error) => error.name);
  const two = requests
    .read("22071", second.signal, load)
    .catch((error: Error) => error.name);
  await Promise.resolve();
  expect(count).toBe(1);
  first.abort();
  expect(await one).toBe("AbortError");
  expect(operation?.aborted).toBe(false);
  second.abort();
  expect(await two).toBe("AbortError");
  expect(operation?.aborted).toBe(true);
  await expect(
    requests.read(
      "22071",
      new AbortController().signal,
      async () => "recovered",
    ),
  ).resolves.toBe("recovered");
});
