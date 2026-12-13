# Phase 2A Texas inventory findings

## Phase 5C historical evidence

Of 2,283 adjacent pairs, the original structural screen passed 1,932. The additional enrollment transaction screen withheld five, giving 1,927 structural-only comparisons before indicator availability. The browser preserves all decision reasons and source references. Verify source dates, published sample denominators and the withholding behavior before any protocol revision. [Continuity results](REPORTING_ENTITY_CONTINUITY.md) · [Panel denominators](FINANCIAL_PANEL_METHODOLOGY.md)

## Phase 5B financial release checks

The five published cohorts contain 577, 577, 578, 587 and 584 Texas observations respectively. The full set contains 2,719 annual-length, 156 short and 28 extended fiscal periods. Under the approved eligibility rules, 2,719 enter the initial summary denominator before indicator availability is applied. Among 2,903 observations, 1,381 have a report review flag, 614 have a history flag, and 550 have one or more invalid derived inputs. These groups can overlap. Each release row and field was matched to a pinned source replay. The financial view retains zero, missing and invalid inputs as distinct states, and shows uncapped historical occupancy proxies and extreme margins. [Financial figures and checks](HOSPITAL_FINANCIAL_DATA.md) · [Quality interface](FINANCIAL_OPERATIONAL_EXPLORER.md#descriptive-summaries-and-quality)

## Phase 5A financial data quality

The five CMS PUFs yielded 2,903 Texas reports for 620 distinct CCNs, with 156 short and 28 extended fiscal periods. The worksheet checks flagged 32 balance-sheet differences and 13 same-scope inpatient-day totals above available bed days. These and other anomalies remain visible in the local report. The separate HCRIS audit matched 429 exact report identities from the 584 Texas 2024 PUF reports and found 154 same-provider, same-period observations with another report number. [Complete Phase 5A findings](HOSPITAL_FINANCIAL_DATA.md)

## Phase 3B publication quality

The source-approved and byte-verified projection covers 254 counties and 6,896 tracts in 254 county partitions, plus the Texas comparison row. The display audit verified 254 county features and 6,896 tract features against their matching 2024 TIGER GEOIDs. Source and output coverage passed shared-edge and polygon validity checks. [Measured display results](DISPLAY_GEOGRAPHY.md) · [Release checks](POPULATION_PUBLICATION.md)

## Phase 3A population results

The source review and local run used 24 checksum-pinned Census files totaling 2,105,415,959 bytes. All selected population identifiers joined one-to-one to a boundary in the compatible vintage. The denominator in each cell is the full Texas population record count at that level. The audit found zero missing population-to-boundary or boundary-to-population records, duplicate identifiers or polygon geometries, invalid areas or polygons, and invalid or out-of-boundary internal points.

| Geography   | April 2020 P.L. 94-171 joined rows |            2020–2024 ACS joined rows |
| ----------- | ---------------------------------: | -----------------------------------: |
| State       |                              1 / 1 |                                1 / 1 |
| County      |                          254 / 254 |                            254 / 254 |
| Tract       |                      6,896 / 6,896 |                        6,896 / 6,896 |
| Block group |                    18,638 / 18,638 |                      18,638 / 18,638 |
| Block       |                  668,757 / 668,757 | ACS does not publish block estimates |

The Texas legacy archive had 943,920 logical rows across all summary levels. The first-line P1 block total was **29,145,505**, equal to the independent Census Texas resident total. Block sums matched every published block group, tract, county and state P1 total. The number of units matched the 2020 Census tallies, and every block P1 count matched TIGER `POP20`. Texas had 606,045 group quarters residents in P5. Parent/child land and water area checks for matched hierarchy levels found no differences in the evaluated attributes. This is an attribute and containment audit. It does not measure every polygon intersection. [Independent resident total](https://www2.census.gov/programs-surveys/decennial/2020/data/apportionment/apportionment-2020-table02.pdf) · [Geographic tallies](https://www.census.gov/geographies/reference-files/time-series/geo/tallies.2020.html)

The separate ACS B01003 statewide period estimate was **30,188,424** with the controlled margin annotation `*****`. County, tract and block-group B01003 point estimates each summed to that same statewide figure for this release. This observed equality does not guarantee additivity for other tables, aggregates, or releases. All 25,789 geographies had a population estimate. ACS published 25,546 numeric B01003 MOEs and 243 controlled MOEs. The twelve national table files contained between 299,181 and 616,690 rows each across all their released geographies. The Texas extracts retained 25,789 rows from each of nine tables and 7,151 rows from each of three tables. The ACS geography lookup contains 52 state or equivalent, 3,222 county or equivalent, 85,382 tract, and 242,297 block-group entries for the whole-geography categories selected.

B08201 (vehicle), B27001 (insurance), and C18108 (disability) have no standard block-group rows in this Summary File. Those indicators use their source coverage. B19013 had 24,022 available median income estimates out of 25,789 Texas geographies. It had 1,767 unavailable estimate/MOE pairs (1,679 block groups and 88 tracts), and an additional 274 open-ended median MOEs. B19013 retained 23,748 numeric margins. The per-table JSON report includes all selected raw estimate and MOE states, Census tokens, and derived indicator denominators and completeness. [Indicator catalog](DEMOGRAPHIC_INDICATORS.md) · [Uncertainty](STATISTICAL_UNCERTAINTY.md)

Of 668,757 blocks, 219,672 had zero published residents and carry no point weight. The Census boundary files identify 13,636 blocks with zero land area, consistent with the water-only tally. Of these, 41 carried a positive published P1 count (434 residents, including 13 in P5 group quarters). Their source values agree between P1 and TIGER. Those geographies have positive reported water area and their published counts remain in the analytical census totals. The underlying mechanism for individual water-only counts is unknown. The candidate points exclude those 41 and retain **449,044 points with 29,145,071 residents**, or 99.9985% of the published Texas weight.

## Phase 3A publication size

The 254-county compact JSON trial is 655,028 bytes or 188,279 bytes under gzip level 6. Other measured sizes include 1.52 MB/0.233 MB for detailed county JSONL, 38.4 MB/5.84 MB for tract JSONL, 119 MB/11.6 MB for block-group JSONL, and 19.7 MB/7.68 MB for the block points CSV. The analytical block JSONL alone is 528 MB/46.5 MB. These sizes exclude TIGER geometry. Use county-first loading and scoped regional requests for a later browser release. [Format comparison](POPULATION_DATA.md#publication-formats)

The completed snapshot occupies 756,665,393 bytes, including its reports and manifest. The measured output data files total 81,565,073 bytes under gzip level 6. Two independent local offline builds, run concurrently in separate workspaces, finished in 698.1 and 695.6 seconds and peaked at 1,609.7 and 1,609.6 MiB per process. Source-byte verification precedes those measured build times. Both builds yielded `322a5c8bfd7cb84851f82d47624a264be542bb432960dc067f0fb1750bfcd779`, and every content file passed verification in both. [Replay instructions](DATA_PIPELINE.md#reproduce-phase-3a)

Phase 2B.1 produced 2,070 publishable federal provider observations from 1,602 distinct CMS IDs. The separate 48-address holdout yielded 24 Census screen passes and four local OSM recovery leads. The location and service release levels remain empty under the frozen methodology. [Geographic recovery](GEOGRAPHIC_RECOVERY.md) · [Publication readiness](PUBLICATION_READINESS.md)

Computed from the pinned CMS QIES Q3 2026 POS and Care Compare November 12, 2026 releases. The pipeline verified both complete files and produced the results below. Rows represent preliminary provider observations, and the matching unit is the CMS Certification Number (CCN). Physical campus verification is pending. Full reports and row-level evidence stay in the ignored local data workspace. [Reproduction instructions](DATA_PIPELINE.md)

| Measure                                                                       |                                                                 Observed result |
| ----------------------------------------------------------------------------- | ------------------------------------------------------------------------------: |
| POS national CSV rows                                                         |                                                                          13,598 |
| Texas POS rows included                                                       |                                                                           1,600 |
| POS exclusions outside Texas                                                  |                                                                          11,998 |
| Exclusions within Texas                                                       |                                                                               0 |
| Distinct CCNs in included POS rows                                            |                                                                           1,600 |
| Duplicate CCN groups, missing CCNs and malformed CCNs among included POS rows |                                                                          0 each |
| POS names missing or unknown                                                  |                                                                               0 |
| POS addresses that need syntax or street-delivery review                      |                                                                      58 / 1,600 |
| POS addresses with missing street, locality, or postal text                   |                                                                       0 / 1,600 |
| Missing POS ownership, subtype, and county FIPS                               |                                                    100, 70, and 1, respectively |
| POS certification status                                                      | 663 active codes, 936 termination codes, 1 conflicting code and date, 0 unknown |
| Termination-code records with missing date                                    |                                                                               1 |
| Care Compare national and Texas observations                                  |                                                                   5,435 and 470 |
| Care Compare Texas duplicate CCN groups, missing or malformed CCN records     |                                                                          0 each |
| Unique exact CCN links between the federal releases                           |                468 / 470 Texas Care Compare rows and 468 / 1,600 Texas POS rows |
| POS and Care Compare Texas observations without a counterpart under this rule |                                                       1,132 and 2, respectively |
| Exact CCN links with at least one comparable difference                       |                                                                        83 / 468 |
| Unresolved identities flagged by cross-source address differences             |                                                                      24 / 1,600 |
| Missing, invalid, and outside-envelope POS coordinate pairs                   |                                                   1,600, 0, and 0, respectively |
| Verified campus and reconciled state license IDs                              |                                                                          0 each |

The 83 exact links with differences had 47 name, 18 street, 4 city, 10 ZIP5, 1 classification, and 23 ownership differences. Categories overlap. Literal label differences can reflect abbreviations, references to different campuses, or snapshot dates. A successful syntax screen for 1,542 addresses is preparation for validation. No input coordinate columns were present, so the zero invalid and outside-envelope counts reflect zero observed coordinate pairs.

## POS classifications

| Normalized class          | Provider observations |
| ------------------------- | --------------------: |
| General acute, short-term |                   966 |
| Psychiatric               |                   151 |
| Rehabilitation            |                   141 |
| Long-term                 |                   112 |
| Critical access           |                   102 |
| Subtype missing           |                    70 |
| Transplant specialty      |                    29 |
| Children's                |                    20 |
| Rural emergency           |                     8 |
| Religious nonmedical      |                     1 |
| **Total**                 |             **1,600** |

## Texas licensing evidence

Phase 2A's baseline counts and its separate state-source assessment remain below. The Phase 2B run and its denominators follow in [Phase 2B results](#phase-2b-results).

The Texas HHSC workbook dated November 16, 2026 was inspected locally. Its general and special hospital sheet contained 654 named rows (408 general and 246 special), 523 distinct license identifiers, and 74 repeated license-ID groups. There were 492 distinct syntactically valid CCNs and 76 repeated valid-CCN groups. An exploratory set overlap found 490 CCNs also present in the Texas POS extract. That overlap provides evidence for a future join and establishes neither a one-to-one campus match nor a state licensure status. State records were excluded from the generated federal inventory. [Source scope and terms](DATA_SOURCES.md)

## Phase 2B results

Run on December 9, 2026 America/Chicago. All 1,600 Q3 POS observations, including 936 termination codes and one program-status conflict, remain available locally. Eligibility never relies on a historical POS record alone. The contemporary evidence pool uses 663 active-coded POS, 470 November Care Compare, and, in the mixed view, 653 of 654 November HHSC observations with terms covering the workbook date. Nine CCNs without an active POS observation had both Care Compare and historical POS evidence in the temporal review ledger. The two Care Compare-only CCNs have separate unresolved identity records. [Facility methodology](FACILITY_RECONCILIATION.md)

| Measure                                                                    | Federal only | Federal plus state |
| -------------------------------------------------------------------------- | -----------: | -----------------: |
| Contemporary unique normalized address groups                              |          643 |                950 |
| Contemporary observations without a supported street address               |           36 |                 37 |
| Exact contemporary federal–state CCN links                                 |            0 |                488 |
| Address groups with agreement on an exact CCN and address plus one license |            0 |                324 |
| Conflicting identifier groups at a shared address                          |           22 |                 25 |
| Provider identifiers linked to multiple candidate addresses                |           19 |                215 |
| License identifiers linked to multiple candidate addresses                 |            0 |                 74 |
| Corroborated campus identities with IDs                                    |            0 |                  9 |
| Verified provider-to-campus and license-to-campus edges                    |        0 / 0 |              9 / 9 |
| Address groups without a corroborated campus identity                      |          643 |                941 |
| Public review export records                                               |            0 |                  0 |

The state view adds 307 address groups and can corroborate or complicate federal evidence. In the mixed grouping, 444 have ambiguous multiple locations, 74 have a provider relationship with a site awaiting confirmation, 79 are unmatched single-site observations, and four are candidate matches without sufficient corroboration. Group counts describe normalized addresses. The address-level audit traced 82 distinct Phase 2A records. Of 24 discrepancies, five had corroborated site evidence still awaiting geographic confirmation, 14 had multiple possible sites, two had conflicting identifiers and three needed historical or address review. Of 58 original address flags, 55 still needed historical or address review, two had multiple possible sites and one had a provider relationship with the site unresolved. Both Care Compare-only records had conflicting site identifiers. [Review method and independent evidence](FACILITY_RECONCILIATION.md#review-of-phase-2a-cases)

### Pilot observed results

| Stratum                      | Submitted | Census matches | Pass all spatial checks | DSHS pairs |
| ---------------------------- | --------: | -------------: | ----------------------: | ---------: |
| Phase 2A address discrepancy |         7 |              6 |                       3 |          1 |
| Multiple source addresses    |         7 |              6 |                       2 |          3 |
| Border county                |         7 |              7 |                       5 |          5 |
| Critical access              |         7 |              7 |                       4 |          2 |
| Specialty                    |         7 |              6 |                       3 |          3 |
| Rural sentinel               |         7 |              5 |                       3 |          0 |
| Large city sentinel          |         7 |              5 |                       3 |          3 |
| **Total**                    |    **49** |         **42** |                  **23** |     **17** |

Seven of the 56 selected records were withheld during address screening. Census matched 42/49 submissions (85.7%), including 29 exact and 13 non-exact matches. It returned seven no-matches (14.3%) and zero ties. The combined address and spatial screen passed 23/49 (46.9%). Within this pilot, 17 paired estimates had median disagreement of 101.56 m and nearest-rank P95 of 5,617.87 m. Sixteen of 17 (94.1%) pairs fell within 500 m. The match rate, screen rate, pair count and P95 each missed its threshold, so the pipeline held the wider inventory. The paired statistics measure locator disagreement. [Prespecified criteria and independent spot checks](GEOCODING.md)

The 49 attempts yielded nine suitable address-level estimates, 14 approximate street estimates, 19 held for conflicting geography and seven unmatched addresses. The other 901 candidates lack geocoded coordinates. Flags overlapped. Seventeen returned addresses disagreed with the submitted street, two distinct addresses shared a point at six decimal places, and one DSHS disagreement exceeded 500 m. No submitted point was flagged for an outside-state polygon, county disagreement, possible representative point or invalid coordinate. Five border-county addresses passed the screen and two remain held. [Geographic checks](GEOCODING.md#spatial-checks-and-coordinate-classes)

### Service eligibility across 950 mixed address groups

| Service                 | Evidence positive / negative / unknown / conflicting | Eligibility eligible / ineligible / unknown / conflicting |
| ----------------------- | ---------------------------------------------------: | --------------------------------------------------------: |
| General acute inpatient |                                 377 / 221 / 336 / 16 |                                         0 / 12 / 922 / 16 |
| Emergency               |                                   377 / 86 / 486 / 1 |                                           0 / 8 / 941 / 1 |

Both service gates require independent geography, site identity and dated operation. There were zero qualifying records. These are group-level results, and no coverage denominator based on people or demand was calculated. All mixed rows carry local-only provenance. The federal-only comparison carries the same observed geography and operation gaps and produced zero publishable rows. [Service rules](SERVICE_ELIGIBILITY.md) · [Source terms](DATA_SOURCES.md)

The generated reports are `quality.json` and `quality.md` in local snapshot `89f91f40a2f1ad3fb7d51d512c0723bc9c3408ee3e75db94ab65897989459c7e`. Off-network replay produced the same snapshot twice from the pinned Phase 2A inputs and captured Census response. [Reproduction](DATA_PIPELINE.md#reproduce-phase-2b)
