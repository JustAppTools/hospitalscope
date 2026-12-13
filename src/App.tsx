import { lazy, Suspense, useEffect, useRef, useState } from "react";
import {
  Activity,
  BookOpen,
  Building2,
  ChartNoAxesCombined,
  ChevronRight,
  Database,
  FlaskConical,
  GitBranch,
  Info,
  LayoutDashboard,
  ListFilter,
  MapPin,
  Menu,
  UsersRound,
  Waypoints,
  X,
} from "lucide-react";
import { Information } from "./ui/Information";

const ProviderExplorer = lazy(() => import("./provider/ProviderExplorer"));
const PopulationExplorer = lazy(
  () => import("./population/PopulationExplorer"),
);
const SyntheticWorkspace = lazy(() => import("./ui/SyntheticWorkspace"));
const FinancialExplorer = lazy(() => import("./finance/FinancialExplorer"));

const pages = {
  overview: {
    title: "Overview",
    icon: LayoutDashboard,
    subtitle: "Explore the geography of hospital access and resilience.",
  },
  "provider-explorer": {
    title: "Texas Provider Explorer",
    icon: ListFilter,
    subtitle:
      "Search the federal hospital directory and compare dated CMS provider observations.",
  },
  "community-population-explorer": {
    title: "Community Population Explorer",
    icon: UsersRound,
    subtitle:
      "Explore and compare Texas communities using Census counts and ACS estimates.",
  },
  "hospital-explorer": {
    title: "Hospital Explorer",
    icon: Building2,
    subtitle:
      "Locate and inspect facilities in the synthetic Texas hospital network.",
  },
  "financial-operational-explorer": {
    title: "Hospital Financial and Operational Explorer",
    icon: ChartNoAxesCombined,
    subtitle: "Explore historical Texas hospital cost reports from CMS.",
  },
  "impact-simulator": {
    title: "Impact Simulator",
    icon: Waypoints,
    subtitle:
      "Model how a hypothetical hospital closure changes geographic access across Texas.",
  },
  "data-sources": {
    title: "Data Sources",
    icon: Database,
    subtitle:
      "Review the observed CMS releases and the synthetic demonstration data.",
  },
  methodology: {
    title: "Methodology",
    icon: BookOpen,
    subtitle:
      "Understand the distance model, population measures, and scenario assumptions.",
  },
  about: {
    title: "About",
    icon: Info,
    subtitle:
      "An open-source platform for exploring healthcare infrastructure.",
  },
} as const;

type Page = keyof typeof pages;

function readPage(): Page {
  const value = window.location.hash.slice(1).split("?")[0] ?? "";
  return Object.hasOwn(pages, value) ? (value as Page) : "impact-simulator";
}

export default function App() {
  const [page, setPage] = useState(readPage);
  const [menu, setMenu] = useState(false);
  const heading = useRef<HTMLHeadingElement>(null);
  const firstPage = useRef(page);
  const { title, subtitle } = pages[page];
  const interactive =
    page === "impact-simulator" || page === "hospital-explorer";
  const providerPage = page === "provider-explorer";
  const populationPage = page === "community-population-explorer";
  const financePage = page === "financial-operational-explorer";

  useEffect(() => {
    function onHashChange() {
      setPage(readPage());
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
    <div className="app-shell">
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
      <header className="topbar">
        <div className="breadcrumb">
          <button
            type="button"
            className="menu-toggle"
            aria-label={menu ? "Close navigation" : "Open navigation"}
            aria-controls="workspace-navigation"
            aria-expanded={menu}
            onClick={() => setMenu(!menu)}
          >
            {menu ? <X size={20} /> : <Menu size={20} />}
          </button>
          <span className="breadcrumb-root">Workspace</span>
          <ChevronRight className="breadcrumb-root" size={15} />
          <strong>{title}</strong>
        </div>
        {providerPage || financePage ? (
          <span className="synthetic-badge observed-badge">
            <Database size={14} /> Observed CMS data
          </span>
        ) : populationPage ? (
          <span className="synthetic-badge observed-badge">
            <Database size={14} /> Aggregate Census data
          </span>
        ) : (
          interactive && (
            <span className="synthetic-badge">
              <FlaskConical size={14} /> Synthetic data
            </span>
          )
        )}
      </header>
      <aside
        className={`sidebar ${menu ? "sidebar--open" : ""}`}
        id="workspace-navigation"
      >
        <a className="brand" href="#overview">
          <span className="brand-icon">
            <Activity size={23} strokeWidth={2.1} />
          </span>
          <span>
            <strong>HospitalScope</strong>
            <small>Access &amp; Resilience Intelligence</small>
          </span>
        </a>
        <nav className="side-nav" aria-label="Main navigation">
          <p>Workspace</p>
          {(
            [
              "overview",
              "provider-explorer",
              "community-population-explorer",
              "financial-operational-explorer",
            ] as const
          ).map((id) => {
            const { icon: Icon, title } = pages[id];
            return (
              <a
                key={id}
                href={`#${id}`}
                aria-current={page === id ? "page" : undefined}
                onClick={() => setMenu(false)}
              >
                <Icon size={18} /> {title}
              </a>
            );
          })}
          <p>Synthetic demo</p>
          {(["hospital-explorer", "impact-simulator"] as const).map((id) => {
            const { icon: Icon, title } = pages[id];
            return (
              <a
                key={id}
                href={`#${id}`}
                aria-current={page === id ? "page" : undefined}
                onClick={() => setMenu(false)}
              >
                <Icon size={18} /> {title}
              </a>
            );
          })}
          <p>Reference</p>
          {(["data-sources", "methodology", "about"] as const).map((id) => {
            const { icon: Icon, title } = pages[id];
            return (
              <a
                key={id}
                href={`#${id}`}
                aria-current={page === id ? "page" : undefined}
                onClick={() => setMenu(false)}
              >
                <Icon size={18} /> {title}
              </a>
            );
          })}
        </nav>
        <div className="sidebar-footer">
          <a href="https://github.com/JustAppTools/hospitalscope">
            <GitBranch size={17} /> <span>GitHub repository</span>
          </a>
        </div>
      </aside>
      <div className="app-body">
        <main className="main-content" id="main-content" tabIndex={-1}>
          <header className="page-head">
            <div>
              <h1 tabIndex={-1} ref={heading}>
                {title}
              </h1>
              <p>{subtitle}</p>
            </div>
            {(interactive || providerPage || populationPage || financePage) && (
              <span className="region-badge">
                <MapPin size={16} /> Texas, United States
              </span>
            )}
          </header>
          {providerPage ? (
            <Suspense
              fallback={
                <section className="panel state-panel" role="status">
                  Loading Provider Explorer…
                </section>
              }
            >
              <ProviderExplorer />
            </Suspense>
          ) : populationPage ? (
            <Suspense
              fallback={
                <section className="panel state-panel" role="status">
                  Loading Community Population Explorer…
                </section>
              }
            >
              <PopulationExplorer />
            </Suspense>
          ) : financePage ? (
            <Suspense
              fallback={
                <section className="panel state-panel" role="status">
                  Loading Financial and Operational Explorer…
                </section>
              }
            >
              <FinancialExplorer />
            </Suspense>
          ) : interactive ? (
            <Suspense
              fallback={
                <section className="panel state-panel" role="status">
                  Loading the synthetic demonstration…
                </section>
              }
            >
              <SyntheticWorkspace page={page} />
            </Suspense>
          ) : (
            <Information page={page} />
          )}
          <footer className="app-footer">
            <span>HospitalScope</span>
            <span>Hospital Access &amp; Resilience Intelligence</span>
          </footer>
        </main>
      </div>
    </div>
  );
}
