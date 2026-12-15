import { z } from "zod";
import release from "../data/provider-release.json" with { type: "json" };

export const POS = "cms-pos-qies";
export const CARE = "cms-care-compare";
const sourceId = z.enum([POS, CARE]);
export type SourceId = z.infer<typeof sourceId>;
export const sourceNames: Record<SourceId, string> = {
  [POS]: "CMS POS",
  [CARE]: "Care Compare",
};

const columns = {
  [POS]: {
    provider_id: ["PRVDR_NUM"],
    name: ["FAC_NAME"],
    street: ["ST_ADR"],
    city: ["CITY_NAME"],
    state: ["STATE_CD"],
    postal_code: ["ZIP_CD"],
    county: ["FIPS_STATE_CD", "FIPS_CNTY_CD"],
    classification: ["PRVDR_CTGRY_CD", "PRVDR_CTGRY_SBTYP_CD"],
    ownership: ["GNRL_CNTL_TYPE_CD"],
    program_participation: ["PGM_PRTCPTN_CD"],
    certification_status: ["PGM_TRMNTN_CD", "TRMNTN_EXPRTN_DT"],
    initial_certification_survey_date: ["CRTFCTN_DT"],
    status_effective_date: ["PGM_TRMNTN_CD", "TRMNTN_EXPRTN_DT"],
    reported_emergency_services: [],
    reporting_period: [],
  },
  [CARE]: {
    provider_id: ["Facility ID"],
    name: ["Facility Name"],
    street: ["Address"],
    city: ["City/Town"],
    state: ["State"],
    postal_code: ["ZIP Code"],
    county: ["County/Parish"],
    classification: ["Hospital Type"],
    ownership: ["Hospital Ownership"],
    program_participation: [],
    certification_status: [],
    initial_certification_survey_date: [],
    status_effective_date: [],
    reported_emergency_services: ["Emergency Services"],
    reporting_period: [],
  },
};
export type FieldName = keyof (typeof columns)[typeof POS];
const text = z.string().trim().min(1).max(320);
const state = z.enum([
  "unknown",
  "not_applicable",
  "conflicting",
  "unverified",
]);
const textCell = z.union([
  text,
  z.null(),
  z
    .tuple([state, text.nullable()])
    .refine(([key, value]) => key === "unverified" || value === null),
]);
const flagCell = z.union([z.boolean(), z.null(), z.tuple([state, z.null()])]);
const inputDay = z.iso.date();
const governmentLink = z
  .url()
  .refine((value) => new URL(value).origin === "https://data.cms.gov");
const digest = z.string().regex(/^[0-9a-f]{64}$/);
const sourceSchema = z.strictObject({
  id: sourceId,
  release: text,
  version_id: text,
  sha256: digest,
  data_url: governmentLink,
  catalog_url: governmentLink,
  title: text,
  organization: z.literal("Centers for Medicare & Medicaid Services"),
  license: z.literal("US government works, attribute CMS"),
  terms_url: governmentLink,
  as_of: inputDay,
  reporting_period: z
    .strictObject({ start: inputDay, end: inputDay })
    .nullable(),
  published_on: inputDay.nullable(),
  national_record_count: z.int().min(1),
  columns: z.record(z.string(), z.array(text)),
});
const rowSchema = z.tuple([
  sourceId,
  z.int().min(1),
  z.string().regex(/^[0-9]{2}[0-9A-Z]{4}$/),
  text,
  textCell,
  textCell,
  textCell,
  textCell,
  textCell,
  textCell,
  textCell,
  textCell,
  textCell,
  textCell,
  flagCell,
]);
const datasetSchema = z.strictObject({
  schema_version: z.literal("1.0.0"),
  readiness: z.literal("publishable_provider_observation"),
  region: z.enum(["TX", "OK", "LA"]),
  attribution: text,
  sources: z.tuple([sourceSchema, sourceSchema]),
  counts_by_source: z.strictObject({
    [POS]: z.int().min(0),
    [CARE]: z.int().min(0),
  }),
  distinct_provider_ids: z.int().min(0),
  records: z.array(rowSchema).min(1),
});

export type Source = z.infer<typeof sourceSchema>;
export type Evidence<T = string | boolean> = {
  state: "known" | "missing" | z.infer<typeof state>;
  value: T | null;
};
export type Observation = {
  reportedState?: "TX" | "OK" | "LA";
  id: string;
  source: SourceId;
  ordinal: number;
  provider_id: string;
  name: string;
  street: Evidence<string>;
  city: Evidence<string>;
  postal_code: Evidence<string>;
  county: Evidence<string>;
  classification: Evidence<string>;
  ownership: Evidence<string>;
  program_participation: Evidence<string>;
  certification_status: Evidence<string>;
  initial_certification_survey_date: Evidence<string>;
  status_effective_date: Evidence<string>;
  reported_emergency_services: Evidence<boolean>;
};
export type Directory = {
  releaseSha256?: string;
  schemaVersion: "1.0.0";
  attribution: string;
  sources: Record<SourceId, Source>;
  observations: Observation[];
  distinctProviderIds: number;
};

function evidence<T extends string | boolean>(
  packed: T | [z.infer<typeof state>, T | null] | null,
): Evidence<T> {
  if (packed === null) return { state: "missing", value: null };
  if (typeof packed === "object") return { state: packed[0], value: packed[1] };
  return { state: "known", value: packed };
}

export function validateDirectory(
  input: unknown,
  region: "TX" | "OK" | "LA" = "TX",
  digest = release.sha256,
): Directory {
  const parsed = datasetSchema.safeParse(input);
  if (!parsed.success) {
    const position = parsed.error.issues[0]?.path.join(".");
    throw new Error(
      `The directory has an invalid field${position ? ` at ${position}` : ""}.`,
    );
  }
  const data = parsed.data;
  if (data.region !== region)
    throw new Error("The provider directory reports a different state.");
  const [pos, care] = data.sources;
  if (
    pos.id !== POS ||
    care.id !== CARE ||
    !pos.reporting_period ||
    pos.published_on ||
    care.reporting_period ||
    !care.published_on ||
    pos.reporting_period.end !== pos.as_of ||
    pos.reporting_period.start > pos.as_of ||
    care.published_on !== care.as_of
  ) {
    throw new Error(
      "The directory reporting periods do not match the approved source types.",
    );
  }
  const sources = { [POS]: pos, [CARE]: care };
  for (const source of data.sources) {
    const expected = Object.entries(columns[source.id]);
    if (
      source.sha256 !== release.source_digests[source.id] ||
      Object.keys(source.columns).length !== expected.length ||
      expected.some(
        ([field, names]) =>
          source.columns[field]?.join("\u0000") !== names.join("\u0000"),
      )
    ) {
      throw new Error(
        "The directory contains an unapproved source or provenance column.",
      );
    }
  }
  const ids = new Set<string>();
  const seen = new Set<string>();
  const counts = { [POS]: 0, [CARE]: 0 };
  const observations = data.records.map(
    ([
      source,
      ordinal,
      provider_id,
      name,
      street,
      city,
      postal,
      county,
      classification,
      ownership,
      participation,
      certification,
      survey,
      effective,
      emergency,
    ]): Observation => {
      const id = `${source}:${sources[source].sha256}:${ordinal}`;
      const status = evidence(certification);
      const initial = evidence(survey);
      const ended = evidence(effective);
      const service = evidence<boolean>(emergency);
      const program = evidence(participation);
      if (seen.has(id) || ordinal > sources[source].national_record_count)
        throw new Error(
          "The directory contains an invalid source record number.",
        );
      if (
        source === POS
          ? service.state !== "not_applicable" ||
            (status.state === "known" &&
              !["active_provider_code", "terminated_provider_code"].includes(
                status.value ?? "",
              ))
          : [status, initial, ended, program].some(
              (item) => item.state !== "not_applicable",
            )
      ) {
        throw new Error(
          "The directory assigns a field to a release that does not report it.",
        );
      }
      if (
        [initial, ended].some(
          (item) =>
            item.state === "known" && !inputDay.safeParse(item.value).success,
        )
      )
        throw new Error(
          "The directory contains an invalid known certification date.",
        );
      seen.add(id);
      ids.add(provider_id);
      counts[source]++;
      return {
        reportedState: region,
        id,
        source,
        ordinal,
        provider_id,
        name,
        street: evidence(street),
        city: evidence(city),
        postal_code: evidence(postal),
        county: evidence(county),
        classification: evidence(classification),
        ownership: evidence(ownership),
        program_participation: program,
        certification_status: status,
        initial_certification_survey_date: initial,
        status_effective_date: ended,
        reported_emergency_services: service,
      };
    },
  );
  if (
    ids.size !== data.distinct_provider_ids ||
    counts[POS] !== data.counts_by_source[POS] ||
    counts[CARE] !== data.counts_by_source[CARE]
  ) {
    throw new Error("Directory counts do not match its published metadata.");
  }
  return {
    releaseSha256: digest,
    schemaVersion: data.schema_version,
    attribution: data.attribution,
    sources,
    observations,
    distinctProviderIds: ids.size,
  };
}

export const METHOD_URL =
  "https://github.com/JustAppTools/hospitalscope/blob/main/docs/METHODOLOGY.md";
export const releaseManifest = release;

export function sourceDate(source: Source) {
  const format = new Intl.DateTimeFormat("en-US", {
    dateStyle: "medium",
    timeZone: "UTC",
  });
  return source.reporting_period
    ? `${format.format(new Date(source.reporting_period.start))} – ${format.format(new Date(source.reporting_period.end))}`
    : `Published ${format.format(new Date(source.as_of))}`;
}

export function fieldProvenance(
  source: Source,
  observation: Observation,
  field: FieldName,
) {
  const inputFields = source.columns[field] ?? [];
  return {
    source_id: source.id,
    release: source.release,
    file_sha256: source.sha256,
    record_number: observation.ordinal,
    input_fields: inputFields,
    method:
      field === "reporting_period"
        ? "release_metadata"
        : inputFields.length
          ? "source_field_mapping"
          : "not_reported_in_release",
  };
}
