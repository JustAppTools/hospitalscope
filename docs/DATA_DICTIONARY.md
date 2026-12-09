# Data dictionary

The Phase 1 fixture is one strict JSON object. Facility and population IDs are lowercase stable strings, unique within their corresponding record array.

| Record and field                                      | Meaning and unit                                                                                                                          |
| ----------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------- |
| `metadata.id`, `version`                              | Stable dataset key and human-readable release version                                                                                     |
| `metadata.source`                                     | Originating organization, dataset name, and HTTP(S) source link                                                                           |
| `metadata.retrievedOn`, `reportingPeriod`             | ISO calendar date and inclusive date range when applicable. `null` indicates an inapplicable or unspecified source date for this fixture. |
| `metadata.geographicCoverage`, `geographicResolution` | Coverage description and spatial granularity                                                                                              |
| `metadata.license`, `classification`, `limitations`   | Source terms, synthetic or observed classification, and caveats                                                                           |
| `facility.id`, `name`, `area`                         | Stable local key, fictional hospital label, and region descriptor                                                                         |
| `facility.classification`                             | `acute-care`, `critical-access`, or `specialty` as a synthetic category                                                                   |
| `facility.status`                                     | `available`, `unavailable`, or `unknown` in the demonstration baseline                                                                    |
| `facility.licensedBeds`                               | `known` and nonnegative integer count, `unknown` where the value is unspecified, or `unavailable` where the measurement is unavailable    |
| `populationUnit.id`, `name`                           | Stable local key and fictional location label                                                                                             |
| `populationUnit.population`                           | Nonnegative integer synthetic resident weight. Zero is valid.                                                                             |
| `coordinates.latitude`, `coordinates.longitude`       | Finite decimal degrees, within ±90° and ±180°, respectively                                                                               |
| `config.scenario`, `thresholdKm`                      | Baseline or one facility closure, and a finite nonnegative threshold in kilometers                                                        |
| `result.impacts`, `facilityPopulations`               | Point-level assignment outcomes and aggregate geographic-assignment counts                                                                |
| `weightedMeanKm`, `changeKm`, `changePercent`         | Derived kilometers or percentage. `null` represents an undefined measurement, separately from true zero.                                  |

GeoJSON coordinates use longitude then latitude in WGS84. Boundary features use Census `NAME` with state `STATEFP` or county `GEOID`. They are used for display and never contribute residents, facility status, or distance inputs.
