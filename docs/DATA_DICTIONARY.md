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

## Phase 2A preliminary provider observations

`inventory.json` contains a versioned envelope, provider-observation records, and the intended Texas geography. This schema is independent of the synthetic fixture. See [typed schema](../data_pipeline/records.py).

| Field                                                                                | Meaning                                                                                                                                                                                             |
| ------------------------------------------------------------------------------------ | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `record_id`                                                                          | Source ID, pinned CSV SHA-256, and one-based data record ordinal. Stable for the original bytes, including rows with missing or duplicate keys.                                                     |
| `provider_key`, `ccn`                                                                | A source-namespaced key and six-character CMS Certification Number, stored as strings. The provider key may recur when distinct source observations share a CCN.                                    |
| `facility_id`, `state_license_id`, `licensure_status`                                | Reserved for validated campus and licensing data. The federal run publishes no verified values for these fields.                                                                                    |
| `name`, `alternative_names`, `address`                                               | POS display fields and reserved future alternate names. Address keeps street, locality, state, postal code, and available Texas county FIPS. The reported physical address needs campus validation. |
| `classification`, `ownership`, `program_participation`                               | Source-specific normalized categories. Raw POS subtype, ownership, and participation codes remain in `source.original`.                                                                             |
| `certification_status`, `initial_certification_survey_date`, `status_effective_date` | Status inferred from the reported POS termination code, source survey date, and reported termination date where applicable. Dates are emitted in ISO format.                                        |
| `emergency_services`                                                                 | If available, a reported Care Compare boolean with an unverified state for applicability to the POS observation.                                                                                    |
| `coordinates`                                                                        | Latitude and longitude in decimal degrees for future declared WGS84 sources, with source and precision. Both are missing in the current files.                                                      |
| `reporting_period`, `source`, `cross_check`                                          | Verified source period when supplied, a source-reference tuple and original selected values, and independent Care Compare evidence with differences.                                                |
| `identity_status`, `simulation_eligibility`, `flags`                                 | Provisional provider or unresolved identity, unassessed simulation eligibility, and review reasons.                                                                                                 |

Every optional normalized value has a state and a value. `known` has a usable normalized value, `missing` indicates an absent value or field, `unknown` includes explicit unknown tokens and unrecognized codes, `not_applicable` marks inapplicable values, `conflicting` preserves incompatible evidence through the source observations, and `unverified` can carry a value that needs further checks. JSON `null` leaves a value unset. Boolean false and string zero remain explicit values when provided.
