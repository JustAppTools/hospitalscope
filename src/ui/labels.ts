import { KM_PER_MILE } from "../domain/geography";
import type { FacilityClass, FacilityStatus } from "../domain/models";

export const facilityClassLabel: Record<FacilityClass, string> = {
  "acute-care": "Acute care",
  "critical-access": "Critical access",
  specialty: "Specialty",
};

export const facilityStatusLabel: Record<FacilityStatus, string> = {
  available: "Available",
  unavailable: "Unavailable",
  unknown: "Status unknown",
};

const integerFormat = new Intl.NumberFormat("en-US");
const decimalFormat = new Intl.NumberFormat("en-US", {
  maximumFractionDigits: 1,
  minimumFractionDigits: 1,
});

export const countLabel = (value: number) => integerFormat.format(value);
export const milesLabel = (km: number | null) =>
  km === null ? "—" : `${decimalFormat.format(km / KM_PER_MILE)} mi`;
