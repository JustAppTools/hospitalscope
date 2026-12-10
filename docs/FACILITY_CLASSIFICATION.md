# Facility inclusion and classification

Keep records with POS `STATE_CD = TX` and `PRVDR_CTGRY_CD = 01` after trimming source codes. Preserve provider observations for current and historical certifications, including missing subtypes and non-general-hospital classifications. An exclusion ledger records rows outside Texas and rows without qualifying category or geography evidence. In the pinned Q3 file, every source record is already category 01.

| POS hospital subtype  | Phase 2A normalized class                           |
| --------------------- | --------------------------------------------------- |
| 01, 22                | Short-term general acute care (22 is Medicaid-only) |
| 02, 27                | Long-term hospital (27 is Medicaid-only)            |
| 03                    | Religious nonmedical institution                    |
| 04, 25                | Psychiatric hospital (25 is Medicaid-only)          |
| 05, 26                | Rehabilitation hospital (26 is Medicaid-only)       |
| 06, 23                | Children's hospital (23 is Medicaid-only)           |
| 07                    | Distinct-part psychiatric hospital                  |
| 11                    | Critical access hospital                            |
| 20                    | Transplant specialty hospital                       |
| 24                    | Children's psychiatric hospital (Medicaid-only)     |
| 28                    | Rural emergency hospital                            |
| Blank or unrecognized | Missing or unknown class, respectively              |

The supplied POS record layout identifies general classifications, but creates no universal service eligibility. For example, religious nonmedical, transplant, specialty, pediatric, psychiatric, critical access, and rural emergency observations each need intended-service and site-specific validation. The normalized eligibility field stays `not_assessed` throughout Phase 2A. Use the subtype and program-participation codes together when later determining the covered program population. [CMS POS hospital layout, pp. 1–2](https://data.cms.gov/sites/default/files/2023-07/0ca58d5d-7914-4532-b22d-41741d3e6151/P.QWB.POSQ.OTHER.LAYOUT.MAR23.pdf#page=1)

Ambulatory surgical centers (POS category 15), freestanding emergency departments without qualifying hospital-category provider evidence, mental health centers outside category 01, and other non-hospital providers are outside the primary inventory. Care Compare can have selected VA and Department of Defense facilities. Its source labels and federal ownership survive as cross-check or unlinked evidence. Coverage of federal, military, nonparticipating, and privately licensed sites is incomplete. A single CCN can cover several sites, and a single street address can host multiple providers. Keep a provisional provider key separate from future campus identity. [Care Compare hospital scope](https://data.cms.gov/provider-data/topics/hospitals)

## Certification evidence

POS code `00` indicates an active provider from the source program's perspective. Codes `01` through `07` report different forms of termination or status change. Where a supported termination code has no usable date, preserve the code and flag the date gap. Code `00` with a termination date is conflicting evidence. Preserve the source date and original code for all cases. The POS certification date refers to initial survey timing under the dictionary definition, and facility licensure is separate. [CMS POS termination and ownership definitions, pp. 28–29](https://data.cms.gov/sites/default/files/2023-07/0ca58d5d-7914-4532-b22d-41741d3e6151/P.QWB.POSQ.OTHER.LAYOUT.MAR23.pdf#page=28)

## Phase 2B use of classifications

Preserve HHSC general and special hospital labels and the hospital's reported term alongside federal category, subtype and separate Care Compare fields. A state label covers licensure classification and supports no specific emergency or inpatient decision by itself. Phase 2B evaluates reported service, campus identity, geography, target population and dated operation independently. [Service eligibility](SERVICE_ELIGIBILITY.md) · [Facility reconciliation](FACILITY_RECONCILIATION.md)
