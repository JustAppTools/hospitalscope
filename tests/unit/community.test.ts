import { describe, expect, it } from "vitest";
import countyData from "../../public/population/counties.json";
import manifest from "../../public/population/manifest.json";
import tractData from "../../public/population/tracts/48339.json";
import { analyze, compare, measure } from "../../src/community/analytics";
import {
  decodeConfiguration,
  defaultConfiguration,
  parseConfiguration,
} from "../../src/community/configuration";
import { researchExport } from "../../src/community/exports";
import { catalog } from "../../src/community/protocol";
import {
  validateManifest,
  validateProfiles,
} from "../../src/population/dataset";
import type { Profile } from "../../src/population/dataset";

const release = validateManifest(manifest);
const counties = validateProfiles(countyData, release, "county", "48");
const tracts = validateProfiles(tractData, release, "tract", "48339");
const profiles = new Map([...counties, ...tracts].map((row) => [row[0], row]));
const base = defaultConfiguration("2026-12-13");
const definition = (key: string) => catalog.find((item) => item.key === key)!;
const harris = profiles.get("48201")!;
const montgomery = profiles.get("48339")!;
const uninsured = definition("uninsured");
const uninsuredIndex = release.indicators.findIndex(
  (item) => item.key === "uninsured",
);

describe("community geography and configuration", () => {
  it("rejects invalid, repeated and nested study or reference GEOIDs", () => {
    const invalid = [
      ["48001", "48001"],
      ["48", "48201"],
      ["48339", "48339690101"],
      ["06037"],
      ["48001-"],
      [48339690101],
    ];
    for (const study of invalid) {
      expect(() => parseConfiguration({ ...base, study })).toThrow();
      expect(() =>
        parseConfiguration({
          ...base,
          references: [{ label: "Reference", ids: study }],
        }),
      ).toThrow();
    }
    expect(() =>
      analyze({ ...base, study: ["48000"] }, profiles, release),
    ).toThrow(/absent/);
    expect(
      parseConfiguration({ ...base, study: ["48201", "48339690101"] }).study,
    ).toEqual(["48201", "48339690101"]);
  });

  it("round-trips versioned inputs and rejects upstream drift, unsupported schemas, markup and oversized files", () => {
    expect(decodeConfiguration(JSON.stringify(base))).toEqual(base);
    expect(() => parseConfiguration({ ...base, schemaVersion: 2 })).toThrow(
      /different schema/,
    );
    expect(() =>
      parseConfiguration({
        ...base,
        releases: { ...base.releases, population: "0".repeat(64) },
      }),
    ).toThrow(/dataset release/);
    expect(() =>
      parseConfiguration({ ...base, secret: "unexpected" }),
    ).toThrow();
    expect(() =>
      parseConfiguration({ ...base, notes: "<img onerror=evil()>" }),
    ).toThrow(/plain text/);
    expect(() =>
      parseConfiguration({ ...base, title: "javascript:alert(1)" }),
    ).toThrow(/plain text/);
    expect(() =>
      parseConfiguration({
        ...base,
        evidence: { ccn: 450024, observation: "x", report: "2020:1" },
      }),
    ).toThrow();
    expect(() => decodeConfiguration(" ".repeat(64 * 1024 + 1))).toThrow(
      /64 KiB/,
    );
  });
});

describe("community estimates", () => {
  it("conserves counts and applies the prespecified denominator weighting", () => {
    const people = measure(
      definition("population"),
      [harris, montgomery],
      release,
    );
    expect(people.value).toEqual([5522735, ["unavailable", null, null, null]]);
    const observation = measure(uninsured, [harris, montgomery], release);
    expect(observation.numerator?.[0]).toBe(1108219);
    expect(observation.denominator?.[0]).toBe(5491751);
    expect(observation.value[0]).toBeCloseTo(20.179702247971548, 10);
    expect(observation.value[1]).toBeCloseTo(0.18589670698855712, 10);
    expect(observation.method).toBe("ratio_of_sums_approximate_subset");
    expect(
      measure(definition("census_population"), [harris, montgomery], release)
        .value[0],
    ).toBe(5351588);
    expect(
      measure(definition("density"), [harris, montgomery], release).value[0],
    ).toBeCloseTo(5522735 / ((harris[2] + montgomery[2]) / 1e6), 10);
  });

  it("does not hide missing sources, zero denominators, controlled margins or open-ended medians", () => {
    const blank = ["missing", null, null, null] as const;
    const missing: Profile = structuredClone(montgomery);
    const missingValue = missing[4][uninsuredIndex]!;
    missingValue[0] = [[...blank], 4];
    missingValue[1] = [[...blank], 5];
    const combined = measure(uninsured, [harris, missing], release);
    expect(combined.coverage).toBe(1);
    expect(combined.exclusion).toMatch(/numerator or denominator/);
    const zero: Profile = structuredClone(montgomery);
    zero[4][uninsuredIndex] = [
      [0, 1],
      [0, 5],
      [[...blank], [...blank]],
      "unavailable",
    ];
    expect(measure(uninsured, [zero, zero], release).exclusion).toMatch(
      /denominator is zero/,
    );
    const loving = measure(uninsured, [profiles.get("48301")!], release);
    expect(loving.value[0]).toBe(0);
    expect(loving.interval).toEqual([0, 100]);
    expect(
      measure(definition("population"), [harris], release).value[1],
    ).toEqual(["controlled", null, "*****", "-555555555"]);
    const median = definition("median_household_income");
    expect(measure(median, [harris, montgomery], release).exclusion).toMatch(
      /individual geographic medians/,
    );
    const index = release.indicators.findIndex(
      (item) => item.key === median.key,
    );
    missing[4][index] = [
      [100000, ["open_ended_median", null, "***", "-333333333"]],
      null,
      null,
      null,
    ];
    const annotated = measure(median, [missing], release);
    expect(annotated.value[1]).toEqual([
      "open_ended_median",
      null,
      "***",
      "-333333333",
    ]);
    expect(annotated.interval).toBeNull();
  });

  it("uses the documented general-ratio fallback when the subset radicand is negative", () => {
    const clone = (profile: Profile) => {
      const row = structuredClone(profile);
      row[4][uninsuredIndex] = [
        [10, 1],
        [20, 20],
        [50, 1],
        "approximate_subset",
      ];
      return row;
    };
    const result = measure(
      uninsured,
      [clone(harris), clone(montgomery)],
      release,
    );
    expect(result.method).toBe("ratio_of_sums_approximate_ratio_fallback");
    expect(result.value[0]).toBe(50);
    expect(result.value[1]).toBeCloseTo((100 * Math.sqrt(202)) / 40);
  });

  it("shows descriptive same-universe comparisons and withholds incompatible or zero-reference ratios", () => {
    const area = analyze(
      {
        ...base,
        study: ["48339690101", "48339690102"],
        references: [{ label: "Montgomery", ids: ["48339"] }],
        indicators: ["uninsured"],
      },
      profiles,
      release,
    );
    const reference = area.references[0]!;
    expect(reference.overlaps).toBe(true);
    expect(reference.comparisons[0]).toMatchObject({
      inference: "descriptive_only",
      difference: 1.3084842142487858,
      unit: "percentage points",
    });
    const study = area.study.measures[0]!;
    const other = reference.measures[0]!;
    expect(compare(study, { ...other, vintage: 2020 }).difference).toBeNull();
    expect(
      compare(study, { ...other, universe: "A different denominator" })
        .difference,
    ).toBeNull();
    expect(compare(study, { ...other, value: [0, 0] }).rateRatio).toBeNull();
    expect(compare(study, other).rateRatio).toBeCloseTo(
      16.409628722970215 / 15.101144508721429,
    );
  });

  it("round-trips exported evidence and protects CSV labels against hidden formula prefixes", () => {
    const configuration = parseConfiguration({
      ...base,
      title: "  =HYPERLINK(1)",
      study: ["48201"],
      references: [{ label: "\u200b=SUM(1)", ids: ["48"] }],
    });
    const analysis = analyze(configuration, profiles, release);
    const report = JSON.parse(
      researchExport(configuration, analysis, release, null, "json"),
    );
    expect(report.configuration.study).toEqual(["48201"]);
    expect(report.attribution).toContain("U.S. Census Bureau");
    expect(
      report.analysis.study.measures.find(
        (item: { definition: { key: string } }) =>
          item.definition.key === "uninsured",
      ).denominator[0],
    ).toBe(4810498);
    expect(
      researchExport(configuration, analysis, release, null, "csv"),
    ).toContain(`"'\u200b=SUM(1)"`);
  });
});
