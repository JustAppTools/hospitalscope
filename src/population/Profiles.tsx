import type { Indicator, Pair, PopulationManifest, Profile } from "./dataset";
import {
  density,
  estimateText,
  formatMeasure,
  getObservation,
  interval,
  marginText,
  numeric,
  profileName,
  unitOf,
} from "./measures";

const number = new Intl.NumberFormat("en-US", { maximumFractionDigits: 1 });
const groups = [
  ["Age", 1, 4],
  ["Income, poverty, education, and employment", 4, 9],
  ["Insurance and disability", 9, 13],
  ["Transportation and household composition", 13, 15],
  ["Race and ethnicity", 15, 23],
  ["Household language", 23, 25],
] as const;

export function IndicatorDefinition({ item }: { item: Indicator }) {
  return (
    <p className="pop-note">
      {item.table === "B01003" && item.key === "density" ? (
        "ACS B01003 divided by 2024 TIGER/Line land area."
      ) : (
        <>
          {item.table} · {item.table_universe}.{" "}
          {item.unit === "2024_usd" && <>2024 inflation-adjusted dollars. </>}
          {item.denominator.length > 0 && (
            <>Percentage denominator: {item.denominator_universe}.</>
          )}
        </>
      )}
    </p>
  );
}

export function CommunityProfile({
  profile,
  manifest,
}: {
  profile: Profile;
  manifest: PopulationManifest;
}) {
  const [id, , area, census] = profile;
  const population = profile[4][0]?.[0];
  const densityPair = getObservation(profile, manifest, density)[0];
  return (
    <section
      className="panel pop-panel pop-profile"
      id="community-profile"
      aria-labelledby="community-profile-heading"
    >
      <header className="pop-profile-header">
        <div>
          <h2 id="community-profile-heading" tabIndex={-1}>
            {profileName(profile)}
          </h2>
          <p>
            {id.length === 11 ? "Census tract" : "County"} · GEOID {id}
          </p>
        </div>
        <span>Aggregate census profile</span>
      </header>
      <div className="pop-profile-metrics">
        <div>
          <p>April 1, 2020 Census</p>
          <strong>{number.format(census[2])}</strong>
          <span>2020 geography · published resident count</span>
        </div>
        <div>
          <p>2020–2024 ACS population</p>
          <strong>
            {population ? estimateText(population, "people") : "Unavailable"}
          </strong>
          <span>
            {population ? marginText(population, "people") : "Unavailable"} ·
            2024 geography
          </span>
        </div>
        <div>
          <p>ACS population density</p>
          <strong>{estimateText(densityPair, "density")}</strong>
          <span>
            {number.format(area / 1_000_000)} km² of land in 2024 TIGER/Line
          </span>
        </div>
      </div>
      <p className="pop-note">
        The decennial count and multi-year survey estimate have distinct
        reference periods and geography. The 2020 Census reports{" "}
        {number.format(census[3])} group quarters residents across{" "}
        {number.format(census[1] / 1_000_000)} km² of land.
      </p>
      <div className="pop-profile-groups">
        {groups.map(([name, from, to], index) => (
          <details key={name} open={index === 0 || undefined}>
            <summary>{name}</summary>
            <div
              className="pop-table-scroll"
              tabIndex={0}
              role="region"
              aria-label={`${name} estimates`}
            >
              <table className="pop-table">
                <caption className="pop-sr">
                  {name} · ACS 2020–2024 for {profileName(profile)}
                </caption>
                <thead>
                  <tr>
                    <th scope="col">Indicator</th>
                    <th scope="col">Estimate</th>
                    <th scope="col">90% MOE</th>
                    <th scope="col">Percent</th>
                    <th scope="col">Percent MOE</th>
                    <th scope="col">90% interval</th>
                  </tr>
                </thead>
                <tbody>
                  {manifest.indicators.slice(from, to).map((definition) => {
                    const [value, denominator, pct] = getObservation(
                      profile,
                      manifest,
                      definition,
                    );
                    const unit = unitOf(definition, pct !== null);
                    const limits = interval(pct ?? value, unit);
                    return (
                      <tr key={definition.key}>
                        <th scope="row">
                          {definition.label}
                          <small>
                            {definition.table} ·{" "}
                            {denominator
                              ? definition.denominator_universe
                              : definition.table_universe}
                            {definition.unit === "2024_usd" &&
                              " · 2024 inflation-adjusted dollars"}
                          </small>
                          {denominator && (
                            <small>
                              Denominator{" "}
                              {estimateText(
                                denominator,
                                definition.unit === "households"
                                  ? "households"
                                  : "people",
                              )}
                            </small>
                          )}
                        </th>
                        <td>
                          {estimateText(value, unitOf(definition))}
                          <small>
                            {definition.numerator.length === 1
                              ? "Published"
                              : "Derived sum"}
                          </small>
                        </td>
                        <td>{marginText(value, unitOf(definition))}</td>
                        <td>{pct ? estimateText(pct, "percent") : "—"}</td>
                        <td>{pct ? marginText(pct, "percent") : "—"}</td>
                        <td>
                          {limits
                            ? `${formatMeasure(limits[0], unit)} to ${formatMeasure(limits[1], unit)}`
                            : "Unavailable"}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </details>
        ))}
      </div>
      <p className="pop-note">
        Published counts, approximate sums and derived percentages use the
        indicated Census definitions. Controlled estimates and unavailable
        margins retain their source states.{" "}
        <a href={manifest.methodology}>Population methods and annotations</a>
      </p>
    </section>
  );
}

export function ComparisonTable({
  manifest,
  rows,
  definition,
  heading,
}: {
  manifest: PopulationManifest;
  rows: Profile[];
  definition: Indicator;
  heading: string;
}) {
  const unit = unitOf(definition, definition.denominator.length > 0);
  const entries = rows.map((row) => {
    const [value, denominator, pct, method] = getObservation(
      row,
      manifest,
      definition,
    );
    const plotted: Pair = pct ?? value;
    return {
      row,
      value,
      denominator,
      pct,
      method,
      plotted,
      interval: interval(plotted, unit),
    };
  });
  const bounds = entries.flatMap(
    (entry) =>
      entry.interval ??
      (numeric(entry.plotted) === null
        ? []
        : [numeric(entry.plotted) as number]),
  );
  const min = Math.min(...bounds, ...(unit === "percent" ? [0] : []));
  const max = Math.max(...bounds);
  const spread = max > min ? max - min : 1;
  const place = (n: number) =>
    3 + 94 * Math.min(1, Math.max(0, (n - min) / spread));
  return (
    <section className="panel pop-panel pop-comparison" aria-label={heading}>
      <h2>{heading}</h2>
      <p className="pop-subtitle">{definition.label} · 2020–2024 ACS</p>
      <IndicatorDefinition item={definition} />
      {bounds.length > 0 && (
        <div className="pop-interval-chart" aria-hidden="true">
          <div className="pop-chart-axis">
            <span>{formatMeasure(min, unit)}</span>
            <span>{formatMeasure(max, unit)}</span>
          </div>
          {entries.map(({ row, plotted, interval: limits }) => {
            const value = numeric(plotted);
            return (
              <div className="pop-chart-row" key={row[0]}>
                <span>{profileName(row)}</span>
                <div className="pop-chart-track">
                  {limits && (
                    <i
                      style={{
                        left: `${place(limits[0])}%`,
                        width: `${place(limits[1]) - place(limits[0])}%`,
                      }}
                    />
                  )}
                  {value !== null && <b style={{ left: `${place(value)}%` }} />}
                </div>
              </div>
            );
          })}
        </div>
      )}
      <div
        className="pop-table-scroll"
        tabIndex={0}
        role="region"
        aria-label="Comparison values and uncertainty"
      >
        <table className="pop-table">
          <caption className="pop-sr">
            Estimates and confidence intervals for {definition.label}
          </caption>
          <thead>
            <tr>
              <th scope="col">Geography</th>
              <th scope="col">Estimate</th>
              <th scope="col">90% MOE</th>
              {definition.denominator.length > 0 && (
                <>
                  <th scope="col">Denominator</th>
                  <th scope="col">Percent</th>
                  <th scope="col">Percent MOE</th>
                </>
              )}
              <th scope="col">90% interval</th>
            </tr>
          </thead>
          <tbody>
            {entries.map(
              ({ row, value, denominator, pct, method, interval: limits }) => (
                <tr key={row[0]}>
                  <th scope="row">
                    {profileName(row)}
                    <small>{row[0]}</small>
                  </th>
                  <td>
                    {estimateText(value, unitOf(definition))}
                    <small>
                      {definition.key === "density"
                        ? "Derived density"
                        : definition.numerator.length === 1
                          ? "Published"
                          : "Derived sum"}
                    </small>
                  </td>
                  <td>{marginText(value, unitOf(definition))}</td>
                  {denominator && pct && (
                    <>
                      <td>{estimateText(denominator, definition.unit)}</td>
                      <td>{estimateText(pct, "percent")}</td>
                      <td>
                        {marginText(pct, "percent")}
                        {typeof pct[1] === "number" && (
                          <small>
                            {method === "approximate_ratio_fallback"
                              ? "Approximate · ratio fallback"
                              : "Approximate"}
                          </small>
                        )}
                      </td>
                    </>
                  )}
                  <td>
                    {limits
                      ? `${formatMeasure(limits[0], unit)} to ${formatMeasure(limits[1], unit)}`
                      : "Unavailable"}
                  </td>
                </tr>
              ),
            )}
          </tbody>
        </table>
      </div>
      <p className="pop-note">
        Points and intervals describe sampling uncertainty. Statistical
        significance requires a separate test. Each statewide row uses the
        corresponding published source values.
      </p>
    </section>
  );
}
