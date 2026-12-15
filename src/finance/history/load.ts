import { fetchVerifiedAsset } from "../load";
import type { BrowseIndex, Manifest } from "../dataset";
import {
  historyManifest,
  scopedHistoryManifest,
  validateEvidence,
  validateMeasures,
  validatePanels,
  validatePeerValues,
} from "./schema";
import type { HistoricalManifest } from "./schema";
import pin from "./release-pin.json";
import { pilotAsset, pilotState } from "../../pilot/assets";
import { stateForPostal, texas } from "../../pilot/scopes";

export async function loadHistoricalManifest(
  financial: Manifest,
  signal: AbortSignal,
) {
  const state = stateForPostal(financial.scope);
  if (state !== texas) {
    const release = await pilotState(state, signal);
    const manifest = scopedHistoryManifest.parse(
      await pilotAsset(state, "history/manifest.json", signal),
    );
    if (
      manifest.financial_release_sha256 !==
        release.manifest.assets["finance/manifest.json"].sha256 ||
      manifest.report_count !== financial.reports ||
      manifest.provider_count !== financial.providers
    )
      throw new Error(
        "Historical coverage differs from the matching financial release.",
      );
    validateMeasures(manifest, financial);
    return manifest;
  }
  const manifest = historyManifest.parse(
    await fetchVerifiedAsset("financial-history", "manifest.json", pin, signal),
  );
  validateMeasures(manifest, financial);
  return manifest;
}

function fromHistory(
  financial: Manifest,
  manifest: HistoricalManifest,
  file: keyof HistoricalManifest["artifacts"],
  signal: AbortSignal,
) {
  const state = stateForPostal(financial.scope);
  const signature = manifest.artifacts[file];
  return state === texas
    ? fetchVerifiedAsset("financial-history", file, signature, signal)
    : pilotAsset(state, `history/${file}`, signal, signature);
}

export async function loadHistoricalPanels(
  manifest: HistoricalManifest,
  index: BrowseIndex,
  financial: Manifest,
  signal: AbortSignal,
) {
  const [evidence, panels] = await Promise.all([
    fromHistory(financial, manifest, "evidence.json", signal),
    fromHistory(financial, manifest, "panels.json", signal),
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
  const values = await fromHistory(
    financial,
    manifest,
    "peer-values.json",
    signal,
  );
  return validatePeerValues(values, manifest, financial, index);
}
