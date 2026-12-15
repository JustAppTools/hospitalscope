import type { Configuration } from "./configuration";
import { getProfiles } from "./analytics";
import {
  loadDisplay,
  loadManifest,
  loadPilotStateProfile,
  loadProfiles,
} from "../population/load";
import type {
  Display,
  PopulationManifest,
  Profile,
} from "../population/dataset";
import { validateStateProfile } from "../population/dataset";
import { loadProviderDirectory } from "../provider/load";
import { loadFinancialIndex, loadHistory } from "../finance/load";
import { isState, scopes, texas, type StateCode } from "../pilot/scopes";
import geographyIndex from "../pilot/geography-index.json";
import { SharedRequests } from "./sharedRequests";

export async function loadResearch(
  signal: AbortSignal,
  state: StateCode = texas,
) {
  if (!globalThis.crypto?.subtle)
    throw new Error(
      "Community release integrity verification requires HTTPS or localhost.",
    );
  const [manifest, profile] = await Promise.all([
    loadManifest(signal, state),
    state === texas
      ? validateStateProfile(geographyIndex.texasProfile, state)
      : loadPilotStateProfile(state, signal),
  ]);
  return new ResearchRelease(manifest, profile, state);
}

export class ResearchRelease {
  private profiles = new SharedRequests<Profile[]>();
  private displays = new SharedRequests<Display>();
  private otherStates = new SharedRequests<ResearchRelease>();

  constructor(
    readonly manifest: PopulationManifest,
    readonly profile: Profile,
    readonly state: StateCode = texas,
  ) {}

  async forState(
    state: StateCode,
    signal: AbortSignal,
  ): Promise<ResearchRelease> {
    signal.throwIfAborted();
    if (this.state === state) return this;
    const released = await this.otherStates.read(state, signal, (shared) =>
      loadResearch(shared, state),
    );
    signal.throwIfAborted();
    if (
      JSON.stringify(released.manifest.indicators) !==
        JSON.stringify(this.manifest.indicators) ||
      released.manifest.sources.acs2024.release !==
        this.manifest.sources.acs2024.release ||
      released.manifest.sources.pl2020.period_start !==
        this.manifest.sources.pl2020.period_start
    )
      throw new Error(
        "The study and reference source definitions or vintages differ.",
      );
    return released;
  }

  getCounties(signal: AbortSignal) {
    return this.profiles.read(this.state, signal, (shared) =>
      loadProfiles(this.manifest, "county", this.state, shared),
    );
  }

  async getTracts(county: string, signal: AbortSignal) {
    if (!Object.hasOwn(this.manifest.coverage.partitions, county))
      throw new Error(
        `County ${county} is absent from the approved population release.`,
      );
    return this.profiles.read(county, signal, (shared) =>
      loadProfiles(this.manifest, "tract", county, shared),
    );
  }

  async getDisplay(parent: string, signal: AbortSignal) {
    const level = parent === this.state ? "county" : "tract";
    return this.displays.read(parent, signal, async (shared) => {
      const profiles = await (level === "county"
        ? this.getCounties(shared)
        : this.getTracts(parent, shared));
      return loadDisplay(this.manifest, level, parent, profiles, shared);
    });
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
    const states = [...new Set(areas.flat().map((id) => id.slice(0, 2)))];
    const used = await Promise.all(
      states.map(async (state) => {
        if (!isState(state))
          throw new Error(
            "A geography is outside the approved study coverage.",
          );
        return this.forState(state, signal);
      }),
    );
    const partitions = await Promise.all(
      counties.map((id) => {
        const release = used.find((item) => id.startsWith(item.state))!;
        return release.getTracts(id, signal);
      }),
    );
    const countyRows = await Promise.all(
      used.map((entry) =>
        areas.flat().some((id) => id.length === 5 && id.startsWith(entry.state))
          ? entry.getCounties(signal)
          : Promise.resolve([entry.profile]),
      ),
    );
    const profiles = new Map(
      [...countyRows, ...partitions].flat().map((row) => [row[0], row]),
    );
    areas.forEach((ids) => getProfiles(ids, profiles));
    return {
      profiles,
      manifests: used.map(({ state, manifest }) => ({
        state,
        name: scopes[state].name,
        manifest,
      })),
    };
  }
}

export async function findObservations(
  ccn: string,
  signal: AbortSignal,
  state: StateCode = texas,
) {
  const directory = await loadProviderDirectory(signal, state);
  return {
    sources: directory.sources,
    observations: directory.observations.filter(
      ({ provider_id }) => provider_id === ccn,
    ),
  };
}

export async function findFinancialReports(
  ccn: string,
  signal: AbortSignal,
  state: StateCode = texas,
) {
  const { manifest, index } = await loadFinancialIndex(signal, state);
  return {
    manifest,
    provider: index.providers.find((provider) => provider.ccn === ccn),
  };
}

export async function resolveEvidence(
  selection: Configuration["evidence"],
  signal: AbortSignal,
  state: StateCode = texas,
) {
  if (!selection) return null;
  const { ccn, observation, report } = selection;
  const { observations, sources } = await findObservations(ccn, signal, state);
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
    state,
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
