import { useState } from "react";
import { sourceNames } from "../provider/dataset";
import type { Configuration } from "./configuration";
import { findFinancialReports, findObservations } from "./load";
import { scopes, type StateCode } from "../pilot/scopes";

type Selection = NonNullable<Configuration["evidence"]>;
const message = (error: unknown) =>
  error instanceof Error
    ? error.message
    : "The CMS release could not be loaded.";

export function EvidenceControls({
  selected,
  change,
  state,
}: {
  selected: Configuration["evidence"];
  change: (selection: Configuration["evidence"]) => void;
  state: StateCode;
}) {
  const [ccn, setCcn] = useState(selected?.ccn ?? "");
  const [directory, setDirectory] =
    useState<Awaited<ReturnType<typeof findObservations>>>();
  const [reports, setReports] =
    useState<Awaited<ReturnType<typeof findFinancialReports>>>();
  const [error, setError] = useState("");
  const [pending, setPending] = useState(false);
  async function lookup() {
    setError("");
    setDirectory(undefined);
    setReports(undefined);
    if (!/^[0-9]{2}[0-9A-Z]{4}$/.test(ccn)) {
      setError("Enter the exact six-character CMS Certification Number.");
      return;
    }
    setPending(true);
    try {
      setDirectory(
        await findObservations(ccn, new AbortController().signal, state),
      );
    } catch (error) {
      setError(message(error));
    } finally {
      setPending(false);
    }
  }
  async function lookupReports(selection: Selection) {
    setPending(true);
    setError("");
    try {
      setReports(
        await findFinancialReports(
          selection.ccn,
          new AbortController().signal,
          state,
        ),
      );
    } catch (error) {
      setError(message(error));
    } finally {
      setPending(false);
    }
  }
  return (
    <details className="community-options">
      <summary>Optional CMS reporting evidence</summary>
      <p>
        Attach a named {scopes[state].name} federal observation using its exact
        CCN. An optional cost report belongs to the same reporting entity.
      </p>
      <label>
        CMS Certification Number
        <input
          value={ccn}
          maxLength={6}
          onChange={(event) => {
            setCcn(event.target.value.trim().toUpperCase());
            setDirectory(undefined);
          }}
          disabled={pending}
        />
      </label>
      <button type="button" onClick={() => void lookup()} disabled={pending}>
        Find provider observations
      </button>
      {error && <p role="alert">{error}</p>}
      {pending && <p role="status">Checking the approved CMS release…</p>}
      {directory &&
        (directory.observations.length ? (
          <label>
            Provider observation
            <select
              value={selected?.observation ?? ""}
              onChange={(event) => {
                const observation = directory.observations.find(
                  (entry) => entry.id === event.target.value,
                );
                change(
                  observation
                    ? {
                        ccn: observation.provider_id,
                        observation: observation.id,
                        report: null,
                      }
                    : null,
                );
                setReports(undefined);
              }}
            >
              <option value="">Choose an observation</option>
              {directory.observations.map((entry) => (
                <option key={entry.id} value={entry.id}>
                  {entry.name} · {sourceNames[entry.source]} ·{" "}
                  {directory.sources[entry.source].as_of} · row {entry.ordinal}
                </option>
              ))}
            </select>
          </label>
        ) : (
          <p>No published provider observation matches {ccn}.</p>
        ))}
      {selected && (
        <>
          <p>
            Selected CCN {selected.ccn}
            {selected.report
              ? ` · financial observation ${selected.report}`
              : ""}
          </p>
          <div className="community-actions">
            <button
              type="button"
              onClick={() => void lookupReports(selected)}
              disabled={pending}
            >
              Find cost reports
            </button>
            <button
              type="button"
              onClick={() => {
                change(null);
                setReports(undefined);
              }}
              disabled={pending}
            >
              Remove CMS evidence
            </button>
          </div>
        </>
      )}
      {selected &&
        reports &&
        (reports.provider ? (
          <label>
            Financial report observation
            <select
              value={selected.report ?? ""}
              onChange={(event) =>
                change({ ...selected, report: event.target.value || null })
              }
            >
              <option value="">Provider evidence only</option>
              {reports.provider.reports.map((report) => (
                <option value={report.id} key={report.id}>
                  {report.number} · {report.start} to {report.end}
                </option>
              ))}
            </select>
          </label>
        ) : (
          <p>No cost report matches CCN {selected.ccn}.</p>
        ))}
    </details>
  );
}
