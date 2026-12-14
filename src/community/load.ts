import type { Configuration } from "./configuration";
import { getProfiles } from "./analytics";
import { loadDisplay, loadManifest, loadProfiles } from "../population/load";
import type {
  Display,
  PopulationManifest,
  Profile,
} from "../population/dataset";
import { loadProviderDirectory } from "../provider/load";
import { loadFinancialIndex, loadHistory } from "../finance/load";

export async function loadResearch(signal: AbortSignal) {
  if (!globalThis.crypto?.subtle)
    throw new Error(
      "Community release integrity verification requires HTTPS or localhost.",
    );
  const manifest = await loadManifest(signal);
  const counties = await loadProfiles(manifest, "county", "48", signal);
  return new ResearchRelease(manifest, counties);
}

export class ResearchRelease {
  private tracts = new Map<string, Promise<Profile[]>>();
  private displays = new Map<string, Promise<Display>>();

  constructor(
    readonly manifest: PopulationManifest,
    readonly counties: Profile[],
  ) {}

  async getTracts(county: string, signal: AbortSignal) {
    signal.throwIfAborted();
    const cached = this.tracts.get(county);
    if (cached) return cached;
    if (!Object.hasOwn(this.manifest.coverage.partitions, county))
      throw new Error(
        `County ${county} is absent from the approved population release.`,
      );
    // The atlas and report share a release request even if one consumer leaves.
    const request = loadProfiles(
      this.manifest,
      "tract",
      county,
      new AbortController().signal,
    ).catch((error: unknown) => {
      this.tracts.delete(county);
      throw error;
    });
    this.tracts.set(county, request);
    return request;
  }

  async getDisplay(parent: string, signal: AbortSignal) {
    signal.throwIfAborted();
    const cached = this.displays.get(parent);
    if (cached) return cached;
    const level = parent === "48" ? "county" : "tract";
    const requestSignal = new AbortController().signal;
    const rows =
      level === "county"
        ? Promise.resolve(this.counties)
        : this.getTracts(parent, requestSignal);
    const request = rows
      .then((profiles) =>
        loadDisplay(this.manifest, level, parent, profiles, requestSignal),
      )
      .catch((error: unknown) => {
        this.displays.delete(parent);
        throw error;
      });
    this.displays.set(parent, request);
    return request;
  }

  async resolve(configuration: Configuration, signal: AbortSignal) {
    const areas = [
      configuration.study,
      ...configuration.references.map(({ ids }) => ids),
    ];
    const counties = [
      ...new Set(
        areas
          .flat()
          .filter((id) => id.length === 11)
          .map((id) => id.slice(0, 5)),
      ),
    ];
    const partitions = await Promise.all(
      counties.map((id) => this.getTracts(id, signal)),
    );
    const profiles = new Map(
      [this.counties, ...partitions].flat().map((row) => [row[0], row]),
    );
    areas.forEach((ids) => getProfiles(ids, profiles));
    return profiles;
  }
}

export async function findObservations(ccn: string, signal: AbortSignal) {
  const directory = await loadProviderDirectory(signal);
  return {
    sources: directory.sources,
    observations: directory.observations.filter(
      ({ provider_id }) => provider_id === ccn,
    ),
  };
}

export async function findFinancialReports(ccn: string, signal: AbortSignal) {
  const { manifest, index } = await loadFinancialIndex(signal);
  return {
    manifest,
    provider: index.providers.find((provider) => provider.ccn === ccn),
  };
}

export async function resolveEvidence(
  selection: Configuration["evidence"],
  signal: AbortSignal,
) {
  if (!selection) return null;
  const { ccn, observation, report } = selection;
  const { observations, sources } = await findObservations(ccn, signal);
  const chosen = observations.find((item) => item.id === observation);
  if (!chosen)
    throw new Error(
      `The selected CMS observation does not match CCN ${ccn} in the pinned directory.`,
    );
  const provider = { observation: chosen, source: sources[chosen.source] };
  if (!report) return { provider, finance: null };
  const { manifest, provider: financialProvider } = await findFinancialReports(
    ccn,
    signal,
  );
  if (!financialProvider)
    throw new Error(
      `No approved financial reports are available for CCN ${ccn}.`,
    );
  const details = await loadHistory(manifest, financialProvider, signal);
  const detail = details.find((item) => item.report.id === report);
  if (!detail)
    throw new Error(
      `The financial observation does not match the selected CCN ${ccn}.`,
    );
  return { provider, finance: { manifest, detail } };
}

export type InstitutionalEvidence = Awaited<ReturnType<typeof resolveEvidence>>;
