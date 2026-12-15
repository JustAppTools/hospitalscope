import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import type { FormEvent } from "react";
import { Download, FileText, Printer } from "lucide-react";
import { useResource } from "../finance/useResource";
import { Atlas } from "./Atlas";
import { analyze, type Analysis } from "./analytics";
import {
  configLimit,
  configStorageKey,
  decodeConfiguration,
  defaultConfiguration,
  isPilotArea,
  withPilotCoverage,
  parseConfiguration,
  type Configuration,
} from "./configuration";
import { downloadExport, researchExport } from "./exports";
import {
  loadResearch,
  resolveEvidence,
  type InstitutionalEvidence,
  type ResearchRelease,
} from "./load";
import { catalog, domains, mapIndicators, overlap, protocol } from "./protocol";
import { EvidenceControls } from "./EvidenceControls";
import { Report } from "./Report";
import {
  isState,
  scopes,
  stateCodes,
  texas,
  type StateCode,
} from "../pilot/scopes";
import geographyIndex from "../pilot/geography-index.json";
import "./community.css";

const geoids = (value: string) => value.split(/[\s,]+/u).filter(Boolean);
const dateToday = () =>
  new Intl.DateTimeFormat("en-CA", {
    year: "numeric",
    day: "2-digit",
    month: "2-digit",
  }).format(new Date());
type Preview = {
  configuration: Configuration;
  analysis: Analysis;
  evidence: InstitutionalEvidence;
  manifests: Awaited<ReturnType<ResearchRelease["resolve"]>>["manifests"];
};
type ReferenceInput = { label: string; text: string };

function Builder({ release }: { release: ResearchRelease }) {
  const { state } = release;
  const scope = scopes[state];
  const [draft, setDraft] = useState(() =>
    defaultConfiguration(dateToday(), state),
  );
  const [study, setStudy] = useState<string>(state);
  const [references, setReferences] = useState<ReferenceInput[]>([]);
  const [preview, setPreview] = useState<Preview>(() => ({
    configuration: draft,
    analysis: analyze(
      draft,
      new Map([[state, release.profile]]),
      release.manifest,
    ),
    evidence: null,
    manifests: [{ state, name: scope.name, manifest: release.manifest }],
  }));
  const [working, setWorking] = useState(false);
  const [showReportMaps, setShowReportMaps] = useState(false);
  const [printing, setPrinting] = useState(false);
  const [error, setError] = useState("");
  const [status, setStatus] = useState("");
  const input = useRef<HTMLInputElement>(null);
  const controller = useRef<AbortController | null>(null);
  useEffect(() => () => controller.current?.abort(), []);
  useEffect(() => {
    if (!printing) return;
    const article = document.getElementById("community-preview");
    if (!article) return;
    const expected = new Set(
      preview.configuration.study.map((id) => id.slice(0, 2)),
    ).size;
    const observer = new MutationObserver(check);
    const timer = window.setTimeout(() => {
      observer.disconnect();
      setPrinting(false);
      setError(
        "The report map is still unavailable. Retry the map or deselect it before printing.",
      );
    }, 15000);
    function check() {
      if (
        article!.querySelectorAll(".community-figure svg").length !== expected
      )
        return;
      observer.disconnect();
      window.clearTimeout(timer);
      window.print();
      setPrinting(false);
    }
    observer.observe(article, { childList: true, subtree: true });
    queueMicrotask(check);
    return () => {
      observer.disconnect();
      window.clearTimeout(timer);
    };
  }, [printing, preview.configuration.study]);

  const ids = useMemo(() => geoids(study), [study]);
  const candidate = {
    ...draft,
    study: ids,
    references: references.map(({ label, text }) => ({
      label,
      ids: geoids(text),
    })),
  };
  const changed =
    JSON.stringify(candidate) !== JSON.stringify(preview.configuration);

  function alert(error: unknown) {
    setError(
      error instanceof Error
        ? error.message
        : "The report configuration could not be read.",
    );
    setStatus("");
  }
  function add(id: string) {
    if (ids.includes(id)) return;
    // Starting with Texas provides a usable report. An explicit atlas choice replaces the default statewide area.
    const next = ids.length === 1 && ids[0] === state ? [id] : [...ids, id];
    if (overlap(next)) {
      alert(
        "Remove the parent or child GEOID before adding overlapping geography.",
      );
      return;
    }
    if (next.length > protocol.geography.maxMembers) {
      alert(
        `At most ${protocol.geography.maxMembers} geographies can be selected in one area.`,
      );
      return;
    }
    setStudy(next.join(", "));
    setError("");
    setStatus(`Added ${id}. Update the preview to apply this selection.`);
  }
  function addReference(label: string, text: string) {
    setReferences((current) =>
      current.length < protocol.geography.maxReferences
        ? [...current, { label, text }]
        : current,
    );
  }
  function updateIndicators(indicators: string[]) {
    setDraft((current) => ({
      ...current,
      indicators,
      chartIndicators: current.chartIndicators.filter((key) =>
        indicators.includes(key),
      ),
    }));
  }
  async function generate(
    read: () => Configuration | Promise<Configuration>,
    imported = false,
  ) {
    controller.current?.abort();
    const request = new AbortController();
    controller.current = request;
    setWorking(true);
    setError("");
    setStatus("");
    try {
      const configuration = await read();
      const [{ profiles, manifests }, evidence] = await Promise.all([
        release.resolve(configuration, request.signal),
        resolveEvidence(
          configuration.evidence,
          request.signal,
          configuration.schemaVersion === 2
            ? configuration.institutionState
            : texas,
        ),
      ]);
      if (request.signal.aborted) return;
      const manifest = manifests.find(
        (item) => item.state === configuration.study[0]!.slice(0, 2),
      )!.manifest;
      const analysis = analyze(configuration, profiles, manifest);
      if (imported || configuration.schemaVersion !== draft.schemaVersion) {
        setDraft(configuration);
        setStudy(configuration.study.join(", "));
        setReferences(
          configuration.references.map(({ label, ids }) => ({
            label,
            text: ids.join(", "),
          })),
        );
      }
      setPreview({ configuration, analysis, evidence, manifests });
      setStatus(
        imported
          ? "Configuration restored and preview reproduced."
          : "Report preview updated.",
      );
    } catch (error) {
      if (!request.signal.aborted) alert(error);
    } finally {
      if (controller.current === request && !request.signal.aborted)
        setWorking(false);
    }
  }
  function submit(event: FormEvent) {
    event.preventDefault();
    void generate(() =>
      candidate.schemaVersion === 1 &&
      isPilotArea([
        ...candidate.study,
        ...candidate.references.flatMap(({ ids }) => ids),
      ])
        ? withPilotCoverage(candidate, state)
        : parseConfiguration(candidate),
    );
  }
  function save() {
    try {
      localStorage.setItem(
        configStorageKey,
        JSON.stringify(preview.configuration),
      );
      setStatus("The current preview configuration was saved in this browser.");
      setError("");
    } catch (error) {
      alert(error);
    }
  }
  function restore() {
    void generate(() => {
      const file = localStorage.getItem(configStorageKey);
      if (file === null)
        throw new Error(
          "This browser does not have a saved report configuration.",
        );
      return decodeConfiguration(file);
    }, true);
  }
  function remove() {
    try {
      localStorage.removeItem(configStorageKey);
      setStatus("The local configuration was removed.");
      setError("");
    } catch (error) {
      alert(error);
    }
  }
  function chooseFile(file: File) {
    void generate(async () => {
      if (file.size > configLimit)
        throw new Error("Report configurations must be at most 64 KiB.");
      return decodeConfiguration(await file.text());
    }, true);
  }
  const containing =
    ids.length === 1 && ids[0]?.length === 11 ? ids[0].slice(0, 5) : null;
  const containingState = containing?.slice(0, 2) ?? null;
  const containingName = isState(containingState)
    ? geographyIndex.counties[containingState].find(
        (row) => row[0] === containing,
      )?.[1]
    : undefined;
  const evidenceKey = preview.configuration.evidence?.observation ?? "no-cms";

  return (
    <div className="community-workspace">
      <div className="community-controls">
        <div className="community-builder-grid">
          <form
            className="community-panel community-form"
            onSubmit={submit}
            aria-labelledby="community-builder"
          >
            <div className="community-section-title">
              <h2 id="community-builder">Report settings</h2>
            </div>
            <fieldset disabled={working}>
              <legend>Report details</legend>
              <label>
                Report title
                <input
                  value={draft.title}
                  maxLength={150}
                  required
                  onChange={(event) =>
                    setDraft({ ...draft, title: event.target.value })
                  }
                />
              </label>
              <div className="community-form-pair">
                <label>
                  Report date
                  <input
                    type="date"
                    value={draft.date}
                    required
                    onChange={(event) =>
                      setDraft({ ...draft, date: event.target.value })
                    }
                  />
                </label>
                <label>
                  Template
                  <select
                    value={draft.template}
                    onChange={(event) =>
                      setDraft({
                        ...draft,
                        template:
                          event.target.value === "chna" ? "chna" : "community",
                      })
                    }
                  >
                    <option value="community">Community research</option>
                    <option value="chna">CHNA research support</option>
                  </select>
                </label>
              </div>
            </fieldset>
            <fieldset disabled={working}>
              <legend>Study geography</legend>
              <label>
                Study GEOIDs
                <textarea
                  value={study}
                  rows={2}
                  aria-describedby="community-geoid-help"
                  onChange={(event) => setStudy(event.target.value)}
                />
              </label>
              <p id="community-geoid-help">
                Select from the atlas or enter comma-separated GEOIDs. Use a
                two-digit pilot state code, five digits for a county or parish,
                or eleven for a tract.
              </p>
              <div className="community-actions">
                <button type="button" onClick={() => setStudy(state)}>
                  Use {scope.name}
                </button>
                <button type="button" onClick={() => setStudy("")}>
                  Clear area
                </button>
              </div>
            </fieldset>
            <fieldset disabled={working}>
              <legend>Comparison areas</legend>
              {references.map((reference, index) => (
                <div className="community-reference" key={index}>
                  <label>
                    Reference {index + 1} name
                    <input
                      value={reference.label}
                      maxLength={100}
                      onChange={(event) =>
                        setReferences(
                          references.map((entry, i) =>
                            i === index
                              ? { ...entry, label: event.target.value }
                              : entry,
                          ),
                        )
                      }
                    />
                  </label>
                  <label>
                    Reference {index + 1} GEOIDs
                    <input
                      value={reference.text}
                      onChange={(event) =>
                        setReferences(
                          references.map((entry, i) =>
                            i === index
                              ? { ...entry, text: event.target.value }
                              : entry,
                          ),
                        )
                      }
                    />
                  </label>
                  <button
                    type="button"
                    onClick={() =>
                      setReferences(references.filter((_, i) => i !== index))
                    }
                  >
                    Remove reference {index + 1}
                  </button>
                </div>
              ))}
              <div className="community-actions">
                <button
                  type="button"
                  disabled={references.length >= 3}
                  onClick={() => addReference(scope.name, state)}
                >
                  Add {scope.name} reference
                </button>
                {containing && containingName && (
                  <button
                    type="button"
                    disabled={references.length >= 3}
                    onClick={() => addReference(containingName, containing)}
                  >
                    Add containing county
                  </button>
                )}
                <button
                  type="button"
                  disabled={references.length >= 3}
                  onClick={() => addReference("", "")}
                >
                  Add custom reference
                </button>
              </div>
              <label>
                Other statewide reference
                <select
                  value=""
                  disabled={references.length >= 3}
                  onChange={(event) => {
                    const selected = event.target.value;
                    if (isState(selected))
                      addReference(scopes[selected].name, selected);
                  }}
                >
                  <option value="">Choose a state</option>
                  {stateCodes
                    .filter((option) => option !== state)
                    .map((option) => (
                      <option value={option} key={option}>
                        {scopes[option].name}
                      </option>
                    ))}
                </select>
              </label>
            </fieldset>
            <details className="community-options">
              <summary>
                Research domains and indicators ({draft.indicators.length}{" "}
                selected)
              </summary>
              {domains.map((domain) => {
                const entries = catalog.filter(
                  (item) => item.domain === domain,
                );
                const keys = entries.map((item) => item.key);
                const all = keys.every((key) => draft.indicators.includes(key));
                return (
                  <fieldset disabled={working} key={domain}>
                    <legend>{domain}</legend>
                    <button
                      type="button"
                      onClick={() =>
                        updateIndicators(
                          all
                            ? draft.indicators.filter(
                                (key) => !keys.includes(key),
                              )
                            : [...new Set([...draft.indicators, ...keys])],
                        )
                      }
                    >
                      {all ? "Clear" : "Select all"} in {domain.toLowerCase()}
                    </button>
                    {entries.map((item) => (
                      <label className="community-check" key={item.key}>
                        <input
                          type="checkbox"
                          checked={draft.indicators.includes(item.key)}
                          onChange={() =>
                            updateIndicators(
                              draft.indicators.includes(item.key)
                                ? draft.indicators.filter(
                                    (key) => key !== item.key,
                                  )
                                : [...draft.indicators, item.key],
                            )
                          }
                        />{" "}
                        {item.label}
                      </label>
                    ))}
                  </fieldset>
                );
              })}
            </details>
            <details className="community-options">
              <summary>Report sections and notes</summary>
              <fieldset disabled={working}>
                <legend>Optional content</legend>
                {(
                  [
                    ["map", "Study area map"],
                    ["tables", "Indicator and comparison tables"],
                    ["charts", "Comparative interval charts"],
                    ["notes", "Researcher notes"],
                  ] as const
                ).map(([key, label]) => (
                  <label key={key} className="community-check">
                    <input
                      type="checkbox"
                      checked={draft.sections[key]}
                      onChange={(event) =>
                        setDraft({
                          ...draft,
                          sections: {
                            ...draft.sections,
                            [key]: event.target.checked,
                          },
                        })
                      }
                    />{" "}
                    {label}
                  </label>
                ))}
                {draft.sections.map && (
                  <label>
                    Printed map indicator
                    <select
                      value={draft.mapIndicator}
                      onChange={(event) =>
                        setDraft({ ...draft, mapIndicator: event.target.value })
                      }
                    >
                      {mapIndicators.map((item) => (
                        <option key={item.key} value={item.key}>
                          {item.label}
                        </option>
                      ))}
                    </select>
                  </label>
                )}
                {draft.sections.charts && (
                  <fieldset>
                    <legend>Interval charts (choose up to three)</legend>
                    {catalog
                      .filter(
                        (item) =>
                          item.kind === "proportion" &&
                          draft.indicators.includes(item.key),
                      )
                      .map((item) => {
                        const included = draft.chartIndicators.includes(
                          item.key,
                        );
                        return (
                          <label className="community-check" key={item.key}>
                            <input
                              type="checkbox"
                              checked={included}
                              disabled={
                                !included && draft.chartIndicators.length === 3
                              }
                              onChange={() =>
                                setDraft({
                                  ...draft,
                                  chartIndicators: included
                                    ? draft.chartIndicators.filter(
                                        (key) => key !== item.key,
                                      )
                                    : [...draft.chartIndicators, item.key],
                                })
                              }
                            />
                            Chart {item.label}
                          </label>
                        );
                      })}
                  </fieldset>
                )}
                {draft.sections.notes && (
                  <label>
                    Non-sensitive research notes
                    <textarea
                      maxLength={4000}
                      value={draft.notes}
                      rows={4}
                      onChange={(event) =>
                        setDraft({ ...draft, notes: event.target.value })
                      }
                    />
                  </label>
                )}
              </fieldset>
            </details>
            <EvidenceControls
              key={evidenceKey}
              state={draft.schemaVersion === 2 ? draft.institutionState : texas}
              selected={draft.evidence}
              change={(value) =>
                setDraft((current) => ({ ...current, evidence: value }))
              }
            />
            <div className="community-actions">
              <button
                className="community-primary"
                disabled={working}
                type="submit"
              >
                <FileText size={17} aria-hidden="true" /> Update preview
              </button>
              <button
                type="button"
                onClick={() => {
                  document.getElementById("community-report-title")?.focus();
                  document
                    .getElementById("community-preview")
                    ?.scrollIntoView();
                }}
              >
                Go to report
              </button>
            </div>
          </form>
          <Atlas release={release} study={ids} add={add} />
        </div>
        <section
          className="community-panel community-output"
          aria-label="Report output"
        >
          <div>
            <h2>Report output</h2>
            <p>
              {changed
                ? "The preview reflects the last generated configuration."
                : "The preview, downloads and print output use this configuration."}
            </p>
          </div>
          <div className="community-actions">
            <button
              type="button"
              className="community-primary"
              disabled={printing}
              onClick={() => {
                if (!preview.configuration.sections.map) window.print();
                else {
                  setShowReportMaps(true);
                  setPrinting(true);
                }
              }}
            >
              <Printer size={17} aria-hidden="true" /> Print / save PDF
            </button>
            {(["csv", "json"] as const).map((format) => (
              <button
                type="button"
                key={format}
                onClick={() =>
                  downloadExport(
                    researchExport(
                      preview.configuration,
                      preview.analysis,
                      release.manifest,
                      preview.evidence,
                      format,
                      preview.manifests,
                    ),
                    `hospitalscope-community-report.${format}`,
                    format,
                  )
                }
              >
                <Download size={16} aria-hidden="true" /> Report{" "}
                {format.toUpperCase()}
              </button>
            ))}
            <button
              type="button"
              onClick={() =>
                downloadExport(
                  JSON.stringify(preview.configuration, null, 2),
                  "hospitalscope-report-configuration.json",
                  "json",
                )
              }
            >
              Export configuration
            </button>
            <button
              type="button"
              onClick={() => input.current?.click()}
              disabled={working}
            >
              Import configuration
            </button>
            <input
              ref={input}
              type="file"
              accept=".json,application/json"
              hidden
              onChange={(event) => {
                const file = event.target.files?.[0];
                event.target.value = "";
                if (file) chooseFile(file);
              }}
            />
            <button type="button" onClick={save} disabled={working}>
              Save locally
            </button>
            <button type="button" onClick={restore} disabled={working}>
              Restore local configuration
            </button>
            <button type="button" onClick={remove} disabled={working}>
              Clear local configuration
            </button>
          </div>
        </section>
        <div className="community-feedback">
          {error && <p role="alert">{error}</p>}
          <p role="status">
            {working
              ? "Checking report configuration and release evidence…"
              : status}
          </p>
        </div>
      </div>
      <Report
        configuration={preview.configuration}
        analysis={preview.analysis}
        release={release}
        evidence={preview.evidence}
        manifests={preview.manifests}
        showMaps={showReportMaps}
        loadMaps={() => setShowReportMaps(true)}
      />
    </div>
  );
}

export default function CommunityReports({
  state = texas,
}: {
  state?: StateCode;
}) {
  const load = useCallback(
    (signal: AbortSignal) => loadResearch(signal, state),
    [state],
  );
  const resource = useResource(load);
  if (resource.error)
    return (
      <section className="panel state-panel">
        <p role="alert">{resource.error}</p>
        <button type="button" onClick={resource.retry}>
          Retry population release
        </button>
      </section>
    );
  if (!resource.value)
    return (
      <section className="panel state-panel" role="status">
        Loading community population profiles…
      </section>
    );
  return <Builder release={resource.value} />;
}
