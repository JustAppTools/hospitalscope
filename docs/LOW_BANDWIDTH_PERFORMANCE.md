# Low-bandwidth performance

Community Reports opens with text, an accessible geographic list and the selected state's compact profiles. The atlas and report map each have a keyboard-accessible activation control. Full provider and institutional indexes, tract data and tract boundaries load on demand. Verified requests are shared in memory. Navigation cancels a request once its final consumer leaves. Search loads the Texas name index on first use. [Architecture](NATIONAL_ARCHITECTURE.md)

## Production measurements

These are medians of three fresh Chromium contexts on one Windows workstation. The mobile profiles use a Pixel 7 viewport and 4× CPU throttling. Standard mobile applied 10 Mbps downstream and 60 ms latency. The constrained profile applied 1.6 Mbps and 150 ms. Transfers are browser-reported bytes from the local Vite preview. The measurements cover the local build.

| Milestone                                                                       |        Desktop |  Standard mobile | Constrained mobile |
| ------------------------------------------------------------------------------- | -------------: | ---------------: | -----------------: |
| Texas preview, Phase 6 → Phase 7A                                               | 1,005 → 493 ms | 2,071 → 1,840 ms |   4,746 → 2,712 ms |
| Oklahoma preview, Phase 7A                                                      |         498 ms |         1,713 ms |           2,932 ms |
| Switch from Oklahoma to Louisiana                                               |          70 ms |           393 ms |             955 ms |
| Both maps, measured from initial navigation and explicit activation in Phase 7A | 1,020 → 964 ms | 3,170 → 3,356 ms |   6,364 → 6,072 ms |
| Both maps, measured from explicit activation in Phase 7A                        |         479 ms |         1,496 ms |           3,314 ms |
| County change after warm-up                                                     |     77 → 82 ms |     523 → 520 ms |       502 → 542 ms |
| First tract preview                                                             |   390 → 382 ms | 2,175 → 2,215 ms |   5,562 → 5,540 ms |
| Warm tract change                                                               |    92 → 128 ms |     643 → 753 ms |       372 → 786 ms |
| Warm multiregion change                                                         |    99 → 105 ms |     678 → 730 ms |       486 → 714 ms |

The Texas initial transfer fell from 609,718 to 249,912 bytes (59.0%). Oklahoma transferred 235,165 bytes. The initial preview met the 400,000-byte budget and the 1,500 / 3,000 / 4,000 ms budgets across all three profiles. Warm selection changes met the desktop 200 ms budget. The 400 ms mobile warm-selection target remains open. The constrained first-tract preview still takes about 5.5 seconds. The Phase 7A map milestone includes two manual activations after the initial preview. Small timing changes should be read in the context of three local samples.

Reproduce with a production build served on port 4174 under the repository base, then run `node scripts/verify-community.mjs` and `node scripts/verify-pilot.mjs`. These commands store measurements locally. [Build and verification commands](STATE_PUBLICATION.md)
