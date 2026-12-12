import { describe, expect, it } from "vitest";
import manifestFixture from "../../public/finance/manifest.json";
import { readManifest, readHistory } from "../../src/finance/dataset";
import type { Report } from "../../src/finance/dataset";
import { defaultFilters, filterInventory } from "../../src/finance/exploration";
import { exactNumericCell, exportData } from "../../src/finance/exports";
import {
  comparisonCautions,
  formatValue,
  quantiles,
} from "../../src/finance/measures";

const report: Report = {
  ccn: "001234",
  index: 0,
  id: "2024:1",
  ordinal: 1,
  cohort: 2024,
  number: "000123",
  start: "2023-07-01",
  end: "2024-06-30",
  days: 366,
  period: "annual_length",
  name: " =Synthetic hospital",
  city: "Example",
  classification: "STH",
  control: "4",
  rurality: "U",
  beds: 0,
  teaching: false,
  available: 1n,
  invalid: 0,
  flags: [],
  history: [],
  eligible: true,
};
const amounts = Array.from({ length: 60 }, (_, i) =>
  i === 0
    ? ["-9007199254740993.01", " -9007199254740993.01"]
    : ["missing", "blank_PUF_cell", ""],
);
const provider = { ccn: report.ccn, reports: [report] };
const manifest = readManifest(manifestFixture);

describe("financial release precision and boundaries", () => {
  it("rejects unexpected data and formula scope mismatches", () => {
    expect(() => readManifest({ ...manifestFixture, campuses: [] })).toThrow();
    const changed = structuredClone(manifestFixture);
    changed.indicators[52]!.scope = "hospital_line14";
    expect(() => readManifest(changed)).toThrow(/inconsistent/);
    expect(() =>
      readHistory(
        [report.ccn, [[2024, 2, "", "", "", amounts]]],
        provider,
        manifest,
      ),
    ).toThrow(/report index/);
    expect(() =>
      readHistory(
        [report.ccn, [[2024, 1, "", "", "", [...amounts.slice(0, 59), "0"]]]],
        provider,
        manifest,
      ),
    ).toThrow(/availability/);
  });

  it("preserves signed decimals, textual identities and CSV formula protection", () => {
    const rows = readHistory(
      [report.ccn, [[2024, 1, "090 Main", "01234", "1", amounts]]],
      provider,
      manifest,
    );
    const csv = exportData(manifest, rows, "csv");
    const exported = JSON.parse(exportData(manifest, rows, "json"));
    expect(exported.reports[0]).toMatchObject({
      ccn: "001234",
      zip: "01234",
      report_number: "000123",
      measurements: {
        inpatient_revenue: { value: "-9007199254740993.01", state: "reported" },
        outpatient_revenue: { value: null, state: "missing", raw: "" },
      },
    });
    expect(csv).toContain(`,"' =Synthetic hospital",`);
    expect(csv).toContain(",-9007199254740993.01,");
    expect(exactNumericCell("-2+2")).toBe('"\'-2+2"');
  });

  it("formats exact monetary values and orders values without floating point coercion", () => {
    expect(formatValue("-9007199254740993.01", "nominal_USD")).toBe(
      "−$9,007,199,254,740,993.01",
    );
    expect(formatValue("4.750", "FTE")).toBe("4.750");
    expect(formatValue(0, "days")).toBe("0");
    expect(
      quantiles(["9007199254740993.02", "9007199254740993.01", "-2.126"]),
    ).toEqual(["-2.126", "9007199254740993.01", "9007199254740993.02"]);
    expect(quantiles([])).toEqual([null, null, null]);
  });

  it("applies combined filters to a single report and exposes comparison restrictions", () => {
    const other: Report = {
      ...report,
      id: "2023:1",
      cohort: 2023,
      classification: "CAH",
      period: "short",
      history: ["control_changed"],
    };
    const records = [{ ...provider, reports: [report, other] }];
    expect(
      filterInventory(records, {
        ...defaultFilters,
        critical: "true",
        cohort: "2024",
      }),
    ).toEqual([]);
    expect(
      filterInventory(records, {
        ...defaultFilters,
        query: "001234 example",
        beds: "small",
        teaching: "false",
        indicator: "0",
      })[0]?.reports,
    ).toHaveLength(2);
    expect(
      filterInventory(records, {
        ...defaultFilters,
        indicator: "1",
        availability: "absent",
        reports: "multiple",
      })[0]?.reports,
    ).toHaveLength(2);
    expect(comparisonCautions([report, other])).toHaveLength(4);
  });
});
