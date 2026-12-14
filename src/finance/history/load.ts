import { fetchVerifiedAsset } from "../load";
import type { BrowseIndex, Manifest } from "../dataset";
import {
  historyManifest,
  validateEvidence,
  validateMeasures,
  validatePanels,
  validatePeerValues,
} from "./schema";
import type { HistoricalManifest } from "./schema";
import pin from "./release-pin.json";

export async function loadHistoricalManifest(
  financial: Manifest,
  signal: AbortSignal,
) {
  const manifest = historyManifest.parse(
    await fetchVerifiedAsset("financial-history", "manifest.json", pin, signal),
  );
  validateMeasures(manifest, financial);
  return manifest;
}

export async function loadHistoricalPanels(
  manifest: HistoricalManifest,
  index: BrowseIndex,
  financial: Manifest,
  signal: AbortSignal,
) {
  const [evidence, panels] = await Promise.all([
    fetchVerifiedAsset(
      "financial-history",
      "evidence.json",
      manifest.artifacts["evidence.json"],
      signal,
    ),
    fetchVerifiedAsset(
      "financial-history",
      "panels.json",
      manifest.artifacts["panels.json"],
      signal,
    ),
  ]);
  return {
    evidence: validateEvidence(evidence, manifest, index, financial),
    panels: validatePanels(panels, manifest),
  };
}

export async function loadPeerValues(
  manifest: HistoricalManifest,
  index: BrowseIndex,
  financial: Manifest,
  signal: AbortSignal,
) {
  const values = await fetchVerifiedAsset(
    "financial-history",
    "peer-values.json",
    manifest.artifacts["peer-values.json"],
    signal,
  );
  return validatePeerValues(values, manifest, financial, index);
}
