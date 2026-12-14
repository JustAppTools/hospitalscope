# Geographic aggregation for community reports

Texas state ID `48`, five-digit county GEOIDs and eleven-digit tract GEOIDs are text. Each area accepts only approved members. Duplicate IDs, a county and any of its tracts, and Texas and any of its descendants are rejected within one area. A custom area can mix a county with a tract in another county. Separate study and reference groups may overlap and are labeled accordingly.

Single geographies read the approved Phase 3B profile. Custom areas require equivalent, complete source components and 2024 geography for each ACS measure. Sum additive counts, and sum the component numerators and denominators before calculating a share. Zero is a value, and a zero denominator yields unavailable. Partial members and missing values are visible in the raw profile data, exports and coverage counts. One unavailable component withholds an otherwise additive aggregate. Independent ACS evidence remains descriptive.

Combined medians cannot be computed from released geographic medians. Density divides the compatible ACS population by the sum of official 2024 TIGER/Line land area in square kilometers. It scales the population MOE by the same land denominator. Simplified map shapes provide display context. Their areas and intersections are never used in the calculations.

The April 1, 2020 headcount and group quarters use the original 2020 geography and logical record numbers carried by the audited Phase 3B release. They aggregate independently in the corresponding 2020 hierarchy. Matching identifiers alone do not demonstrate comparable footprints. Reports do not calculate growth between the headcount and ACS estimate or substitute one population for the other.

[Population data](POPULATION_DATA.md) · [Approved display geography](DISPLAY_GEOGRAPHY.md) · [Validation cases](COMMUNITY_HEALTH_REPORTING.md#texas-verification-cases)
