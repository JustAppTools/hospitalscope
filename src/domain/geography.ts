import type {
  AccessibilityMeasurement,
  Coordinates,
  HospitalFacility,
} from "./models";

export const EARTH_RADIUS_KM = 6371.0088;
export const TIE_TOLERANCE_KM = 1e-9;
export const KM_PER_MILE = 1.609344;

export function isCoordinates(value: unknown): value is Coordinates {
  if (
    !value ||
    typeof value !== "object" ||
    !("latitude" in value) ||
    !("longitude" in value)
  ) {
    return false;
  }
  const { latitude, longitude } = value;
  return (
    typeof latitude === "number" &&
    Number.isFinite(latitude) &&
    Math.abs(latitude) <= 90 &&
    typeof longitude === "number" &&
    Number.isFinite(longitude) &&
    Math.abs(longitude) <= 180
  );
}

const radians = (degrees: number) => (degrees * Math.PI) / 180;

export function greatCircleKm(from: Coordinates, to: Coordinates): number {
  if (!isCoordinates(from) || !isCoordinates(to)) {
    throw new RangeError(
      "Distance requires two valid latitude and longitude pairs.",
    );
  }
  const deltaLongitude = ((to.longitude - from.longitude + 540) % 360) - 180;
  if (
    from.latitude === to.latitude &&
    (deltaLongitude === 0 || Math.abs(from.latitude) === 90)
  ) {
    return 0;
  }
  const lat1 = radians(from.latitude);
  const lat2 = radians(to.latitude);
  const a =
    Math.sin((lat2 - lat1) / 2) ** 2 +
    Math.cos(lat1) *
      Math.cos(lat2) *
      Math.sin(radians(deltaLongitude) / 2) ** 2;
  return (
    2 * EARTH_RADIUS_KM * Math.asin(Math.sqrt(Math.min(1, Math.max(0, a))))
  );
}

export function nearestEligibleFacility(
  from: Coordinates,
  facilities: readonly HospitalFacility[],
): AccessibilityMeasurement {
  if (!isCoordinates(from)) {
    throw new RangeError(
      "Facility assignment requires a valid population location.",
    );
  }
  const candidates = facilities
    .filter((facility) => facility.status === "available")
    .map((facility) => ({
      facilityId: facility.id,
      distanceKm: greatCircleKm(from, facility.coordinates),
    }));
  let minimum = Infinity;
  for (const candidate of candidates)
    minimum = Math.min(minimum, candidate.distanceKm);

  let nearest: (typeof candidates)[number] | undefined;
  for (const candidate of candidates) {
    if (
      candidate.distanceKm - minimum <= TIE_TOLERANCE_KM &&
      (!nearest || candidate.facilityId < nearest.facilityId)
    ) {
      nearest = candidate;
    }
  }

  return nearest
    ? { kind: "reachable", ...nearest }
    : { kind: "no-eligible-facility" };
}
