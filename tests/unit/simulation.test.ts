import { describe, expect, it } from "vitest";
import { greatCircleKm, TIE_TOLERANCE_KM } from "../../src/domain/geography";
import type { SimulationConfig } from "../../src/domain/models";
import { simulateAccessibility } from "../../src/domain/simulation";
import { hospital, point, testDataset } from "../fixtures";

const baseline: SimulationConfig = {
  scenario: { kind: "baseline" },
  thresholdKm: 225,
};
const closure: SimulationConfig = {
  scenario: { kind: "closure", facilityId: "a" },
  thresholdKm: 225,
};
const oneDegree = greatCircleKm(point(0), point(1));

describe("closure metrics", () => {
  it("weights distance by population and computes absolute and relative deltas", () => {
    const result = simulateAccessibility(testDataset(), closure);
    expect(result.baseline.weightedMeanKm).toBeCloseTo(oneDegree * 1.25);
    expect(result.scenario.weightedMeanKm).toBeCloseTo(oneDegree * 2.75);
    expect(result.changeKm).toBeCloseTo(oneDegree * 1.5);
    expect(result.changePercent).toBeCloseTo(120);
    expect(result.increasedDistancePopulation).toBe(3);
    expect(result.changedAssignmentPopulation).toBe(4);
    expect(result.impacts.map(({ outcome }) => outcome)).toEqual([
      "farther",
      "reassigned",
    ]);
    expect(result.facilityPopulations).toEqual([
      { facilityId: "a", baseline: 4, scenario: 0 },
      { facilityId: "b", baseline: 0, scenario: 4 },
    ]);
  });
  it("counts strictly greater than the threshold, separately from unassigned residents", () => {
    const result = simulateAccessibility(testDataset(), {
      ...closure,
      thresholdKm: 2 * oneDegree,
    });
    expect(result.baseline.beyondThresholdPopulation).toBe(0);
    expect(result.scenario.beyondThresholdPopulation).toBe(3);
  });
  it("reports loss of access when the final available facility closes", () => {
    const result = simulateAccessibility(
      testDataset([hospital("a", 0), hospital("b", 4, "unavailable")]),
      closure,
    );
    expect(result.scenario).toEqual({
      population: 4,
      reachablePopulation: 0,
      unreachablePopulation: 4,
      beyondThresholdPopulation: 0,
      weightedMeanKm: null,
    });
    expect(result.newlyUnreachablePopulation).toBe(4);
    expect(result.increasedDistancePopulation).toBe(0);
    expect(result.changeKm).toBeNull();
    expect(result.changePercent).toBeNull();
    expect(
      result.impacts.every(({ outcome }) => outcome === "lost-access"),
    ).toBe(true);
  });
  it("reports existing unreachability in an empty baseline", () => {
    const result = simulateAccessibility(testDataset([]), baseline);
    expect(result.scenario).toEqual(result.baseline);
    expect(result.baseline.unreachablePopulation).toBe(4);
    expect(result.newlyUnreachablePopulation).toBe(0);
    expect(result.baseline.weightedMeanKm).toBeNull();
  });
  it("assigns zero-population points without weighting them", () => {
    const empty = simulateAccessibility(testDataset(undefined, []), closure);
    const zero = simulateAccessibility(testDataset(undefined, [0, 0]), closure);
    expect(empty.impacts).toHaveLength(0);
    expect(zero.impacts[0]?.outcome).toBe("farther");
    expect(zero.scenario.weightedMeanKm).toBeNull();
    expect(zero.increasedDistancePopulation).toBe(0);
  });
  it("leaves the percentage undefined when the baseline mean is zero", () => {
    const result = simulateAccessibility(
      testDataset([hospital("a", 1), hospital("b", 4)], [3]),
      closure,
    );
    expect(result.baseline.weightedMeanKm).toBe(0);
    expect(result.changeKm).toBeGreaterThan(0);
    expect(result.changePercent).toBeNull();
  });
  it.each([-1, NaN, Infinity])(
    "rejects invalid distance threshold %s",
    (thresholdKm) => {
      expect(() =>
        simulateAccessibility(testDataset(), { ...baseline, thresholdKm }),
      ).toThrow(/threshold/);
    },
  );
  it.each(["missing", "b"])(
    "rejects invalid closure target %s",
    (facilityId) => {
      const dataset = testDataset([
        hospital("a", 0),
        hospital("b", 4, "unavailable"),
      ]);
      expect(() =>
        simulateAccessibility(dataset, {
          ...closure,
          scenario: { kind: "closure", facilityId },
        }),
      ).toThrow(/available facility/);
    },
  );
  it("is deterministic, preserves matched population sums and never reduces nearest distance on removal", () => {
    const dataset = testDataset(
      [hospital("a", 0), hospital("b", 4), hospital("c", 8)],
      [3, 1, 7, 2, 5, 0, 8, 19],
    );
    for (const { id } of dataset.facilities) {
      const config = {
        ...closure,
        scenario: { kind: "closure", facilityId: id },
      } as const;
      const result = simulateAccessibility(dataset, config);
      expect(result).toEqual(simulateAccessibility(dataset, config));
      expect(
        result.facilityPopulations.reduce(
          (sum, item) => sum + item.scenario,
          0,
        ),
      ).toBe(result.scenario.reachablePopulation);
      expect(
        result.impacts.every(
          ({ baseline, scenario }) =>
            baseline.kind !== "reachable" ||
            scenario.kind !== "reachable" ||
            scenario.distanceKm >= baseline.distanceKm - TIE_TOLERANCE_KM,
        ),
      ).toBe(true);
      expect(result.scenario.beyondThresholdPopulation).toBeGreaterThanOrEqual(
        result.baseline.beyondThresholdPopulation,
      );
    }
  });
});
