import { countLabel } from "../ui/labels";
import { CARE, POS, sourceDate } from "./dataset";
import type { Directory } from "./dataset";
import {
  emergencyKey,
  evidenceLabel,
  facetLabel,
  reportedLabel,
  statusKey,
  tally,
  valueStates,
} from "./exploration";

function Distribution({
  title,
  rows,
  denominator,
}: {
  title: string;
  rows: [string, number][];
  denominator: number;
}) {
  const highest = rows[0]?.[1] ?? 1;
  return (
    <section className="provider-distribution" aria-label={title}>
      <h3>{title}</h3>
      <p>{countLabel(denominator)} observations in the denominator</p>
      <ul>
        {rows.map(([label, count]) => (
          <li key={label}>
            <span>{label}</span>
            <strong>{countLabel(count)}</strong>
            <div className="provider-bar" aria-hidden="true">
              <span style={{ width: `${(count / highest) * 100}%` }} />
            </div>
          </li>
        ))}
      </ul>
    </section>
  );
}

export function ProviderOverview({ directory }: { directory: Directory }) {
  const rows = directory.observations;
  const pos = rows.filter((row) => row.source === POS);
  const care = rows.filter((row) => row.source === CARE);
  const cities = tally(rows, (row) =>
    row.city.state === "known"
      ? (row.city.value ?? "").toUpperCase()
      : "City unavailable",
  );
  const missingAddress = rows.filter((row) =>
    [row.street, row.city, row.postal_code].some(
      (value) => value.state !== "known",
    ),
  );
  const emergencyLabels: Record<string, string> = {
    ...valueStates,
    yes: "Yes reported",
    no: "No reported",
  };

  return (
    <section
      className="panel provider-overview"
      aria-labelledby="provider-overview-title"
    >
      <header>
        <h2 id="provider-overview-title">Inventory overview</h2>
        <p>
          Full release including historical CMS program records. Bars compare
          observation counts within each group.
        </p>
      </header>
      <div className="provider-distributions">
        <Distribution
          title="Observations by source"
          denominator={rows.length}
          rows={[
            ["CMS POS", pos.length],
            ["Care Compare", care.length],
          ]}
        />
        <Distribution
          title="CMS program status · POS"
          denominator={pos.length}
          rows={tally(pos, (row) =>
            row.certification_status.value
              ? reportedLabel(statusKey(row))
              : evidenceLabel(row.certification_status),
          )}
        />
        <Distribution
          title="Emergency reporting · Care Compare"
          denominator={care.length}
          rows={tally(
            care,
            (row) => emergencyLabels[emergencyKey(row)] ?? "Unresolved",
          )}
        />
        <Distribution
          title="Most reported cities"
          denominator={rows.length}
          rows={cities.slice(0, 5)}
        />
      </div>
      <p className="provider-detail-note">
        {countLabel(missingAddress.length)} of {countLabel(rows.length)}{" "}
        observations have an incomplete or unverified street, city or postal
        code.
      </p>
      <div className="provider-overview-releases">
        {Object.values(directory.sources).map((source) => (
          <a key={source.id} href={source.catalog_url}>
            <strong>{source.title}</strong>
            <span>{sourceDate(source)}</span>
          </a>
        ))}
      </div>
      {(["classification", "ownership"] as const).map((field) => (
        <details className="provider-provenance" key={field}>
          <summary>Full {field} distribution</summary>
          <table className="provider-compare-table">
            <caption className="sr-only">
              Observation counts by reported {field} and source
            </caption>
            <thead>
              <tr>
                <th scope="col">Reported label and source</th>
                <th scope="col">Observations</th>
              </tr>
            </thead>
            <tbody>
              {tally(rows, (row) => facetLabel(row, field)).map(
                ([label, count]) => (
                  <tr key={label}>
                    <th scope="row">{label}</th>
                    <td>{countLabel(count)}</td>
                  </tr>
                ),
              )}
            </tbody>
          </table>
        </details>
      ))}
    </section>
  );
}
