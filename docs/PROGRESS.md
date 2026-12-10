# Progress

Current development phase is **Phase 2A · Public hospital data acquisition and preliminary inventory**. The browser application remains on the Phase 1 synthetic prototype.

## December 8, 2026

- Confirmed the requested workspace and GitHub repository were empty. Initialized Git in `D:\Creation\HospitalScope` on `main` with `JustAppTools/hospitalscope` as `origin`.
- Selected a static React and Vite application with strict TypeScript, Tailwind, and Leaflet. Confirmed Node/npm compatibility and pinned Actions. Bundled Census context with source verification and kept the synthetic analytical dataset separate from display geography.
- Implemented the six application views, delegated map rendering to Leaflet, and integrated the validated synthetic data, nearest-facility model, closure state, reporting, map controls, and reset.
- Added browser, unit, integration, and accessibility checks. During review, corrected a distance reference fixture, definition-list markup and the brand link's accessible name, and a narrow-layout overflow in the results table.
- Enabled private vulnerability reporting and confirmed the repository’s Actions configuration.

## Local verification

- Clean install with Node 24.15.0 and npm 11.12.1. Formatting, ESLint, strict TypeScript, and the Vite production build passed.
- 42 unit tests, 4 integration tests, and 9 Chromium browser tests passed. Browser checks ran against the static build under `/hospitalscope/` and included keyboard selection, pan and zoom, degraded map operation, invalid input, and reset. Axe reported zero WCAG A/AA violations in the baseline and active closure views.
- Reviewed the baseline and applied map in Chromium, used keyboard pan and reset, checked the rendered layout on desktop and mobile, and confirmed no page-wide horizontal scrolling at 320, 390, or 768 CSS pixels.
- The default Bluebonnet Crossing Hospital scenario moved weighted mean distance from 48.2 mi to 55.5 mi and increased finite distance for 56,300 synthetic residents. All 342,500 residents retained an eligible facility somewhere in the modeled network.
- npm reported zero known vulnerabilities in both the production-only audit and the complete locked tree. The optional Census conversion tool is outside that tree and has a separately documented transitive warning.
- The [initial GitHub quality workflow](https://github.com/JustAppTools/hospitalscope/actions/runs/48206877359) passed. The initial Dependabot npm update attempted an unsupported TypeScript major update. The update rules now follow the verified TypeScript ESLint peer range and the Node 24 runtime. See [GitHub Actions](https://github.com/JustAppTools/hospitalscope/actions) for follow-up runs.

## December 8, 2026 · Phase 2A

- Fetched `origin/main` and confirmed the documented Phase 1 baseline at `f67809e33781743d1398d1427b3c106e28513c78`. Reviewed three open Dependabot Action update proposals. Created `feat/phase-2a-hospital-data-pipeline`.
- Executed the baseline suite before implementing the pipeline. All 42 unit, 4 integration, and 9 Chromium tests passed, as did formatting, linting, TypeScript, and the production build.
- Pinned and verified the Q3 2026 CMS POS and November 12, 2026 Care Compare CSVs and their referenced dictionaries. Generated 1,600 Texas POS provider observations and 468 exact CCN links locally. Eighty-three matches contained at least one comparable difference, including 24 address differences flagged for identity review. All normalized observations lack input coordinates. [Quality report](DATA_QUALITY.md)
- Verified the existence and structure of the HHSC directory workbook and inspected the DSHS survey inventory listing. The HHSC workbook has repeated license numbers and CCNs with unresolved campus identity. State records and row-level federal data stay outside the repository and the browser application. [Data sources and terms](DATA_SOURCES.md)
- Added a Python pipeline with no runtime packages, a digest-pinned Python 3.14.11 CI job, and fixture-based unit and integration coverage. The application code and synthetic fixtures remain on the Phase 1 architecture. [Pipeline guide](DATA_PIPELINE.md)
- Local Python verification passed 21 tests, Ruff linting, and formatting. Two separately acquired federal inputs and an offline rebuild led to the same snapshot hash, `d2f559a4bcfc35b71e1b61cedec1127fca83e426e0aa73d244d766aebb99076a`. Production and full npm audits reported zero vulnerabilities, and PyPI and OSV returned no Ruff advisory records.

## December 9, 2026 · Phase 2A review

- [PR #5](https://github.com/JustAppTools/hospitalscope/pull/5) was open with passing checks and no review comments when review began. Phase 2B implementation depends on Phase 2A reaching `main`.
- Fixed two regressions on the Phase 2A branch. Failed receipt writes now leave the raw cache available for a clean retry. National CCN collisions continue to block exact matches, while Texas duplicate counts use only Texas observations.
- Independently verified the pinned CSV hashes, 1,600 Texas POS observations, 468 unique exact CCN links, all POS subtype totals, and the 663 active codes, 936 termination codes, and one conflicting code/date. Rebuilt the same `d2f559a4bcfc35b71e1b61cedec1127fca83e426e0aa73d244d766aebb99076a` snapshot.
- Passed 23 Python tests, 42 application unit tests, 4 integration tests, and 9 Chromium tests. Ruff, Prettier, ESLint, strict TypeScript, and the production build passed. Both npm audits reported zero known vulnerabilities, and PyPI and OSV returned zero Ruff advisories.

## Phase 2B implementation plan

1. **Confirm integration and source terms.** Fetch `main`, confirm it contains Phase 2A, and create `feat/phase-2b-facility-reconciliation-geocoding` from the integrated revision. Verify the HHSC workbook pin, authoritative rules on multiple locations, and permissions for transformed publication. Keep HHSC-derived records local pending clarification and check publication eligibility against the provenance of each row. [HHSC licensing](https://www.hhs.texas.gov/providers/health-care-facilities-regulation/hospitals-general-hospitals) · [HHSC reuse terms](https://www.hhs.texas.gov/policies-practices-privacy)
2. **Reconcile dated evidence.** Model providers, licenses, campuses, observations, services, and historical events independently. Keep a decision ledger and issue persistent campus IDs only after corroborating the physical site. Begin with the 24 address-related identities, 58 address flags, and two unmatched Texas Care Compare observations. Preserve all 1,600 POS records. Interpret the 936 termination codes as program evidence and verify any claimed closure, relocation, or conversion independently.
3. **Pilot geocoding and geographic validation.** Freeze a stratified sample and acceptance criteria before sending verified public facility addresses. Include urban, rural, critical access, specialty, multicampus, address-conflict, and border cases. Evaluate the Census ACS2026 benchmark (8) and vintage (826), capture each request and response for offline replay, and label street interpolation explicitly. Use versioned full-resolution TIGER/Line state and county boundaries, and independently sourced campus references where available. Report match and unmatched rates, median and higher-percentile disagreement with explicit denominators, and review county mismatches, repeated coordinates, and border outliers. [Census API](https://geocoding.geo.census.gov/geocoder/Geocoding_Services_API.html) · [Benchmark and vintage metadata](https://geocoding.geo.census.gov/geocoder/vintages?benchmark=8) · [TIGER/Line](https://www.census.gov/geographies/mapping-files/time-series/geo/tiger-line-file.html)
4. **Set service and publication gates.** Evaluate general acute inpatient and emergency eligibility separately against dated operational and service evidence. Expand only classes and locations supported by the pilot. Save versions of the candidate inventory, unresolved evidence, historical observations, and quality reports locally. Phase 2C should begin with a filtered Explorer export containing eligible publication fields, provenance, coordinate confidence, and coverage gaps. The synthetic simulator uses its existing separate inputs. [Roadmap](ROADMAP.md)
