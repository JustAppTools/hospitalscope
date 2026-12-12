# Hospital financial and operational data

Phase 5B approved the PUF-only browser projection after replaying the Phase 5A snapshot. Release 1.0.0 includes all 2,903 Texas reports and 620 CCNs. The raw HCRIS audit and expanded research snapshot remain local. [Public release, reproduction and measurements](FINANCIAL_PUBLICATION.md)

Phase 5A builds a local, provider-level research snapshot from the CMS Hospital Provider Cost Report public-use file. It covers 2,903 Texas observations for 620 CCNs across five cohorts, with 52 reported indicators and eight derived indicators. Source CSVs, research evidence and candidate outputs live under `.hospital-data/phase5a`. The application continues to serve its independently approved provider and population releases and its fictional simulation. [Cost report methodology](COST_REPORT_METHODOLOGY.md) · [Financial indicators](FINANCIAL_INDICATORS.md) · [Operational indicators](OPERATIONAL_INDICATORS.md)

## Verified source releases

CMS lists annual PUF editions from 2011 through 2024. The five selected editions were retrieved December 11, 2026 Central time. Each actual CSV has 117 columns in the same order. CMS modified the 2020 entry on September 30, 2026, and the 2021–2024 entries on October 5, 2026. The 2024 API page lists October 2, 2026 as its creation date. Catalog temporal metadata labels nominal calendar-year cohorts. The fiscal dates below come from the reports themselves. [CMS API edition list](https://data.cms.gov/provider-compliance/cost-reports/hospital-provider-cost-report/api-docs) · [Exact URLs, file digests and retrieval timestamps](../data_pipeline/phase5a/pins.json)

| Cohort | Edition UUID                           | National reports / CCNs | Texas reports / CCNs | National reported fiscal coverage |
| ------ | -------------------------------------- | ----------------------: | -------------------: | --------------------------------- |
| 2020   | `4ebc26db-f8f2-4f7e-89cd-a5bc84dcbfbd` |           6,060 / 5,990 |            577 / 565 | Oct 2019–Oct 2021                 |
| 2021   | `98b7383e-ad67-44d5-a7d8-0a80a92a72c1` |           6,058 / 5,984 |            577 / 571 | Oct 2020–Sep 2022                 |
| 2022   | `8457c184-a531-40db-8597-2497fec80c7a` |           6,069 / 6,004 |            578 / 568 | Oct 2021–Sep 2023                 |
| 2023   | `f08d4c46-c0e4-4bcb-a54a-c62c87d59251` |           6,109 / 6,046 |            587 / 575 | Oct 2022–Sep 2024                 |
| 2024   | `bcddce31-68ff-4475-9024-77f6eb3a1e96` |           6,109 / 6,026 |            584 / 574 | Oct 2023–Oct 2025                 |

CMS publishes the PUF for public use. CMS's general terms allow reuse of federal government works and note the possibility of dataset-specific limits. The inspected catalog and methodology supplied no separate restriction for these PUFs. Attribute CMS and identify HospitalScope's transformations. The HCRIS disclaimer distinguishes CMS's disclosed records from downstream interpretations. Its archive is retained for local verification. The candidate files contain only allowlisted values and derived measures from the PUF. Approval of a subsequent public projection requires an explicit review of its fields, licenses, provenance and contents. [CMS reuse terms](https://data.cms.gov/about) · [HCRIS provenance and disclaimer](https://www.cms.gov/data-research/statistics-trends-and-reports/cost-reports)

## Reporting quality and selected findings

- The national data contains **30,405 observations** and zero repeated report numbers within or across these editions. Texas has 50 provider-cohort groups with multiple observations. The 2,903 Texas observations have zero identical or overlapping fiscal periods for the same CCN. The pipeline retains and flags competing reports when present. The five PUFs lack an explicit revision trail.
- All Texas fiscal dates were valid. There were **2,719 annual-length**, **156 short**, and **28 extended** reports, spanning 45–458 days. There were 1,155 fiscal ends outside the nominal cohort year, and five reports whose full period fell outside that year. The original dates and cohort assignments are preserved.
- Texas completeness was 2,863/2,903 for net patient revenue, 2,869/2,903 for operating expense, 2,857/2,903 for reported beds, 2,833/2,903 for payroll FTEs and 1,785/2,903 for charity care cost. Patient-service margin was available for 2,861, report-total margin for 2,782, the current ratio for 2,495, and the historical occupancy proxy for 2,848 reports. Blank cells and invalid denominators are distinct.
- The pipeline retained and flagged 13 line 14 occupancy proxies above 100%, 131 patient-service margins with absolute value above 100%, and 32 balance-sheet differences above $2 among 2,856 comparable reports. Two negative net patient revenue observations and one negative operating expense remained signed reported values. The diagnostics convey source anomalies, with no inference about distress or causation.
- In 2024, the 584 Texas observations included 279 with the CCN short-term hospital label, 91 with critical access, 76 with rehabilitation, 70 with psychiatric and 43 with long-term care. These source labels, provider-type labels and ownership codes are retained separately. The 2024 subset included 229 proprietary-corporation, 87 voluntary nonprofit other, 81 proprietary-partnership, and 75 hospital-district control codes. There were 397 urban, 179 rural and eight unknown rural/urban observations.

The following medians use independently eligible reports of 365 or 366 days, with nonoverlapping fiscal periods. Counts in parentheses give the available denominator for each measure. Values are report-level distributions in nominal terms, without aggregation across providers or years.

| Cohort | Eligible reports | Net patient revenue | Operating expense | Patient-service margin | Reported beds |
| ------ | ---------------: | ------------------: | ----------------: | ---------------------: | ------------: |
| 2020   |              538 |       $32.60m (533) |     $33.96m (534) |            1.36% (533) |      56 (534) |
| 2021   |              552 |       $35.79m (547) |     $37.94m (549) |            1.27% (546) |      56 (549) |
| 2022   |              549 |       $37.26m (543) |     $40.12m (544) |            0.25% (543) |      56 (543) |
| 2023   |              540 |       $39.58m (536) |     $41.97m (536) |            1.74% (536) |      58 (534) |
| 2024   |              540 |       $42.36m (534) |     $42.69m (535) |            2.08% (534) |      55 (531) |

For the 2024 annual-length subset, the median historical bed occupancy proxy was 56.39% among 528 available reports and median charity care cost was $5.40m among 340. Those denominators and the provider mix can differ between measures and cohorts. [Comparability rules](FINANCIAL_COMPARABILITY.md)

## Identity, history and revision results

All 2,903 reports matched POS by exact CCN, and 2,165 matched Care Compare. All 620 distinct cost-report CCNs had a directory counterpart. Of 1,602 Texas directory CCNs, 982 had no report in this selection. POS address comparisons were 1,279 agree, 879 disagree, and 745 insufficient. POS names agreed in 1,167 comparisons, and broad facility type agreed in 2,839. Broad ownership comparisons agreed in 2,202, disagreed in 676 and were insufficient in 25. POS and Care Compare matched the reported state wherever an exact CCN link was found. The 216 POS termination dates after the report's fiscal end are later certification evidence. Twenty observations linked to a termination on or before fiscal end and were retained for chronology review.

522 of 620 Texas CCNs appear in all five cohorts. The 2,283 ordered, dated within-provider pairs yielded 1,932 structural comparison candidates. Flags included 188 pairs with a nonannual period, 113 with a different fiscal start cycle, 58 with changed reported control, 65 with a changed name, and six involving a report entirely outside its nominal cohort. Flag categories overlap. Structural candidates still require evidence of consistent reporting scope.

The separately acquired HCRIS FY 2024 archive had **6,113 ledger rows**, with exact report ID, CCN and dates for **429 of 584** Texas 2024 PUF reports. For 154 of the 155 without an exact match, the HCRIS file carried a different report number at the same CCN and fiscal period. One had no alternative ledger ID for that period. The dates and extract status do not establish the revision sequence across files. Of exact matches, 281 were submitted, 84 settled without audit, and 64 amended. For net patient revenue, operating expense and net income, each comparison yielded 421 exact cell agreements and eight pairs with a missing or unusable cell. The HCRIS download contains 135,705,434 bytes and has SHA-256 `291749abb7dca4d20aa93e7a5f6c560c4052206a626b8755963a7891b0dc8af2`. [CMS FY 2024 archive](https://www.cms.gov/data-research/statistics-trends-and-reports/cost-reports/cost-reports-fiscal-year/hospital-2010-fy-2024)

## Reproduction and publication measurements

The local snapshot is `bb20895d0845e5766dd6e581d27c669d08a4d39c93e020813126fe0b17cbcf4f`. An isolated offline replay from copied, verified PUF and directory inputs reproduced the digest and all 633 files. Content totals 34,056,606 bytes excluding the snapshot manifest. The primary build and content verification took 11.345 seconds and reached 98.8 MiB peak process memory. The isolated replay took 12.3 seconds with a 99.4 MiB peak. The HCRIS audit took 25.113 seconds at a 55.4 MiB peak. These were local Windows process measurements. [Reproduction commands](DATA_PIPELINE.md#reproduce-phase-5a)

| Candidate arrangement                               | Files | Raw bytes | Gzip bytes |
| --------------------------------------------------- | ----: | --------: | ---------: |
| Complete JSON                                       |     1 | 2,515,573 |    701,560 |
| Cohort JSON partitions                              |     5 | 2,515,577 |    704,274 |
| Provider JSON histories                             |   620 | 2,516,192 |    790,404 |
| CSV with measurement availability states            |     1 | 3,257,367 |    744,453 |
| Shared provenance manifest and indicator dictionary |     2 |    25,889 |      5,304 |

The median provider file was 4,000 bytes and the largest was 9,375 bytes. A provider view would load both shared files once, then request one history on demand. In a local headless Chromium process, the median parse of 25 attempts was 14.7 ms for the full file, 1.8 ms for the 2024 file, and below the 0.1 ms timer resolution for the median provider file. These times cover parsing only. Phase 5B can use provider histories for on-demand details with a compact browse index, a reviewed list of fields, and provenance-aware downloads. A statewide historical or peer comparison requires the additional Phase 5C methodology.
