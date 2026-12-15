# Cross-state validation

## Sources and geographic checks

The six added archives are the August 2021 legacy P.L. 94-171 files for Oklahoma and Louisiana and their 2020 and 2024 TIGER/Line tract shapefiles. The pilot reuses the pinned national state and county TIGER/Line files, the 2020–2024 ACS five-year Detailed Tables, CMS Q3 2026 POS, November 12, 2026 Care Compare, CMS cost-report cohorts 2020–2024 and the Phase 5C CPI and ownership inputs. The source locks retain the exact editions and file digests. The raw source archives and retrieval receipts stay in the ignored workspace. [New archive pins](../data_pipeline/phase7a/sources.json) · [Source assessment](DATA_SOURCES.md)

| State     | April 2020 Census | 2020–2024 ACS population | County equivalents | Tracts |
| --------- | ----------------: | -----------------------: | -----------------: | -----: |
| Texas     |        29,145,505 |               30,188,424 |       254 counties |  6,896 |
| Oklahoma  |         3,959,353 |                4,028,634 |        77 counties |  1,205 |
| Louisiana |         4,657,757 |                4,611,961 |        64 parishes |  1,388 |

The two added states reconcile exactly to the separate published apportionment resident totals. State, county-equivalent and tract Census totals and group-quarter counts reconcile within the 2020 hierarchy. The state polygons have no interior overlap in either vintage. Each added state passed geographic hierarchy, identifier, topology and source-join checks in both vintages. Display validation confirmed shared edges, multipart preservation and the frozen tolerances. Maximum observed county and tract area changes were 0.74% and 9.72% in Oklahoma and 1.51% and 6.67% in Louisiana. Maximum displacement was 0.0381° and 0.0046° in Oklahoma and 0.0314° and 0.0084° in Louisiana. Display coordinates support visualization. The Census ALAND attributes supply analytical land area. [Independent Census resident totals](https://www2.census.gov/programs-surveys/decennial/2020/data/apportionment/apportionment-2020-table02.pdf)

## CMS and cost-report verification

| State     |   POS | Care Compare | Distinct CCNs | Contemporary source observations | POS terminated | POS certification unresolved | CCNs in both sources |
| --------- | ----: | -----------: | ------------: | -------------------------------: | -------------: | ---------------------------: | -------------------: |
| Texas     | 1,600 |          470 |         1,602 |                            1,133 |            936 |                            1 |                  468 |
| Oklahoma  |   334 |          135 |           334 |                              306 |            163 |                            0 |                  135 |
| Louisiana |   551 |          162 |           551 |                              370 |            343 |                            0 |                  162 |

The 2,487 pilot CCNs are deduplicated by exact source identity. No pilot identifier appeared in another reported state in the provider sources examined. CCN geography is still recorded per observation. Missing or annotated street fields affected 37 Oklahoma and 28 Louisiana observations. Source-specific field labels can differ in representation, including county codes versus parish names and different classification taxonomies. Exact in-state directory relationships were present for all 158 Oklahoma and 218 Louisiana financial CCNs. These checks do not substantiate physical campus identity.

| Observation inventory                    |                Oklahoma |               Louisiana |
| ---------------------------------------- | ----------------------: | ----------------------: |
| Reports / distinct reporting CCNs        |               747 / 158 |             1,033 / 218 |
| Cohort counts, 2020 through 2024         | 148, 147, 147, 152, 153 | 208, 209, 209, 205, 202 |
| Annual-length / short / extended         |            702 / 40 / 5 |            983 / 41 / 9 |
| CCN/cohort cells with competing reports  |                      13 |                       9 |
| Historical pairs / structural-only pairs |               589 / 476 |               815 / 681 |
| Documented transaction pairs             |                      21 |                      12 |
| Balanced / unbalanced eligible CCNs      |                37 / 152 |                80 / 212 |

| Indicator availability        | Oklahoma of 747 | Louisiana of 1,033 |
| ----------------------------- | --------------: | -----------------: |
| Net patient revenue           |             697 |              1,005 |
| Total operating expense       |             728 |              1,021 |
| Reported beds, hospital scope |             721 |              1,017 |
| Patient-service margin        |             695 |              1,005 |
| Current ratio                 |             610 |                909 |

The publisher retains a local inventory of all 60 indicators, fiscal periods and quality flags. For example, 36 Oklahoma and 22 Louisiana reports had absolute patient-service margins above 100%. Four Louisiana reports exceeded 100% on the hospital-scope historical occupancy proxy. Worksheet values and unknowns remain in their reported roles. The examples do not characterize demand, staffed beds or observed utilization.

The independent check read four exact CMS source rows. For CCN `370001`, nominal net patient revenue was $517,015,270 in report `767089` and $563,802,300 in `797410`. The state peer sample for the second report had 40 valid observations and a $73,727,175 median. For CCN `190002`, the corresponding values were $492,476,653 in `836876` and $474,771,021 in `839285`. Its second report had 49 valid peers and a $47,078,316 median. Structural eligibility establishes compatibility under the frozen comparison rules. It does not establish organizational continuity or justify causal inference. [Historical methodology](PHASE_5C_PROTOCOL.md)

## Independent community cases

The independent evaluator read the five-year ACS B27001 cells directly and reconstructed the numerators, denominators and 90% margins. Production Chromium matched the reference values, comparisons and separate population counts, and generated reports with the selected maps. The three-state engine retains Phase 6 aggregation and appropriate descriptive comparisons.

| Case                                          | Uninsured / applicable population |  Share | 90% MOE | Difference from reference |
| --------------------------------------------- | --------------------------------: | -----: | ------: | ------------------------: |
| Oklahoma County vs Oklahoma                   |                 108,398 / 793,730 | 13.66% | 0.34 pp |                  +0.78 pp |
| Orleans Parish vs Louisiana                   |                  29,700 / 366,361 |  8.11% | 0.43 pp |                  +0.27 pp |
| Cimarron County vs Oklahoma                   |                       437 / 2,204 | 19.83% | 7.05 pp |                  +6.96 pp |
| Tensas Parish vs Louisiana                    |                       205 / 3,674 |  5.58% | 2.55 pp |                  −2.26 pp |
| Oklahoma vs Louisiana                         |               507,270 / 3,940,868 | 12.87% | 0.12 pp |                  +5.03 pp |
| Louisiana vs Oklahoma                         |               353,984 / 4,515,627 |  7.84% | 0.13 pp |                  −5.03 pp |
| Oklahoma County + Orleans Parish vs Oklahoma  |               138,098 / 1,160,091 | 11.90% | 0.27 pp |                  −0.97 pp |
| Oklahoma tract 40109100100 vs Oklahoma County |                       460 / 3,056 | 15.05% | 5.92 pp |                  +1.40 pp |
| Louisiana tract 22071000100 vs Orleans Parish |                        53 / 2,640 |  2.01% | 2.83 pp |                  −6.10 pp |

Cross-state comparisons and references are descriptive. Matching codes preserve named source observations but do not imply identical footprints across vintages. The mixed county–parish case uses a compatible weighted denominator, withholds the combined median, and labels reference overlap. The Louisiana tract retains its margin despite the sampling interval reaching zero. [Geographic aggregation](GEOGRAPHIC_AGGREGATION.md) · [Reproduction](STATE_PUBLICATION.md)

## Browser captures

[Oklahoma population](screenshots/phase7a/oklahoma-population.png) · [Oklahoma finance](screenshots/phase7a/oklahoma-finance.png) · [Louisiana population](screenshots/phase7a/louisiana-population.png) · [Louisiana provider directory](screenshots/phase7a/louisiana-providers.png)
