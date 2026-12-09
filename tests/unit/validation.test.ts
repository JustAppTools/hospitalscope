import { describe, expect, it } from "vitest";
import fixture from "../../src/data/synthetic-texas.json";
import { validateDataset } from "../../src/data/validation";

function input() {
  return {
    ...fixture,
    facilities: fixture.facilities.slice(0, 1),
    populationUnits: fixture.populationUnits.slice(0, 1),
  };
}

describe("dataset validation", () => {
  it("preserves true zero, unknown measurements and absent reporting periods", () => {
    const zeroBeds = {
      ...fixture.facilities[0],
      licensedBeds: { kind: "known", value: 0 },
    };
    const record = { ...fixture.populationUnits[0], population: 0 };
    const result = validateDataset({
      ...input(),
      facilities: [zeroBeds, fixture.facilities[14]],
      populationUnits: [record],
    });
    expect(result.facilities[0]?.licensedBeds).toEqual({
      kind: "known",
      value: 0,
    });
    expect(result.facilities[1]?.licensedBeds).toEqual({ kind: "unknown" });
    expect(result.populationUnits[0]?.population).toBe(0);
    expect(result.metadata.reportingPeriod).toBeNull();
  });
  it("rejects duplicate facility and population identifiers with useful field paths", () => {
    expect(() =>
      validateDataset({
        ...input(),
        facilities: [fixture.facilities[0], fixture.facilities[0]],
        populationUnits: [
          fixture.populationUnits[0],
          fixture.populationUnits[0],
        ],
      }),
    ).toThrow(
      /facilities\.1\.id.*Duplicate.*populationUnits\.1\.id.*Duplicate/,
    );
  });
  it.each([-1, 0.5, Infinity, NaN, "10", null, Number.MAX_SAFE_INTEGER + 1])(
    "rejects invalid population %s",
    (population) => {
      expect(() =>
        validateDataset({
          ...input(),
          populationUnits: [{ ...fixture.populationUnits[0], population }],
        }),
      ).toThrow(/populationUnits\.0\.population/);
    },
  );
  it("rejects population totals outside the supported integer range", () => {
    const populationUnits = fixture.populationUnits
      .slice(0, 2)
      .map((unit) => ({ ...unit, population: Number.MAX_SAFE_INTEGER }));
    expect(() => validateDataset({ ...input(), populationUnits })).toThrow(
      /Total population exceeds/,
    );
  });
  it("rejects a missing required field and invalid coordinates", () => {
    expect(() =>
      validateDataset({
        ...input(),
        facilities: [
          {
            ...fixture.facilities[0],
            name: undefined,
            coordinates: { latitude: 95, longitude: 2 },
          },
        ],
      }),
    ).toThrow(/name.*coordinates/);
    expect(() =>
      validateDataset({
        ...input(),
        populationUnits: [
          { ...fixture.populationUnits[0], coordinates: undefined },
        ],
      }),
    ).toThrow(/populationUnits\.0\.coordinates/);
  });
  it("rejects unsupported statuses and inconsistent measurement fields", () => {
    expect(() =>
      validateDataset({
        ...input(),
        facilities: [
          {
            ...fixture.facilities[0],
            status: "open",
            licensedBeds: { kind: "unknown", value: 3 },
          },
        ],
      }),
    ).toThrow(/status.*licensedBeds/);
  });
  it("rejects a reversed reporting period and empty provenance", () => {
    expect(() =>
      validateDataset({
        ...input(),
        metadata: {
          ...fixture.metadata,
          reportingPeriod: { start: "2025-01-01", end: "2024-01-01" },
        },
      }),
    ).toThrow(/ends before/);
    expect(() =>
      validateDataset({
        ...input(),
        metadata: { ...fixture.metadata, license: "" },
      }),
    ).toThrow(/license/);
  });
});
