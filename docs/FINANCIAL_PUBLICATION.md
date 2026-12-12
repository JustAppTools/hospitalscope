# Financial publication

Phase 5B publishes version 1.0.0 of the Texas projection of the CMS Hospital Provider Cost Report public-use files. The allowlist is the five PUF CSVs in the Phase 5A lock and the two official CMS references. The PUF catalog and its five dated editions provide reporting coverage, release links and attribution. CMS publishes these data for reuse, subject to its published terms. Read the source license and metadata with any reuse. [Source lock](../data_pipeline/phase5a/pins.json) · [CMS catalog](https://data.cms.gov/provider-compliance/cost-reports/hospital-provider-cost-report) · [CMS reuse](https://data.cms.gov/about)

## Reproduction and assertions

Use Python 3.14.11, Node 24.15.0 and npm 11.12.1. Run the following from the repository root. The acquisition and 5A build steps establish an absent local cache and snapshot. Existing verified inputs support an offline replay.

```sh
python -m data_pipeline acquire
python -m data_pipeline.phase5a acquire
python -m data_pipeline.phase5a build --state TX
python -m data_pipeline.phase5a verify bb20895d0845e5766dd6e581d27c669d08a4d39c93e020813126fe0b17cbcf4f
python -m data_pipeline.phase5b.publish
python -m data_pipeline.phase5b.publish --check
npm ci
npm run build
npm run preview -- --host 127.0.0.1 --port 4174 --strictPort --base /hospitalscope/
```

Open `http://127.0.0.1:4174/hospitalscope/#financial-operational-explorer`. For dev mode, use `npm run dev`.

The publisher verifies the full 633-file Phase 5A snapshot. It verifies the saved CSV and reference bytes, replays the national inputs, selects the records with the source-reported state `TX`, and reconciles every public record and measurement against its local source-bound snapshot observation. It takes public values from the replayed CSVs. It recalculates review and history flags using the Phase 5A rules. The optional HCRIS archive, directory assessment records, county and CBSA fields, coordinates, state reconciliation and research files stay outside this projection. `--check` rebuilds all public bytes and compares them to the checked-in artifacts and their two binding files.

The versioned manifest binds 623 data assets to their byte counts, SHA-256 digests and source metadata. The application build verifies the manifest pin, allowlisted CMS metadata, exact static paths and schemas. It checks the provider link index, reconciles each individual history with the full export and compares every overview cell to its detailed value. The browser verifies every fetched asset with Web Crypto before use. Use HTTPS or a local secure origin. Offline builds and normal CI use checked-in release assets and synthetic Python fixtures.

The verified manifest SHA-256 is `a8a231258a5b0e49e03bcdbb41eac0d5f01167db638d947e491c5f04cf017ea8`. The release contains 624 files, including its manifest and 620 provider histories.

## Artifact layout

| Asset                  | Read behavior                                                                                                                                                 |
| ---------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `manifest.json`        | Initial financial entry. Source editions, identity column names, 60 scoped indicator definitions and all artifact digests.                                    |
| `index.json`           | Initial financial entry. 620 CCN groups, 2,903 ordered report identities, selection fields, fiscal dates and flags, and a 60-bit indicator availability mask. |
| `overview.json`        | First overview access. 25 fields in the same report order as the index.                                                                                       |
| `providers/<CCN>.json` | Requested provider profile or a small filtered export. One file per CCN.                                                                                      |
| `reports.json`         | Explicit complete or larger filtered export. Compact copy of all provider histories.                                                                          |

A shared manifest and one browse index avoid per-cohort fan-out at entry. Provider partitions support exact CCN links and direct history reads. ZIP or regional partitions would require grouping by address and are unnecessary for routine use. Small filtered exports request at most 12 histories. Larger filtered exports use a single complete export request. Asset order follows CCN, fiscal end, fiscal start and unique source ordinal. The app applies the same report masks and indexes throughout.

Money and fractional observations use exact decimal strings. Counts use integral values. The detail encoding preserves source strings when they differ from canonical values and retains the original missing and invalid tokens. Source IDs and report numbers stay strings. Display percentiles compare scaled integers with `BigInt`. The client reads the eight precomputed approved ratios. [Comparison and eligibility rules](REPORT_COMPARISON.md)

## Performance

The pre-implementation targets were at most 1.5 seconds desktop and 3 seconds mobile to browse readiness, and at most 200 milliseconds from filter or comparison action to displayed results. Measure from a locally built static preview with a fresh Chromium context for each of five desktop and five mobile trials. Desktop uses 1440 × 1180, 25 Mbps and 15 ms latency. Mobile uses 390 × 844, 10 Mbps and 60 ms latency with 4× CPU throttling. Times include browser automation and rendering. Resource Timing records the actual local transfer. Gzip sizes use level 9 and represent independent files. Hosted results depend on network and host compression.

Measured in Chromium 159.0.8154.6. Every final-build browse, filter and comparison trial met its target.

| Action                                | Desktop median (range), ms | Mobile median (range), ms |
| ------------------------------------- | -------------------------: | ------------------------: |
| Initial browse ready                  |              927 (909–988) |       1,586 (1,335–1,611) |
| Filter and render                     |                 20 (19–36) |                68 (64–74) |
| Open verified provider history        |              133 (130–148) |             198 (179–272) |
| Show two-report comparison            |                 48 (45–68) |             115 (104–133) |
| Generate comparison JSON              |              179 (151–191) |             184 (158–207) |
| Download and generate full Texas JSON |              721 (623–764) |       3,661 (3,570–3,687) |

Both profiles transferred 284,405 bytes through browse readiness, including 95,429 bytes for the manifest and index. The compressed content sizes below come from the files themselves.

| Asset                                             |  Raw bytes | Gzip bytes |
| ------------------------------------------------- | ---------: | ---------: |
| Entry JavaScript                                  |    245,542 |     76,311 |
| Finance JavaScript                                |     50,310 |     15,185 |
| Finance CSS                                       |      6,050 |      1,928 |
| Shared schema runtime                             |     95,910 |     26,764 |
| Shared exact-CCN link lookup                      |      5,134 |      1,803 |
| Release manifest                                  |     84,525 |     30,953 |
| Indicator and identity dictionary inside manifest |      9,605 |      2,008 |
| Browse index                                      |    562,348 |     61,878 |
| Overview projection                               |    549,638 |    216,086 |
| Median provider history by raw size               |      3,759 |      1,204 |
| Largest provider history by raw size              |      9,889 |        202 |
| Complete release data, on demand                  |  2,385,183 |    615,234 |
| Financial artifact tree                           |  5,966,256 |  1,607,040 |
| Entire production build                           | 30,760,193 |  8,735,305 |

```sh
npx playwright install chromium
node scripts/measure-finance.mjs
```

The script compares the production directory and population files byte for byte to their respective public inputs. It writes timings and screenshots under `.hospital-data/phase5b/`. [Explorer and keyboard behavior](FINANCIAL_OPERATIONAL_EXPLORER.md#export-and-accessibility)
