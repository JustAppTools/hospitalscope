import { useCallback, useMemo, useReducer, useState } from "react";
import {
  CircleHelp,
  FlaskConical,
  Layers2,
  Play,
  RotateCcw,
  Settings2,
} from "lucide-react";
import type { AccessibilityDataset } from "../domain/models";
import { simulateAccessibility } from "../domain/simulation";
import {
  createScenarioState,
  parseThresholdMiles,
  simulationConfig,
  updateScenario,
  type ScenarioAction,
  type ScenarioState,
} from "../app/scenarioState";
import { AccessMap } from "../map/AccessMap";
import { FacilityDetails } from "./FacilityDetails";
import { ImpactMetrics, ImpactReport } from "./ImpactReport";
import { facilityStatusLabel } from "./labels";

export function Simulator({ dataset }: { dataset: AccessibilityDataset }) {
  const [state, dispatch] = useReducer(
    (current: ScenarioState, action: ScenarioAction) =>
      updateScenario(current, action, dataset.facilities),
    dataset.facilities,
    createScenarioState,
  );
  const [showAssignments, setShowAssignments] = useState(true);
  const select = useCallback(
    (id: string) => dispatch({ type: "select", id }),
    [],
  );
  const { appliedClosureId, appliedThresholdMiles } = state;
  const result = useMemo(
    () =>
      simulateAccessibility(
        dataset,
        simulationConfig({ appliedClosureId, appliedThresholdMiles }),
      ),
    [dataset, appliedClosureId, appliedThresholdMiles],
  );
  const selected = dataset.facilities.find(
    ({ id }) => id === state.selectedFacilityId,
  );
  const closed = dataset.facilities.find(
    ({ id }) => id === state.appliedClosureId,
  );
  const modeled = closed !== undefined;
  const invalidThreshold = parseThresholdMiles(state.thresholdMiles) === null;
  const canRun = selected?.status === "available" && !invalidThreshold;
  const eligibleCount =
    dataset.facilities.filter(({ status }) => status === "available").length -
    (modeled ? 1 : 0);

  return (
    <>
      <ImpactMetrics result={result} modeled={modeled} />
      <div className="workspace-grid">
        <section className="panel map-panel" aria-labelledby="network-heading">
          <header className="panel-head map-panel-head">
            <div>
              <h2 id="network-heading">Accessibility map</h2>
              <p>Hospital network and synthetic population locations</p>
            </div>
            <button
              type="button"
              className="button layer-button"
              aria-pressed={showAssignments}
              onClick={() => setShowAssignments((visible) => !visible)}
            >
              <Layers2 size={16} /> Assignments
            </button>
          </header>
          <AccessMap
            facilities={dataset.facilities}
            impacts={result.impacts}
            selectedId={state.selectedFacilityId}
            closedId={state.appliedClosureId}
            showAssignments={showAssignments}
            onSelect={select}
          />
          <footer className="panel-foot">
            <span>
              <span className="small-dot" /> {eligibleCount} eligible hospitals
            </span>
            <span>Straight-line assignment</span>
          </footer>
        </section>
        <section
          className="panel scenario-panel"
          aria-labelledby="scenario-heading"
        >
          <header className="panel-head scenario-head">
            <div className="scenario-heading">
              <span className="scenario-icon">
                <Settings2 size={19} />
              </span>
              <div>
                <h2 id="scenario-heading">Scenario setup</h2>
                <p>Hospital closure</p>
              </div>
            </div>
          </header>
          <div className="scenario-body">
            <div
              className={`scenario-status ${modeled ? "scenario-status--active" : ""}`}
              role="status"
            >
              <div>
                <span className="small-dot" />{" "}
                <strong>
                  {modeled ? "Hypothetical closure" : "Baseline network"}
                </strong>
              </div>
              <p>
                {closed
                  ? `${closed.name} is excluded from the modeled network.`
                  : "Every available hospital is included."}
              </p>
            </div>
            <form
              onSubmit={(event) => {
                event.preventDefault();
                dispatch({ type: "run" });
              }}
            >
              <label className="field">
                <span>Hospital to close</span>
                <select
                  value={state.selectedFacilityId}
                  onChange={(event) => select(event.currentTarget.value)}
                >
                  <option value="" disabled>
                    Select a facility
                  </option>
                  {dataset.facilities.map(({ id, name, status }) => (
                    <option key={id} value={id}>
                      {name}
                      {status === "available"
                        ? ""
                        : ` (${facilityStatusLabel[status]})`}
                    </option>
                  ))}
                </select>
              </label>
              {selected && <FacilityDetails facility={selected} />}
              {selected && selected.status !== "available" && (
                <p className="field-error">
                  Choose an available hospital to run a closure.
                </p>
              )}
              <label className="field threshold-field">
                <span>Distance threshold</span>
                <span className="input-with-unit">
                  <input
                    type="number"
                    inputMode="decimal"
                    min="0"
                    step="any"
                    required
                    value={state.thresholdMiles}
                    aria-describedby="threshold-help"
                    aria-invalid={invalidThreshold}
                    onChange={(event) =>
                      dispatch({
                        type: "threshold",
                        value: event.currentTarget.value,
                      })
                    }
                  />
                  <span aria-hidden="true">mi</span>
                </span>
              </label>
              <p
                className={`field-help ${invalidThreshold ? "field-error" : ""}`}
                id="threshold-help"
              >
                {invalidThreshold
                  ? "Enter a finite, nonnegative distance in miles."
                  : "Counts assigned residents beyond this straight-line distance."}
              </p>
              <button
                type="submit"
                className="button primary full run-button"
                disabled={!canRun}
              >
                <Play size={16} /> Run closure simulation
              </button>
              <button
                type="button"
                className="button secondary full reset-button"
                onClick={() => dispatch({ type: "reset" })}
              >
                <RotateCcw size={15} /> Reset scenario
              </button>
            </form>
            <a className="scenario-help" href="#methodology">
              <CircleHelp size={16} /> How this model works
            </a>
          </div>
        </section>
      </div>
      <ImpactReport
        result={result}
        facilities={dataset.facilities}
        status={modeled ? "hypothetical" : "baseline"}
        thresholdMiles={state.appliedThresholdMiles}
      />
    </>
  );
}

export function SyntheticNotice() {
  return (
    <aside className="synthetic-notice" aria-label="Synthetic data disclosure">
      <span className="notice-icon">
        <FlaskConical size={18} />
      </span>
      <p>
        <strong>Synthetic demonstration data.</strong> Facility locations, bed
        counts, and population figures are fictional. Closure results represent
        hypothetical straight-line access.
      </p>
      <a href="#data-sources">Data sources</a>
    </aside>
  );
}
