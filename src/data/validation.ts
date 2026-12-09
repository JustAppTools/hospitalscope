import { z } from "zod";
import { isCoordinates } from "../domain/geography";
import {
  facilityClasses,
  facilityStatuses,
  type AccessibilityDataset,
} from "../domain/models";

const text = z.string().trim().min(1);
const identifier = z
  .string()
  .regex(/^[a-z0-9][a-z0-9-]*$/, "Use a lowercase, stable identifier.");
const count = z.number().int().min(0, "Count must be nonnegative.");
const coordinates = z
  .strictObject({ latitude: z.number(), longitude: z.number() })
  .refine(
    isCoordinates,
    "Latitude must be within ±90° and longitude within ±180°.",
  );
const metadata = z.strictObject({
  id: identifier,
  version: text,
  source: z.strictObject({ organization: text, name: text, url: z.httpUrl() }),
  retrievedOn: z.iso.date().nullable(),
  reportingPeriod: z
    .strictObject({ start: z.iso.date(), end: z.iso.date() })
    .refine(
      (period) => period.start <= period.end,
      "Reporting period ends before it starts.",
    )
    .nullable(),
  geographicCoverage: text,
  geographicResolution: text,
  license: text,
  classification: z.enum(["synthetic", "observed"]),
  limitations: z.array(text).min(1),
});

const datasetSchema = z
  .strictObject({
    metadata,
    facilities: z.array(
      z.strictObject({
        id: identifier,
        name: text,
        area: text,
        coordinates,
        classification: z.enum(facilityClasses),
        status: z.enum(facilityStatuses),
        licensedBeds: z.discriminatedUnion("kind", [
          z.strictObject({ kind: z.literal("known"), value: count }),
          z.strictObject({ kind: z.literal("unknown") }),
          z.strictObject({ kind: z.literal("unavailable") }),
        ]),
      }),
    ),
    populationUnits: z.array(
      z.strictObject({
        id: identifier,
        name: text,
        coordinates,
        population: count,
      }),
    ),
  })
  .superRefine((dataset, context) => {
    for (const key of ["facilities", "populationUnits"] as const) {
      const ids = new Set<string>();
      for (const [index, record] of dataset[key].entries()) {
        if (ids.has(record.id)) {
          context.addIssue({
            code: "custom",
            path: [key, index, "id"],
            message: `Duplicate identifier "${record.id}".`,
          });
        }
        ids.add(record.id);
      }
    }
    if (
      !Number.isSafeInteger(
        dataset.populationUnits.reduce((sum, unit) => sum + unit.population, 0),
      )
    ) {
      context.addIssue({
        code: "custom",
        path: ["populationUnits"],
        message: "Total population exceeds the supported integer range.",
      });
    }
  });

export function validateDataset(input: unknown): AccessibilityDataset {
  const result = datasetSchema.safeParse(input);
  if (!result.success) {
    throw new Error(
      result.error.issues
        .map(
          (issue) => `${issue.path.join(".") || "dataset"}: ${issue.message}`,
        )
        .join(" "),
    );
  }
  return result.data;
}
