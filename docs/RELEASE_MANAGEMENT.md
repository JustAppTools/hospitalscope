# Release promotion and rollback

The state publisher verifies both candidate release folders and checks their nested manifest hashes. It stages each complete state directory on the same filesystem and renames it to the immutable manifest-derived path. It writes the active coverage pointer and its corresponding build pin after state manifests and assets verify. The production build checks both pointers and rejects partial, modified or unexpected assets. Review the pin and pointer together, and promote a whole static build on any future host.

Archive a verified deployment bundle with its HTML, browser resources, integrity pin and release files. A prior bundle preserves the original approved data required by archived report configurations. Retiring a state requires a new reviewed directory and coverage selection. Hold older bundles outside the active site to keep its file count bounded.

The local release command archives the built site by hashing its sorted inventory. Promotion and rollback both verify every file before atomically updating the local pointer. The synthetic rollback test selects an earlier bundle and confirms a modified bundle cannot replace it. The actual pilot rehearsal promoted two validated static builds, rolled back to the earlier one, and restored the newer build. These operations run inside the ignored research workspace.

```powershell
python -m data_pipeline.phase7a.release archive
python -m data_pipeline.phase7a.release promote APPROVED_BUNDLE_SHA256
python -m data_pipeline.phase7a.release rollback PREVIOUS_BUNDLE_SHA256
```

For a future authorized deployment, revalidate entry documents and bind the global coverage pointer to their compiled pin. Use longer caching for immutable content paths. [Hosting feasibility](STATIC_HOSTING_ASSESSMENT.md)
