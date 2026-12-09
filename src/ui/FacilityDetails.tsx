import { Building2 } from "lucide-react";
import type { HospitalFacility } from "../domain/models";
import { countLabel, facilityClassLabel, facilityStatusLabel } from "./labels";

export function FacilityDetails({ facility }: { facility: HospitalFacility }) {
  const { licensedBeds, status } = facility;
  return (
    <div className="facility-detail">
      <div className="facility-detail-head">
        <span className="facility-icon">
          <Building2 size={19} />
        </span>
        <div>
          <strong>{facility.name}</strong>
          <p>
            {facility.area} · {facilityClassLabel[facility.classification]}
          </p>
        </div>
      </div>
      <dl className="facility-detail-list">
        <div>
          <dt>Network status</dt>
          <dd className={status === "available" ? "available-status" : ""}>
            {facilityStatusLabel[status]}
          </dd>
        </div>
        <div>
          <dt>Licensed beds</dt>
          <dd>
            {licensedBeds.kind === "known"
              ? countLabel(licensedBeds.value)
              : licensedBeds.kind === "unknown"
                ? "Unknown"
                : "Unavailable"}
          </dd>
        </div>
        <div>
          <dt>Coordinates</dt>
          <dd>
            {facility.coordinates.latitude.toFixed(2)}°,{" "}
            {facility.coordinates.longitude.toFixed(2)}°
          </dd>
        </div>
      </dl>
    </div>
  );
}
