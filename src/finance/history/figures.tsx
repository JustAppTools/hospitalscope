import type { Indicator, Report, Scalar } from "../dataset";
import { formatValue } from "../measures";
import type { OrganizationEvent } from "./schema";

const yearLabel = (value: number) => new Date(value).toISOString().slice(0, 10);
export const transactionLabels = {
  CH: "Change of ownership",
  AM: "Acquisition or merger",
  CO: "Consolidation",
};
export const decisionLabels = {
  structural_only: "Structurally comparable",
  documented_change: "Documented enrollment transaction",
  possible_entity_change: "Possible reporting-entity change",
  incompatible_period: "Incompatible fiscal interval",
  competing_reports: "Competing report evidence",
  insufficient_evidence: "Insufficient structural evidence",
};

export function HistoryFigure({
  points,
  item,
  events,
  real,
}: {
  points: { report: Report; value: Scalar | null; comparable: boolean }[];
  item: Indicator;
  events: OrganizationEvent[];
  real: boolean;
}) {
  const visible = points.filter((point) => point.value !== null);
  if (!visible.length)
    return (
      <p role="status">The selected reports have no values for this chart.</p>
    );
  const span = points.map(({ report }) => Date.parse(report.end));
  const start = Math.min(...span);
  const end = Math.max(...span);
  const ordered = visible
    .map(({ value }) => value!)
    .sort((a, b) => Number(a) - Number(b));
  const low = Number(ordered[0]);
  const high = Number(ordered.at(-1));
  const x = (day: number) =>
    end > start ? 20 + ((day - start) / (end - start)) * 560 : 300;
  const y = (val: Scalar) =>
    high > low ? 145 - ((Number(val) - low) / (high - low)) * 119 : 84;
  return (
    <figure className="history-figure">
      <figcaption>
        Observations by actual fiscal end date {real && "· 2024 dollars"}
      </figcaption>
      <div className="history-axis-label">
        <span>High {formatValue(ordered.at(-1)!, item.unit)}</span>
        <span>Low {formatValue(ordered[0]!, item.unit)}</span>
      </div>
      <svg
        viewBox="0 0 600 170"
        role="img"
        aria-label="Fiscal observations. Circles mark structural comparisons, diamonds mark other observations and dashed lines mark dated transactions. Exact values are in the following table."
      >
        {[26, 85, 145].map((height) => (
          <line
            key={height}
            x1="20"
            x2="580"
            y1={height}
            y2={height}
            className="history-grid"
          />
        ))}
        {[...new Set(events.map(([day]) => Date.parse(day)))]
          .filter((day) => day >= start && day <= end)
          .map((day) => (
            <line
              key={day}
              x1={x(day)}
              x2={x(day)}
              y1="13"
              y2="154"
              className="history-transaction"
            />
          ))}
        {visible.map(({ report, value, comparable }) => {
          const cx = x(Date.parse(report.end));
          const cy = y(value!);
          return comparable ? (
            <circle
              key={report.id}
              cx={cx}
              cy={cy}
              r="7"
              className="history-circle"
            />
          ) : (
            <path
              key={report.id}
              d={`M${cx} ${cy - 8} l8 8 -8 8 -8 -8z`}
              className="history-diamond"
            />
          );
        })}
      </svg>
      <div className="history-axis-label">
        <span>{yearLabel(start)}</span>
        {end > start && <span>{yearLabel(end)}</span>}
      </div>
      <p className="fin-note">
        ● Structurally comparable pair member · ◇ Other observation · Dashed
        vertical line indicates a dated enrollment transaction.
      </p>
    </figure>
  );
}

export function PeerFigure({
  values,
  subject,
  indicator,
}: {
  values: Scalar[];
  subject: Scalar | null;
  indicator: Indicator;
}) {
  const [p10, q1, median, q3, p90] = values;
  const endpoints = [...values, ...(subject === null ? [] : [subject])].map(
    Number,
  );
  const min = Math.min(...endpoints);
  const max = Math.max(...endpoints);
  const x = (value: Scalar) =>
    max > min ? 20 + ((Number(value) - min) / (max - min)) * 560 : 300;
  return (
    <figure className="history-figure">
      <figcaption>Peer interval and selected report</figcaption>
      <svg
        viewBox="0 0 600 100"
        role="img"
        aria-label="Peer interval from 10th to 90th percentile. The box shows the interquartile range, an inner line shows the median, and the diamond shows the selected report. Exact values are in the following table."
      >
        <line
          x1={x(p10!)}
          x2={x(p90!)}
          y1="45"
          y2="45"
          className="history-whisker"
        />
        <rect
          x={x(q1!)}
          width={Math.max(2, x(q3!) - x(q1!))}
          y="28"
          height="34"
          className="history-quartiles"
        />
        <line
          x1={x(median!)}
          x2={x(median!)}
          y1="25"
          y2="65"
          className="history-whisker"
        />
        {subject !== null && (
          <path
            d={`M${x(subject)} 66 l8 8 -8 8 -8 -8z`}
            className="history-diamond"
          />
        )}
      </svg>
      <div className="history-axis-label">
        <span>10th percentile {formatValue(p10!, indicator.unit)}</span>
        <span>90th percentile {formatValue(p90!, indicator.unit)}</span>
      </div>
      <p className="fin-note">
        Box shows the middle half of valid observations. The vertical line marks
        the median and the diamond marks the selected report.
      </p>
    </figure>
  );
}
