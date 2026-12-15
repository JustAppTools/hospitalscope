import {
  estimateText,
  formatMeasure,
  marginText,
  numeric,
} from "../population/measures";
import { formatValue, indicatorLabel, stateLabels } from "../finance/measures";
import { sourceNames } from "../provider/dataset";
import type { Pair } from "../population/dataset";
import { memo } from "react";
import type { ReactNode } from "react";
import { ReportMap } from "./Atlas";
import { acsPeriod, type Analysis, type Measure } from "./analytics";
import type { Configuration } from "./configuration";
import type { InstitutionalEvidence, ResearchRelease } from "./load";
import { domains, mapIndicators } from "./protocol";
import { scopedRoute, stateForPostal } from "../pilot/scopes";

const landFormat = new Intl.NumberFormat("en-US", { maximumFractionDigits: 6 });
const smallShare = new Intl.NumberFormat("en-US", {
  maximumSignificantDigits: 2,
});
function display(value: number, unit: string, margin = false) {
  return unit === "percent" && value !== 0 && Math.abs(value) < 0.05
    ? `${smallShare.format(value)}${margin ? " pp" : "%"}`
    : formatMeasure(value, unit, margin);
}
function amount(pair: Pair | null, unit: string) {
  if (!pair) return "—";
  const value = numeric(pair);
  if (unit === "percent" && value !== null) return display(value, unit);
  return unit === "km²" && value !== null
    ? `${landFormat.format(value)} km²`
    : estimateText(pair, unit);
}
const span = (item: Measure) =>
  item.interval
    ? item.interval.map((value) => display(value, item.unit)).join(" to ")
    : "Unavailable";
const marginLabel = (value: Pair, unit: string) =>
  typeof value[1] === "number"
    ? `±${display(value[1], unit, true)}`
    : marginText(value, unit);
const percentagePoint = (value: number) =>
  `${value > 0 ? "+" : ""}${display(value, "percent", true)}`;
const oneDecimal = new Intl.NumberFormat("en-US", { maximumFractionDigits: 2 });

function Table({
  name,
  headers,
  children,
}: {
  name: string;
  headers: string[];
  children: ReactNode;
}) {
  return (
    <div
      className="community-scroll"
      role="region"
      aria-label={name}
      tabIndex={0}
    >
      <table>
        <thead>
          <tr>
            {headers.map((header) => (
              <th key={header} scope="col">
                {header}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>{children}</tbody>
      </table>
    </div>
  );
}

function Uncertainty({ measure }: { measure: Measure }) {
  if (measure.source !== "acs2024") return <>Not applicable</>;
  return (
    <>
      {marginLabel(measure.value, measure.unit)}
      <small>90% interval {span(measure)}</small>
    </>
  );
}

function ProfileTable({
  measures,
  label,
}: {
  measures: Measure[];
  label: string;
}) {
  return (
    <Table
      name={label}
      headers={[
        "Indicator and universe",
        "Estimate",
        "90% uncertainty",
        "Counts and coverage",
      ]}
    >
      {measures.map((item) => (
        <tr key={item.definition.key} data-indicator={item.definition.key}>
          <th scope="row">
            {item.definition.label}
            <small>{item.universe}</small>
          </th>
          <td>
            {amount(item.value, item.unit)}
            {item.unit === "usd" && <small>2024 USD</small>}
            <small>{item.exclusion}</small>
          </td>
          <td>
            <Uncertainty measure={item} />
          </td>
          <td>
            {item.denominator && (
              <span>
                {amount(item.numerator, "people")} /{" "}
                {amount(
                  item.denominator,
                  item.unit === "density" ? "km²" : "people",
                )}
              </span>
            )}
            <small>
              {item.coverage} of {item.count} member
              {item.count === 1 ? "" : "s"} with required values
            </small>
          </td>
        </tr>
      ))}
    </Table>
  );
}

function ComparisonTables({ analysis }: { analysis: Analysis }) {
  return analysis.references.map((reference, group) => (
    <section key={group} className="community-report-section">
      <h3>{reference.label}</h3>
      <p>
        {reference.ids.join(", ")}.{" "}
        {reference.overlaps
          ? "Study and reference overlap."
          : "Study and reference are geographically disjoint."}{" "}
        Differences are descriptive.
      </p>
      <Table
        name={`Comparison with ${reference.label}`}
        headers={[
          "Indicator and universe",
          "Study estimate",
          "Reference estimate",
          "Descriptive difference",
        ]}
      >
        {reference.comparisons.map((difference, i) => {
          const study = analysis.study.measures[i]!;
          const other = reference.measures[i]!;
          const delta =
            difference.difference === null
              ? "Unavailable"
              : study.unit === "percent"
                ? percentagePoint(difference.difference)
                : formatMeasure(difference.difference, study.unit);
          return (
            <tr
              key={difference.indicator}
              data-indicator={difference.indicator}
            >
              <th scope="row">
                {study.definition.label}
                <small>{study.universe}</small>
                <small>{study.period}</small>
              </th>
              <td>
                {amount(study.value, study.unit)}
                <small>
                  <Uncertainty measure={study} />
                </small>
                {study.denominator && (
                  <small>
                    Denominator{" "}
                    {amount(
                      study.denominator,
                      study.unit === "density" ? "km²" : "people",
                    )}
                  </small>
                )}
              </td>
              <td>
                {amount(other.value, other.unit)}
                <small>
                  <Uncertainty measure={other} />
                </small>
                {other.denominator && (
                  <small>
                    Denominator{" "}
                    {amount(
                      other.denominator,
                      other.unit === "density" ? "km²" : "people",
                    )}
                  </small>
                )}
              </td>
              <td>
                {delta}
                <small>
                  {difference.rateRatio !== null
                    ? `Rate ratio ${oneDecimal.format(difference.rateRatio)}×`
                    : difference.reason}
                </small>
              </td>
            </tr>
          );
        })}
      </Table>
    </section>
  ));
}

function IntervalCharts({
  analysis,
  selected,
}: {
  analysis: Analysis;
  selected: string[];
}) {
  const indicators = analysis.study.measures.filter((item) =>
    selected.includes(item.definition.key),
  );
  if (!indicators.length)
    return <p>Choose a percentage indicator to draw an interval chart.</p>;
  return (
    <div className="community-charts">
      {indicators.map((item) => {
        const included = [
          { label: analysis.study.label, item },
          ...analysis.references.map((entry) => ({
            label: entry.label,
            item: entry.measures.find(
              (ref) => ref.definition.key === item.definition.key,
            )!,
          })),
        ];
        return (
          <figure
            className="community-interval-chart"
            key={item.definition.key}
          >
            <figcaption>
              <strong>{item.definition.label}</strong>
              <span>{item.universe} · percent</span>
            </figcaption>
            <svg
              viewBox={`0 0 320 ${30 + included.length * 27}`}
              aria-hidden="true"
            >
              {[0, 25, 50, 75, 100].map((value) => (
                <g key={value}>
                  <line
                    x1={15 + value * 2.9}
                    x2={15 + value * 2.9}
                    y1="7"
                    y2={included.length * 27}
                    stroke="#d3cbd8"
                  />
                  <text
                    x={15 + value * 2.9}
                    y={included.length * 27 + 16}
                    textAnchor="middle"
                  >
                    {value}
                  </text>
                </g>
              ))}
              {included.map(({ item: value }, index) => {
                const estimate = numeric(value.value);
                const y = 13 + index * 27;
                if (estimate === null) return null;
                const x = 15 + estimate * 2.9;
                return (
                  <g key={index}>
                    {value.interval && (
                      <line
                        x1={15 + value.interval[0] * 2.9}
                        x2={15 + value.interval[1] * 2.9}
                        y1={y}
                        y2={y}
                        stroke="#634590"
                        strokeWidth="3"
                      />
                    )}
                    {index === 0 ? (
                      <rect
                        x={x - 4}
                        y={y - 4}
                        width="8"
                        height="8"
                        fill="#634590"
                      />
                    ) : (
                      <circle
                        cx={x}
                        cy={y}
                        r="4"
                        fill="#fffdf8"
                        stroke="#634590"
                        strokeWidth="2"
                      />
                    )}
                  </g>
                );
              })}
            </svg>
            <ul>
              {included.map(({ label, item: value }, i) => (
                <li key={i}>
                  <strong>{label}</strong> {amount(value.value, value.unit)} ·
                  90% interval {span(value)}
                </li>
              ))}
            </ul>
          </figure>
        );
      })}
    </div>
  );
}

const prompts = [
  [
    "Community served",
    "Describe the community served and explain how the institution defined it.",
  ],
  [
    "Quantitative community evidence",
    "Review the Census estimates, definitions and uncertainty in this report. Add independently verified evidence needed for your assessment.",
  ],
  [
    "Community engagement",
    "Document whom you consulted, when and how. Record topics and limitations.",
  ],
  [
    "Public health input",
    "Document input from relevant public health departments or organizations.",
  ],
  [
    "Input representing underserved populations",
    "Document engagement with medically underserved, low-income and minority populations or their representatives.",
  ],
  [
    "Identification and prioritization",
    "Describe the evidence and criteria used to identify and prioritize significant health needs.",
  ],
  [
    "Community resources",
    "Identify resources that may address the documented needs and verify current availability.",
  ],
  [
    "Implementation strategy",
    "Record planned actions, accountable teams, resources, timelines and needs the institution will not address.",
  ],
  [
    "Evaluation of prior activities",
    "Record available evidence about actions taken since the preceding assessment.",
  ],
  [
    "Institutional review and adoption",
    "Record the authorized body's review, adoption and publication decisions.",
  ],
] as const;

function Evidence({
  evidence,
}: {
  evidence: NonNullable<InstitutionalEvidence>;
}) {
  const { observation, source } = evidence.provider;
  return (
    <section className="community-report-section">
      <h2>Institutional context</h2>
      <p>
        Researcher-selected federal records describe a reporting entity. The
        selected Census geography does not establish its campus locations,
        service area or patients.
      </p>
      <h3>{observation.name}</h3>
      <p>
        CCN {observation.provider_id} · {sourceNames[observation.source]} ·{" "}
        {source.release} · as of {source.as_of} · source row{" "}
        {observation.ordinal}
        {source.reporting_period
          ? ` · ${source.reporting_period.start} to ${source.reporting_period.end}`
          : ""}
      </p>
      <p>
        <a href={source.catalog_url}>CMS provider source and definitions</a> ·{" "}
        <a
          href={scopedRoute(
            "provider-explorer",
            stateForPostal(observation.reportedState ?? "TX"),
            new URLSearchParams({ ccn: observation.provider_id }),
          )}
        >
          Provider Explorer
        </a>
      </p>
      {evidence.finance &&
        (() => {
          const { detail, manifest } = evidence.finance;
          const { report } = detail;
          const edition = manifest.sources[report.cohort - 2020]!;
          const definitions = manifest.indicators.filter((item) =>
            manifest.financial_overview.slice(0, 6).includes(item.id),
          );
          return (
            <>
              <h3>CMS Hospital Provider Cost Report</h3>
              <p>
                CCN {report.ccn} · report {report.number} · fiscal period{" "}
                {report.start} to {report.end} ({report.days} days) ·{" "}
                {report.cohort} source cohort. Monetary values are nominal.
                Fiscal observations and worksheet scopes remain independent of
                the Census estimates.
              </p>
              <Table
                name="Selected institutional financial evidence"
                headers={[
                  "Measure",
                  "Exact value",
                  "Worksheet scope and evidence",
                ]}
              >
                {definitions.map((definition) => {
                  const item =
                    detail.values[manifest.indicators.indexOf(definition)]!;
                  return (
                    <tr key={definition.id}>
                      <th scope="row">{indicatorLabel(definition)}</th>
                      <td>{formatValue(item.value, definition.unit)}</td>
                      <td>
                        {definition.scope} · {stateLabels[item.state]}
                        <small>
                          {"worksheet" in definition
                            ? `${definition.worksheet} · ${definition.column}`
                            : definition.interpretation}
                        </small>
                      </td>
                    </tr>
                  );
                })}
              </Table>
              <p>
                <a href={edition.url}>CMS source edition</a> ·{" "}
                <a href={manifest.dictionary_url}>CMS data dictionary</a> ·{" "}
                <a
                  href={scopedRoute(
                    "financial-operational-explorer",
                    stateForPostal(manifest.scope),
                    new URLSearchParams({ ccn: report.ccn }),
                  )}
                >
                  Financial Explorer
                </a>
              </p>
            </>
          );
        })()}
    </section>
  );
}

export const Report = memo(function Report({
  configuration,
  analysis,
  release,
  evidence,
  manifests,
  showMaps,
  loadMaps,
}: {
  configuration: Configuration;
  analysis: Analysis;
  release: ResearchRelease;
  evidence: InstitutionalEvidence;
  manifests: Awaited<ReturnType<ResearchRelease["resolve"]>>["manifests"];
  showMaps: boolean;
  loadMaps: () => void;
}) {
  const { study, population } = analysis;
  const missing = study.measures.filter((item) => item.exclusion).length;
  const unavailableMargins = study.measures.filter(
    (item) => item.source === "acs2024" && typeof item.value[1] !== "number",
  ).length;
  const mapIndicator = mapIndicators.find(
    (item) => item.key === configuration.mapIndicator,
  )!;
  return (
    <article
      className="community-paper"
      id="community-preview"
      aria-labelledby="community-report-title"
    >
      <header className="community-paper-header">
        <img
          src={`${import.meta.env.BASE_URL}hospitalscope.svg`}
          width="38"
          height="38"
          alt=""
        />
        <p>
          HospitalScope ·{" "}
          {configuration.template === "chna"
            ? "CHNA research support"
            : "Community research report"}
        </p>
        <h2 id="community-report-title" tabIndex={-1}>
          {configuration.title}
        </h2>
        <p>
          {study.label} ·{" "}
          <time dateTime={configuration.date}>{configuration.date}</time>
        </p>
        <p>
          {acsPeriod} · April 1, 2020 Census · TIGER/Line 2024 · population
          release {release.manifest.version}
        </p>
      </header>
      <section className="community-report-section">
        <h2>Executive summary</h2>
        <p>
          {study.label} covers {study.members.length} selected geograph
          {study.members.length === 1 ? "y" : "ies"}. The {acsPeriod} total
          population estimate is {amount(population.value, population.unit)}.
          The 90% margin of error is{" "}
          {marginLabel(population.value, population.unit).toLowerCase()}.
        </p>
        <p>
          {study.measures.length} selected indicators across{" "}
          {
            new Set(study.measures.map(({ definition }) => definition.domain))
              .size
          }{" "}
          domains. {missing} have an unavailable estimate and{" "}
          {unavailableMargins} ACS indicators have no numeric 90% margin.
        </p>
        {analysis.references.map((reference, index) => {
          const selected = reference.comparisons
            .map((value, i) => ({ value, i }))
            .filter(
              ({ value }) =>
                value.difference !== null && value.unit === "percentage points",
            )
            .sort(
              (a, b) =>
                Math.abs(b.value.difference!) - Math.abs(a.value.difference!),
            )[0];
          if (!selected)
            return (
              <p key={index}>
                No eligible percentage-point difference is available for{" "}
                {reference.label} among the selected indicators.
              </p>
            );
          const a = study.measures[selected.i]!;
          const b = reference.measures[selected.i]!;
          return (
            <p key={index}>
              Among the selected shares, {a.definition.label} has the largest
              absolute gap versus {reference.label}, with a study estimate of{" "}
              {amount(a.value, a.unit)} ({marginLabel(a.value, a.unit)}) and a
              reference estimate of {amount(b.value, b.unit)} (
              {marginLabel(b.value, b.unit)}), a descriptive difference of{" "}
              {percentagePoint(selected.value.difference!)} in the {acsPeriod}{" "}
              release.
            </p>
          );
        })}
      </section>
      <section className="community-report-section">
        <h2>Geographic context</h2>
        <p>
          Study membership uses 2024 geography for ACS and land area. April 2020
          Census counts retain their own 2020 boundaries and are separate
          observations.
        </p>
        {configuration.sections.map &&
          (showMaps ? (
            <ReportMap
              release={release}
              study={configuration.study}
              definition={mapIndicator}
            />
          ) : (
            <button
              type="button"
              className="community-screen"
              onClick={loadMaps}
            >
              Load report maps
            </button>
          ))}
        <Table
          name="Study geography identifiers"
          headers={[
            "2024 study member",
            "GEOID",
            "2020 Census context",
            "2020 logical record",
          ]}
        >
          {study.members.map((member) => (
            <tr key={member.id}>
              <th scope="row">{member.name}</th>
              <td>{member.id}</td>
              <td>{member.decennialName}</td>
              <td>{member.censusRecord}</td>
            </tr>
          ))}
        </Table>
      </section>
      {configuration.sections.tables &&
        domains.map((domain) => {
          const measures = study.measures.filter(
            (item) => item.definition.domain === domain,
          );
          return (
            measures.length > 0 && (
              <section className="community-report-section" key={domain}>
                <h2>{domain}</h2>
                <ProfileTable measures={measures} label={domain} />
              </section>
            )
          );
        })}
      {(configuration.sections.charts ||
        (configuration.sections.tables && analysis.references.length > 0)) && (
        <section className="community-report-section">
          <h2>Comparative analysis</h2>
          <p>
            Intervals describe uncertainty around individual ACS estimates.
            Interval overlap alone does not establish a statistical difference.
          </p>
          {configuration.sections.charts && (
            <IntervalCharts
              analysis={analysis}
              selected={configuration.chartIndicators}
            />
          )}
          {configuration.sections.tables && (
            <ComparisonTables analysis={analysis} />
          )}
        </section>
      )}
      {evidence && <Evidence evidence={evidence} />}
      {configuration.template === "chna" && (
        <section className="community-report-section">
          <h2>CHNA planning prompts</h2>
          <p>
            Quantitative research support for institutional assessment.
            Community input, identification of health needs, adoption, and
            implementation require separate institutional work. This report
            alone cannot satisfy Section 501(r)(3).{" "}
            <a href="https://www.irs.gov/charities-non-profits/community-health-needs-assessment-for-charitable-hospital-organizations-section-501r3">
              IRS CHNA guidance
            </a>
          </p>
          <ol className="community-prompts">
            {prompts.map(([label, prompt]) => (
              <li key={label}>
                <strong>{label}</strong>
                <p>{prompt}</p>
              </li>
            ))}
          </ol>
        </section>
      )}
      {configuration.sections.notes && configuration.notes && (
        <section className="community-report-section">
          <h2>Researcher notes</h2>
          <p className="community-notes">{configuration.notes}</p>
        </section>
      )}
      <section className="community-report-section">
        <h2>Research limitations</h2>
        <p>
          Census indicators describe aggregate population and socioeconomic
          conditions. Individual health, clinical outcomes, causal
          relationships, community needs, and actual hospital access require
          separate evidence. The 2020 headcount and 2020–2024 survey estimate
          represent different periods and products. Approved map boundaries are
          simplified for display.
        </p>
        <p>
          Missing values and controlled margins remain explicit. Complete
          compatible geographic components are required for aggregation. Summed
          margins approximate uncertainty with zero covariance. Combined medians
          are unavailable. Descriptive comparisons preserve both estimates even
          for overlapping geographies.
        </p>
      </section>
      <section className="community-report-section">
        <h2>Sources and methods</h2>
        <p>{release.manifest.attribution}</p>
        <p>
          {configuration.schemaVersion === 2 ? "Phase 7A" : "Phase 6"} protocol
          version {configuration.protocolVersion} ·{" "}
          <code>{configuration.protocolSha256}</code>
          <br />
          {configuration.schemaVersion === 2
            ? "Pilot coverage SHA-256 "
            : "Population release SHA-256 "}
          <code>
            {configuration.schemaVersion === 2
              ? configuration.pilotCoverageSha256
              : configuration.releases.population}
          </code>
        </p>
        {configuration.schemaVersion === 2 &&
          manifests.map(({ state, name, manifest }) => (
            <p key={state}>
              {name} population snapshot <code>{manifest.snapshot_sha256}</code>
            </p>
          ))}
        <ul>
          {Object.entries(release.manifest.sources).map(([id, source]) => (
            <li key={id}>
              <a href={source.documentation_url}>{source.title}</a> ·{" "}
              {source.release}
            </li>
          ))}
        </ul>
        <Table
          name="Indicator methods and source variables"
          headers={["Indicator", "Source variables", "Calculation"]}
        >
          {study.measures.map((item) => {
            const definition = item.definition;
            return (
              <tr key={definition.key}>
                <th scope="row">{definition.label}</th>
                <td>
                  {"table" in definition ? (
                    <>
                      {definition.table}
                      <small>
                        {definition.numerator.join(", ")}
                        {definition.denominator.length
                          ? ` / ${definition.denominator.join(", ")}`
                          : ""}
                      </small>
                    </>
                  ) : (
                    definition.source
                  )}
                </td>
                <td>
                  {item.method.replaceAll("_", " ")}
                  <small>
                    {item.period} · {item.vintage} geography
                  </small>
                </td>
              </tr>
            );
          })}
        </Table>
      </section>
      {configuration.sections.tables && analysis.raw.length > 1 && (
        <details className="community-report-section community-screen">
          <summary>Individual geography evidence</summary>
          {analysis.raw.map(({ label, ids, measures }) => (
            <section key={ids[0]}>
              <h3>
                {label} · {ids[0]}
              </h3>
              <ProfileTable
                measures={measures}
                label={`Indicators for ${label}`}
              />
            </section>
          ))}
        </details>
      )}
    </article>
  );
});
