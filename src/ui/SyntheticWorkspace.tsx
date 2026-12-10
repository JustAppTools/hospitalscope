import { useEffect, useState } from "react";
import { fetchDemoDataset } from "../data/loadDataset";
import datasetUrl from "../data/synthetic-texas.json?url&no-inline";
import type { AccessibilityDataset } from "../domain/models";
import { Explorer } from "./Explorer";
import { Simulator, SyntheticNotice } from "./Simulator";

type State =
  | { kind: "loading" }
  | { kind: "ready"; dataset: AccessibilityDataset }
  | { kind: "error"; detail: string };

export default function SyntheticWorkspace({
  page,
}: {
  page: "impact-simulator" | "hospital-explorer";
}) {
  const [data, setData] = useState<State>({ kind: "loading" });
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    void fetchDemoDataset(datasetUrl, controller.signal)
      .then((dataset) => {
        if (!controller.signal.aborted) setData({ kind: "ready", dataset });
      })
      .catch((error: unknown) => {
        if (!controller.signal.aborted)
          setData({
            kind: "error",
            detail:
              error instanceof Error
                ? error.message
                : "The demonstration data could not be read.",
          });
      });
    return () => controller.abort();
  }, [attempt]);

  return (
    <>
      <SyntheticNotice />
      {data.kind === "loading" && (
        <section className="panel state-panel" aria-busy="true" role="status">
          Loading the synthetic Texas dataset…
        </section>
      )}
      {data.kind === "error" && (
        <section className="panel state-panel" role="alert">
          <h2>Dataset unavailable</h2>
          <p>{data.detail}</p>
          <button
            type="button"
            className="button secondary"
            onClick={() => {
              setData({ kind: "loading" });
              setAttempt((value) => value + 1);
            }}
          >
            Retry loading
          </button>
        </section>
      )}
      {data.kind === "ready" &&
        (page === "impact-simulator" ? (
          <Simulator dataset={data.dataset} />
        ) : (
          <Explorer dataset={data.dataset} />
        ))}
    </>
  );
}
