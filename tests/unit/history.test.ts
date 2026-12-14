import { describe, expect, it } from "vitest";
import financialManifest from "../../public/finance/manifest.json";
import financialIndex from "../../public/finance/index.json";
import historyEvidence from "../../public/financial-history/evidence.json";
import publication from "../../public/financial-history/manifest.json";
import historicalPanels from "../../public/financial-history/panels.json";
import peerValues from "../../public/financial-history/peer-values.json";
import { readIndex, readManifest } from "../../src/finance/dataset";
import {
  applyFactor,
  benchmark,
  difference,
  reportChange,
} from "../../src/finance/history/analytics";
import type { Criterion } from "../../src/finance/history/analytics";
import {
  historyManifest,
  validateEvidence,
  validatePanels,
  validatePeerValues,
} from "../../src/finance/history/schema";

const financial = readManifest(financialManifest);
const index = readIndex(financialIndex, financial);
const manifest = historyManifest.parse(publication);
const values = validatePeerValues(peerValues, manifest, financial, index);

describe("historical research publication", () => {
  it("rejects foreign evidence, mismatched period factors and false denominators", () => {
    expect(() =>
      historyManifest.parse({ ...publication, ownership_details: [] }),
    ).toThrow();
    expect(() =>
      validateEvidence(
        { ...historyEvidence, owner_names: [] },
        manifest,
        index,
        financial,
      ),
    ).toThrow();
    const corrupt = structuredClone(historyEvidence);
    corrupt.factor_index[0] = 999;
    expect(() => validateEvidence(corrupt, manifest, index, financial)).toThrow(
      /fiscal periods/,
    );
    const valid = validateEvidence(historyEvidence, manifest, index, financial);
    expect(
      valid.decisions.filter((entry) => entry[2] === "documented_change"),
    ).toHaveLength(42);
    const panels = structuredClone(historicalPanels);
    panels.panels.net_patient_revenue.real.balanced[0]![2] = 217;
    expect(() => validatePanels(panels, manifest)).toThrow(/denominators/);
  });

  it("keeps decimal differences and cents exact while restricting percent changes", () => {
    expect(applyFactor("9007199254740993.01", "1")).toBe("9007199254740993.01");
    expect(applyFactor("-2.125", "1")).toBe("-2.12");
    expect(applyFactor("19.05", "9/4")).toBe("42.86");
    expect(applyFactor("0", null)).toBe(null);
    expect(difference("9007199254740993.02", "9007199254740993.01")).toBe(
      "0.01",
    );
    expect(difference(0, 0)).toBe("0");
    const money = financial.indicators.find(
      (entry) => entry.id === "net_patient_revenue",
    )!;
    const margin = financial.indicators.find(
      (entry) => entry.id === "patient_service_margin",
    )!;
    expect(reportChange("-10", "20", money)).toEqual({
      absolute: "30",
      percent: null,
    });
    expect(reportChange(0, "20", money)).toEqual({
      absolute: "20",
      percent: null,
    });
    expect(reportChange("100", "125", money)).toEqual({
      absolute: "25",
      percent: "25.00",
    });
    expect(reportChange("5", "6", margin)).toEqual({
      absolute: "1",
      percent: null,
    });
  });

  it("matches independently generated peer thresholds and sensitivity results", () => {
    const results = validatePanels(historicalPanels, manifest).sensitivity
      .peer_examples;
    const variants: [string, number, number, Criterion[], boolean][] = [
      ["default", 92, 20, [], false],
      ["minimum_10", 92, 10, [], false],
      ["minimum_30", 92, 30, [], false],
      ["window_183_days", 183, 20, [], false],
      ["same_rurality", 92, 20, ["rurality"], false],
      ["same_bed_scale", 92, 20, ["beds"], false],
      ["remove_indicator_flags", 92, 20, [], true],
    ];
    for (const [ccn, indicators] of Object.entries(results)) {
      const subject = index.providers
        .find((provider) => provider.ccn === ccn)!
        .reports.find((report) => report.cohort === 2024)!;
      for (const [metric, expected] of Object.entries(indicators))
        for (const [name, window, minimum, criteria, exclude] of variants) {
          const position = manifest.measures.findIndex(
            ([key]) => key === metric,
          );
          const actual = benchmark(
            subject,
            index.reports,
            values,
            position,
            metric,
            criteria,
            window,
            minimum,
            exclude,
          );
          expect(actual.valid).toBe(expected[name]!.valid);
          expect(actual.members.every(({ report }) => report.ccn !== ccn)).toBe(
            true,
          );
          expect(
            new Set(actual.members.map(({ report }) => report.ccn)).size,
          ).toBe(actual.members.length);
          expect(actual.distribution).toEqual(
            expected[name]!.quantiles ?? null,
          );
          expect(actual.rank).toBe(expected[name]!.midrank ?? null);
        }
    }
  });
});
