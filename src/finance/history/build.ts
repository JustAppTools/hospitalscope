import { createHash } from "node:crypto";
import { readFileSync, readdirSync } from "node:fs";
import { join, resolve } from "node:path";
import { isDeepStrictEqual } from "node:util";
import sourcePins from "../../../data_pipeline/phase5c/pins.json" with { type: "json" };
import { readHistory, readIndex, readManifest } from "../dataset.ts";
import {
  historyManifest,
  validateEvidence,
  validateMeasures,
  validatePanels,
  validatePeerValues,
} from "./schema.ts";
import pin from "./release-pin.json" with { type: "json" };

export function verifyHistoricalRelease() {
  const publicFolder = resolve("public");
  const folder = join(publicFolder, "financial-history");
  const financialFolder = join(publicFolder, "finance");
  function verify(blob: Buffer, label: string, expected: typeof pin) {
    if (
      blob.length !== expected.bytes ||
      createHash("sha256").update(blob).digest("hex") !== expected.sha256
    )
      throw new Error(`Historical release failed integrity for ${label}.`);
    return JSON.parse(blob.toString("utf8")) as unknown;
  }
  const manifest = historyManifest.parse(
    verify(readFileSync(join(folder, "manifest.json")), "manifest.json", pin),
  );
  const expected = new Set([
    "manifest.json",
    ...Object.keys(manifest.artifacts),
  ]);
  if (
    readdirSync(folder, { withFileTypes: true }).some(
      (entry) => !entry.isFile() || !expected.delete(entry.name),
    ) ||
    expected.size
  )
    throw new Error(
      "Historical static assets differ from the approved file list.",
    );
  const protocol = readFileSync(resolve("docs", "PHASE_5C_PROTOCOL.md"));
  if (
    createHash("sha256").update(protocol).digest("hex") !==
    manifest.protocol_sha256
  )
    throw new Error("The historical release is bound to the frozen protocol.");
  const { chow, cpi } = manifest.sources;
  if (
    !Object.entries(chow.releases).every(([key, value]) =>
      Object.entries(value).every(([field, actual]) =>
        isDeepStrictEqual(
          actual,
          sourcePins.chow.releases[key as keyof typeof chow.releases][
            field as keyof typeof value
          ],
        ),
      ),
    ) ||
    chow.catalog !== sourcePins.chow.catalog ||
    chow.terms !== sourcePins.chow.terms ||
    chow.coverage !== sourcePins.chow.coverage ||
    chow.dictionary !== sourcePins.chow.references["chow-dictionary.pdf"].url ||
    chow.guidance !== sourcePins.chow.references["chow-guidance.pdf"].url ||
    !Object.entries(cpi).every(([key, value]) =>
      isDeepStrictEqual(value, sourcePins.cpi[key as keyof typeof cpi]),
    )
  ) {
    throw new Error(
      "Historical source metadata differs from the reviewed federal input pins.",
    );
  }
  const financeSource = readFileSync(join(financialFolder, "manifest.json"));
  if (
    createHash("sha256").update(financeSource).digest("hex") !==
    manifest.financial_release_sha256
  )
    throw new Error(
      "Historical analysis needs its exact underlying financial release.",
    );
  const financial = readManifest(JSON.parse(financeSource.toString("utf8")));
  const index = readIndex(
    JSON.parse(readFileSync(join(financialFolder, "index.json"), "utf8")),
    financial,
  );
  const artifact = (name: keyof typeof manifest.artifacts) =>
    verify(readFileSync(join(folder, name)), name, manifest.artifacts[name]);
  const evidence = validateEvidence(
    artifact("evidence.json"),
    manifest,
    index,
    financial,
  );
  const panels = validatePanels(artifact("panels.json"), manifest);
  const values = validatePeerValues(
    artifact("peer-values.json"),
    manifest,
    financial,
    index,
  );
  const counts = new Map<string, number>();
  for (const [, , state] of evidence.decisions)
    counts.set(state, (counts.get(state) ?? 0) + 1);
  if (
    !isDeepStrictEqual(
      Object.fromEntries(counts),
      panels.sensitivity.pair_states,
    )
  )
    throw new Error(
      "Public historical counts differ from the decision ledger.",
    );
  const measures = validateMeasures(manifest, financial);
  const histories = JSON.parse(
    readFileSync(join(financialFolder, "reports.json"), "utf8"),
  ) as unknown[];
  for (const [i, provider] of index.providers.entries())
    for (const row of readHistory(histories[i], provider, financial)) {
      if (
        !isDeepStrictEqual(
          measures.map((j) => row.values[j]!.value),
          values[row.report.index],
        )
      )
        throw new Error(
          `Peer measurements differ from approved report ${row.report.id}.`,
        );
    }
}
