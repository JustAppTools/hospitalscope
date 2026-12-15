# HospitalScope

**Hospital Access & Resilience Intelligence**

HospitalScope is a free, open-source geospatial platform for exploring how changes in healthcare infrastructure could affect geographic access. Hospital administrators, policymakers, public health researchers, emergency preparedness teams, and students often need specialized GIS skills and extensive data preparation to answer these questions. HospitalScope aims to make the underlying workflows reproducible and easier to use.

## Phase 1 · Texas prototype

- Explore 15 fictional hospitals on an interactive Texas map. Search by name or region and filter by classification or availability.
- Close one available facility in a hypothetical scenario. Compare baseline and scenario distances, threshold counts, coverage, and geographic assignments for 32 fictional population locations.
- Inspect facility details, toggle assignment lines, review the comparison tables, reset the scenario, and read the source and methodology disclosures.
- Use the application in a browser with a keyboard or at narrow viewport widths. Geographic context, fonts, fixtures, and computations are provided by the static application.

Synthetic records describe a fictional network. Calculated distances are spherical straight-line distances. The model provides no travel times, clinical recommendations, utilization predictions, capacity estimates, or empirical estimates of access. It has yet to be externally validated. See [methodology](docs/METHODOLOGY.md) and [limitations](docs/LIMITATIONS.md).

## Phase 2A · Public hospital data pipeline

The local pipeline acquires, verifies, and normalizes two pinned CMS releases. It produces a preliminary Texas provider inventory, compares exact provider identifiers across the federal files, and reports excluded and unresolved records. The observed provider records stay in an ignored local workspace, while the browser continues to use the fictional demonstration.

Install Python **3.14.11** alongside the pinned Node.js runtime, then run:

```sh
python -m data_pipeline run
```

See the [pipeline guide](docs/DATA_PIPELINE.md) for offline reproduction and tests.

## Phase 2B · Texas campus reconciliation

The local pipeline links dated federal provider evidence, state licenses, candidate addresses and corroborated campus identities. It ran a 49-address Census pilot with 42 matches and 23 complete spatial screen passes. The pilot fell short of its expansion criteria. Nine campus identities have local address-level support, and the public observed export is empty. [Results](docs/DATA_QUALITY.md#phase-2b-results) · [Reproduction](docs/DATA_PIPELINE.md#reproduce-phase-2b) · [Roadmap](docs/ROADMAP.md)

## Phase 2B.1 · Provider directory and geographic recovery

The local build now produces a candidate directory of 2,070 publishable CMS provider observations with field-level provenance. A held-out pilot evaluated Census, OpenStreetMap and archived HIFLD data, with USGS centroids as a supplemental check. The location and service gates remain closed. The browser application continues to render its synthetic demonstration. [Publication levels](docs/PUBLICATION_READINESS.md) · [Geographic recovery](docs/GEOGRAPHIC_RECOVERY.md)

## Phase 2C · Texas Provider Explorer

Open **Texas Provider Explorer** to browse 2,070 dated CMS observations across 1,602 distinct identifiers. Search, combine filters, compare source records, inspect field-level provenance, or export CSV and JSON. The synthetic map and simulator remain under **Synthetic demo**. [Explorer guide](docs/PROVIDER_EXPLORER.md) · [Static release reproduction](docs/DATA_PIPELINE.md#reproduce-the-phase-2c-static-release)

## Phase 3A · Texas population data infrastructure

The local Census pipeline pins the 2020 Texas redistricting counts, 2020–2024 ACS estimates and uncertainty, and matching TIGER/Line geography. It produces reproducible population snapshots and candidate block weights for research. The static application continues to show the CMS Provider Explorer and synthetic workspace. [Population data](docs/POPULATION_DATA.md) · [Reproduction](docs/DATA_PIPELINE.md#reproduce-phase-3a)

## Phase 3B · Community Population Explorer

Browse all 254 Texas counties, open county-partitioned census tract maps and profiles, and compare ACS estimates with uncertainty. Export source-attributed profiles and filtered indicators for research. [Explorer guide](docs/COMMUNITY_POPULATION_EXPLORER.md) · [Publication reproduction](docs/POPULATION_PUBLICATION.md)

## Phase 3C · Regional proximity research

The offline engine and bounded Wichita–Clay study document geographic distance, coverage and sensitivity. The observed facility network has insufficient independent premises and service evidence for publication. [Regional results](docs/REGIONAL_RESEARCH_PILOT.md) · [Evidence needed to resume](docs/GEOGRAPHIC_EVIDENCE_PLAN.md)

## Phase 5A · Hospital financial and operational data

The local cost-report pipeline verifies five CMS editions and processes Texas provider reports with their actual fiscal periods, source definitions, validated financial and operational measures, and field provenance. It also checks selected values against the separately released HCRIS archive. Candidate publication files are measured locally for a future Financial and Operational Explorer. [Financial data and findings](docs/HOSPITAL_FINANCIAL_DATA.md) · [Reproduction](docs/DATA_PIPELINE.md#reproduce-phase-5a)

## Phase 5B · Hospital Financial and Operational Explorer

Browse all 2,903 approved Texas CMS cost reports across 620 reporting CCNs from the 2020–2024 cohorts. Inspect actual fiscal periods, source values and formulas for 52 reported and eight derived indicators. Apply descriptive peer filters, compare up to three report observations, or download documented CSV and JSON. The financial workspace uses separate static assets and preserves each source's dated evidence. [Explorer guide](docs/FINANCIAL_OPERATIONAL_EXPLORER.md) · [Publication and reproduction](docs/FINANCIAL_PUBLICATION.md) · [Comparison rules](docs/REPORT_COMPARISON.md)

## Phase 5C · Historical financial intelligence

Use **Historical analysis** to inspect actual fiscal histories, compare supported report pairs, view monetary amounts in nominal or 2024 dollars, and examine balanced and unbalanced reporting panels. **Peer benchmarks** compares a selected observation with a documented descriptive group. The application now uses a horizontal research header and an expanded Population atlas. [Historical Explorer](docs/HISTORICAL_FINANCIAL_ANALYSIS.md) · [Design and screenshots](docs/VISUAL_IDENTITY.md) · [Windows reproduction](docs/HISTORICAL_FINANCIAL_PUBLICATION.md#windows-reproduction)

## Phase 6 · Community Reports

Open **Community Reports** from the Population Explorer or **Research & Methods**. Assemble a Texas study area, compare Census indicators with uncertainty, and generate reproducible reports. The workspace provides CSV, JSON, local configurations and browser printing. An optional CHNA template supports quantitative research and planning. Explicitly selected CMS records retain separate institutional scopes and periods. [Community reporting guide and cases](docs/COMMUNITY_HEALTH_REPORTING.md) · [Report Builder](docs/REPORT_BUILDER.md) · [Frozen protocol](docs/PHASE_6_PROTOCOL.md)

## Phase 7A · Cross-state research pilot

Use the state selector in the research header to explore Texas, Oklahoma and Louisiana. Provider, Population and Financial and Operational Explorers use the selected state's releases. Historical analysis uses its documented reporting cohorts. Peer Benchmarks can explicitly pool the pilot states. Community Reports can combine compatible geographies across state lines. Existing Texas bookmarks and archived configurations retain their original sources.

[State coverage and reproducibility](docs/STATE_PUBLICATION.md) · [Verification cases and screenshots](docs/CROSS_STATE_VALIDATION.md) · [Performance](docs/LOW_BANDWIDTH_PERFORMANCE.md)

## Run locally

Use Git, Node.js **24.15.0**, and npm **11.12.1**, the versions used for the initial lockfile and checks. The Phase 1 development and build commands require no Python installation, secrets, service accounts, or API keys.

```sh
npm ci
npm run dev
```

Open the URL Vite prints. The default entry is Impact Simulator. Use the research header to switch views.

## Test and build

```sh
npm run format:check
npm run lint
npm run typecheck
npm run test:unit
npm run test:integration
npm run build
npx playwright install chromium
npm run test:browser
npm audit --omit=dev --audit-level=moderate
npm audit --audit-level=moderate
```

Use `npx playwright install --with-deps chromium` when Linux system browser dependencies are needed. Browser tests use the existing production build. Run `npm run preview` to inspect it locally. The static files are in `dist/`. Run `npm test` to execute the unit and integration suites together.

## Architecture and contributions

The static application is built with React, strict TypeScript, Vite, and Tailwind CSS. Leaflet displays bundled Census boundary GeoJSON and synthetic points. Dataset validation and provenance sit between the fixtures and an independently tested geographic and simulation engine. There is no server-side application, database, registration, tracking, or external basemap dependency. See [architecture](docs/ARCHITECTURE.md), [data sources](docs/DATA_SOURCES.md), and the [data dictionary](docs/DATA_DICTIONARY.md).

See [Contributing](CONTRIBUTING.md) for the development workflow and [Security](SECURITY.md) for vulnerability reporting. Code and synthetic fixtures are available under the [MIT license](LICENSE). Census-derived boundary files have their own provenance and source attribution.
