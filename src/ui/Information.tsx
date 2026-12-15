import {
  ArrowRight,
  BookOpen,
  ChartNoAxesCombined,
  Database,
  FlaskConical,
  UsersRound,
} from "lucide-react";
import { scopedRoute, scopes, texas, type StateCode } from "../pilot/scopes";
import pilot from "../../public/pilot/coverage.json" with { type: "json" };

const repository = "https://github.com/JustAppTools/hospitalscope";
const docs = `${repository}/blob/main/docs`;

const catalog = [
  {
    routes: [["provider-explorer", "Texas Provider Explorer"]],
    coverage: "2,070 observations · 1,602 CMS identifiers",
    source: "CMS Provider of Services and Care Compare",
    description:
      "Search the federal directory, compare dated source records and inspect field-level evidence.",
  },
  {
    routes: [
      ["community-population-explorer", "Community Population Explorer"],
      ["community-reports", "Community Reports"],
    ],
    coverage: "254 counties · 6,896 census tracts",
    source: "2020 Census and 2020–2024 American Community Survey",
    description:
      "Read the Texas atlas, compare communities and examine statistical uncertainty.",
  },
  {
    routes: [
      [
        "financial-operational-explorer",
        "Hospital Financial and Operational Explorer",
      ],
    ],
    coverage: "2,903 cost reports · 620 reporting CCNs",
    source: "CMS Hospital Provider Cost Report, 2020–2024 cohorts",
    description:
      "Study financial statements, operational measures and comparable fiscal periods.",
  },
  {
    routes: [
      ["hospital-explorer", "Hospital Explorer"],
      ["impact-simulator", "Impact Simulator"],
    ],
    coverage: "15 fictional hospitals · 32 modeled population locations",
    source: "HospitalScope synthetic research fixtures",
    description:
      "Inspect a fictional hospital network and simulate straight-line access under a hypothetical closure.",
  },
] as const;

const planned = [
  [
    "Verified physical campus evidence",
    "Link independently supported locations with reviewed campus identity and service evidence.",
  ],
  [
    "Population and network accessibility",
    "Evaluate Census population estimates, road-network distance, and travel time with explicit uncertainty.",
  ],
  [
    "Capacity, equity, and historical analysis",
    "Study capacity and community impact using validated source definitions and documented closure events.",
  ],
];

export function Information({
  page,
  state = texas,
}: {
  page: "overview" | "data-sources" | "methodology" | "about";
  state?: StateCode;
}) {
  const scope = scopes[state];
  const regional = state === texas ? undefined : pilot.releases[state].coverage;
  switch (page) {
    case "overview":
      return (
        <div className="research-overview">
          <section
            className="research-introduction"
            aria-labelledby="research-intro"
          >
            <div>
              <h2 id="research-intro">Hospital infrastructure in context</h2>
              <p>
                Use public federal data to investigate hospital reporting
                entities, communities and institutional finances. Explore
                geographic resilience through a clearly labeled fictional
                network.
              </p>
              <a className="text-link" href="#methodology">
                Explore the methodology <ArrowRight size={16} />
              </a>
            </div>
            <aside aria-label="Evidence boundary">
              <strong>{scope.name} research coverage</strong>
              <p>
                Provider and cost-report records describe federal reporting
                entities. Observed campus-level accessibility requires
                independently verified sites and services.
              </p>
              <a className="text-link" href="#data-sources">
                Read source coverage <ArrowRight size={16} />
              </a>
            </aside>
          </section>
          <section
            className="research-catalog"
            aria-labelledby="research-catalog"
          >
            <h2 id="research-catalog">Research workspaces</h2>
            <ul>
              {catalog.map(({ routes, coverage, source, description }) => (
                <li key={routes[0][0]}>
                  <div className="research-catalog-main">
                    <h3>
                      {routes.map(([route, label]) => (
                        <a
                          href={
                            route === "hospital-explorer" ||
                            route === "impact-simulator"
                              ? `#${route}`
                              : scopedRoute(route, state)
                          }
                          key={route}
                        >
                          {label.replace("Texas", scope.name)}{" "}
                          <ArrowRight size={18} aria-hidden="true" />
                        </a>
                      ))}
                    </h3>
                    <p>{description}</p>
                  </div>
                  <p className="research-catalog-source">
                    <strong>
                      {regional && routes[0][0] === "provider-explorer"
                        ? `${regional.observations.toLocaleString()} observations · ${regional.providers.toLocaleString()} CMS identifiers`
                        : regional &&
                            routes[0][0] === "community-population-explorer"
                          ? `${regional.counties} ${scope.county_plural} · ${regional.tracts.toLocaleString()} census tracts`
                          : regional &&
                              routes[0][0] === "financial-operational-explorer"
                            ? `${regional.reports.toLocaleString()} cost reports · ${regional.financial_providers} reporting CCNs`
                            : coverage}
                    </strong>
                    <span>{source}</span>
                  </p>
                </li>
              ))}
            </ul>
          </section>
          <section className="panel info-section">
            <h2>Planned research and features</h2>
            <ul className="info-list">
              {planned.map(([title, description]) => (
                <li key={title}>
                  <strong>{title}</strong>
                  <p>{description}</p>
                </li>
              ))}
            </ul>
            <a className="text-link" href={`${docs}/ROADMAP.md`}>
              Development roadmap <ArrowRight size={16} />
            </a>
          </section>
        </div>
      );
    case "data-sources":
      return (
        <div className="info-stack">
          <section className="panel info-section">
            <h2>
              <Database size={21} /> Observed CMS provider directory
            </h2>
            <p>
              The Texas Provider Explorer uses the Q3 2026 Provider of Services
              file and the November 12, 2026 Care Compare release. It preserves
              separate observations and field provenance.
            </p>
            <p>
              Reported addresses, CMS statuses and emergency service attributes
              describe dated observations. Campus geography and current
              operating evidence require separate validation.
            </p>
            <a className="text-link" href="#provider-explorer">
              Open the provider directory <ArrowRight size={16} />
            </a>
          </section>
          <section className="panel info-section">
            <h2>
              <UsersRound size={21} /> Aggregate Census population data
            </h2>
            <p>
              The Explorer uses 2020 Census P.L. 94-171 counts and 2020–2024 ACS
              estimates. The map uses simplified 2024 TIGER/Line boundaries for
              display.
            </p>
            <a className="text-link" href="#community-population-explorer">
              Open the population workspace <ArrowRight size={17} />
            </a>
          </section>
          <section className="panel info-section">
            <h2>
              <ChartNoAxesCombined size={21} /> CMS hospital cost reports
            </h2>
            <p>
              The financial workspace uses the five pinned CMS Hospital Provider
              Cost Report public-use releases for 2020–2024. Each observation
              retains its original fiscal dates, worksheet scope and source
              edition.
            </p>
            <a className="text-link" href="#financial-operational-explorer">
              Open the financial workspace <ArrowRight size={16} />
            </a>
          </section>
          <section className="panel info-section">
            <h2>
              <FlaskConical size={21} /> Synthetic Texas network
            </h2>
            <p>
              HospitalScope authored the fictional facilities and population
              points. The sample has no reporting period and its coordinates
              represent illustrative positions within Texas. The synthetic
              dataset is version 1.0.0 and is released under MIT.
            </p>
            <p>
              Texas and surrounding state boundaries come from the U.S. Census
              Bureau’s 2024 Cartographic Boundary Files. They provide display
              context at a 1:20 million scale.
            </p>
            <a
              className="text-link"
              href="https://www.census.gov/geographies/mapping-files/time-series/geo/cartographic-boundary.html"
            >
              Census Bureau boundary source <ArrowRight size={16} />
            </a>
          </section>
          <section className="panel info-section">
            <h2>
              <Database size={21} /> Public datasets under review
            </h2>
            <p>
              Phase 2 will compare federal CMS facility files with Texas
              licensure and hospital survey records. The research inventory also
              covers Census, HRSA, CDC, USDA, road networks, and historical
              closure records.
            </p>
            <a className="text-link" href={`${docs}/DATA_SOURCES.md`}>
              Read the data source assessment <ArrowRight size={16} />
            </a>
          </section>
        </div>
      );
    case "methodology":
      return (
        <div className="info-stack">
          <section className="panel info-section">
            <h2>
              <ChartNoAxesCombined size={21} /> How cost reports are compared
            </h2>
            <p>
              Cost report comparisons use explicitly selected observations.
              Overview percentiles describe eligible annual-length reports, use
              valid indicator values and preserve nominal dollars. Cost report
              history shares CMS identifiers with the provider directory. Campus
              attribution requires separate evidence.
            </p>
            <a
              className="text-link"
              href={`${docs}/COST_REPORT_METHODOLOGY.md`}
            >
              Read the cost report methodology <ArrowRight size={16} />
            </a>
          </section>
          <section className="panel info-section">
            <h2>
              <Database size={21} /> How provider observations are compared
            </h2>
            <p>
              Provider Explorer counts dated CMS observations and distinct
              identifiers separately. A CCN can cover multiple physical
              campuses. The default view uses active-coded POS and the pinned
              Care Compare release.
            </p>
            <p>
              Compare reported names and address fields after case and spacing
              normalization. Classification and ownership retain source
              definitions. Missing emergency responses remain separate from a
              reported “No.”
            </p>
            <p>
              Operating status and physical closure require independent
              evidence. The provider directory has no campus coordinates or
              accessibility results.
            </p>
            <a className="text-link" href="#data-sources">
              Review the source releases <ArrowRight size={16} />
            </a>
          </section>
          <section className="panel info-section">
            <h2>
              <BookOpen size={21} /> How a closure is modeled
            </h2>
            <ol className="info-list">
              <li>
                <strong>Establish the baseline.</strong>
                <p>
                  Assign each synthetic population point to the nearest
                  available facility by Haversine great-circle distance. A
                  stable facility identifier resolves ties.
                </p>
              </li>
              <li>
                <strong>Apply the hypothetical closure.</strong>
                <p>
                  Remove one available facility and assign each point again
                  using the same rules. All other facility statuses and
                  population values stay fixed.
                </p>
              </li>
              <li>
                <strong>Compare changes.</strong>
                <p>
                  Count residents with a greater finite distance and report
                  residents who lose their only eligible facility separately.
                  Distance means weight every assigned location by its
                  population.
                </p>
              </li>
            </ol>
          </section>
          <section className="panel info-section">
            <h2>Interpretation and limits</h2>
            <p>
              Map lines show geographic assignments. Roads, driving time,
              service availability, capacity, patient behavior, and facilities
              across state borders are outside this model. A mean is unavailable
              when nobody is reachable. Changes in means are reported only when
              their reachable populations match.
            </p>
            <a className="text-link" href={`${docs}/METHODOLOGY.md`}>
              Read the full methodology <ArrowRight size={16} />
            </a>
          </section>
        </div>
      );
    case "about":
      return (
        <section className="panel info-section">
          <h2>Hospital Access &amp; Resilience Intelligence</h2>
          <p>
            HospitalScope is a free, open-source project for geospatial
            healthcare infrastructure research. Its goal is to make reproducible
            analysis more accessible to planners, researchers, educators, and
            community organizations.
          </p>
          <p>
            Phase 1 demonstrates the workflow using a fictional Texas network.
            Use it to explore the model and its assumptions. The prototype has
            yet to be validated for institutional or operational decisions.
          </p>
          <a className="text-link" href={repository}>
            View the MIT-licensed project on GitHub <ArrowRight size={16} />
          </a>
        </section>
      );
  }
}
