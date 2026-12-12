# Hospital Financial and Operational Explorer

Open the **Hospital Financial and Operational Explorer** from the sidebar or use `#financial-operational-explorer`. Release 1.0.0 contains all 2,903 approved Texas report observations from 620 CMS Certification Numbers (CCNs) across five CMS cohorts. Each cost report is an observation from a Medicare institutional reporting entity. A reporting entity can cover multiple sites. [Release and reproduction](FINANCIAL_PUBLICATION.md)

## Search, history and comparison

- Search by name, city or CCN. Terms and filters must match one report. The number of matching reports per CCN is evaluated after report filtering. Each inventory row presents the distinct reported names, cities and classifications among its matching reports. Sort by name, CCN, city or matched count and browse 12 providers at a time.
- Open a profile to see all reports for the CCN, including observations outside the current filters. Inspect the actual fiscal interval, the nominal CMS cohort, source report number, reported identity fields, missing cohorts, annual-length status and review flags. Choose a report to inspect source cells and worksheet references for 52 reported measures and formulas with input values for eight derived measures.
- Add up to three explicitly chosen observations from one or multiple provider profiles. Open **Compare reports** for scoped financial and operating values, availability, fiscal and reporting identity, and comparability cautions. [Comparison methods](REPORT_COMPARISON.md)
- A financial history link in the Texas Provider Explorer matches exact CCNs. The two sources retain their own dates, attributes and interpretations. All 620 financial CCNs appear in the directory, and 982 directory CCNs have no observation in the selected financial cohorts. An unavailable history describes release coverage.

## Descriptive summaries and quality

The financial view shows ten distributions covering revenue, expenses, income, margin, liquidity, liabilities and uncompensated care. The operational view shows fifteen distributions covering period-end beds, days, discharges, payer-specific use, labor and occupancy proxies. All distributions report nearest-rank 10th, 50th and 90th percentiles. Their denominator is the number of eligible annual-length observations within the selected filters. Each field also reports the valid observation count. Cohort, actual fiscal duration, provider and overall report counts describe the entire selection.

The quality view shows availability for all 60 indicators and counts report-level checks and historical comparability flags. Multiple flags can apply to one observation. Flagged observations remain inspectable. Extreme values and consistency discrepancies indicate a reason for review. Administrative cost reports have not been independently audited by HospitalScope.

## Export and accessibility

Download CSV or JSON for one report, a provider history, a comparison, a filtered set, selected descriptive summaries or the full approved Texas release. Detailed exports include identity, fiscal dates, source edition, pinned CSV hash and ordinal, source definitions, values, missing states and flags. Summary exports include filter settings, source editions and both the eligible and valid denominators. JSON keeps CCNs, report numbers, ZIP codes and decimal measurements as strings. Import those columns as text in spreadsheet software for leading zeros and values above its numeric precision. CSV quotes text and neutralizes formula-like text, including original source strings. Canonical signed amounts remain numeric literals in CSV.

Search and filters use native controls. Sort state is spoken by sortable headers, tables have scoped headers and keyboard-scrollable regions, and explicit inspection moves focus to the report heading. Loading, errors and export status are announced. Table values and warning text convey the same information without color. [Accessibility and performance checks](FINANCIAL_PUBLICATION.md#performance)
