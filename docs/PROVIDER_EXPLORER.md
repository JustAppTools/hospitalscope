# Texas Provider Explorer

The Explorer displays 2,070 Level 1 observations from the two pinned CMS releases, representing 1,602 distinct CMS Certification Numbers (CCNs). CMS POS contributes 1,600 observations from Q3 2026. Care Compare contributes 470 from its November 12, 2026 Hospital General Information release. The sources share 468 identifiers. An identifier can cover multiple physical campuses and a campus can have several source observations. [Source assessment](DATA_SOURCES.md) · [Publication levels](PUBLICATION_READINESS.md)

## Browse and compare

Open **Texas Provider Explorer** from the workspace navigation. Search by provider name, CCN, city or ZIP code. Search ignores case, accents and punctuation, and every entered word must appear in one of the searchable fields. Combine classification, ownership, source, CMS program status, emergency reporting and history filters. Sort from table headers or the mobile sort control. Pagination and exports operate on observations rather than deduplicated campuses.

The initial **Contemporary evidence** view includes 663 active-coded POS rows and all 470 Care Compare rows. The separate history options cover all observations, the 936 reported POS terminations, and the one unresolved POS status. CMS certification and emergency service fields are dated source claims. Program termination records a participation change. Physical closure and current service or operating status require separate evidence.

Select a provider name to inspect every available observation for that CCN, including observations outside the current filters. Details include reported address, classification, ownership, program participation, initial certification survey date, termination date when available, emergency reporting, provenance and quality flags. The POS county field is a reported FIPS code, while Care Compare supplies a county name. The record number counts CSV data rows starting at one, after the header.

The comparison shows POS and Care Compare fields alongside each other. Known names and address components are compared after case and whitespace normalization. Postal comparisons use ZIP5, while the details retain the reported ZIP+4 if supplied. Differences are reported without adjudicating provider or campus identity. County, classification and ownership use distinct source definitions. Missing, unknown, not applicable, conflicting and unverified states stay explicit. Reporting periods are shown as distinct dated evidence, and the interface does not use an unavailable emergency response as a reported “No.”

## Inventory overview

Overview counts the entire approved release, including historical evidence. The source, reported city, classification and ownership distributions count observations. The POS status distribution uses the 1,600 POS observations as its denominator, and the emergency reporting distribution uses the 470 Care Compare observations. Reported city is a text field, so spelling variants and unidentified locations affect the distribution. The top-city view shows only the leading categories and declares its full denominator. The interface uses visible counts and text labels alongside graphical bars.

## Exports

Choose **Filtered observations** to download all current matches across pages in the selected order, or **All observations** for the full approved directory in source order. Both formats include their scope, the observation-based unit, source timing, provenance, attribution and methodology. JSON emits each field as a value, state and per-field source reference. CSV includes status columns next to every value, the source release, SHA-256, CSV record number and the source column map. The full source attribution and methodology URL travel with the export.

CCNs are strings in JSON. CSV emits the literal identifier inside a quoted cell. Import that field as text in spreadsheets to retain any leading zeros. CSV also quotes and escapes all cells and prefixes potentially formula-like values with an apostrophe, including values beginning with formula markers after whitespace or control characters.

## Release boundary

The application uses the compact, versioned static release verified against the two original CMS files. Source tables and field column mappings are explicit. The build checks the file digest, shape, source allowlist and observation totals without network access. The browser loads the release only on the Provider Explorer route, verifies its size and checks its SHA-256 where Web Crypto is available, then validates the dataset before rendering. Neither validation nor browsing consumes the restricted workspace. [Reproduction](DATA_PIPELINE.md#reproduce-the-phase-2c-static-release)

The original Phase 2B and Phase 2B.1 location decisions still apply. The Explorer has no campus points or accessibility eligibility. The existing Hospital Explorer map and Impact Simulator use the separate fictional dataset. [Geographic findings](GEOGRAPHIC_RECOVERY.md) · [Limitations](LIMITATIONS.md)
