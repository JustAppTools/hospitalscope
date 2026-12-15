# State publication and reproduction

The active [coverage manifest](../public/pilot/coverage.json) binds a manifest for each of the three states. Oklahoma and Louisiana use immutable state directories derived from their manifest digests. The [Texas manifest](../public/pilot/texas-manifest.json) references the original approved artifacts at their existing paths. Each state manifest binds its coverage, geography vintages and source releases. Nested Census, finance and historical manifests bind their own assets. Content digests check integrity. The reviewed repository revision supplies the trust anchor. The publisher and Vite build fail for missing, incompatible, changed or unexpected active assets.

| State     | Assets under the state manifest | Bytes under the state manifest |
| --------- | ------------------------------: | -----------------------------: |
| Texas     |                           1,140 |                     30,344,057 |
| Oklahoma  |                             326 |                      6,310,397 |
| Louisiana |                             360 |                      8,002,027 |

Asset counts exclude the three state manifests. The full deployment also includes the coverage pointer, a lazy Texas search index, browser code, styles, fonts and the synthetic map context.

Use [the established source-cache workflows](DATA_PIPELINE.md) for the existing inputs. The [six new Census archive pins](../data_pipeline/phase7a/sources.json) include exact official URLs, byte counts, and SHA-256 values. Use pinned Python 3.14.11, Node 24.15.0 and npm 11.12.1.

```powershell
Set-Location D:/Creation/HospitalScope
python -m pip install --only-binary=:all: --require-hashes -r requirements-data-dev.txt -r requirements-population.txt
python -m data_pipeline.phase7a.population --acquire
python -m data_pipeline.phase7a.institutions
python -m data_pipeline.phase7a.publish --check
python -m data_pipeline.phase7a.verify
npm.cmd ci
npx.cmd playwright install chromium
npm.cmd run build
npm.cmd run preview -- --host 127.0.0.1 --port 4174 --strictPort --base /hospitalscope/
```

From a second PowerShell at the repository root, use `node scripts/verify-pilot.mjs` for production case verification, state switching and screenshots. Use `python -m data_pipeline.phase6.verify` and `node scripts/verify-community.mjs` for the archived Texas cases and matched network profiles. The committed pilot assets also support a build without the source caches. Use `python -m data_pipeline.phase7a.publish` only for promoting independently verified local state candidates. Results remain in `.hospital-data`. [Release management](RELEASE_MANAGEMENT.md)
