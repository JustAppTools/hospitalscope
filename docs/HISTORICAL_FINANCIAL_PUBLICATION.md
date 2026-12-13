# Historical finance publication

Version 1.0.0 binds the frozen [analysis protocol](PHASE_5C_PROTOCOL.md) and the approved Phase 5B release `a8a231258a5b0e49e03bcdbb41eac0d5f01167db638d947e491c5f04cf017ea8`. Its manifest SHA-256 is `407a7c776beb20150a7b8b882e72b3662a429b709fb4f099aa31d309430d626a`.

## Sources and processing

The publisher reproduces Phase 5B from the 633-file approved Phase 5A snapshot and verified CMS data. It validates CHOW CSV bytes, header and effective dates, reproduces exact CCN evidence, checks the BLS monthly series and reference value, and regenerates the selected measurement, evidence and panel overlays. The three CHOW snapshots and their dictionaries are pinned. The locked BLS observation hash isolates the exact cells selected from a response that carries volatile envelope fields. Original response and acquisition receipts stay in the ignored workspace. CMS PUF and transaction evidence and BLS index values carry their source attributions and reuse references. [Federal source pins](../data_pipeline/phase5c/pins.json)

The static build checks expected files, pinned hashes, the frozen protocol digest, approved source metadata, observation linkage, evidence and denominator invariants. It reconciles every projected peer value to the original financial report. The lazy-loaded research module verifies each fetched artifact before showing it. The common wire order is the original Phase 5B browse index. Actual fiscal periods and exact nominal source values come from that release. Report and enrollment provenance use source edition and ordinal.

| Artifact           | Load condition and contents                                                                           |
| ------------------ | ----------------------------------------------------------------------------------------------------- |
| `manifest.json`    | Opening a Phase 5C view. Protocol, source metadata, approved indicator treatment and digests.         |
| `evidence.json`    | Historical view. Exact fiscal factors, 2,283 paired decisions and selected transaction evidence.      |
| `panels.json`      | Historical view. Selected panel and sensitivity summaries.                                            |
| `peer-values.json` | Benchmark provider selection. Only the 19 approved measurement columns, in the original report order. |

Original detailed provider histories remain separate. The publisher writes a more detailed audit and market basket sensitivity summary under `.hospital-data/phase5c`. The public release contains no raw files, counterpart owner or enrollment identifiers, HCRIS observations, campus geography or market basket series.

## Windows reproduction

Use Python 3.14.11, Node 24.15.0 and npm 11.12.1. Run the acquisition and baseline build commands when the approved inputs are absent. Subsequent publication checks can run offline.

```powershell
Set-Location 'D:\Creation\HospitalScope'
python -m data_pipeline acquire
python -m data_pipeline.phase5a acquire
python -m data_pipeline.phase5a build --state TX
python -m data_pipeline.phase5a verify bb20895d0845e5766dd6e581d27c669d08a4d39c93e020813126fe0b17cbcf4f
python -m data_pipeline.phase5b.publish --check
python -m data_pipeline.phase5c.publish --acquire
python -m data_pipeline.phase5c.publish --check
npm.cmd ci
npm.cmd run build
npm.cmd run preview -- --host 127.0.0.1 --port 4174 --strictPort --base /hospitalscope/
```

In a second PowerShell terminal, open the application and run optional verification:

```powershell
Start-Process 'http://127.0.0.1:4174/hospitalscope/#financial-operational-explorer'
npx.cmd playwright install chromium
node scripts/capture-workspaces.mjs
node scripts/measure-history.mjs
node scripts/measure-finance.mjs 'http://127.0.0.1:4174/hospitalscope/' '.hospital-data/phase5c/after/finance'
```

Select **Historical analysis** or **Peer benchmarks**. The publisher can verify the public projection with or without the optional local FY 2024 HCRIS audit archive. See the pinned archive path and verification instructions for replaying that separate audit. [Phase 5A pipeline](DATA_PIPELINE.md#reproduce-phase-5a)

## Performance and visual verification

Chromium 159.0.8154.6 used five fresh contexts for each profile under a local production preview. Desktop used 1,440 × 1,180, 25 Mbps and 15 ms latency. Mobile used 390 × 844, 10 Mbps, 60 ms latency and 4× CPU throttling. Measurements include automation and rendering. The prospective targets were 1.5 seconds desktop and 3 seconds mobile to browse readiness, plus 200 ms from a loaded peer selection to a result. The final trials met them.

| Local action, median milliseconds                       | Desktop | Mobile |
| ------------------------------------------------------- | ------: | -----: |
| Phase 5B initial browse readiness                       |     927 |  1,586 |
| Phase 5C initial browse readiness                       |     943 |  1,785 |
| Phase 5B browse filter                                  |      20 |     68 |
| Phase 5C browse filter                                  |      28 |    102 |
| Open historical view and panel data                     |     880 |    976 |
| Load selected provider history and chart                |     122 |    294 |
| Render a different indicator on the loaded chart        |      22 |     68 |
| Open peer view with provider and load inputs            |     256 |  1,008 |
| Calculate and render peer comparison from loaded inputs |      22 |    103 |
| Generate benchmark JSON                                 |     202 |    180 |

The matched rerun of the Phase 5B benchmark reached browse readiness at 956 ms desktop and 1,497 ms mobile. Its existing report comparison rose from 48 to 69 ms desktop and from 115 to 165 ms mobile. One mobile report-comparison trial took 262 ms. This benchmark loads and compares two existing Phase 5B reports. The new peer benchmark uses its separate inputs listed above.

Initial browse transfer was 286,603 bytes, up 2,198 bytes from Phase 5B. Transfer through the selected historical chart was 331,516 bytes, including 30,154 for Phase 5C manifest, evidence and panel files. The subsequent peer projection added 200,809 bytes on demand. Local preview measurements include the preview's response encoding and headers. They are not hosted latency measurements.

| File or build                   |  Raw bytes | Gzip bytes |
| ------------------------------- | ---------: | ---------: |
| Entry JavaScript                |    245,041 |     76,417 |
| Shared entry CSS                |     44,530 |     13,817 |
| Historical workspace JavaScript |     35,932 |     11,484 |
| Historical workspace CSS        |      2,414 |        896 |
| Original SVG mark and favicon   |        294 |        214 |
| Historical assets, four files   |    660,458 |    228,261 |
| Entire production build         | 31,464,026 |  8,977,661 |

Shared CSS grew from 42,273 raw bytes. The design reuses the existing 218,512 bytes of self-hosted font variants. The build verified all 1,136 existing provider, population and financial assets byte for byte. Captured 54 before and 66 after screenshots across six widths. The final captures had no page-wide horizontal overflow. Production Chromium and targeted axe checks covered navigation, focus, map alternatives, chart alternatives, data loading, error recovery and research exports. [Visual verification](VISUAL_IDENTITY.md)
