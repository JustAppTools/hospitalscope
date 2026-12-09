import { KM_PER_MILE } from "../domain/geography";
import type { HospitalFacility, SimulationConfig } from "../domain/models";

const defaultThresholdMiles = "50";

export interface ScenarioState {
  readonly selectedFacilityId: string;
  readonly thresholdMiles: string;
  readonly appliedClosureId: string | null;
  readonly appliedThresholdMiles: string;
}

export type ScenarioAction =
  | { readonly type: "select"; readonly id: string }
  | { readonly type: "threshold"; readonly value: string }
  | { readonly type: "run" }
  | { readonly type: "reset" };

export function createScenarioState(
  facilities: readonly HospitalFacility[],
): ScenarioState {
  return {
    selectedFacilityId:
      facilities.find(({ status }) => status === "available")?.id ?? "",
    thresholdMiles: defaultThresholdMiles,
    appliedClosureId: null,
    appliedThresholdMiles: defaultThresholdMiles,
  };
}

export function parseThresholdMiles(value: string): number | null {
  const miles = Number(value);
  return value.trim() && Number.isFinite(miles * KM_PER_MILE) && miles >= 0
    ? miles
    : null;
}

export function updateScenario(
  state: ScenarioState,
  action: ScenarioAction,
  facilities: readonly HospitalFacility[],
): ScenarioState {
  switch (action.type) {
    case "select":
      return { ...state, selectedFacilityId: action.id };
    case "threshold":
      return { ...state, thresholdMiles: action.value };
    case "run":
      return parseThresholdMiles(state.thresholdMiles) !== null &&
        facilities.some(
          ({ id, status }) =>
            state.selectedFacilityId === id && status === "available",
        )
        ? {
            ...state,
            appliedClosureId: state.selectedFacilityId,
            appliedThresholdMiles: state.thresholdMiles,
          }
        : state;
    case "reset":
      return createScenarioState(facilities);
  }
}

export function simulationConfig(
  state: Pick<ScenarioState, "appliedClosureId" | "appliedThresholdMiles">,
): SimulationConfig {
  return {
    scenario: state.appliedClosureId
      ? { kind: "closure", facilityId: state.appliedClosureId }
      : { kind: "baseline" },
    thresholdKm: Number(state.appliedThresholdMiles) * KM_PER_MILE,
  };
}
