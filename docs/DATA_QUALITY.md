# Phase 2A Texas inventory findings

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

The Texas HHSC workbook dated November 16, 2026 was inspected locally. Its general and special hospital sheet contained 654 named rows (408 general and 246 special), 523 distinct license identifiers, and 74 repeated license-ID groups. There were 492 distinct syntactically valid CCNs and 76 repeated valid-CCN groups. An exploratory set overlap found 490 CCNs also present in the Texas POS extract. That overlap provides evidence for a future join and establishes neither a one-to-one campus match nor a state licensure status. State records were excluded from the generated federal inventory. [Source scope and terms](DATA_SOURCES.md)
