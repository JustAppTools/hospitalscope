# Architecture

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
