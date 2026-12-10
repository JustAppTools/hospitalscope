import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";
import { CARE, POS, validateDirectory } from "../../src/provider/dataset";
import type { Observation } from "../../src/provider/dataset";
import {
  csvCell,
  makeProviderExport,
  providerCsv,
} from "../../src/provider/exports";
import {
  compareFields,
  defaultFilters,
  facetKey,
  filterObservations,
  indexObservations,
  pageOf,
  sortObservations,
  summarizeDirectory,
} from "../../src/provider/exploration";

// Use the shipped release header to exercise the exact source allowlist with synthetic rows.
const sourceEnvelope = JSON.parse(
  readFileSync("public/data/texas-cms-providers.v1.json", "utf8"),
);

function fixture() {
  return {
    ...sourceEnvelope,
    counts_by_source: { [POS]: 2, [CARE]: 2 },
    distinct_provider_ids: 3,
    records: [
      [
        POS,
        2,
        "001234",
        "Álpha Hospital",
        "100 Model Way",
        "Testville",
        "70001",
        "48001",
        "general_acute_short_term",
        "proprietary",
        "medicare_only",
        "active_provider_code",
        "2020-01-31",
        ["not_applicable", null],
        ["not_applicable", null],
      ],
      [
        POS,
        3,
        "450003",
        "Former Hospital",
        "800 Model Way",
        "Testville",
        "70001",
        "48001",
        "critical_access",
        "proprietary",
        "medicare_only",
        "terminated_provider_code",
        "2020-01-31",
        "2021-01-31",
        ["not_applicable", null],
      ],
      [
        CARE,
        4,
        "001234",
        "Alpha Medical Center",
        "120 Model Way",
        "Testville",
        "70001-0123",
        "Example",
        "Critical Access Hospitals",
        "Proprietary",
        ["not_applicable", null],
        ["not_applicable", null],
        ["not_applicable", null],
        ["not_applicable", null],
        false,
      ],
      [
        CARE,
        5,
        "450004",
        "Unknown Hospital",
        null,
        null,
        null,
        null,
        "Psychiatric",
        "Other",
        ["not_applicable", null],
        ["not_applicable", null],
        ["not_applicable", null],
        ["not_applicable", null],
        ["unknown", null],
      ],
    ],
  };
}

describe("the approved Level 1 release", () => {
  it("validates the observation and identifier counts and preserves explicit false", () => {
    const directory = validateDirectory(fixture());
    expect(directory.observations).toHaveLength(4);
    expect(directory.distinctProviderIds).toBe(3);
    expect(summarizeDirectory(directory.observations)).toEqual({
      unique: 3,
      overlap: 1,
    });
    expect(directory.observations[2]?.reported_emergency_services).toEqual({
      state: "known",
      value: false,
    });
  });

  it("rejects unreviewed sources, fields, provenance columns, duplicate ordinals, and mismatched counts", () => {
    for (const change of [
      (file: ReturnType<typeof fixture>) => {
        file.sources[0].id = "texas-hhsc";
      },
      (file: ReturnType<typeof fixture>) => {
        file.sources[0].columns.street = ["unapproved"];
      },
      (file: ReturnType<typeof fixture>) => {
        file.sources[1].sha256 = "0".repeat(64);
      },
      (file: ReturnType<typeof fixture>) => file.records[0]?.push([31, -101]),
      (file: ReturnType<typeof fixture>) => {
        if (file.records[1]) file.records[1][1] = 2;
      },
      (file: ReturnType<typeof fixture>) => {
        file.distinct_provider_ids = 4;
      },
    ]) {
      const file = structuredClone(fixture());
      change(file);
      expect(() => validateDirectory(file)).toThrow();
    }
    expect(() => validateDirectory({ ...fixture(), campuses: [] })).toThrow();
  });
});

describe("provider exploration and export", () => {
  const directory = validateDirectory(fixture());
  const [pos, , care, unknown] = directory.observations as [
    Observation,
    Observation,
    Observation,
    Observation,
  ];
  const index = indexObservations(directory.observations);

  it("searches CCN, accented name, city and ZIP together", () => {
    expect(
      filterObservations(index, {
        ...defaultFilters,
        search: "001234 alpha testville 70001",
      }).map((row) => row.source),
    ).toEqual([POS, CARE]);
  });

  it("combines history, source, classification, ownership, status and independent emergency filters", () => {
    expect(filterObservations(index, defaultFilters)).toHaveLength(3);
    expect(
      filterObservations(index, {
        ...defaultFilters,
        history: "terminated",
        status: "terminated_provider_code",
      }),
    ).toHaveLength(1);
    expect(
      filterObservations(index, {
        ...defaultFilters,
        source: CARE,
        classification: facetKey(care, "classification"),
        ownership: facetKey(care, "ownership"),
        status: "not_applicable",
        emergency: "no",
      }),
    ).toEqual([care]);
    expect(
      filterObservations(index, { ...defaultFilters, emergency: "unknown" }),
    ).toEqual([unknown]);
  });

  it("sorts deterministically, places missing locations last and clamps pagination", () => {
    const ordered = sortObservations(
      directory.observations,
      "city",
      "desc",
      directory.sources,
    );
    expect(ordered.at(-1)).toBe(unknown);
    expect(pageOf(ordered, 5, 3)).toMatchObject({
      page: 2,
      pages: 2,
      start: 3,
      end: 4,
      rows: [unknown],
    });
    expect(pageOf([], 1, 25).rows).toEqual([]);
  });

  it("keeps source values distinct and differentiates disagreement, incompleteness and definitions", () => {
    expect(compareFields(pos, care, "street")).toBe(
      "Different reported values",
    );
    expect(compareFields(pos, care, "postal_code")).toBe("Agrees");
    expect(compareFields(pos, care, "reported_emergency_services")).toBe(
      "Incomplete evidence",
    );
    expect(compareFields(pos, care, "classification")).toBe(
      "Source definitions differ",
    );
    expect(compareFields(pos, care, "reporting_period")).toBe(
      "Separate release dates",
    );
  });

  it("includes observation-level provenance and states in filtered CSV and JSON", () => {
    const data = makeProviderExport(
      directory,
      [{ ...care, name: "=FAKE()" }, unknown],
      "filtered",
    );
    expect(data.unit).toBe("provider_observation");
    expect(data.observation_count).toBe(2);
    expect(data.observations[0]?.fields.provider_id?.value).toBe("001234");
    expect(
      data.observations[0]?.fields.reported_emergency_services,
    ).toMatchObject({
      state: "known",
      value: false,
      provenance: { input_fields: ["Emergency Services"], record_number: 4 },
    });
    const csv = providerCsv(data);
    expect(csv).toContain(`"'=FAKE()"`);
    expect(csv).toContain(`"001234"`);
    expect(csv).toContain(`"false","known"`);
    expect(csv).toContain(`"","unknown"`);
    expect(csv).toContain("source_sha256");
    expect(csv).not.toContain("campus_coordinate");
  });

  it("guards formula prefixes behind spacing and quotes text safely", () => {
    expect(csvCell("\u200B +data")).toBe(`"'\u200B +data"`);
    expect(csvCell("\tvalue")).toBe(`"'\tvalue"`);
    expect(csvCell("  ＝VALUE")).toBe(`"'  ＝VALUE"`);
    expect(csvCell('North, "Annex"')).toBe('"North, ""Annex"""');
  });
});
