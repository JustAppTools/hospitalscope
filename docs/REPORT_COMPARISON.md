# Cost report comparison rules

## Observation, time and scope

The unit is the source report observation. Its stable identity combines the CMS PUF edition, textual report number and one-based CSV record ordinal. The CCN groups federal reporting histories and can cover multiple sites or changes in the reporting entity. A current directory value is never used to fill or relabel a historical report. The actual fiscal interval is inclusive. Annual length means 365–366 days, short is fewer, and extended is more. The CMS cohort is the nominal PUF release, so its year can differ from actual fiscal dates.

An analyst explicitly selects two or three observations. Report-level comparisons expose fiscal and classification differences, control, review flags and structural changes. They are descriptive. Formal longitudinal analysis requires separate evidence of organizational and accounting continuity, coherent periods and review of data coverage. [Phase 5A comparability screen](FINANCIAL_COMPARABILITY.md)

## Peer selections and denominator

Reusable filters describe the CMS report's class, critical access evidence, control, rurality, bed scale, period duration and cohort. Bed scale uses S-3 hospital line 14 period-end beds. Positive approved intern/resident FTEs distinguish selected teaching-participation evidence from observed zero and unavailable. These filters describe a selected cohort of observations. Their utility for risk-adjusted benchmarking requires separate validation.

Distributions use the Phase 5A annual-length eligibility rules, excluding repeated report numbers, identical or overlapping periods and CMS cohorts wholly outside the actual fiscal calendar years. All reports remain inspectable. Missing or invalid values are excluded one indicator at a time. Percentiles use the observation at rank `ceil(p × n)` when sorted ascending. Every valid observation receives equal weight. This is a report-weighted description, and an empty denominator produces an unavailable result.

## Formula and quality interpretation

Derived ratios use worksheet-compatible inputs, a strictly positive denominator, and a nonnegative numerator where required by the catalog. Formula output is rounded half-even to four decimal places by Phase 5A. The original report components and worksheets remain available. Patient-service margin uses patient-service income and net patient revenue. Report-total margin uses net income over net patient revenue plus other income. Current ratio uses current assets and current liabilities. Liabilities-to-assets uses total liabilities and total assets. The deductions rate uses reported deductions and gross patient revenue. The two occupancy proxies divide inpatient days by reported available bed days within their respective hospital scopes. Inpatient days per discharge uses hospital-scope total discharges.

Historical occupancy can exceed 100% and extreme margins can occur. The Explorer preserves and flags such values. A positive bed count describes its historical worksheet, with distinct hospital and subprovider scopes. The ratio of total days to discharges cannot establish individual stays. The project preserves negative monetary values and nominal dollars. [Reported and derived definitions](FINANCIAL_INDICATORS.md) · [Operational worksheet scopes](OPERATIONAL_INDICATORS.md) · [Quality checks](DATA_QUALITY.md)
