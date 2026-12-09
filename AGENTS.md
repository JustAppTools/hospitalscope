# HospitalScope repository instructions

## Before substantial work

Inspect the repository state, active branch, and remote. Read [progress](docs/PROGRESS.md), [roadmap](docs/ROADMAP.md), and the relevant [architecture](docs/ARCHITECTURE.md), [methodology](docs/METHODOLOGY.md), and [data documentation](docs/DATA_SOURCES.md) before choosing work. Confirm the project root is HospitalScope and keep other projects untouched. Resume from the last verified checkpoint.

## Engineering workflow

- Keep the application static-first. Keep domain and simulation code independent of React, Leaflet, and browser APIs. Separate ingestion, validation, units, provenance, reporting, visualization, and UI state.
- Use strict TypeScript and the pinned Node and npm versions. Keep the lockfile synchronized. Prefer deterministic processing, local fixtures, and reproducible static builds.
- Maintain accessible keyboard entry points, semantic forms, visible focus, responsive layouts, and geographic symbols distinguishable by shape. Keep maps backed by an accessible list or table.
- Validate inputs at the ingestion boundary. Preserve explicit units and reject invalid required values with actionable messages. Preserve true zero, unknown, unavailable, and absent provenance.
- Run formatting, linting, type checks, unit and integration tests, production build, browser checks, and production and full dependency audits before committing substantial changes. Use targeted behavior and invariant tests when changing calculations, eligibility, data validation, or workflows.
- Update progress with completed work, observed test results, decisions, blockers, and next steps. Update methodology, limitations, source notes, architecture, and data dictionary when affected. Record a verification claim only after executing the relevant check.

## Scientific integrity, privacy, and licensing

- Label observed records, synthetic fixtures, derived measures, assumptions, hypothetical results, and unavailable information. Describe geographic assignment as a model of distance. Clinical appropriateness, patient behavior, real demand, and causal inference require evidence and separate validation.
- Distinguish licensed, staffed, available, and occupied beds. Preserve source-specific definitions and reporting periods. Document missingness, comparison denominators, uncertainty, and any suppression or imputation.
- Require source organization, title, URL, version, retrieval date, reporting period, coverage, resolution, redistribution permission, processing steps, quality considerations, known limitations, missing handling, and update cadence for production inputs.
- Exclude patient records, PHI, private employer data, proprietary data without permission, credentials, hidden tracking, and secret-dependent tests. Keep CI least privilege. Audit production and development dependencies and review fixes before applying them.
- Keep use free and the project MIT-licensed. Keep research defensible. Consider free static hosting only when deployment is authorized.

## Git

The canonical repository is `https://github.com/JustAppTools/hospitalscope.git` and the integration branch is `main`. Review the full staged diff and sensitive-information check before creating logical commits. Push when authorized, verify Actions and remote files, and preserve remote history and protections.
