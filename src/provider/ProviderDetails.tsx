import { useEffect, useRef, useState } from "react";
import { ExternalLink, X } from "lucide-react";
import { financialProfileLink } from "../finance/links";
import { stateForPostal } from "../pilot/scopes";
import { CARE, POS, fieldProvenance, sourceDate, sourceNames } from "./dataset";
import type { Directory, FieldName, Observation, Source } from "./dataset";
import {
  compareFields,
  evidenceLabel,
  fieldLabels,
  observationField,
  qualityFlags,
} from "./exploration";

const detailFields = Object.keys(fieldLabels) as FieldName[];
const comparedFields: FieldName[] = [
  "name",
  "street",
  "city",
  "state",
  "postal_code",
  "county",
  "classification",
  "ownership",
  "program_participation",
  "certification_status",
  "reported_emergency_services",
  "reporting_period",
];
const labeledFields = new Set<FieldName>([
  "classification",
  "ownership",
  "program_participation",
  "certification_status",
]);

function describe(row: Observation, field: FieldName, source: Source) {
  return field === "reporting_period"
    ? sourceDate(source)
    : evidenceLabel(observationField(row, field), labeledFields.has(field));
}

export function ProviderDetails({
  directory,
  initial,
  observations,
  close,
}: {
  directory: Directory;
  initial: Observation;
  observations: Observation[];
  close: () => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const dismiss = useRef<HTMLButtonElement>(null);
  const [selected, setSelected] = useState(initial.id);
  const [view, setView] = useState<"observation" | "compare">("observation");
  const current = observations.find((row) => row.id === selected) ?? initial;
  const pos = observations.filter((row) => row.source === POS);
  const care = observations.filter((row) => row.source === CARE);
  const [leftId, setLeft] = useState(pos[0]?.id);
  const [rightId, setRight] = useState(care[0]?.id);
  const left = pos.find((row) => row.id === leftId);
  const right = care.find((row) => row.id === rightId);
  const source = directory.sources[current.source];
  const flags = qualityFlags(current);
  const financialLink = financialProfileLink(
    initial.provider_id,
    stateForPostal(initial.reportedState ?? "TX"),
  );

  useEffect(() => {
    const node = dialog.current;
    const trigger = document.activeElement;
    node?.showModal();
    dismiss.current?.focus();
    return () => {
      node?.close();
      if (trigger instanceof HTMLElement && trigger.isConnected)
        trigger.focus();
    };
  }, []);

  return (
    <dialog
      ref={dialog}
      className="provider-dialog"
      aria-labelledby="provider-detail-title"
      onCancel={(event) => {
        event.preventDefault();
        close();
      }}
    >
      <div className="provider-dialog-head">
        <div>
          <p className="provider-dialog-identifier">
            CMS Certification Number {initial.provider_id}
          </p>
          <h2 id="provider-detail-title">{current.name}</h2>
          <p>A CMS identifier can refer to more than one physical campus.</p>
        </div>
        <button
          type="button"
          className="button secondary provider-icon-button"
          aria-label="Close provider details"
          ref={dismiss}
          onClick={close}
        >
          <X size={19} />
        </button>
      </div>
      <div className="provider-dialog-body">
        <p>
          {financialLink ? (
            <a
              className="button secondary"
              href={financialLink}
              onClick={close}
            >
              View CMS cost report history
            </a>
          ) : (
            "Cost report history unavailable in the 2020–2024 CMS cohorts."
          )}
        </p>
        <div
          className="provider-switch"
          aria-label="Provider details view"
          role="group"
        >
          <button
            type="button"
            aria-pressed={view === "observation"}
            onClick={() => setView("observation")}
          >
            Source observations ({observations.length})
          </button>
          <button
            type="button"
            aria-pressed={view === "compare"}
            onClick={() => setView("compare")}
          >
            Compare sources
          </button>
        </div>
        {view === "observation" ? (
          <>
            {observations.length > 1 && (
              <label className="provider-detail-picker">
                Source observation
                <select
                  value={current.id}
                  onChange={(event) => setSelected(event.target.value)}
                >
                  {observations.map((row) => (
                    <option key={row.id} value={row.id}>
                      {sourceNames[row.source]} ·{" "}
                      {directory.sources[row.source].release} · row{" "}
                      {row.ordinal}
                    </option>
                  ))}
                </select>
              </label>
            )}
            <div className="provider-detail-source">
              <div>
                <strong>{sourceNames[current.source]}</strong>
                <p>
                  {source.title} · {sourceDate(source)}
                </p>
              </div>
              <a href={source.catalog_url}>
                Source catalog <ExternalLink size={14} />
              </a>
            </div>
            <dl className="provider-detail-grid">
              {detailFields.map((field) => (
                <div key={field}>
                  <dt>{fieldLabels[field]}</dt>
                  <dd>{describe(current, field, source)}</dd>
                </div>
              ))}
            </dl>
            <p className="provider-detail-note">
              CMS program termination records a participation change. Physical
              hospital closure requires separate evidence.
            </p>
            {flags.length > 0 && (
              <section
                className="provider-detail-flags"
                aria-label="Data quality flags"
              >
                <h3>Data quality flags</h3>
                <ul>
                  {flags.map((flag) => (
                    <li key={flag}>{flag}</li>
                  ))}
                </ul>
              </section>
            )}
            <details className="provider-provenance">
              <summary>Field-level provenance</summary>
              <p>
                Source version <strong>{source.version_id}</strong> · CSV record{" "}
                {current.ordinal}
              </p>
              <p>
                Source file SHA-256 <code>{source.sha256}</code>
              </p>
              <dl>
                {detailFields.map((field) => {
                  const proof = fieldProvenance(source, current, field);
                  return (
                    <div key={field}>
                      <dt>{fieldLabels[field]}</dt>
                      <dd>
                        {field === "reporting_period"
                          ? "Source release metadata"
                          : proof.input_fields.length
                            ? proof.input_fields.join(", ")
                            : "Field unavailable in this source"}
                      </dd>
                    </div>
                  );
                })}
              </dl>
            </details>
          </>
        ) : left && right ? (
          <>
            <p className="provider-compare-intro">
              Compare the original source fields for the same CCN.
              Classification and ownership use source-specific definitions.
            </p>
            {(pos.length > 1 || care.length > 1) && (
              <div className="provider-compare-pickers">
                <label>
                  POS observation
                  <select
                    value={leftId}
                    onChange={(event) => setLeft(event.target.value)}
                  >
                    {pos.map((row) => (
                      <option key={row.id} value={row.id}>
                        CSV row {row.ordinal}
                      </option>
                    ))}
                  </select>
                </label>
                <label>
                  Care Compare observation
                  <select
                    value={rightId}
                    onChange={(event) => setRight(event.target.value)}
                  >
                    {care.map((row) => (
                      <option key={row.id} value={row.id}>
                        CSV row {row.ordinal}
                      </option>
                    ))}
                  </select>
                </label>
              </div>
            )}
            <div
              className="provider-table-scroll"
              tabIndex={0}
              role="region"
              aria-label="Source comparison table"
            >
              <table className="provider-compare-table">
                <thead>
                  <tr>
                    <th scope="col">Field</th>
                    <th scope="col">CMS POS</th>
                    <th scope="col">Care Compare</th>
                    <th scope="col">Comparison</th>
                  </tr>
                </thead>
                <tbody>
                  {comparedFields.map((field) => {
                    const outcome = compareFields(left, right, field);
                    return (
                      <tr key={field}>
                        <th scope="row">{fieldLabels[field]}</th>
                        <td>{describe(left, field, directory.sources[POS])}</td>
                        <td>
                          {describe(right, field, directory.sources[CARE])}
                        </td>
                        <td>
                          <span
                            className={
                              outcome === "Different reported values"
                                ? "provider-difference"
                                : undefined
                            }
                          >
                            {outcome}
                          </span>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </>
        ) : (
          <p className="provider-detail-note">
            This CCN appears in one of the two pinned releases. The source
            observation remains available to review.
          </p>
        )}
      </div>
    </dialog>
  );
}
