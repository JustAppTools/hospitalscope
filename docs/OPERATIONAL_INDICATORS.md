# Operational indicators

The operational overview and profiles expose the distinct S-3 and wage-index scopes, actual fiscal periods and availability. Historical period-end beds, same-scope occupancy proxies and days per discharge retain their documented interpretations in the browser and research downloads. [Explorer guide](FINANCIAL_OPERATIONAL_EXPLORER.md)

The PUF reports facility aggregate measures over the actual cost-report period. The [indicator catalog](../data_pipeline/phase5a/indicators.py) stores the original headers and worksheet scope. [CMS data dictionary](https://data.cms.gov/sites/default/files/2024-03/9756088d-5280-4090-80b9-449d31ef25a3/Cost%20Report%20Data%20Dictionary%20Update.pdf)

| Scope              | Measures                                                                                                                                                                       |
| ------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| S3 Part I line 14  | Period-end reported beds, available bed days, total inpatient days, Medicare and Medicaid days, total discharges, Medicare and Medicaid discharges, and payroll employee FTEs. |
| S3 Part I line 1   | Adult and pediatric beds, available bed days, inpatient days and discharges.                                                                                                   |
| S3 Part I line 27  | Reported beds with subproviders and approved intern and resident FTEs.                                                                                                         |
| S3 Part II line 11 | Direct-care contract labor expense, including certain management services under the source definition.                                                                         |

Beds here are period-end quantities defined by Form CMS-2552-10. The catalog keeps them separate from available bed days, point-in-time licensed counts, staffing and present utilization. Historical employee FTEs use the source period's payroll definition. Approved teaching FTEs have their own reporting scope and do not serve as a general staffing measure. Payer fields use their reported statutory classes, and total activity can include additional classes.

| Derived measure                     | Formula                                                                   |
| ----------------------------------- | ------------------------------------------------------------------------- |
| Historical bed occupancy proxy      | S3 I line 14 total inpatient days ÷ available bed days on that line × 100 |
| Adult and pediatric occupancy proxy | S3 I line 1 total inpatient days ÷ available bed days on that line × 100  |
| Inpatient days per discharge        | S3 I line 14 total inpatient days ÷ total discharges on that line         |

The engine uses source-reported bed days. It never imputes them from a bed count and period length. Fiscal-period days per discharge can differ from stay-level length of stay when admissions cross period boundaries. Each formula has compatible numerator and denominator scopes. Counts are nonnegative integers and FTEs are nonnegative exact decimals. Division by a zero, negative, missing or incompatible denominator returns an explicit state. Same-scope inpatient days above available bed days and payer discharge counts above the total are review flags. The project does not coerce these observations into plausible ranges.
