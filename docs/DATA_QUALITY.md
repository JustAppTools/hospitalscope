# Phase 2A Texas inventory findings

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
