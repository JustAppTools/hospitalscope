# Phase 1 methodology

## Phase 7A cross-state research

The prospective pilot protocol specifies Census vintages, universes, allowed geographic memberships, financial eligibility and verification cases. State-to-state and cross-border study areas preserve Census periods, sum the source components for ratios and retain their uncertainty rules. Peer benchmarks use the same eligible fiscal and reporting definition in each included state. [Frozen protocol](PHASE_7A_PROTOCOL.md) · [Independent verification](CROSS_STATE_VALIDATION.md)

## Community reporting

Prespecified Census comparisons preserve source period, vintage, universe, 90% margin and unavailable states. Custom areas require nonoverlapping members, complete source counts and ratio-of-sums weighting. All geographic differences are descriptive. [Geographic aggregation](GEOGRAPHIC_AGGREGATION.md) · [Health equity methodology](HEALTH_EQUITY_METHODOLOGY.md)

## Phase 5C historical finance

Compare actual consecutive fiscal intervals only when the structural screen passes. Preserve documented enrollment transactions as separate evidence and withhold affected changes. Report balanced and unbalanced panel denominators and descriptive peer membership. CPI-U conversion uses fiscal day weights for monetary flows and the close-month index for balance-sheet stocks. [Frozen protocol](PHASE_5C_PROTOCOL.md)

## Historical financial and operating observations

Phase 5B presents dated CMS cost-report observations and explicitly selected descriptive comparisons. The source facility class, ownership or control, fiscal dates and original worksheet definitions travel with each observation. Summary percentiles are weighted by report and conditional on annual-length eligibility and indicator availability. The application preserves nominal amounts, separate missing states and unreconciled anomalies. [Comparison methodology](REPORT_COMPARISON.md)

## Phase 5A finance and utilization

Cost reports retain the fiscal period and reporting entity as supplied. Signed monetary observations use exact decimals and nominal source units. Historical occupancy divides same-scope inpatient days by available bed days. Other derived ratios and worksheet checks preserve denominator and scope constraints. Provider-level reconciliation and structural longitudinal screening run separately. [Fiscal methods](COST_REPORT_METHODOLOGY.md) · [Financial measures](FINANCIAL_INDICATORS.md) · [Operational measures](OPERATIONAL_INDICATORS.md)

## Phase 3C service-specific proximity

The regional protocol independently screens each campus position, provider relationship, operation, service and general-public access. The proximity engine uses spherical geographic distance, Census representative point weights and conservative bounds for campus uncertainty and omitted alternatives. Search geography and inventory completeness are separate. The pilot held regional observed results. [Protocol](REGIONAL_RESEARCH_PILOT.md) · [Analytical methods](OBSERVED_ACCESSIBILITY.md)

## Phase 3B descriptive population analysis

County and tract comparisons use matching ACS periods and statistical universes. Texas comparisons use the Census-published statewide estimate and uncertainty. Mapped classes use fixed Texas quantiles by geographic level, and the profile shows decennial counts separately. No change measure is derived from the two population products. [Explorer and comparison methods](COMMUNITY_POPULATION_EXPLORER.md) · [Display limits](DISPLAY_GEOGRAPHY.md)

## Phase 3A population inputs

The 2020 P1 and P5 source counts use matching 2020 boundaries. The ACS 2020–2024 period estimates use their applicable 2024 TIGER release and retain published uncertainties and statistical universes. Geographic representative points assign historical block weights to validated Census internal points. No hospital observations or synthetic facility coordinates participate in normalization or weighting. [Population methods](POPULATION_GEOGRAPHY.md) · [Statistical uncertainty](STATISTICAL_UNCERTAINTY.md)

## Inputs and assumptions

One fictional weighted point represents each synthetic population location. Hospitals and population points have latitude and longitude in decimal degrees. Only facilities with the explicit `available` status are eligible. Each eligibility decision applies to the network as a whole at every point. A closure removes one available facility, with all other statuses, coordinates, and populations held fixed. Geographic assignment ignores bed counts and clinical service coverage.

## Distance and assignment

The model uses Haversine great-circle distance, an approximation to straight-line surface distance on a spherical Earth. With latitudes φ and longitudes λ in radians, normalize Δλ to the shortest longitude difference. Use `a = sin²(Δφ/2) + cos(φ₁) cos(φ₂) sin²(Δλ/2)` and `d = 2R asin(√a)`, where the argument `a` is clamped to [0, 1] for floating-point stability and `R = 6371.0088 km` is the mean Earth radius. The interface uses international miles with `1 mi = 1.609344 km`. Units and thresholds are evaluated before display rounding.

For each point, compute distances to eligible facilities and find the minimum. Choose the lexicographically smallest facility ID whose distance is within `10⁻⁹ km` of that minimum, and report its calculated distance. This deterministic tolerance handles floating-point ties. A point with no eligible facility has an explicit unassigned result. Missing or invalid coordinates fail validation rather than fabricating an assignment.

## Metrics

For a network, the mean distance is `Σ(pᵢ × dᵢ) / Σpᵢ` over points with a finite distance, where `pᵢ` is the synthetic resident count. A zero denominator yields an unavailable mean. Zero-population points can have assignments and outcomes, with zero contribution to totals and means.

| Measure                             | Definition                                                                                                                                                                                                                                                        |
| ----------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Reachable and unreachable residents | Sum of point populations with and without an eligible assignment. These counts always add up to the network population.                                                                                                                                           |
| Beyond threshold                    | Assigned residents with distance strictly greater than the user-entered threshold. Unassigned residents are reported separately. The default threshold is 50 mi and is illustrative.                                                                              |
| Mean change                         | Scenario mean minus baseline mean, shown only if both means exist and their reachable populations match. Under a single-facility removal this ensures the same positive population is represented. Differences at or below the tie tolerance are treated as zero. |
| Percentage change                   | Mean change divided by a positive baseline mean, multiplied by 100. A zero or unavailable baseline mean yields an unavailable percentage.                                                                                                                         |
| Increased distance                  | Residents whose point remains assigned and whose distance increases by more than the tie tolerance.                                                                                                                                                               |
| Newly without an alternative        | Residents assigned at baseline whose point becomes unassigned after the closure.                                                                                                                                                                                  |
| Affected point                      | A point with greater finite distance, a different tied assignment, or a lost assignment. Already unassigned points remain unchanged.                                                                                                                              |
| Assigned residents per facility     | Sum of resident weights assigned by proximity at baseline or in the hypothetical scenario. It represents modeled geographic assignment.                                                                                                                           |

The UI rounds displayed distances to one decimal place. Dashed map lines connect each population point to its current nearest eligible facility. County boundaries and map labels are visual context.

## Validation and reproduction

Use the versioned fixture in `src/data/synthetic-texas.json`, the configuration and units above, and `npm run test:unit` and `npm run test:integration`. Tests compare independent meridian and equatorial arcs and a spherical cosine result, then verify tie cases, the denominator, assignment totals, and the invariant that removing a candidate cannot improve the true minimum. Browser tests verify that the displayed scenario responds to inputs and resets.

Empirical validation would require a versioned, geocoded facility network, independent routing and historical evidence, and a prespecified comparison of errors and source biases. See [limitations](LIMITATIONS.md) for modeling constraints.

## Phase 2A corpus construction

The standalone data pipeline measures inventory coverage and cross-source agreement. It selects Texas POS category 01 observations, including historical records, and compares records only where a valid normalized CCN is unique in both pinned files. A CCN collision outside Texas can block an exact link. Texas duplicate counts use only Texas observations. Comparison adjusts case and whitespace and compares postal codes at ZIP5. Source values stay independent. Duplicate keys, absent counterparts, and comparable differences are logged for review. Provider counts use provider observations or distinct CCNs as explicitly labeled.

Stage 2A assigns neither campus positions nor simulation eligibility. Data quality is an inventory finding independent of community distance impacts. See [classification](FACILITY_CLASSIFICATION.md), [data quality](DATA_QUALITY.md), and [pipeline reproduction](DATA_PIPELINE.md).

## Phase 2B campus reconciliation and geographic pilot

Maintain repeated CCNs and license associations and their effective dates. Group conservative address keys as candidates and corroborate a physical site through agreement on the address, identifier and location estimates. Reconcile 2026 address and certification evidence with a 2024 locator reference only where stable observed fields agree. The risk-stratified pilot is designed to identify potential address and spatial errors. Raw Census match rate, spatial-screen rate, and disagreement between suitable paired estimates each use their own denominators. Phase 2B calculates only coordinate disagreement and inventory quality. It computes no modeled accessibility from observed records. [Reconciliation](FACILITY_RECONCILIATION.md) · [Geocoding protocol](GEOCODING.md) · [Eligibility](SERVICE_ELIGIBILITY.md) · [Executed quality assessment](DATA_QUALITY.md#phase-2b-results)

## Phase 2B.1 held-out comparison

Freeze sample rules and thresholds before geocoding addresses excluded from the original pilot. Compare the original strict screen with predefined route normalization on the same held-out addresses and measure agreement against separately sourced mapped hospital footprints. Archived imagery locations and USGS centroids supply supplemental disagreement measures with their own denominators. These measurements compare mapped features and provide no survey error estimate. Directory publication relies on reported source fields and verified reuse terms through a separate path. [Recovery protocol and results](GEOGRAPHIC_RECOVERY.md) · [Publication levels](PUBLICATION_READINESS.md)

## Phase 2C directory analytics

Compute tabulations directly from the approved provider observations. Count shared identifiers by the intersection of the source CCN sets. Source, class, ownership and reported city counts describe observations. CMS program status uses POS observations, and emergency reporting completeness uses Care Compare observations. Compare known names and reported address fields after case and spacing normalization, with postal codes compared at ZIP5. Display classifications and ownership side by side without asserting semantic equivalence across source vocabularies. [Explorer methodology](PROVIDER_EXPLORER.md)
