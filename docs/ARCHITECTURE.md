# Architecture

## Cross-state static publication

The research shell uses a canonical state code while honoring the existing implicit Texas routes. The approved coverage pin and per-state manifests bind data, sources and vintages through SHA-256. Each route lazily loads its selected state's resources. Community Reports validates each member against its own state release. Financial history and pooling retain state-scoped source observations and the Phase 5C eligibility boundary. [National architecture](NATIONAL_ARCHITECTURE.md) · [State publication](STATE_PUBLICATION.md)

## Community reports

The lazy Community Reports route reuses integrity-validated population assets and optional CMS releases. The analytics module computes deterministic measures, aggregation and comparisons independently of browser state. A strict configuration boundary validates versions and source identities. One analysis model serves the preview, structured export and print layout. The atlas and report share verified geographic partition requests in memory. [Community reporting workflow](COMMUNITY_HEALTH_REPORTING.md)

## Research navigation and historical finance

`src/ui/ResearchNavigation.tsx` and `research.css` provide the horizontal shell and shared tokens. Existing data routes and exact CCN fragments keep their destinations. `src/finance/history` is a lazy financial subworkspace. It separates strict overlay schemas and verified fetches, exact value calculations, charts, data tables and exports. `data_pipeline/phase5c` independently verifies source bytes, records adjudication and CPI factors, and produces a four-file overlay without replacing the Phase 5B release. Vite binds that overlay to its original data, federal pins and frozen protocol. [Design system](DESIGN_SYSTEM.md) · [Publication architecture](HISTORICAL_FINANCIAL_PUBLICATION.md)

## Financial and Operational Explorer

The finance route lazily imports its workspace alongside the existing provider, population and synthetic workspaces. Schema validation and file verification live in `src/finance/dataset.ts` and `load.ts`. Pure selection and exact-decimal presentation live in `exploration.ts` and `measures.ts`. Views share report-level filter state and hold up to three explicitly selected detailed observations in memory. The finance route fetches the approved manifest and browse index first, then loads overview, history or export data when needed. The directory's compiled CCN allowlist enables exact links without requesting financial data. The app has no finance-to-campus, finance-to-population or finance-to-simulator data joins. [Artifact and integrity design](FINANCIAL_PUBLICATION.md)

## Phase 5A financial research boundary

`data_pipeline/phase5a` reuses the existing CMS acquisition and CSV validation boundary. It separates cost-report identities and periods, indicator definitions and decimal measures, dated provider reconciliation, quality summaries, and candidate projections. The optional HCRIS audit has a separately pinned source and report join. It does not enrich the earlier PUF silently. The offline financial workspace is `.hospital-data/phase5a`. Browser builds consume no Phase 5A files. [Cost report architecture and methodology](COST_REPORT_METHODOLOGY.md)

## Phase 3C regional proximity research boundary

`data_pipeline/phase3c` separates mutable HRSA retrieval and replay, pinned federal reconciliation, independent evidence and rights evaluation, study-population extraction, service-specific proximity, coverage bounds and synthetic benchmarking. Restricted inputs and research diagnostics live under `.hospital-data/phase3c`. Vite has no Phase 3C input or route. [Research boundary](OBSERVED_ACCESSIBILITY.md)

## Phase 3B Community Population Explorer boundary

`data_pipeline/phase3b` projects approved Census state, county and tract records from the pinned Phase 3A snapshot and validates the simplified display coverage. `src/population` separates manifest and observation validation, requests, indicator measurements, map rendering, profile and comparison rendering, and exports. Vite verifies every committed asset during an offline build. One county release and map load on entry. County-specific tract requests occur when the user opens a region. Leaflet renders local display geometry without tile requests. The CMS, population, and synthetic workspaces load their data independently. [Publication workflow](POPULATION_PUBLICATION.md)

## Phase 3A population boundary

The `data_pipeline/phase3a` package separates acquisition and checksum verification, Census identifiers, table normalization, statistical utilities, polygon QA, and content-addressed reporting. Its local snapshot contains observations, compact source cells, point eligibility, and diagnostics. Original TIGER polygons stay in the pinned raw cache and their GEOIDs are referenced from normalized observations. GEOS and shapefile tooling are Python pipeline dependencies only. Phase 3A artifacts are confined to `.hospital-data/phase3a` and never enter the Vite input tree. [Pipeline and workspace](DATA_PIPELINE.md#reproduce-phase-3a)

## Phase 1 decisions

| Decision                                   | Rationale and tradeoffs                                                                                                                                                                                                                                                                                                                                                         |
| ------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| React 19, strict TypeScript 6, Vite 8      | React handles interactive UI state, and Vite outputs a static bundle with relative assets. Next.js static export offers file-based routing and pre-rendering, which this client-only analytical workflow can add later if justified. TypeScript 6 stays within the verified TypeScript ESLint peer range. npm and Node 24 are pinned and the dependency graph is locked.        |
| Tailwind 4 and shared CSS                  | Vite integrates Tailwind for resets and layout utilities. Named CSS classes control application and Leaflet styling, shared colors, focus treatments, and responsive behavior. Inter is bundled locally.                                                                                                                                                                        |
| Leaflet 1.9.4                              | The stable Leaflet line handles static GeoJSON, pointer and keyboard pan/zoom, and DOM markers for a small regional demo. Leaflet is BSD-2-Clause and runs without WebGL. MapLibre GL JS is BSD-3-Clause and offers vector tiles, WebGL rendering, and rich style and layer support. Reassess MapLibre once nationwide feature counts or rendering benchmarks justify a change. |
| Bundled cartographic GeoJSON               | The Census state and county extract provides context. A local layer failure leaves hospital markers and analytical controls available. GeoJSON is inspectable and fits the current data size. Evaluate PMTiles and range-request hosting for large tiled layers.                                                                                                                |
| Validated JSON and browser computation     | Zod validates untrusted payloads at the loading boundary. Domain logic receives typed inputs and returns deterministic results without access to fetch, React, Leaflet, or storage.                                                                                                                                                                                             |
| Vitest, Playwright, GitHub Actions         | Vitest exercises data and analytical modules. Playwright tests the built app under a repository-style subpath and axe checks both simulator states. Actions use read-only checkout permissions, verified SHA pins, and the npm cache.                                                                                                                                           |
| Python for future production preprocessing | Pinned Python environments with geospatial libraries are suitable for repeatable acquisition, geocoding-quality review, spatial joins, and source QA. Phase 1 uses an authored fixture and a one-off reproducible Census boundary conversion. Python adds no runtime or CI dependency in Phase 1.                                                                               |

Compatibility was checked against package registry engines and peers, official [Vite support](https://vite.dev/releases), [Leaflet’s stable release](https://leafletjs.com/download), [Tailwind Vite integration](https://tailwindcss.com/docs/installation/using-vite), [MapLibre documentation](https://maplibre.org/maplibre-gl-js/docs/), and the installed dependency tree. Exact selections are in `package.json` and `package-lock.json`.

## Module boundaries

| Module                     | Ownership                                                                            |
| -------------------------- | ------------------------------------------------------------------------------------ |
| `src/domain/models.ts`     | Facility, population, provenance, scenario, explicit measurement states, and results |
| `src/domain/geography.ts`  | Coordinate validity, kilometers, Haversine distance, nearest eligible facility       |
| `src/domain/simulation.ts` | Baseline and closure assignments, coverage and weighted metrics                      |
| `src/data/`                | Synthetic source, validation, provenance, and asynchronous loading                   |
| `src/app/scenarioState.ts` | Draft form inputs, last applied configuration, default threshold, and reset          |
| `src/map/`                 | Leaflet rendering, geography, controls, symbols, and selection interactions          |
| `src/ui/`                  | Rendering, reporting tables, unit labels, and reference content                      |
| `src/App.tsx`              | Navigation, subpath-safe fragment routes, application shell, and dataset lifecycle   |

The analytical input is a validated facility and population-point dataset. Each simulation performs up to two scans over eligible facilities per population point, taking O(P × F) time for P population points and F facilities. Results are recomputed when an applied scenario changes. Map layer controls and draft inputs leave the applied model fixed. The subpath build is suitable for free static hosting. Public deployment is deferred.

For larger domains, benchmark spatial indexing and caching baseline nearest alternatives first. A Web Worker can move computation off the UI thread when latency warrants it. A precomputed accessibility matrix may help with road networks or repeated scenarios. Its provenance, versioning, coverage, storage size, and refresh strategy would need validation before use.

## Phase 2A pipeline boundary

The offline-facing Python 3.14.11 pipeline processes public federal CSVs outside the application. Python's standard library covers decoding, CSV structure, archive-free ingestion, checksums, and reports. The Care Compare HTTPS download uses the existing Node runtime for client compatibility. Ruff is a hash-pinned development tool and the only Python package installed by CI.

| Module                                        | Ownership                                                                                   |
| --------------------------------------------- | ------------------------------------------------------------------------------------------- |
| `data_pipeline/sources.json` and `sources.py` | Release pins, source terms, verification, acquisition, and download receipts                |
| `data_pipeline/records.py`                    | Typed and versioned observation model, input normalization, and output invariants           |
| `data_pipeline/inventory.py`                  | Texas selection, exact-identifier comparison, unresolved evidence, and data quality metrics |
| `data_pipeline/output.py` and `__main__.py`   | Requests, ignored workspaces, and deterministic, content-addressed snapshots                |

The clinical and browser models continue using the Phase 1 synthetic dataset. Tailwind scans the application source directory, keeping pipeline code and research documentation outside CSS generation. Future integration will consume a separate reviewed release after site identity, licensing, and geographic quality are validated. See [data pipeline](DATA_PIPELINE.md).

## Phase 2B campus pipeline boundary

The independent `data_pipeline.phase2b` CLI reads the verified Phase 2A snapshot and pinned supplemental inputs. `sources.py` handles immutable input verification, `model.py` and `reconcile.py` group dated observations, `geocode.py` assembles batches and verifies receipts, `geography.py` validates points, `pilot.py` selects and measures the sample, and `services.py` evaluates service and publication evidence. `__main__.py` composes these steps into local content-addressed outputs. Node's built-in `fetch` handles HTTPS acquisition and Census form submission. No runtime packages, browser globals or database are needed for this pipeline. [Reproduction and output paths](DATA_PIPELINE.md#reproduce-phase-2b)

Geocoding, eligibility, and publication are distinct boundaries. Local map review can use a corroborated address estimate, accessibility requires independently supported coordinates, and a future federal-only public export also requires allowed provenance and verified operation. The browser and model code continue to consume the synthetic inventory. [Geographic QA](GEOCODING.md) · [Eligibility](SERVICE_ELIGIBILITY.md)

## Phase 2B.1 directory and recovery boundary

`data_pipeline.phase2b1.directory` reads the verified federal source CSVs directly. Source-derived fields and their evidence can be recomputed for an exact audit of a candidate export. `locations.py` reads archived HIFLD data through the standard-library SQLite GeoPackage reader and parses a separately licensed Texas OSM extract. The optional pinned Osmium toolchain is only used to create that local extract. `pilot.py` and `usgs.py` handle held-out evaluation and a separate supplemental comparison. `readiness.py` holds the gates for located records, campuses and services. All outputs stay local while the application remains on the synthetic inputs. [Reproduction](DATA_PIPELINE.md#reproduce-phase-2b1)

## Phase 2C provider route

`data_pipeline.phase2c.publish` verifies the Phase 2B.1 directory against the exact CMS bytes and produces a compact Level 1 artifact plus its SHA-256 release manifest. The Vite build accepts one approved provider asset and validates it offline. `src/provider/` owns the independent schema, browser loading, query, provenance, comparison and export logic. React loads this route and its data on demand. Separate entry points load the fictional simulation input only for the synthetic views. [Release workflow](DATA_PIPELINE.md#reproduce-the-phase-2c-static-release) · [Explorer behavior](PROVIDER_EXPLORER.md)
