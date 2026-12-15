# Limitations

## Cross-state pilot

The release covers Texas, Oklahoma and Louisiana. It describes Census geographies and eligible public CMS observations within those states. State and county membership identifies reporting geography. Established campus location, available clinical service, patient travel and empirical access require independent evidence. Financial comparisons are descriptive and remain conditional on their dated cohorts and eligibility rules. The national sizes are projections, and the constrained mobile first-tract preview and warm-update targets remain open. [Validation](CROSS_STATE_VALIDATION.md) · [Performance](LOW_BANDWIDTH_PERFORMANCE.md) · [Evidence dependencies](GEOGRAPHIC_EVIDENCE_PLAN.md)

## Community reports

Published Census aggregates do not establish individual outcomes, disease prevalence, service use, hospital coverage, causality or institutional CHNA compliance. Custom ACS uncertainty uses a documented covariance approximation. Controlled margins and combined medians can remain unavailable. The geographic and service gates remain in force for CMS evidence. [Community reporting methodology](HEALTH_EQUITY_METHODOLOGY.md) · [CHNA scope](CHNA_RESEARCH_SUPPORT.md)

## Phase 5C continuity and peer scope

Structural eligibility supports descriptive comparison of dated public reports. Reporting-entity continuity remains unresolved in the absence of independent positive evidence. CMS transactions have enrollment and publication limits. HCRIS alternate reports lack complete revision chronology. CPI-U measures general purchasing power, and peer positions describe the selected filing sample. Geographic attribution, risk adjustment, causal conclusions and closure prediction require additional research evidence. [Historical limits](REPORTING_ENTITY_CONTINUITY.md) · [Peer sensitivity](PEER_BENCHMARKING.md)

## Financial and Operational Explorer

CMS cost reports are historical administrative filings, with gaps, changing reporting scopes, and limited information on submission status and revisions. CCNs support exact links between federal releases. Establishing a campus, current staffed capacity, occupancy or operational continuity requires separate evidence. Report-level distributions describe the chosen reports and retain nominal amounts. Risk adjustment, real-dollar trends, causal interpretation and current service assessments require independent methods and evidence. [Comparison rules](REPORT_COMPARISON.md)

## Phase 5A financial reporting

The CMS extract describes administrative reporting entities and may include multiple campuses and subproviders. Blank values, revisions, fiscal periods and accounting scope can affect comparability. The raw HCRIS status and date evidence came from a separate release and does not establish a complete revision history. Dollar amounts are nominal. The historical operational ratios cannot establish live capacity, and the recorded financial measures do not predict distress or closure. [Research limits and comparison policy](FINANCIAL_COMPARABILITY.md)

## Phase 3C observed network

Provider records, HRSA points and administrative notices supplied geographic and operating leads. Coordinate generation and accuracy, independent premises corroboration, reuse terms and network coverage were insufficient to publish either service. The verified 2020 weights and a future 2026 service network would describe a mixed-period model. The sensitivity and removal benchmarks use fictional data. [Regional findings](FACILITY_NETWORK_VALIDATION.md)

## Community Population Explorer

The ACS describes population characteristics for a five-year period. Observed differences reflect sampling uncertainty and can also reflect differences in geography or source coverage. Simplified outlines support visual interpretation and selection. Provider observations, facility service eligibility, and aggregate demographics require separate evidence before modeling observed access. [Explorer guide](COMMUNITY_POPULATION_EXPLORER.md)

## Census population research

Decennial counts are dated and subject to disclosure avoidance. ACS estimates describe a multi-year period with sampling and nonsampling error, table-specific coverage, and source annotations. Cross-vintage area overlap cannot by itself allocate population. Internal points approximate geographic units and do not locate individual residents. The population snapshot carries no independently validated hospital network or usage evidence. [Census sources](POPULATION_DATA.md) · [Quality findings](DATA_QUALITY.md#phase-3a-population-results)

- Hospital and population records are fictional. Coordinates are illustrative. The sample provides no estimate of Texas facility coverage, population totals, or access.
- Great-circle distances omit road topology, physical barriers, mode of transportation, traffic, travel times, and emergency response conditions. Map lines show modeled point-to-facility proximity.
- Each population location uses a single point. Large or geographically dispersed communities can have substantial within-area variation. Results may change with the representation of population and data extent.
- The model treats available facilities as eligible regardless of service line, patient needs, hospital capacity, insurance, referral patterns, or facility preferences. Licensed beds are displayed only as a synthetic descriptive field.
- The demonstration network has a Texas boundary. Facilities across state or national borders may be essential for real-world studies.
- Reachability means that an eligible simulated facility exists somewhere in the network. An infinite or missing distance is handled explicitly as an unassigned result. Means describe reachable residents, and coverage is shown alongside distance measures.
- Phase 1 has no empirical validation, statistical confidence intervals, or forecasting. It provides no inference about utilization, clinical outcomes, mortality, financial vulnerability, or causal effects.
- Display boundaries are generalized cartography. The map is supplemented by HTML search, facility details, scenario controls, and result tables. Automated accessibility checks are supplemented by keyboard and visual checks, with screen reader and cross-browser review still needed.

See the [methodology](METHODOLOGY.md) for exact definitions and the [data source inventory](DATA_SOURCES.md) for the scope of the public-data review.

## Preliminary provider inventory

- CMS sources differ in participation, coverage, and timing. Code 00 describes program-provider status, and Care Compare emergency reporting describes a source attribute. Live care availability requires separate evidence.
- The POS file includes historical terminations and unresolved subtype, address, and identity observations. A CCN agreement identifies a provider key with unverified campus coverage.
- The federal source CSVs have no coordinate fields. Phase 2B evaluated a limited address pilot against polygon and locator evidence. Coordinate disagreement, state source age, and unconfirmed redistribution of transformed Texas records constrain use. The DSHS survey and joint survey materials remain distinct from the licensure inventory. [Phase 2B results](DATA_QUALITY.md#phase-2b-results)

## Geographic coverage and border effects

Phase 2B covers Texas provider and license evidence available in the selected releases. The inventory has incomplete coverage of federal and military sites, non-Medicare participants, separately licensed sites, and multi-premise providers. Federal coverage gaps include two Care Compare observations without POS counterparts and two HHSC CCNs without POS counterparts. The Texas-only network has unobserved facilities across state and international boundaries. Points near real boundaries can also disagree because the federal data assigns addresses to interpolation ranges. [Source coverage](DATA_SOURCES.md) · [Pilot review](GEOCODING.md)

Before any measured Texas accessibility study, assemble compatible records from New Mexico, Oklahoma, Arkansas and Louisiana, harmonize service and population access definitions, and validate alternatives through a buffer chosen for the distance threshold or routing domain. Compare the Texas-only result to that expanded domain and disclose residual edge bias. Where travel to Mexican facilities could matter, assess cross-border routes, legal and payment access, and service comparability separately. Texas-only selection can overstate distances for nearby populations. Phase 2B provides no estimate of the size of that bias. [Roadmap](ROADMAP.md)

- The Phase 2B.1 provider directory retains dated claims and nominal identifiers, including historical ones. The data do not represent a roster of verified physical sites or live services. The 48-address study excluded the first pilot's address keys, but it may contain different addresses for the same provider. HIFLD observations are dated and overlap state sources, OpenStreetMap footprints are community mapped, and USGS points are structure centroids. The observed inventory stays outside the synthetic application. [Phase 2B.1 limitations](GEOGRAPHIC_RECOVERY.md) · [Publication requirements](PUBLICATION_READINESS.md)

## Texas Provider Explorer

Level 1 release rows reflect two federal reporting scopes and periods. Counts can include repeat claims under the same CCN, historic certifications and entries with unresolved addresses. “Contemporary evidence” groups active-coded POS with the pinned Care Compare release. The directory has no verified operational roster, precise campus coordinates, capacity, or real-time emergency status. Geographic tabulations use reported administrative locality text. The observed directory and fictional map or simulator use separate data paths. [Explorer scope](PROVIDER_EXPLORER.md)
