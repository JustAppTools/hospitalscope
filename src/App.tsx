import { lazy, Suspense, useEffect, useRef, useState } from "react";
import { Database, FlaskConical, MapPin } from "lucide-react";
import { Information } from "./ui/Information";
import { ResearchNavigation } from "./ui/ResearchNavigation";
import {
  isState,
  scopedRoute,
  scopes,
  stateCodes,
  texas,
} from "./pilot/scopes";

const ProviderExplorer = lazy(() => import("./provider/ProviderExplorer"));
const PopulationExplorer = lazy(
  () => import("./population/PopulationExplorer"),
);
const SyntheticWorkspace = lazy(() => import("./ui/SyntheticWorkspace"));
const FinancialExplorer = lazy(() => import("./finance/FinancialExplorer"));
const CommunityReports = lazy(() => import("./community/CommunityReports"));
const PilotSearch = lazy(() => import("./pilot/PilotSearch"));

const pages = {
  overview: {
    title: "Overview",
    subtitle:
      "Open research on Texas hospital infrastructure, communities and resilience.",
  },
  "provider-explorer": {
    title: "Texas Provider Explorer",
    subtitle:
      "Search the federal directory and compare dated CMS provider observations.",
  },
  "community-population-explorer": {
    title: "Community Population Explorer",
    subtitle:
      "Examine Texas communities through Census counts, survey estimates and display geography.",
  },
  "community-reports": {
    title: "Community Reports",
    subtitle:
      "Define a Texas study area, compare Census indicators and prepare a reproducible research report.",
  },
  "hospital-explorer": {
    title: "Hospital Explorer",
    subtitle:
      "Explore the locations and modeled availability of facilities in the fictional Texas network.",
  },
  "financial-operational-explorer": {
    title: "Hospital Financial and Operational Explorer",
    subtitle:
      "Investigate historical CMS cost reports for Texas hospital reporting entities.",
  },
  "impact-simulator": {
    title: "Impact Simulator",
    subtitle:
      "Model how a hypothetical closure changes straight-line distances across the fictional network.",
  },
  "data-sources": {
    title: "Data Sources",
    subtitle:
      "Find the releases, coverage, provenance and publication rules behind each workspace.",
  },
  methodology: {
    title: "Methodology",
    subtitle:
      "Read the methods, assumptions and evidence limits for HospitalScope research.",
  },
  about: {
    title: "About",
    subtitle:
      "An independent, open-source healthcare infrastructure research project.",
  },
} as const;

type Page = keyof typeof pages;
function readPage(): Page {
  const value = window.location.hash.slice(1).split("?")[0] ?? "";
  return Object.hasOwn(pages, value) ? (value as Page) : "impact-simulator";
}

export default function App() {
  const [location, setLocation] = useState(() => window.location.hash);
  const page = readPage();
  const requested = new URLSearchParams(location.split("?")[1]).get("state");
  const state = isState(requested) ? requested : texas;
  const scope = scopes[state];
  const [menu, setMenu] = useState(false);
  const heading = useRef<HTMLHeadingElement>(null);
  const firstPage = useRef(page);
  const { title: baseTitle, subtitle: baseSubtitle } = pages[page];
  const demo = page === "impact-simulator" || page === "hospital-explorer";
  const population =
    page === "community-population-explorer" || page === "community-reports";
  const workspace =
    demo ||
    population ||
    page === "provider-explorer" ||
    page === "financial-operational-explorer";
  const title = demo ? baseTitle : baseTitle.replace("Texas", scope.name);
  const subtitle = demo
    ? baseSubtitle
    : baseSubtitle.replace("Texas", scope.name);
  const evidence = demo
    ? "Synthetic data"
    : population
      ? "Aggregate Census data"
      : "Observed CMS data";
  const EvidenceIcon = demo ? FlaskConical : Database;

  useEffect(() => {
    function onHashChange() {
      setLocation(window.location.hash);
      setMenu(false);
    }
    window.addEventListener("hashchange", onHashChange);
    return () => window.removeEventListener("hashchange", onHashChange);
  }, []);

  useEffect(() => {
    document.title = `${title} | HospitalScope`;
    if (firstPage.current !== page) {
      firstPage.current = page;
      heading.current?.focus({ preventScroll: true });
      window.scrollTo(0, 0);
    }
  }, [page, title]);

  return (
    <div className="app-shell" data-workspace={page}>
      <a
        className="skip-link"
        href="#main-content"
        onClick={(event) => {
          event.preventDefault();
          document.getElementById("main-content")?.focus();
        }}
      >
        Skip to main content
      </a>
      <ResearchNavigation
        page={page}
        open={menu}
        setOpen={setMenu}
        state={state}
      />
      <main className="main-content" id="main-content" tabIndex={-1}>
        <header className="page-head">
          <div>
            {workspace && (
              <div className="research-context">
                <span>
                  <MapPin size={15} aria-hidden="true" />{" "}
                  {demo ? "Texas" : scope.name} research
                </span>
                <span className={demo ? "research-fictional" : undefined}>
                  <EvidenceIcon size={15} aria-hidden="true" /> {evidence}
                </span>
              </div>
            )}
            <h1 tabIndex={-1} ref={heading}>
              {title}
            </h1>
            <p>{subtitle}</p>
          </div>
          {!demo && (workspace || page === "overview") && (
            <label className="research-coverage">
              Research state
              <select
                value={state}
                onChange={(event) => {
                  if (isState(event.target.value))
                    window.location.hash = scopedRoute(
                      page,
                      event.target.value,
                    );
                }}
              >
                {stateCodes.map((id) => (
                  <option key={id} value={id}>
                    {scopes[id].name}
                  </option>
                ))}
              </select>
            </label>
          )}
        </header>
        <Suspense
          fallback={
            <section className="panel state-panel" role="status">
              Loading {title}…
            </section>
          }
        >
          {!demo && requested !== null && !isState(requested) ? (
            <section className="panel state-panel" role="alert">
              This jurisdiction has no approved pilot release. Choose an
              available research state.
            </section>
          ) : page === "provider-explorer" ? (
            <ProviderExplorer key={state} state={state} />
          ) : page === "community-population-explorer" ? (
            <PopulationExplorer key={state} state={state} />
          ) : page === "community-reports" ? (
            <CommunityReports key={state} state={state} />
          ) : page === "financial-operational-explorer" ? (
            <FinancialExplorer key={state} state={state} />
          ) : demo ? (
            <SyntheticWorkspace page={page} />
          ) : page === "overview" ? (
            <>
              <PilotSearch state={state} key={state} />
              <Information page={page} state={state} />
            </>
          ) : (
            <Information page={page} />
          )}
        </Suspense>
        <footer className="app-footer">
          <span>HospitalScope</span>
          <span>Hospital Access &amp; Resilience Intelligence</span>
          <a href="#methodology">Methods</a>
          <a href="#data-sources">Data sources</a>
        </footer>
      </main>
    </div>
  );
}
