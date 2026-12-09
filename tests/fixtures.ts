import type {
  AccessibilityDataset,
  HospitalFacility,
} from "../src/domain/models";
import fixture from "../src/data/synthetic-texas.json";
import { loadDemoDataset } from "../src/data/loadDataset";

export const point = (longitude: number, latitude = 0) => ({
  latitude,
  longitude,
});

export function hospital(
  id: string,
  longitude: number,
  status: HospitalFacility["status"] = "available",
): HospitalFacility {
  return {
    id,
    name: id,
    area: "Test area",
    coordinates: point(longitude),
    classification: "acute-care",
    status,
    licensedBeds: { kind: "unknown" },
  };
}

export function testDataset(
  facilities = [hospital("a", 0), hospital("b", 4)],
  counts = [3, 1],
): AccessibilityDataset {
  return {
    metadata: loadDemoDataset(fixture).metadata,
    facilities,
    populationUnits: counts.map((population, i) => ({
      id: `place-${i}`,
      name: `Place ${i}`,
      coordinates: point(i + 1),
      population,
    })),
  };
}
