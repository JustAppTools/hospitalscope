import {
  ArrowDownRight,
  ArrowRight,
  Route,
  Users,
  Waypoints,
} from "lucide-react";
import { useState } from "react";
import type {
  AccessibilityMeasurement,
  HospitalFacility,
  PopulationImpact,
  SimulationResult,
} from "../domain/models";
import { countLabel, milesLabel } from "./labels";

type MetricStatus = "baseline" | "hypothetical";

export function ImpactMetrics({
  result,
  modeled,
}: {
  result: SimulationResult;
  modeled: boolean;
}) {
  const cards = [
    {
      label: "Synthetic population",
      value: countLabel(result.baseline.population),
      description: `${result.impacts.length} population locations`,
      icon: Users,
      style: "blue",
    },
    {
      label: "Baseline mean distance",
      value: milesLabel(result.baseline.weightedMeanKm),
      description: "Population-weighted · straight-line",
      icon: Route,
      style: "blue",
    },
    {
      label: "Scenario mean distance",
      value: modeled ? milesLabel(result.scenario.weightedMeanKm) : "—",
      description: !modeled
        ? "Run a closure to compare"
        : result.changeKm === null
          ? "Mean change unavailable"
          : `${result.changeKm > 0 ? "+" : ""}${milesLabel(result.changeKm)} from baseline`,
      icon: ArrowDownRight,
      style: "violet",
    },
    {
      label: "Residents farther away",
      value: modeled ? countLabel(result.increasedDistancePopulation) : "—",
      description: modeled
        ? `${countLabel(result.newlyUnreachablePopulation)} newly without an alternative`
        : "Finite distance increases only",
      icon: Waypoints,
      style: "amber",
    },
  ];

  return (
    <dl className="metrics-grid" aria-label="Summary metrics">
      {cards.map(({ label, value, description, icon: Icon, style }) => (
        <div className="metric-card" key={label}>
          <dt className="metric-head">
            <span className={`metric-icon metric-icon--${style}`}>
              <Icon size={17} />
            </span>
            {label}
          </dt>
          <dd className="metric-value">{value}</dd>
          <dd className="metric-description">{description}</dd>
        </div>
      ))}
    </dl>
  );
}

function describeAssignment(
  assignment: AccessibilityMeasurement,
  facilityNames: ReadonlyMap<string, string>,
) {
  if (assignment.kind === "no-eligible-facility") return "No eligible hospital";
  return `${facilityNames.get(assignment.facilityId)} · ${milesLabel(assignment.distanceKm)}`;
}

const outcomeLabel: Record<PopulationImpact["outcome"], string> = {
  unchanged: "Unchanged",
  reassigned: "Reassigned at equal distance",
  farther: "Farther away",
  "lost-access": "No alternative",
};

export function ImpactReport({
  result,
  facilities,
  status,
  thresholdMiles,
}: {
  result: SimulationResult;
  facilities: readonly HospitalFacility[];
  status: MetricStatus;
  thresholdMiles: string;
}) {
  const [affectedOnly, setAffectedOnly] = useState(true);
  const modeled = status === "hypothetical";
  const facilityNames = new Map(facilities.map(({ id, name }) => [id, name]));
  const impacts = result.impacts.filter(
    ({ outcome }) => !modeled || !affectedOnly || outcome !== "unchanged",
  );
  const metrics = [
    [
      "Weighted mean distance",
      milesLabel(result.baseline.weightedMeanKm),
      milesLabel(result.scenario.weightedMeanKm),
    ],
    [
      `Residents beyond ${thresholdMiles} mi (assigned)`,
      countLabel(result.baseline.beyondThresholdPopulation),
      countLabel(result.scenario.beyondThresholdPopulation),
    ],
    [
      "Residents with an eligible hospital",
      countLabel(result.baseline.reachablePopulation),
      countLabel(result.scenario.reachablePopulation),
    ],
    [
      "Residents without an eligible hospital",
      countLabel(result.baseline.unreachablePopulation),
      countLabel(result.scenario.unreachablePopulation),
    ],
  ];
  return (
    <section className="panel report-panel" aria-labelledby="impact-comparison">
      <header className="panel-head">
        <div>
          <h2 id="impact-comparison">Accessibility comparison</h2>
          <p>
            Compare straight-line access across the baseline and hypothetical
            networks.
          </p>
        </div>
        <a className="text-link" href="#methodology">
          Methodology <ArrowRight size={15} />
        </a>
      </header>
      <div
        className="table-scroll"
        tabIndex={0}
        role="region"
        aria-label="Accessibility metrics table"
      >
        <table className="data-table">
          <caption className="sr-only">
            Distance and synthetic population metrics
          </caption>
          <thead>
            <tr>
              <th scope="col">Measure</th>
              <th scope="col">Baseline</th>
              <th scope="col">Hypothetical scenario</th>
            </tr>
          </thead>
          <tbody>
            {metrics.map(([label, baseline, scenario]) => (
              <tr key={label}>
                <th scope="row">{label}</th>
                <td>{baseline}</td>
                <td>{modeled ? scenario : "—"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="table-note">
        {modeled ? (
          <>
            Mean change {milesLabel(result.changeKm)}
            {result.changePercent !== null
              ? ` (${result.changePercent.toFixed(1)}%)`
              : ""}
            .{" "}
            <span>
              Distance means use residents with an eligible hospital as the
              denominator.
            </span>
          </>
        ) : (
          "Apply a hypothetical closure to populate the scenario column."
        )}
      </p>
      <details className="report-details">
        <summary>
          Population assignments ({result.impacts.length} locations)
        </summary>
        {modeled && (
          <label className="check-field details-check">
            <input
              type="checkbox"
              checked={affectedOnly}
              onChange={(event) => setAffectedOnly(event.currentTarget.checked)}
            />{" "}
            Show affected locations only
          </label>
        )}
        {impacts.length ? (
          <div
            className="table-scroll"
            tabIndex={0}
            role="region"
            aria-label="Population assignment table"
          >
            <table className="data-table">
              <caption className="sr-only">
                Population locations and their geographic hospital assignments
              </caption>
              <thead>
                <tr>
                  <th scope="col">Population location</th>
                  <th scope="col">Residents</th>
                  <th scope="col">Baseline destination</th>
                  <th scope="col">Scenario destination</th>
                  <th scope="col">Change</th>
                </tr>
              </thead>
              <tbody>
                {impacts.map(
                  ({ unit, baseline, scenario, outcome, changeKm }) => (
                    <tr key={unit.id}>
                      <th scope="row">{unit.name}</th>
                      <td>{countLabel(unit.population)}</td>
                      <td>{describeAssignment(baseline, facilityNames)}</td>
                      <td>
                        {modeled
                          ? describeAssignment(scenario, facilityNames)
                          : "—"}
                      </td>
                      <td>
                        {modeled
                          ? `${outcomeLabel[outcome]}${changeKm !== null && changeKm > 0 ? ` · +${milesLabel(changeKm)}` : ""}`
                          : "—"}
                      </td>
                    </tr>
                  ),
                )}
              </tbody>
            </table>
          </div>
        ) : (
          <p className="table-note">No population locations match this view.</p>
        )}
      </details>
      <details className="report-details">
        <summary>Assigned population by facility</summary>
        <div
          className="table-scroll"
          tabIndex={0}
          role="region"
          aria-label="Facility assignment table"
        >
          <table className="data-table">
            <caption className="sr-only">
              Synthetic population assigned by geographic proximity
            </caption>
            <thead>
              <tr>
                <th scope="col">Facility</th>
                <th scope="col">Baseline residents</th>
                <th scope="col">Scenario residents</th>
              </tr>
            </thead>
            <tbody>
              {result.facilityPopulations.map(
                ({ facilityId, baseline, scenario }) => (
                  <tr key={facilityId}>
                    <th scope="row">{facilityNames.get(facilityId)}</th>
                    <td>{countLabel(baseline)}</td>
                    <td>{modeled ? countLabel(scenario) : "—"}</td>
                  </tr>
                ),
              )}
            </tbody>
          </table>
        </div>
      </details>
    </section>
  );
}
