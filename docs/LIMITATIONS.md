# Limitations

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
- The selected CSVs have no coordinate fields. No full-scale geocoding or campus adjudication has been performed. The HHSC bulk workbook contains repeated state license and CCN values, and its applicable derived redistribution conditions still need confirmation. The DSHS survey list and joint survey materials remain distinct from the licensure inventory.
- These observed federal records remain outside the synthetic application. See [Phase 2A findings](DATA_QUALITY.md) and the [data source assessment](DATA_SOURCES.md).
