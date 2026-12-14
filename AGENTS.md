# HospitalScope repository instructions

## Before substantial work

Inspect the repository state, active branch, and remote. Read [progress](docs/PROGRESS.md), [roadmap](docs/ROADMAP.md), and the relevant [architecture](docs/ARCHITECTURE.md), [methodology](docs/METHODOLOGY.md), and [data documentation](docs/DATA_SOURCES.md) before choosing work. Confirm the project root is HospitalScope and keep other projects untouched. Resume from the last verified checkpoint.

## Engineering workflow

- Keep the application static-first. Keep domain and simulation code independent of React, Leaflet, and browser APIs. Separate ingestion, validation, units, provenance, reporting, visualization, and UI state.
- Use strict TypeScript and the pinned Node and npm versions. Keep the lockfile synchronized. Prefer deterministic processing, local fixtures, and reproducible static builds.
- Keep hospital and population data engineering under `data_pipeline/` and work with pinned Python. Preserve synthetic-only pipeline fixtures for routine CI. Store raw source files, retrieval receipts, and normalized outputs in the ignored data workspace.
- Maintain accessible keyboard entry points, semantic forms, visible focus, responsive layouts, and geographic symbols distinguishable by shape. Keep maps backed by an accessible list or table.
- Validate inputs at the ingestion boundary. Preserve explicit units and reject invalid required values with actionable messages. Preserve true zero, unknown, unavailable, and absent provenance.
- Run formatting, linting, type checks, unit and integration tests, production build, browser checks, and production and full dependency audits before committing substantial changes. Use targeted behavior and invariant tests when changing calculations, eligibility, data validation, or workflows.
- Update progress with completed work, observed test results, decisions, blockers, and next steps. Update methodology, limitations, source notes, architecture, and data dictionary when affected. Record a verification claim only after executing the relevant check.

## Scientific integrity, privacy, and licensing

- Label observed records, synthetic fixtures, derived measures, assumptions, hypothetical results, and unavailable information. Describe geographic assignment as a model of distance. Clinical appropriateness, patient behavior, real demand, and causal inference require evidence and separate validation.
- Distinguish licensed, staffed, available, and occupied beds. Preserve source-specific definitions and reporting periods. Document missingness, comparison denominators, uncertainty, and any suppression or imputation.
- Require source organization, title, URL, version, retrieval date, reporting period, coverage, resolution, redistribution permission, processing steps, quality considerations, known limitations, missing handling, and update cadence for production inputs.
- Refresh a source only after inspecting its actual files, checksum, scope and dictionary. Record release dates and terms in the [federal source lock](data_pipeline/sources.json), [campus source lock](data_pipeline/phase2b/pins.json), [pipeline guide](docs/DATA_PIPELINE.md), and [source assessment](docs/DATA_SOURCES.md). Preserve the Phase 2A baseline and the Phase 2B offline cache. Keep federal provider IDs, state license IDs, and corroborated campus identities distinct. Keep the observed candidate inventory and restricted derivatives out of the repository and application. Phase 2C requires independent evidence and an approved public release.
- Build the [provider directory](docs/PUBLICATION_READINESS.md) directly from the CMS releases with field-level provenance. Retain Phase 2B.1 geographic inputs and derived ODbL and state-dependent records in the ignored workspace. Freeze a new protocol before testing location methods and keep each evidence level distinct from service modeling.
- Regenerate the Phase 2C Level 1 artifact only through the [pinned CMS publication workflow](docs/DATA_PIPELINE.md#reproduce-the-phase-2c-static-release). Review the artifact, manifest and field restrictions together. Keep the provider route separate from synthetic model inputs and preserve the existing campus, geographic and service evidence gates.
- Regenerate Phase 3A locally using the [pinned Census workflow](docs/DATA_PIPELINE.md#reproduce-phase-3a). Tie GEOIDs to their vintages, preserve Census statistical universes and ACS uncertainty, and keep decennial block weights independent of the hospital network. Phase 3B requires an approved projection and its own display geography QA.
- Publish the Community Population Explorer only through the [Census release workflow](docs/POPULATION_PUBLICATION.md). Validate the snapshot, source allowlist, data and display assets together. Preserve the 2020 count and ACS period estimate as separate observations and retain the accessible geographic list.
- Build financial snapshots through the [pinned CMS cost-report workflow](docs/DATA_PIPELINE.md#reproduce-phase-5a) and publish financial assets only through the [Phase 5B release workflow](docs/FINANCIAL_PUBLICATION.md). Preserve CCN and report numbers as text, actual fiscal periods, competing records and field provenance. Keep monetary values exact and nominal, preserve worksheet scopes, and distinguish reported values from ratios. Keep campus geography, raw HCRIS evidence and local audit artifacts outside public finance assets.
- Reproduce historical overlays through the [Phase 5C publisher](docs/HISTORICAL_FINANCIAL_PUBLICATION.md) and preserve the underlying Phase 5B manifest and the [frozen protocol](docs/PHASE_5C_PROTOCOL.md). Treat structural and independently supported continuity as separate evidence levels. Keep transaction counterpart identifiers and local HCRIS evidence outside the browser. Follow the [design system](docs/DESIGN_SYSTEM.md) for navigation, data tables, maps, charts and source disclosures.
- Exclude patient records, PHI, private employer data, proprietary data without permission, credentials, hidden tracking, and secret-dependent tests. Keep CI least privilege. Audit production and development dependencies and review fixes before applying them.
- Keep use free and the project MIT-licensed. Keep research defensible. Consider free static hosting only when deployment is authorized.

## Git

The canonical repository is `https://github.com/JustAppTools/hospitalscope.git` and the integration branch is `main`. Review the full staged diff and sensitive-information check before creating logical commits. Push when authorized, verify Actions and remote files, and preserve remote history and protections.
