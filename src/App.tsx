import { useEffect, useRef, useState } from "react";
import {
  Activity,
  BookOpen,
  Building2,
  ChevronRight,
  Database,
  FlaskConical,
  GitBranch,
  Info,
  LayoutDashboard,
  MapPin,
  Menu,
  Waypoints,
  X,
} from "lucide-react";
import datasetUrl from "./data/synthetic-texas.json?url&no-inline";
import type { AccessibilityDataset } from "./domain/models";
import { Explorer } from "./ui/Explorer";
import { Information } from "./ui/Information";
import { Simulator, SyntheticNotice } from "./ui/Simulator";

const pages = {
  overview: {
    title: "Overview",
    icon: LayoutDashboard,
    subtitle: "Explore the geography of hospital access and resilience.",
  },
  "hospital-explorer": {
    title: "Hospital Explorer",
    icon: Building2,
    subtitle:
      "Locate and inspect facilities in the synthetic Texas hospital network.",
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
      "Review the prototype’s inputs and candidate datasets for future research.",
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
type DataState =
  | { kind: "loading" }
  | { kind: "ready"; dataset: AccessibilityDataset }
  | { kind: "error"; detail: string };

function readPage(): Page {
  const value = window.location.hash.slice(1);
  return Object.hasOwn(pages, value) ? (value as Page) : "impact-simulator";
}

export default function App() {
  const [page, setPage] = useState(readPage);
  const [menu, setMenu] = useState(false);
  const [data, setData] = useState<DataState>({ kind: "loading" });
  const [attempt, setAttempt] = useState(0);
  const heading = useRef<HTMLHeadingElement>(null);
  const firstPage = useRef(page);
  const { title, subtitle } = pages[page];
  const interactive =
    page === "impact-simulator" || page === "hospital-explorer";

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

  useEffect(() => {
    const controller = new AbortController();
    void import("./data/loadDataset")
      .then(({ fetchDemoDataset }) =>
        fetchDemoDataset(datasetUrl, controller.signal),
      )
      .then((dataset) => {
        if (!controller.signal.aborted) setData({ kind: "ready", dataset });
      })
      .catch((error: unknown) => {
        if (!controller.signal.aborted)
          setData({
            kind: "error",
            detail:
              error instanceof Error
                ? error.message
                : "The demonstration data could not be read.",
          });
      });
    return () => controller.abort();
  }, [attempt]);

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
        <span className="synthetic-badge">
          <FlaskConical size={14} /> Synthetic data
        </span>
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
          {(["overview", "hospital-explorer", "impact-simulator"] as const).map(
            (id) => {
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
            },
          )}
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
          <p>
            <span className="small-dot" /> Phase 1 prototype
          </p>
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
            {interactive && (
              <span className="region-badge">
                <MapPin size={16} /> Texas, United States
              </span>
            )}
          </header>
          {interactive ? (
            <>
              <SyntheticNotice />
              {data.kind === "loading" && (
                <section
                  className="panel state-panel"
                  aria-busy="true"
                  role="status"
                >
                  Loading the synthetic Texas dataset…
                </section>
              )}
              {data.kind === "error" && (
                <section className="panel state-panel" role="alert">
                  <h2>Dataset unavailable</h2>
                  <p>{data.detail}</p>
                  <button
                    type="button"
                    className="button secondary"
                    onClick={() => {
                      setData({ kind: "loading" });
                      setAttempt((value) => value + 1);
                    }}
                  >
                    Retry loading
                  </button>
                </section>
              )}
              {data.kind === "ready" &&
                (page === "impact-simulator" ? (
                  <Simulator dataset={data.dataset} />
                ) : (
                  <Explorer dataset={data.dataset} />
                ))}
            </>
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
