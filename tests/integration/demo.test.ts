import { afterEach, describe, expect, it, vi } from "vitest";
import {
  createScenarioState,
  simulationConfig,
  updateScenario,
} from "../../src/app/scenarioState";
import { fetchDemoDataset, loadDemoDataset } from "../../src/data/loadDataset";
import fixture from "../../src/data/synthetic-texas.json";
import { simulateAccessibility } from "../../src/domain/simulation";

afterEach(() => vi.unstubAllGlobals());

describe("demo data and applied scenario", () => {
  it("loads validated data, calculates baseline, applies closure, then resets", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(new Response(JSON.stringify(fixture))),
    );
    const dataset = await fetchDemoDataset(
      "/data.json",
      new AbortController().signal,
    );
    const options = dataset.facilities;
    expect(options).toHaveLength(15);
    expect(dataset.populationUnits).toHaveLength(32);
    const initial = createScenarioState(options);
    const baseline = simulateAccessibility(dataset, simulationConfig(initial));
    expect(baseline.baseline.reachablePopulation).toBe(
      baseline.baseline.population,
    );
    let state = updateScenario(
      initial,
      { type: "select", id: "bluebonnet-crossing" },
      options,
    );
    state = updateScenario(state, { type: "threshold", value: "35" }, options);
    expect(simulationConfig(state)).toEqual(simulationConfig(initial));
    state = updateScenario(state, { type: "run" }, options);
    const closure = simulateAccessibility(dataset, simulationConfig(state));
    expect(closure.baseline.weightedMeanKm).toEqual(
      baseline.baseline.weightedMeanKm,
    );
    expect(closure.increasedDistancePopulation).toBeGreaterThan(0);
    expect(closure.changeKm).toBeGreaterThan(0);
    expect(
      closure.facilityPopulations.find(
        ({ facilityId }) => facilityId === "bluebonnet-crossing",
      )?.scenario,
    ).toBe(0);
    state = updateScenario(state, { type: "reset" }, options);
    expect(state).toEqual(initial);
    expect(simulateAccessibility(dataset, simulationConfig(state))).toEqual(
      baseline,
    );
  });
  it("keeps the applied scenario fixed when an invalid draft is submitted", () => {
    const dataset = loadDemoDataset(fixture);
    const initial = createScenarioState(dataset.facilities);
    const applied = updateScenario(
      initial,
      { type: "run" },
      dataset.facilities,
    );
    const invalid = updateScenario(
      applied,
      { type: "threshold", value: "" },
      dataset.facilities,
    );
    expect(
      simulationConfig(
        updateScenario(invalid, { type: "run" }, dataset.facilities),
      ),
    ).toEqual(simulationConfig(applied));
    const unavailable = updateScenario(
      applied,
      { type: "select", id: "cedar-veil" },
      dataset.facilities,
    );
    expect(
      simulationConfig(
        updateScenario(unavailable, { type: "run" }, dataset.facilities),
      ),
    ).toEqual(simulationConfig(applied));
  });
  it("propagates HTTP errors from dataset loading", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(new Response(null, { status: 503 })),
    );
    await expect(
      fetchDemoDataset("/data.json", new AbortController().signal),
    ).rejects.toThrow(/503/);
  });
  it("rejects corrupt datasets and a mislabeled observed fixture", () => {
    expect(() => loadDemoDataset({ metadata: fixture.metadata })).toThrow(
      /facilities/,
    );
    expect(() =>
      loadDemoDataset({
        ...fixture,
        metadata: { ...fixture.metadata, classification: "observed" },
      }),
    ).toThrow(/classified as synthetic/);
  });
});
