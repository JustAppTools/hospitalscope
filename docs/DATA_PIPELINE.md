# Phase 2A data pipeline

## Reproduce Phase 7A

The state workflow verifies six pinned Census archives and reuses the national CMS and Census caches. It validates full-resolution source geometry and coverage before constructing display data. It publishes only allowlisted static files after candidate verification. Run the independent case verifier against the approved releases. Raw downloads, receipts, calculations and the release vault stay in the ignored workspace. [Windows and offline reproduction](STATE_PUBLICATION.md) · [Independent and geographic checks](CROSS_STATE_VALIDATION.md)

For Phase 6, run `python -m data_pipeline.phase6.verify` against the approved, committed Phase 3B release. The verifier checks the frozen protocol and source digests, performs independent case calculations, and writes verification results under `.hospital-data/phase6/`. It uses no source downloads. Reproduce browser reports and print outputs with [the Phase 6 commands](COMMUNITY_HEALTH_REPORTING.md#reproduce-the-cases-locally).

## Reproduce Phase 5C

With the approved Phase 5A snapshot and Phase 5B projection available, run the publisher to acquire missing approved federal inputs and generate the historical assets. Repeat with `--check` to verify every published byte without network access. The optional market basket and HCRIS sensitivity outputs stay in the ignored workspace. [Exact Windows commands and source constraints](HISTORICAL_FINANCIAL_PUBLICATION.md#windows-reproduction)

```powershell
python -m data_pipeline.phase5c.publish --acquire
python -m data_pipeline.phase5c.publish --check
```

## Reproduce Phase 5B

Verify the approved Phase 5A snapshot and replay the pinned CMS public-use files. The financial publisher reconciles the output against the snapshot and writes the static projection and build bindings. `--check` repeats source verification and fails if any public asset differs. Normal static builds verify the versioned, checked-in assets without acquiring source files.

```sh
python -m data_pipeline.phase5b.publish
python -m data_pipeline.phase5b.publish --check
```

[Inputs, exact commands and artifact layout](FINANCIAL_PUBLICATION.md)

## Reproduce Phase 5A

Use pinned Python 3.14.11. The PUF build uses the Python standard library. The existing locked population dependencies remain part of the repository's complete test setup. The provider reconciliation uses the already pinned POS and Care Compare cache. Use `python -m data_pipeline acquire` if that cache is absent. Fetch the five exact PUF CSVs and two reference PDFs once, then build and verify offline.

```sh
python -m data_pipeline.phase5a acquire
python -m data_pipeline.phase5a build --state TX
python -m data_pipeline.phase5a verify bb20895d0845e5766dd6e581d27c669d08a4d39c93e020813126fe0b17cbcf4f
python -m data_pipeline.phase5a benchmark bb20895d0845e5766dd6e581d27c669d08a4d39c93e020813126fe0b17cbcf4f
python -m unittest discover -s tests/data_pipeline -v
```

For the optional HCRIS audit, place the official FY 2024 archive at `.hospital-data/phase5a/hcris/HOSP10FY2024.ZIP`. The audit verifies the exact byte count, digest and archive members before streaming the selected tables. The ZIP is independent of normal builds and tests. [Official archive](https://downloads.cms.gov/FILES/HCRIS/HOSP10FY2024.ZIP) · [Source lock](../data_pipeline/phase5a/pins.json)

```sh
python -m data_pipeline.phase5a audit-hcris --state TX
```

The snapshot includes the report and pair ledgers, quality summary, source and worksheet provenance, and the local-only candidate files. Verification checks all content paths, lengths and digests. Wall time, peak memory and gzip measurements are reported separately from the content digest.

## Reproduce Phase 3C

Use Python 3.14.11 and the pinned population and development requirements. The offline replay expects the existing verified CMS raw files, Phase 3A snapshot and county ZIP, and Phase 2B.1 HIFLD GeoPackage. Use the prior reproduction commands to restore those inputs if needed. The HRSA capture is a mutable-service retrieval. Run the optional acquisition command only to create a fresh retrieval, then select its returned digest if examining that new snapshot.

```sh
python -m pip install --only-binary=:all: --require-hashes -r requirements-data-dev.txt -r requirements-population.txt
python -m data_pipeline.phase3c.hrsa acquire
python -m data_pipeline.phase3c.hrsa verify bc145369d72272198f19a2ee4e70534519ca8d258c185a7b4c75ec17e787784f
python -m data_pipeline.phase3c.reconcile bc145369d72272198f19a2ee4e70534519ca8d258c185a7b4c75ec17e787784f
python -m data_pipeline.phase3c.pilot
python -m data_pipeline.phase3c.benchmark 2500
python -m data_pipeline.phase3c.benchmark 449044
python -m unittest discover -s tests/data_pipeline -v
```

The pilot replay needs the reviewed `.hospital-data/phase3c/evidence/regional-review.json` next to its downloaded source receipts. The register contains the digest of the exact candidate observations file, a digest of the canonical protocol, a `sources` map and a `candidates` array. A source has `url`, `organization`, `lineage`, `retrieved`, and `rights`, plus an archived `filename` and `sha256` where available. Each candidate records a `campus_ref`, a nullable `ccn`, the CMS observation decision `provider_level_1`, a documented `disposition`, and campus-specific `claims`. Claims include source key, evidence kind, effective date, outcome and any service, validity end or provider subject. Positions require independent adjudication. This manual assessment cannot be recreated by rerunning a mutable search. The retained register SHA-256 is `3275a507e4e386f11b5b7c4a1e85afcd297ea7b82bedc94ee969546be2f5297e`. The captured responses and research outputs are kept under the ignored workspace. The benchmarks need only the tracked code and pinned dependencies.

## Reproduce Phase 3B

Run `python -m data_pipeline.phase3b.publish --check` against the approved Phase 3A snapshot and verified Census cache to regenerate and byte-compare the static Community Population Explorer. The workflow publishes a compact county release and county-partitioned tract profiles and display geometry. [Exact commands and release format](POPULATION_PUBLICATION.md)

## Reproduce Phase 3A

Run from the HospitalScope root with Python 3.14.11. The lock contains 24 official file URLs and expected bytes and SHA-256. Acquiring missing inputs takes approximately 2.11 GB of downloads. Use the default ignored workspace and leave room for extracted shapefiles and snapshots.

```sh
python -m pip install --only-binary=:all: --require-hashes -r requirements-population.txt
python -m data_pipeline.phase3a acquire
python -m data_pipeline.phase3a build
python -m data_pipeline.phase3a verify SNAPSHOT_SHA256
```

Use the exact SHA-256 printed by `build`. The `acquire` command verifies already cached files and records local receipts. `build` verifies all raw source bytes and operates offline. For an independent replay workspace, copy the pinned raw files to `.hospital-data/phase3a/replay/raw/` and run `python -m data_pipeline.phase3a --workspace .hospital-data/phase3a/replay build`. Compare both printed digests and verify their individual snapshots.

The default workspace is `.hospital-data/phase3a/`. It holds `raw/`, `receipts/`, `snapshots/snapshot-<sha256>/` and `performance/`. The algorithm stages all outputs in a temporary workspace and publishes complete local snapshots by manifest digest. Per-run timing and peak memory remain outside the snapshot digest. Gzip sizes use DEFLATE level 6, for evaluating possible transfer sizes. No acquisition or observed Census input is part of routine CI.

PyShp 3.1.14 (MIT) reads the file format. Shapely 2.2.0 (BSD-3-Clause) uses GEOS for geometry operations, validity and containment. Its linked native libraries retain their upstream licenses. The NumPy 2.5.5 wheel is a pinned Shapely dependency with BSD-3-Clause and bundled-component notices. The requirements file pins supported CPython 3.14 binary wheels by hash. These tools are only needed in the local and CI Python data-pipeline environments. [Population dataset](POPULATION_DATA.md) · [Data quality](DATA_QUALITY.md#phase-3a-population-results)

The pipeline builds a local preliminary Texas provider inventory from the two pinned federal CSVs in [sources.json](../data_pipeline/sources.json). Python 3.14.11 provides CSV parsing, hashing, normalization, reconciliation, and output through the standard library. The acquisition step also uses the project's existing Node.js 24.15.0 for the Care Compare CSV because its public download endpoint returned HTTP 403 to Python's HTTP client during verification. No runtime packages, credentials, or service accounts are needed.

## Reproduce the inventory

From the repository root, with Python and Node on PATH:

```sh
python --version
node --version
python -m data_pipeline run
```

The command downloads the two exact source files when absent, validates the files, and prints the completed snapshot path under `.hospital-data/normalized/`. The application build remains independent of this workspace.

For separate acquisition and offline build steps:

```sh
python -m data_pipeline acquire
python -m data_pipeline build
```

To verify the inspected dictionary PDFs against their original checksums as well:

```sh
python -m data_pipeline acquire --include-dictionaries
```

The Care Compare dictionary link is maintained in place by CMS and may serve different bytes later. An optional dictionary verification fails clearly if that happens. The two pinned CSVs are sufficient to reproduce the inventory. A developer who already has the official, exact CSV bytes can place each file in the corresponding `raw/<source-id>/` directory and run `build`. That verifies all bytes and schema offline. Retroactive retrieval timestamps for manually supplied files are unavailable.

`--workspace <path>` goes before the subcommand. Inside the checkout, use a directory under `.hospital-data/`. An external workspace is also supported. This keeps raw records and normalized outputs outside the static application and the tracked file tree.

## Files and reproducibility

| Location                                                         | Contents                                                                                                                                                                                                                                                                   |
| ---------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `raw/<source-id>/<original-filename>`                            | Verified original bytes. SHA-256, exact size, full header fingerprint, required columns, encoding, row widths, and total CSV records are checked. A corrupt existing file produces an error that names the file. Remove or relocate it deliberately and rerun acquisition. |
| `intermediate/acquisitions/<source-id>/<original-filename>.json` | Per-file receipt recording the actual download URL, release, timestamp in UTC, size, and SHA-256. Cache hits preserve existing receipts.                                                                                                                                   |
| `normalized/snapshot-<sha256>/inventory.json`                    | Canonical versioned provider observations with typed value states and source references.                                                                                                                                                                                   |
| `inventory.csv`                                                  | A review subset. Potential spreadsheet formulas are escaped, so use the JSON for exact values and missingness. Import identifiers as strings to preserve leading zeros.                                                                                                    |
| `excluded.jsonl` and `unresolved.jsonl`                          | Source record ordinals and exclusion reasons, unresolved links or differences, and unmatched Texas Care Compare evidence.                                                                                                                                                  |
| `quality.json` and `quality.md`                                  | Machine-readable and narrative totals, group sizes, field state counts, and coverage limits.                                                                                                                                                                               |
| `provenance.json`                                                | Exact input releases and checksums, hashes of the analytical outputs, and the receipt location.                                                                                                                                                                            |

The CLI accepts only pinned HTTPS CMS URLs. Download staging enforces byte limits and verifies the input before saving the retrieval receipt and promoting the bytes to the raw cache. If saving the receipt fails, retry after fixing the receipt path or permissions. It reads CSVs directly and checks only PDF signatures and pinned bytes for optional dictionary downloads. No source archive is extracted by the pipeline. Normalized outputs publish together as a content-addressed snapshot. A repeat run validates any existing snapshot against the byte-identical result.

For offline development and CI checks:

```sh
python -m pip install --only-binary=:all: --require-hashes -r requirements-data-dev.txt
python -m ruff format --check data_pipeline tests/data_pipeline
python -m ruff check data_pipeline tests/data_pipeline
python -m unittest discover -s tests/data_pipeline -v
```

Ruff is used only for development. Routine CI uses synthetic fixture CSVs and downloads no government data. To refresh a source, inspect the release download and exact dictionary, document any schema and scope changes, update pins deliberately, and compare quality results before publishing any revised metadata. See [classification](FACILITY_CLASSIFICATION.md), [quality findings](DATA_QUALITY.md), and [source assessment](DATA_SOURCES.md).

## Reproduce Phase 2B

Use pinned Python 3.14.11 and Node 24.15.0. The Phase 2B CLI verifies the Phase 2A snapshot hash and original Care Compare archive independently. Run from the project root. The online step sends the frozen batch of public federal addresses to Census. If an existing cache is present, the CLI uses its verified responses. [Pilot rules](GEOCODING.md)

```sh
python -m data_pipeline build
python -m data_pipeline.phase2b acquire
python -m data_pipeline.phase2b prepare
python -m data_pipeline.phase2b run --online --pilot-plan snapshot-ca2b6b2a76c6c5575bd66d011921738b97dfa441558d00750ec3555dd7946431
python -m data_pipeline.phase2b run --pilot-plan snapshot-ca2b6b2a76c6c5575bd66d011921738b97dfa441558d00750ec3555dd7946431
```

For a new workspace, run the Phase 2A `acquire` step before `build`. The Phase 2B acquisition step checks exact sizes and SHA-256 from [the supplemental lock](../data_pipeline/phase2b/pins.json). A mutable source URL can later deliver a different release. Retain the pinned bytes in the local workspace for exact reproduction and update pins only as part of a deliberate source refresh. Cache responses and receipts travel together for offline reproduction. New Census responses and timestamps can yield a different snapshot even with the same benchmark and vintage. `--workspace <path>` accepts an ignored `.hospital-data` subdirectory or an external workspace. Pass a locally reviewed registry file with `--registry <path>` on refresh. [Registry semantics](FACILITY_RECONCILIATION.md)

| Path under `.hospital-data/campus/` | Contents                                                                                                                                                                                           |
| ----------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `inputs/` and `input-receipts/`     | Checksum-verified HHSC, DSHS and Census source files and receipts for new CLI downloads. The lock keeps the initial verification date.                                                             |
| `plans/snapshot-*/`                 | Reproducible request manifest, source hashes, selection labels and withheld observations.                                                                                                          |
| `geocoding/<cache-key>/`            | Exact CSV request and response bytes and URL, date, CRS, benchmark, vintage, row count and digests.                                                                                                |
| `normalized/snapshot-*/`            | Candidate, resolved, unresolved and federal-only views, observations and history, eligibility and publication records, geographic QA, decision ledger, registry, provenance and aggregate reports. |

See [data dictionary](DATA_DICTIONARY.md) for each output. The public review projection stays in the local workspace and was empty in the executed run. The static build reads its existing synthetic files and public Census display geography.

## Reproduce Phase 2B.1

Use Python 3.14.11 and Node 24.15.0. The directory only needs the pinned Phase 2A CMS CSVs. Add `python -m data_pipeline acquire` before these commands if the federal raw workspace is empty.

```sh
python -m data_pipeline.phase2b1 directory
python -m data_pipeline.phase2b1 verify-directory .hospital-data/geographic-recovery/directory/snapshot-a232ffa53321ffe1bd8111ab99d9178181cee0995d2ae15e75e078b453014145/provider_directory.json
```

For geographic evaluation, retain the verified Phase 2A snapshot, the Phase 2B plan, its research snapshot, and the previously pinned TIGER and Gazetteer files. Fetch the exact dated Texas PBF from the [source lock](../data_pipeline/phase2b1/pins.json) into `.hospital-data/geographic-recovery/inputs/texas-261208.osm.pbf`. Retain the bytes locally because the public archive can rotate. If the large transfer resets, resume with a range-capable download, then verify against the pinned SHA-256. Install the optional extractor only when building the ODbL file from PBF. Its exact output can otherwise be reused without the optional packages.

```sh
python -m pip install --only-binary=:all: --require-hashes -r requirements-osm-extract.txt
python -m data_pipeline.phase2b1 acquire-hifld
python -m data_pipeline.phase2b1 acquire-usgs
python -m data_pipeline.phase2b1 extract-osm
python -m data_pipeline.phase2b1 prepare
python -m data_pipeline.phase2b1 run --pilot-plan snapshot-2eb227f135fa540e6a025b5cc53807351be8d38b9cdbb3a2e308f01cfdce6583
```

Run `run --online --pilot-plan <prepared-snapshot>` if there are no verified local Census receipts. The offline command reads exact request and response bytes with their original receipt. Retain the authority evidence locally and use `--reviewed-sites` only for adjudicated entries. Each entry is indexed by candidate key, with separate `premises` and optional `operation` evidence. The review requires the same address and provider details, dated records with source URLs, independently documented premises coordinates and a separate operating status assessment. Reported results did not use a reviewed-sites file. [Independent requirements](PUBLICATION_READINESS.md)

The standalone directory snapshot is `a232ffa53321ffe1bd8111ab99d9178181cee0995d2ae15e75e078b453014145`. The completed geographic run wrote `337e2e22f9ff26121d244f8cb24aea779e21e1d8441a9bab8f1a09dc713993a0` under `research/` and the candidate release bundle `5b0ad65a81c698d91827f40ccc1e61b7e4d49473618f005a83ead5bd7c144a9c` under `public-candidates/`. All are local to the ignored workspace. [Schema and scope](PUBLICATION_READINESS.md)

## Reproduce the Phase 2C static release

Use the pinned Python and Node versions. If the CMS raw inputs are absent, use `python -m data_pipeline acquire` to retrieve the two pinned files into the ignored workspace. No geographic inputs are needed. Generate the Phase 2B.1 directory and verify it before projecting the produced file into the static release.

```sh
python -m data_pipeline.phase2b1 directory
python -m data_pipeline.phase2b1 verify-directory .hospital-data/geographic-recovery/directory/snapshot-a232ffa53321ffe1bd8111ab99d9178181cee0995d2ae15e75e078b453014145/provider_directory.json
python -m data_pipeline.phase2c.publish --directory .hospital-data/geographic-recovery/directory/snapshot-a232ffa53321ffe1bd8111ab99d9178181cee0995d2ae15e75e078b453014145/provider_directory.json
python -m data_pipeline.phase2c.publish --check --directory .hospital-data/geographic-recovery/directory/snapshot-a232ffa53321ffe1bd8111ab99d9178181cee0995d2ae15e75e078b453014145/provider_directory.json
npm run build
```

For another reviewed release, substitute its directory path after confirming its new CMS pins and field schema. Review the two output files as a unit. The committed 541,890-byte `public/data/texas-cms-providers.v1.json` is the compact Level 1 release. `src/data/provider-release.json` records its exact SHA-256, byte count and the two original source digests. The publisher verifies the source projection before writing, and `--check` compares both outputs byte for byte. Each packed observation occupies one line, making field changes reviewable. Committing the approved release keeps CI and static builds reproducible when government endpoints are unavailable. Raw CSVs, retrieval receipts and geographic or state-dependent research remain in the ignored workspace. [Explorer and exports](PROVIDER_EXPLORER.md)
