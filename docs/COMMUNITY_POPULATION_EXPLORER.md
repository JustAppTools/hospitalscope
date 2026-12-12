# Community Population Explorer

Open **Community Population Explorer** from the workspace navigation. The default view displays the Texas county map and selects Travis County. Search the geographic list by official Census name or GEOID. Select a geography in the list or map to inspect its profile, or choose **Explore tracts** to load data for the selected county. The accessible geographic list shows the same indicator values as the map and can be ordered by name or value. Search and selection leave the statewide map thresholds fixed.

## Profiles and comparisons

Each profile labels the April 1, 2020 decennial count separately from the 2020–2024 ACS period estimate. The profile includes the source geography vintage, Census GEOID, land area, density, group quarters, and the 25 ACS indicators. Tract names identify Census statistical areas. County and tract GEOIDs link separately dated observations within a profile. Matching identifiers alone cannot establish that boundaries are identical. [Indicator catalog](DEMOGRAPHIC_INDICATORS.md) · [Population sources](POPULATION_DATA.md)

Choose two or three counties and an indicator in **Compare counties**. Add the published Texas statewide result with the Texas checkbox. Tract browsing compares the selected tract with its containing county and Texas. All comparison rows use the same ACS period, units and statistical universe. County and tract maps use their own statewide quantile breaks. These breaks remain fixed when panning, filtering, or choosing another county within the same level. Tied cut points are combined.

Percentile cut points show where values fall in the Texas distribution for data with different units and ranges. Equal-width bins can concentrate most geographies into one class for skewed indicators such as population. Policy thresholds require independent program definitions. Dashed shapes and the labeled geographic list expose unavailable data and open-ended medians.

When available, reports include the numerator estimate, statistical denominator, margin of error, and percentage. For proportions, the comparison chart and interval column show the derived percentage. Other indicators show their value in the original units. Percent intervals are bounded at 0 and 100. For counts and density the lower display bound is zero. An open-ended median appears as a reported bound, with its Census annotation and without a numeric interval or map class. A controlled margin retains its annotation. The visual interval chart has a corresponding readable table. Cross-community differences are descriptive. Large margins stay visible, and a separate test is required for statistical significance. [Uncertainty methodology](STATISTICAL_UNCERTAINTY.md)

## Research exports

Download the selected profile, all Texas county profiles, a selected comparison, a loaded county tract partition, or the current indicator for the geographic search results, across all pages. Exports include the release version, snapshot and publication digests, source products, reporting periods, Census attribution, and definitions and units. ACS cells are the published or derived estimate and margin of error, with any source states and annotation tokens. Decennial counts are separate in JSON and in their own source rows in CSV. Source variables, release-file digests and Census geographic keys provide field-level lineage. The 2020 counts trace to the original legacy-file logical records.

JSON keeps GEOIDs as strings. CSV quotes all values, encodes compound state cells as JSON text, and neutralizes formula-like prefixes. Import geographic identifier columns as text to preserve leading zeros. [Publication reproduction](POPULATION_PUBLICATION.md)

The Provider Explorer and Community Population Explorer share workspace navigation. Provider source-reported county evidence and verified physical campus identity are distinct, so these views have no automatic geographic joins or provider-to-population ratios. Community characteristics can guide descriptive research. Estimates of healthcare needs, shortages, and accessibility require separate evidence. [Facility publication gates](PUBLICATION_READINESS.md)
