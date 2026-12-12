# Proximity sensitivity and computation

Only fictional campuses and fictional resident weights were used for these benchmarks, sensitivity tests and facility removal. The seed is `20261211`. The sample of 2,500 points has 24 fictional campuses, 160,014 represented weight and 17 exclusions. At full point scale, 449,044 is the count of Texas Census points, while the inputs and facility coordinates in the experiment are generated independently.

## Computational validation

| Fictional origins | Campuses | Wall time for assignment and summary | Peak process memory | Serialized summary / assignment JSONL | Independent brute-force sample | Maximum distance difference |
| ----------------: | -------: | -----------------------------------: | ------------------: | ------------------------------------: | -----------------------------: | --------------------------: |
|             2,500 |       24 |                              0.030 s |            46.6 MiB |                     833 B / 482,289 B |                            313 |             9.60 × 10⁻¹³ km |
|           449,044 |       24 |                              14.31 s |           335.9 MiB |                1,021 B / 86,361,478 B |                            301 |             8.62 × 10⁻¹³ km |

Each sample origin was compared against all 24 campuses using an independent scalar unit-vector cross/dot calculation. Both samples produced zero campus ID mismatches. The wall measurements cover assignment and the complete summary. The process high-water mark includes Python and its dependencies, source objects, and reporting. Tests include antimeridian, near-antipodal, exact ties, coordinate ranges and chunk order. Output sizes are uncompressed. Benchmarks use a local Windows workstation and report the observed run, with runtime and memory dependent on machine and workload.

## Population resolution and representative point methodology

The block-level mean was 20.500 km and the weighted median was 20.687 km in the fictional regional experiment. After grouping by GEOID and replacing all represented points within a group with a spherical population-weighted center, each resolution preserved the 160,014 assigned weight. The engine also accepts external coarse geography representative points when its coverage cases are independently available. The coordinate-shift experiment illustrates the effect of an alternative point convention. Its generalization to real block internal points would need validation.

| Fictional variant                       | Point count | Change in weighted mean | Change in weighted median |
| --------------------------------------- | ----------: | ----------------------: | ------------------------: |
| Block-group population-weighted centers |          64 |      −0.136 km (−0.66%) |        −2.037 km (−9.85%) |
| Tract population-weighted centers       |          16 |      −0.139 km (−0.68%) |       −2.376 km (−11.49%) |
| County population-weighted centers      |           2 |      −1.076 km (−5.25%) |        −0.504 km (−2.43%) |
| Block points shifted 0.01° east         |       2,500 |      +0.383 km (+1.87%) |        +0.385 km (+1.86%) |

Using a 250 m campus radius left the deliberately well-separated assigned sites stable in the regional benchmark. It made 1,652 and 4,316 fictional resident weight unresolved at the 10 and 25 km thresholds. All represented weight remained within 50 km. Targeted fixtures show that an overlapping campus radius can make a nearest ID unresolved, an unknown possible location can affect every origin and an alternative across a simulated boundary can change the assignment. These are deterministic sensitivity cases. Future mixed-period comparisons would require different observed population or service releases under separate provenance and would measure a combination of temporal changes. There was no simulated replacement of 2020 weights with ACS and no empirical resolution sensitivity calculation.

## Hypothetical fictional removal

Removing the fictional campus with the largest assigned weight from the exhaustive fictional network increased distance and changed campus assignment for 81,077 weight. The weighted mean increased by 28.103 km and median by 48.108 km. At 25 km, within-threshold weight moved from 116,486 to 61,262. The excluded weight stayed 17. All 160,014 represented weight still had an alternative in the exhaustive experiment. With a hypothetical 25 km lower bound to external alternatives, rechecking after removal made 55,224 previously assigned weight unresolved, illustrating why coverage from a valid baseline cannot be carried into a removal scenario. The invariant tests check that removal cannot improve the minimum distance where both assignments are resolved.
