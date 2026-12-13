# HospitalScope visual identity

The design takes its cues from a research atlas and institutional publication. Georgia headings, warm paper surfaces, violet annotations and thin rules organize the material. An original layered geographic mark replaces the previous pulse symbol and serves as favicon. The horizontal header replaces the desktop sidebar and uses native disclosures for grouped links. [Design system](DESIGN_SYSTEM.md)

The Overview is a coverage catalog. Providers uses a date-aware directory ledger with explicit source context. Population puts an expandable atlas ahead of detailed geography and comparison views. Finance uses analytical tables and plots with adjacent exact values and provenance. Both synthetic views identify fictional inputs and retain shape-coded maps and the comparison workflow. Reference pages use restrained editorial sections and source links.

Before images were captured at the Phase 5B build. The final capture script records existing workspaces and both historical views at 1,920, 1,440, 1,024, 768, 390 and 320 CSS pixels. It stores screenshots and document widths in the ignored research workspace. Keyboard and accessibility checks are part of the production Chromium suite. The local screenshot paths are `.hospital-data/phase5c/before` and `.hospital-data/phase5c/after`. [Capture script](../scripts/capture-workspaces.mjs)

The measured contrast ratios on the main surface were 14.80:1 for primary text, 6.38:1 for muted text and 7.42:1 for the brand accent. The focus color on the application canvas measured 6.07:1. The browser checks included narrow-screen and disclosure behavior. These results describe the tested views and token pairs.

Visual review identified an overlap between the wordmark and the menu at 320 pixels. The narrow header uses a smaller mark and wordmark, and a browser test now checks that their bounds stay clear of the menu. The final captures use the corrected header.
