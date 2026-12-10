# Phase 2A data pipeline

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
