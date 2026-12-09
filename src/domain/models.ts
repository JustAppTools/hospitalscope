export interface Coordinates {
  readonly latitude: number;
  readonly longitude: number;
}

export const facilityClasses = [
  "acute-care",
  "critical-access",
  "specialty",
] as const;
export const facilityStatuses = [
  "available",
  "unavailable",
  "unknown",
] as const;
export type FacilityClass = (typeof facilityClasses)[number];
export type FacilityStatus = (typeof facilityStatuses)[number];

export type Measurement<T> =
  | { readonly kind: "known"; readonly value: T }
  | { readonly kind: "unknown" | "unavailable" };

export interface HospitalFacility {
  readonly id: string;
  readonly name: string;
  readonly area: string;
  readonly coordinates: Coordinates;
  readonly classification: FacilityClass;
  readonly status: FacilityStatus;
  readonly licensedBeds: Measurement<number>;
}

export interface PopulationUnit {
  readonly id: string;
  readonly name: string;
  readonly coordinates: Coordinates;
  readonly population: number;
}

export interface DatasetMetadata {
  readonly id: string;
  readonly version: string;
  readonly source: {
    readonly organization: string;
    readonly name: string;
    readonly url: string;
  };
  readonly retrievedOn: string | null;
  readonly reportingPeriod: {
    readonly start: string;
    readonly end: string;
  } | null;
  readonly geographicCoverage: string;
  readonly geographicResolution: string;
  readonly license: string;
  readonly classification: "synthetic" | "observed";
  readonly limitations: readonly string[];
}

export interface AccessibilityDataset {
  readonly metadata: DatasetMetadata;
  readonly facilities: readonly HospitalFacility[];
  readonly populationUnits: readonly PopulationUnit[];
}

export type Scenario =
  | { readonly kind: "baseline" }
  | { readonly kind: "closure"; readonly facilityId: string };

export interface SimulationConfig {
  readonly scenario: Scenario;
  readonly thresholdKm: number;
}

export type AccessibilityMeasurement =
  | {
      readonly kind: "reachable";
      readonly facilityId: string;
      readonly distanceKm: number;
    }
  | { readonly kind: "no-eligible-facility" };

export interface PopulationImpact {
  readonly unit: PopulationUnit;
  readonly baseline: AccessibilityMeasurement;
  readonly scenario: AccessibilityMeasurement;
  readonly outcome: "unchanged" | "reassigned" | "farther" | "lost-access";
  readonly changeKm: number | null;
}

export interface AccessibilitySummary {
  readonly population: number;
  readonly reachablePopulation: number;
  readonly unreachablePopulation: number;
  readonly beyondThresholdPopulation: number;
  readonly weightedMeanKm: number | null;
}

export interface MethodologicalAssumptions {
  readonly metric: "great-circle";
  readonly earthRadiusKm: number;
  readonly distanceTieToleranceKm: number;
  readonly eligibility: "available-status";
  readonly populationRepresentation: "one-point-per-unit";
}

export interface SimulationResult {
  readonly config: SimulationConfig;
  readonly assumptions: MethodologicalAssumptions;
  readonly baseline: AccessibilitySummary;
  readonly scenario: AccessibilitySummary;
  readonly impacts: readonly PopulationImpact[];
  readonly increasedDistancePopulation: number;
  readonly newlyUnreachablePopulation: number;
  readonly changedAssignmentPopulation: number;
  readonly changeKm: number | null;
  readonly changePercent: number | null;
  readonly facilityPopulations: readonly {
    readonly facilityId: string;
    readonly baseline: number;
    readonly scenario: number;
  }[];
}
