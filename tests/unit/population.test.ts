import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";
import {
  validateDisplay,
  validateManifest,
  validateProfiles,
} from "../../src/population/dataset";
import type { Profile } from "../../src/population/dataset";
import { populationCsv, populationExport } from "../../src/population/exports";
import {
  classIndex,
  density,
  estimateText,
  getObservation,
  interval,
  marginText,
  numeric,
  searchProfiles,
} from "../../src/population/measures";

const asset = (name: string): unknown =>
  JSON.parse(readFileSync(`public/population/${name}`, "utf8"));
const manifest = validateManifest(asset("manifest.json"));
const counties = validateProfiles(
  asset("counties.json"),
  manifest,
  "county",
  "48",
);

describe("population release boundaries", () => {
  it("validates the state and county coverage against the contracted geometry", () => {
    expect(counties).toHaveLength(255);
    expect(metrics().map((row) => row[0])).toEqual(["48", "48001"]);
    expect(
      validateDisplay(asset("counties.geojson"), counties).features,
    ).toHaveLength(254);
    expect(manifest.coverage.partitions["48201"]).toBe(1115);
  });

  it("rejects unknown fields, mixed periods, and unauthorized artifact names", () => {
    expect(() =>
      validateManifest({ ...manifest, hospital_locations: [] }),
    ).toThrow();
    expect(() =>
      validateManifest({
        ...manifest,
        sources: {
          ...manifest.sources,
          acs2024: { ...manifest.sources.acs2024, geography_vintage: 2020 },
        },
      }),
    ).toThrow(/coverage or definitions/);
    expect(() =>
      validateManifest({
        ...manifest,
        artifacts: {
          ...manifest.artifacts,
          "hhsc.json": manifest.artifacts["counties.json"],
        },
      }),
    ).toThrow(/coverage or definitions/);
  });

  it("validates a single tract partition and rejects mismatched geographic identity", () => {
    const input = asset("tracts/48001.json");
    const rows = validateProfiles(input, manifest, "tract", "48001");
    expect(
      rows.every((row) => row[0].length === 11 && row[0].startsWith("48001")),
    ).toBe(true);
    expect(() => validateProfiles(input, manifest, "tract", "48003")).toThrow(
      /partition/,
    );
    expect(() =>
      validateDisplay(asset("tracts/48003.geojson"), rows),
    ).toThrow();
  });
});

function metrics() {
  return counties.slice(0, 2);
}

describe("population measures", () => {
  it("distinguishes open-ended medians, controlled uncertainty, and true zero", () => {
    const open = [
      250_000,
      ["open_ended_median", null, "***", "-333333333"],
    ] as const;
    expect(estimateText([open[0], [...open[1]]], "usd")).toContain(
      "reported bound $250,000",
    );
    expect(numeric([open[0], [...open[1]]])).toBeNull();
    expect(interval([open[0], [...open[1]]], "usd")).toBeNull();
    const control: Parameters<typeof marginText>[0] = [
      10,
      ["controlled", null, "*****", "-555555555"],
    ];
    expect(marginText(control, "people")).toContain("Controlled");
    expect(interval(control, "people")).toBeNull();
    expect(numeric([0, 4])).toBe(0);
    expect(interval([0, 4], "percent")).toEqual([0, 4]);
    expect(interval([99, 8], "percent")).toEqual([91, 100]);
  });

  it("preserves an invalid denominator as unavailable and excludes zero-land density", () => {
    expect(
      estimateText(
        [["invalid_denominator_or_subset", null, null, null], 1],
        "percent",
      ),
    ).toContain("denominator");
    const fixture = counties[1] as Profile;
    const noLand: Profile = [fixture[0], fixture[1], 0, fixture[3], fixture[4]];
    expect(numeric(getObservation(noLand, manifest, density)[0])).toBeNull();
    expect(
      numeric(getObservation(fixture, manifest, density)[0]),
    ).toBeGreaterThan(0);
    expect(classIndex(0, [0, 10, 20])).toBe(0);
    expect(classIndex(24, [0, 10, 20])).toBe(3);
    expect(searchProfiles(counties, "48001").map((item) => item[0])).toEqual([
      "48001",
    ]);
  });

  it("exports separated vintages, explicit source cells, definitions, and safe CSV", () => {
    const profile = counties[1] as Profile;
    const injected: Profile = [
      profile[0],
      " \t=FAKE()",
      profile[2],
      profile[3],
      profile[4],
    ];
    const data = populationExport(manifest, [injected], "selected");
    expect(data.observations[0]?.geoid).toBe("48001");
    expect(data.observations[0]?.geography_vintage).toBe(2024);
    expect(data.observations[0]?.census?.vintage).toBe(2020);
    expect(data.observations[0]?.acs[0]?.source_key).toBe("0500000US48001");
    const csv = populationCsv(data);
    expect(csv).toContain(`"' \t=FAKE()"`);
    expect(csv).toContain('"P5_001N"');
    expect(csv).toContain('"2020-04-01"');
    expect(csv).toContain('"2024-12-31"');
    const filtered = populationExport(
      manifest,
      [profile],
      "indicator",
      density,
    );
    expect(filtered.observations[0]?.acs).toHaveLength(1);
    expect(filtered.observations[0]?.census).toBeUndefined();
  });
});
