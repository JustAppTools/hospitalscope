import {
  EARTH_RADIUS_KM,
  nearestEligibleFacility,
  TIE_TOLERANCE_KM,
} from "./geography";
import type {
  AccessibilityDataset,
  AccessibilitySummary,
  MethodologicalAssumptions,
  PopulationImpact,
  SimulationConfig,
  SimulationResult,
} from "./models";

const assumptions: MethodologicalAssumptions = {
  metric: "great-circle",
  earthRadiusKm: EARTH_RADIUS_KM,
  distanceTieToleranceKm: TIE_TOLERANCE_KM,
  eligibility: "available-status",
  populationRepresentation: "one-point-per-unit",
};

function summarize(
  impacts: readonly PopulationImpact[],
  field: "baseline" | "scenario",
  thresholdKm: number,
  assignments: Map<string, number>,
): AccessibilitySummary {
  let population = 0;
  let reachablePopulation = 0;
  let beyondThresholdPopulation = 0;
  let weightedDistance = 0;
  for (const impact of impacts) {
    const count = impact.unit.population;
    const measurement = impact[field];
    population += count;
    if (measurement.kind === "reachable") {
      const { facilityId, distanceKm } = measurement;
      reachablePopulation += count;
      weightedDistance += count * distanceKm;
      assignments.set(facilityId, (assignments.get(facilityId) ?? 0) + count);
      if (distanceKm > thresholdKm) beyondThresholdPopulation += count;
    }
  }
  return {
    population,
    reachablePopulation,
    unreachablePopulation: population - reachablePopulation,
    beyondThresholdPopulation,
    weightedMeanKm: reachablePopulation
      ? weightedDistance / reachablePopulation
      : null,
  };
}

export function simulateAccessibility(
  dataset: AccessibilityDataset,
  config: SimulationConfig,
): SimulationResult {
  if (!Number.isFinite(config.thresholdKm) || config.thresholdKm < 0) {
    throw new RangeError(
      "The distance threshold must be a finite, nonnegative number of kilometers.",
    );
  }
  const { scenario } = config;
  const available = dataset.facilities.filter(
    (facility) => facility.status === "available",
  );
  const closedId = scenario.kind === "closure" ? scenario.facilityId : null;
  if (
    closedId !== null &&
    !available.some((facility) => facility.id === closedId)
  ) {
    throw new Error(
      "Select an available facility for the hypothetical closure.",
    );
  }
  const remaining =
    closedId === null
      ? available
      : available.filter((facility) => facility.id !== closedId);
  let increasedDistancePopulation = 0;
  let newlyUnreachablePopulation = 0;
  let changedAssignmentPopulation = 0;
  const impacts = dataset.populationUnits.map((unit): PopulationImpact => {
    const baseline = nearestEligibleFacility(unit.coordinates, available);
    const scenario =
      closedId === null
        ? baseline
        : nearestEligibleFacility(unit.coordinates, remaining);
    let outcome: PopulationImpact["outcome"] = "unchanged";
    let changeKm: number | null = null;
    if (baseline.kind === "reachable" && scenario.kind === "reachable") {
      const difference = scenario.distanceKm - baseline.distanceKm;
      changeKm = Math.abs(difference) <= TIE_TOLERANCE_KM ? 0 : difference;
      if (changeKm > 0) {
        outcome = "farther";
        increasedDistancePopulation += unit.population;
      } else if (baseline.facilityId !== scenario.facilityId) {
        outcome = "reassigned";
      }
    } else if (baseline.kind === "reachable") {
      outcome = "lost-access";
      newlyUnreachablePopulation += unit.population;
    }
    if (outcome !== "unchanged") changedAssignmentPopulation += unit.population;
    return { unit, baseline, scenario, outcome, changeKm };
  });
  const baselineAssignments = new Map<string, number>();
  const scenarioAssignments = new Map<string, number>();
  const baseline = summarize(
    impacts,
    "baseline",
    config.thresholdKm,
    baselineAssignments,
  );
  const modeled = summarize(
    impacts,
    "scenario",
    config.thresholdKm,
    scenarioAssignments,
  );
  const changeKm =
    baseline.weightedMeanKm !== null &&
    modeled.weightedMeanKm !== null &&
    baseline.reachablePopulation === modeled.reachablePopulation
      ? Math.abs(modeled.weightedMeanKm - baseline.weightedMeanKm) <=
        TIE_TOLERANCE_KM
        ? 0
        : modeled.weightedMeanKm - baseline.weightedMeanKm
      : null;
  return {
    config,
    assumptions,
    baseline,
    scenario: modeled,
    impacts,
    increasedDistancePopulation,
    newlyUnreachablePopulation,
    changedAssignmentPopulation,
    changeKm,
    changePercent:
      changeKm !== null &&
      baseline.weightedMeanKm !== null &&
      baseline.weightedMeanKm > 0
        ? (changeKm / baseline.weightedMeanKm) * 100
        : null,
    facilityPopulations: dataset.facilities.map(({ id }) => ({
      facilityId: id,
      baseline: baselineAssignments.get(id) ?? 0,
      scenario: scenarioAssignments.get(id) ?? 0,
    })),
  };
}
