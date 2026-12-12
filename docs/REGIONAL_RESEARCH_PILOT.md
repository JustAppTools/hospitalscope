# Wichita–Clay regional research pilot

The population study includes Wichita and Clay counties, Texas. Wichita Falls provides a compact urban center and Henrietta and the surrounding Clay County blocks provide a rural counterpart. Sherman–Denison and Fannin County offered a larger collection of potential sites and edge alternatives. Texarkana and Cass County offered a second rural contrast, but the metropolitan core already spans two states and adds a second population-release integration problem. Wichita–Clay was selected for its compact Texas population and suitable test of the Red River boundary with accessible Texas and Oklahoma sources. The choice preceded individual campus adjudication. [Wichita Falls Census QuickFacts](https://www.census.gov/quickfacts/fact/table/wichitafallscitytexas/PST045224) · [Clay County Census QuickFacts](https://www.census.gov/quickfacts/claycountytexas)

The separate candidate search covers Archer, Baylor, Clay, Jack, Montague, Wichita, Wilbarger, Wise, and Young counties in Texas and Comanche, Cotton, Jefferson, Love, Stephens, and Tillman counties in Oklahoma. The federal capture also includes Arkansas, Louisiana and New Mexico for comparison across nearby states. The candidate count is a workload target. Extend beyond the frozen county search if an outside alternative could change either a baseline or removal result. The regional investigation only addresses domestic alternatives. The Mexican hospital inventory was outside this study and cross-border assertions cannot be generalized to southern Texas.

## Protocol

The [machine-readable protocol](../data_pipeline/phase3c/protocol.json) was frozen at commit `c5cb53d` on December 11, 2026, at 10:16:26 p.m. Central time, before assessment of the final candidate set. The LF-normalized committed file SHA-256 is `d120e9fe173e2029f34f3582f748d3233185ffae9ce8665dda374fe4aa514814`. Facility evidence is assessed as of December 11, 2026. Positive evidence must be dated within the preceding 365 days or carry an explicit period covering the reference date. An effective closure remains adverse evidence unless independently resolved. Dated administrative, construction, licensing and reimbursement records establish only the facts they actually report.

1. **Provider observation.** Validate eligible CMS source fields and preserve provider IDs and original source dates.
2. **Geographically located record.** Require dated, documented official premises evidence for an occupied hospital building or service entrance, an uncertainty radius of at most 250 m, and documented reuse rights. A parcel address, road match, or locator coordinate without a point definition is insufficient.
3. **Corroborated physical campus.** Reconcile the CCN and physical campus using a separate source lineage. Independently check the occupied premises with a different organization and lineage. The measured point offset plus the independent source's uncertainty must fit within the claimed radius. Keep each site under a shared CCN distinct.
4. **Service eligibility.** Require positive dated and campus-specific operation, service and general-public access. Classify general acute inpatient and general emergency independently. An acute care or critical-access label is a lead for inpatient review. A rural emergency hospital can be considered for emergency proximity on its evidence and lacks inpatient eligibility under the designation. Psychiatric, pediatric, rehabilitation, long-term, specialty, military, IHS and restricted sites require explicit review of relevant service and general-public eligibility. Evidence of a referral, trauma level, reported beds, or CMS certification supports only its own field.

Apply a further network-level gate to facility lineage, service evidence and permission, population evidence, field provenance, reproducible calculation, documented coverage and content verification. This individually adjudicated pathway is designed to bound error for a particular regional network. The [Phase 2B.1 holdout](GEOGRAPHIC_RECOVERY.md) remains the record for the earlier statewide geographic validation.

## Population and search geometry results

| 2020 Census geography | Enumerated | Represented | Excluded | Group quarters in represented weight |
| --------------------- | ---------: | ----------: | -------: | -----------------------------------: |
| Clay County           |     10,218 |      10,218 |        0 |                                   72 |
| Wichita County        |    129,350 |     129,350 |        0 |                               11,128 |
| Total                 |    139,568 |     139,568 |        0 |                               11,200 |

The verified Phase 3A snapshot supplies 3,531 block representative points. Their GEOIDs retain county, tract and block-group hierarchy. The population reference is April 1, 2020. The native NAD83 coordinates are carried through EPSG:1188 using its zero-translation transformation and quoted 4 m operation accuracy. Campus distances remain unavailable. A future calculation with a dated 2026 network and 2020 Census weights would be mixed-period. [Population geography](POPULATION_GEOGRAPHY.md) · [EPSG operation](https://epsg.io/1188)

The following table gives population weight where a conservative modeled distance to omitted search space exceeds a stated threshold. This test uses the geometry of the county union alone. Restricting the search to Texas leaves nearly the entire population without a 25 km boundary guarantee. Including Oklahoma expands the geometric guarantee, while 5,288 residents still lack a 50 km guarantee. Candidate uncertainty and omissions within the search area remain independent of this test.

| Search geography                   | Bound >10 km | Bound >25 km | Bound >50 km |
| ---------------------------------- | -----------: | -----------: | -----------: |
| Study counties                     |       18,052 |            0 |            0 |
| Texas search counties              |      113,674 |        3,019 |            0 |
| Texas and Oklahoma search counties |      139,568 |      139,568 |      134,280 |

All 139,568 represented residents have unresolved facility coverage in both service models. Assigned, verified-unassigned and excluded weights are each zero. None of these population weights means that a resident lacks a nearby hospital. The [facility validation](FACILITY_NETWORK_VALIDATION.md) explains why the candidate inventory could not support observed assignments.
