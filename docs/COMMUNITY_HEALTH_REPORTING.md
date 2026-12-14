# Community health reporting

Use **Research & Methods → Community Reports** or **Build a community report** from the Population Explorer. Select Texas, a county, a tract, or up to 24 nonoverlapping geographies. The atlas includes fixed Census choropleth breaks, a keyboard-accessible geographic list and an outline for selected members. Add up to three references. A reference can be an explicitly chosen set, a containing county or the published Texas row.

The report summarizes 25 existing ACS Detailed Tables indicators and four population-context measures. Domains cover population and demographics, income and poverty, education and employment, insurance and disability, access to household vehicles, living alone and household language, land area and group quarters. These data describe places and populations at their published periods. Claims about health outcomes, individual needs, hospital services or clinical risk require other evidence.

## Texas verification cases

The independent Python verifier used the frozen protocol and digest-verified county profiles and two tract partitions. It checked April 2020 Census population and group quarters conservation across Texas counties and April 2020 tract population conservation within Harris and Montgomery. Chromium reproduced each expected estimate, study membership, reference, source denominator, 90% margin, descriptive gap, and population through the production import, generation and download workflow.

| Study                     | GEOID or GEOIDs          | 2020 Census | 2020–2024 ACS population | Uninsured / applicable population | Uninsured % ± 90% MOE | Difference in pp |
| ------------------------- | ------------------------ | ----------: | -----------------------: | --------------------------------: | --------------------: | ---------------: |
| Harris County             | 48201                    |   4,731,145 |                4,838,303 |             1,005,342 / 4,810,498 |          20.90 ± 0.20 |            +3.77 |
| Brewster County           | 48043                    |       9,546 |                    9,503 |                     1,451 / 9,441 |          15.37 ± 3.71 |            −1.76 |
| Montgomery County         | 48339                    |     620,443 |                  684,432 |                 102,877 / 681,253 |          15.10 ± 0.49 |            −2.02 |
| Harris and Montgomery     | 48201, 48339             |   5,351,588 |                5,522,735 |             1,108,219 / 5,491,751 |          20.18 ± 0.19 |            +3.05 |
| Harris uncertain tract    | 48201250901              |       3,548 |                    4,067 |                        88 / 4,067 |           2.16 ± 2.27 |           −18.74 |
| Montgomery custom tracts  | 48339690101, 48339690102 |      11,671 |                   12,255 |                    2,011 / 12,255 |          16.41 ± 4.39 |            +1.31 |
| Loving County sensitivity | 48301                    |          64 |                       33 |                            0 / 33 |         0.00 ± 192.85 |           −17.13 |

The Texas uninsured reference was 17.13%. The tract cases used their published containing counties. Every case in the table overlaps its reference. The Harris tract displays a bounded interval of approximately 0% to 4.44%. Loving County retains the released true zero and the very large margin, with a displayed interval of 0% to 100%. Harris and Montgomery preserve controlled population margins, so their combined total has no numeric MOE. The combined median is unavailable in both custom areas. Their component medians remain available in the geographic evidence and structured exports.

## Reproduce the cases locally

Use pinned Node 24.15.0, npm 11.12.1 and Python 3.14.11. These commands use only the committed static releases for reports. Install Chromium if it is absent.

```powershell
Set-Location D:/Creation/HospitalScope
npm.cmd ci
npx.cmd playwright install chromium
python -m data_pipeline.phase6.verify
npm.cmd run build
npm.cmd run preview -- --host 127.0.0.1 --port 4174 --strictPort --base /hospitalscope/
```

From a second PowerShell at the same root, run `node scripts/verify-community.mjs`. It writes reports, configurations, CSV files, PDFs and visual and performance captures under the ignored `.hospital-data/phase6/` workspace. Open [the local report workspace](http://127.0.0.1:4174/hospitalscope/#community-reports) or import one of the configuration JSON files. Date and release pins remain in each example.

See [report use and print](REPORT_BUILDER.md), [research configuration](REPORT_CONFIGURATION.md), [indicator methodology](HEALTH_EQUITY_METHODOLOGY.md) and the [prospective protocol](PHASE_6_PROTOCOL.md).

## Application captures

The desktop atlas and report preview use the Harris–Montgomery case. The mobile capture shows the same study settings in the narrow layout.

![Community Reports showing the Harris–Montgomery study area and Texas choropleth](screenshots/community/study-area.png)

![Report preview showing the Harris–Montgomery summary and geographic context](screenshots/community/report-preview.png)

[Mobile report settings](screenshots/community/mobile.png)

## Production verification and performance

Local verification passed 110 Python tests, 70 TypeScript unit tests, four integration tests and 38 production Chromium tests. Formatting, Ruff, ESLint, strict TypeScript, the production build and both npm audits passed. PyPI and OSV reported no advisories for the four pinned Python packages. Production tests covered focus and keyboard interaction, 320, 390, 768, 1,024 and 1,920 CSS pixels, geographic table alternatives, optional CMS selections and print controls. The automated axe checks reported no violations in the tested scopes. These checks do not establish WCAG conformance.

Chromium 159 used three fresh contexts per profile. Desktop used local networking at 1,440 × 1,000. The emulated Pixel 7 profiles used 4× CPU throttling, 10 Mbps and 60 ms latency for mobile, and 1.6 Mbps and 150 ms latency for constrained mobile. Timings include automation. Preview timing starts with the **Update preview** action and ends when the new title is visible. The benchmark measures cold and warm tract requests separately.

| Median milliseconds                          | Desktop | Mobile | Constrained mobile |
| -------------------------------------------- | ------: | -----: | -----------------: |
| Initial county report ready                  |   1,005 |  2,071 |              4,746 |
| Initial choropleth and report map ready      |   1,020 |  3,170 |              6,364 |
| Updated single-county preview                |      77 |    523 |                502 |
| Updated tract preview, first profile request |     390 |  2,175 |              5,562 |
| Updated tract preview, loaded profile        |      92 |    643 |                372 |
| Updated multi-county preview                 |      99 |    678 |                486 |
| Report JSON download                         |     173 |    275 |                285 |
| Chromium Letter PDF generation               |   1,157 |  7,621 |              7,382 |

Desktop met the frozen 1.5 s county and 200 ms warm targets. The 10 Mbps mobile profile met the 3 s county and first-tract targets. Mobile preview updates commonly exceeded the 400 ms target. The constrained connection missed the initial and first-tract targets. Timings cover the completed preview and the new feature's scripts and source assets. They are not hardware-independent limits.

The report builder's lazy JavaScript is 64,517 bytes, or 19,195 gzip bytes with Node's gzip implementation. Entry JavaScript is 245,652 bytes, 611 more than the Phase 5C baseline. The production build is 31,537,136 bytes. The initial workspace transferred 609,718 resource bytes including existing code, CSS, fonts, one population manifest, county profiles and county boundaries. No tract or institutional assets loaded on initial entry. The unchanged approved releases total 23,175,453 Census bytes, 541,890 provider bytes, 5,966,256 finance bytes and 660,458 historical overlay bytes.

Each of the seven PDFs was verified as US Letter, with six or seven pages. Raster inspection covered the first page, map and chart readability, CHNA prompts, repeated table headers, denominators and source annotations. An A4 override for the Harris–Montgomery case rendered six pages and a legible first page. Chromium files were untagged. HTML and structured downloads remain available for semantic access.
