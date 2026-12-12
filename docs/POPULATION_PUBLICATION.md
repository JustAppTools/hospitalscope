# Static population publication

The approved release version is **1.0.0**, derived from the reviewed Phase 3A snapshot `322a5c8bfd7cb84851f82d47624a264be542bb432960dc067f0fb1750bfcd779`. This snapshots the two population products without allocating records across vintages. The original snapshot contains all analytical resolutions and the representative block points. The release only projects approved state and county attributes, tract partitions and 2024 display geometry. [Phase 3A provenance and source terms](POPULATION_DATA.md)

## Performance targets

Local production-preview targets are 1.5 seconds to the selectable county map on a fresh browser context, 2.5 seconds to a selectable map for the largest county tract partition, and 300 ms to update an indicator or selected county on an already loaded map. These targets are workstation checks. Network, decompression and device differences affect hosted performance.

Five fresh Chromium browser contexts at 1440 × 1050 on the local production preview reached the 254 selectable county polygons in a median 1,165 ms, with a maximum of 1,194 ms. Changing indicators took a median 57 ms and selecting a county with the keyboard took 40 ms. Harris County's 1,115 tract shapes appeared in a median 866 ms and a maximum of 959 ms. Timings include local browser automation and are distinct from hosted network measurements. The preview delivered 357,141 response body bytes on entry across the manifest, county profiles and county boundaries, or 358,041 bytes including response overhead. It compressed JSON profiles and the manifest and served the GeoJSON uncompressed.

| Artifact                                                  | Raw bytes | Gzip bytes (level 6) |
| --------------------------------------------------------- | --------: | -------------------: |
| Application entry JavaScript                              |   242,950 |               75,806 |
| Explorer JavaScript and CSS                               |    42,639 |               13,548 |
| Lazy map module and shared Leaflet JavaScript             |   150,424 |               43,933 |
| County profiles with Texas comparison                     |   673,006 |              194,625 |
| County display boundaries                                 |   134,022 |               36,319 |
| Release manifest                                          |    88,754 |               30,586 |
| Anderson County tract profiles and boundaries, 12 tracts  |    71,735 |               21,290 |
| Travis County tract profiles and boundaries, 290 tracts   |   820,346 |              239,729 |
| Harris County tract profiles and boundaries, 1,115 tracts | 2,934,042 |              859,454 |

The complete static build is 24,728,847 bytes. It includes all regional partitions for static-host distribution. The three data assets for initial entry are 895,782 bytes uncompressed or 261,530 bytes at gzip level 6. Keyboard selection, zoom and reset, and profile focus were exercised in Chromium. Widths of 320, 390, and 768 CSS pixels had no page-wide horizontal overflow.

## Reproduce and verify

Run at the repository root with Python 3.14.11, Node.js 24.15.0, and npm 11.12.1.

```sh
python -m pip install --only-binary=:all: --require-hashes -r requirements-population.txt
python -m data_pipeline.phase3a acquire
python -m data_pipeline.phase3a build
python -m data_pipeline.phase3a verify 322a5c8bfd7cb84851f82d47624a264be542bb432960dc067f0fb1750bfcd779
python -m data_pipeline.phase3b.publish
python -m data_pipeline.phase3b.publish --check
npm ci
npm run build
npm run dev
```

Open `#community-population-explorer`. For routine development from the committed artifacts, start at `npm ci`. The 2.105 GB original Census cache and local research snapshot are only needed to recreate the static release. The separate offline Phase 3A replay verified the approved snapshot again for Phase 3B.

The publisher checks the full snapshot manifest and all pinned input bytes. It compares the research source and indicator schema with the Census allowlist, validates the exact observation field sets, checks source vintage, identity and hierarchy, and retains only selected cells and approved provenance. It builds the display coverage from the pinned 2024 TIGER/Line polygons. `--check` independently regenerates every artifact and compares its bytes with the tracked release. Vite validates the manifest pin, original source metadata, asset list, digests, profile schemas and geometry GEOIDs without network access. The browser validates size and schema and verifies checksums wherever Web Crypto is available.

`public/population/` contains one manifest with indicator definitions, source pins, file digests, actual sizes and display quality. The county profiles include the statewide values, and a separate county map asset contains 254 features. Each county has its own tract data and geometry pair, fetched when the user opens that county’s tracts. No nationwide or statewide tract request is needed. Explicit runtime limits were 1.1 MB for initial county data and 5 MB for a single regional partition, both uncompressed. The generated release contains 511 files and 23,175,453 bytes total. CMS and fictional workspace data use independent lazy routes. [Display geography](DISPLAY_GEOGRAPHY.md)
