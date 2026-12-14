import type { Indicator, Report, Scalar } from "../dataset";
import type { Scale } from "./schema";

const precision = 12;
const unitFactor = 10n ** BigInt(precision);
const unknown = new Set<Scalar | boolean | null>([
  "",
  "NA",
  "UNKNOWN",
  "N/A",
  null,
]);
const anomalies: Record<string, string> = {
  historical_occupancy_proxy: "historical_occupancy_proxy_above_100_pct",
  patient_service_margin: "patient_service_margin_absolute_above_100_pct",
  report_total_margin: "report_total_margin_absolute_above_100_pct",
};

function scaled(value: Scalar) {
  const text = String(value);
  const [whole, fraction = ""] = text.replace(/^-/, "").split(".");
  return (
    (BigInt(whole!) * unitFactor + BigInt(fraction.padEnd(precision, "0"))) *
    (text.startsWith("-") ? -1n : 1n)
  );
}

function decimal(value: bigint, places: number) {
  const text = (value < 0n ? -value : value)
    .toString()
    .padStart(places + 1, "0");
  const sign = value < 0n ? "-" : "";
  return places
    ? `${sign}${text.slice(0, -places)}.${text.slice(-places)}`
    : sign + text;
}

function round(numerator: bigint, denominator: bigint) {
  const negative = numerator < 0n;
  const value = negative ? -numerator : numerator;
  const quotient = value / denominator;
  const remainder = value % denominator;
  const ties = 2n * remainder === denominator && quotient % 2n === 1n;
  const rounded = quotient + (2n * remainder > denominator || ties ? 1n : 0n);
  return negative ? -rounded : rounded;
}

export function applyFactor(value: Scalar | null, factor: string | null) {
  if (value === null || factor === null) return null;
  const [num, den = "1"] = factor.split("/");
  return decimal(
    round(scaled(value) * BigInt(num!) * 100n, unitFactor * BigInt(den)),
    2,
  );
}

export function difference(later: Scalar, earlier: Scalar) {
  return decimal(scaled(later) - scaled(earlier), precision).replace(
    /\.?0+$/,
    "",
  );
}

export function reportChange(
  earlier: Scalar | null,
  later: Scalar | null,
  indicator: Indicator,
) {
  if (earlier === null || later === null)
    return { absolute: null, percent: null };
  const first = scaled(earlier);
  const second = scaled(later);
  const comparePercent = !["percent", "ratio", "days_per_discharge"].includes(
    indicator.unit,
  );
  return {
    absolute: difference(later, earlier),
    percent:
      comparePercent && first > 0n && second >= 0n
        ? decimal(round((second - first) * 10_000n, first), 2)
        : null,
  };
}

export function periodFactor(
  prices: [string | null, string | null],
  mode: Scale,
) {
  return mode === "flow" ? prices[0] : mode === "stock" ? prices[1] : null;
}

export const peerCriteria = [
  ["rurality", "Match reported rurality"],
  ["control", "Match reported control"],
  ["beds", "Match bed scale"],
  ["teaching", "Match reported teaching participation"],
] as const;
export type Criterion = (typeof peerCriteria)[number][0];

function criteriaValue(report: Report, key: Criterion) {
  if (key !== "beds") return report[key];
  if (report.beds === null) return null;
  return report.beds < 50 ? 0 : report.beds < 200 ? 1 : 2;
}

export function benchmark(
  subject: Report,
  reports: Report[],
  values: (Scalar | null)[][],
  column: number,
  metric: string,
  criteria: Criterion[],
  window: number,
  minimum: number,
  excludeFlagged: boolean,
) {
  const cohorts = new Map<string, number>();
  const key = (report: Report) => `${report.ccn}:${report.cohort}`;
  for (const row of reports)
    cohorts.set(key(row), (cohorts.get(key(row)) ?? 0) + 1);
  const eligibleSubject =
    subject.eligible &&
    cohorts.get(key(subject)) === 1 &&
    !unknown.has(subject.classification);
  const subjectValue = values[subject.index]?.[column] ?? null;
  const universe = reports.filter(
    (row) =>
      row.ccn !== subject.ccn &&
      row.cohort === subject.cohort &&
      row.end.slice(0, 4) === subject.end.slice(0, 4),
  );
  const flag = anomalies[metric];
  const date = Date.parse(subject.end);
  const members = eligibleSubject
    ? universe.flatMap((row) => {
        if (
          !row.eligible ||
          cohorts.get(key(row)) !== 1 ||
          subject.classification !== row.classification ||
          Math.abs(Date.parse(row.end) - date) > window * 86_400_000 ||
          (excludeFlagged && flag && row.flags.includes(flag)) ||
          !criteria.every((criterion) => {
            const expected = criteriaValue(subject, criterion);
            return (
              !unknown.has(expected) &&
              expected === criteriaValue(row, criterion)
            );
          })
        )
          return [];
        return [
          {
            report: row,
            value: values[row.index]?.[column] ?? null,
            flagged: flag ? row.flags.includes(flag) : false,
          },
        ];
      })
    : [];
  const valid = members
    .flatMap(({ value }) =>
      value === null ? [] : [{ value, order: scaled(value) }],
    )
    .sort((a, b) => (a.order < b.order ? -1 : a.order > b.order ? 1 : 0));
  const available = valid.length >= minimum;
  const distribution = available
    ? [10, 25, 50, 75, 90].map(
        (p) => valid[Math.ceil((p * valid.length) / 100) - 1]!.value,
      )
    : null;
  const subjectExact = subjectValue === null ? null : scaled(subjectValue);
  const lower =
    subjectExact === null
      ? 0
      : valid.filter((row) => row.order < subjectExact).length;
  const equal =
    subjectExact === null
      ? 0
      : valid.filter((row) => row.order === subjectExact).length;
  return {
    members,
    eligibleSubject,
    subjectValue,
    valid: valid.length,
    distribution,
    excluded: universe.length - members.length,
    flagged: members.filter((row) => row.flagged).length,
    difference:
      distribution && subjectValue !== null
        ? difference(subjectValue, distribution[2]!)
        : null,
    iqr: distribution ? difference(distribution[3]!, distribution[1]!) : null,
    rank:
      available && subjectExact !== null
        ? decimal(
            round(BigInt(2 * lower + equal) * 5_000n, BigInt(valid.length)),
            2,
          )
        : null,
  };
}
