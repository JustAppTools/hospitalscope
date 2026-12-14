# Descriptive peer benchmarks

The default uses the same reported CCN facility classification, CMS source cohort and actual fiscal-end year. An eligible annual period must be within 92 days of the subject end date. A CCN with competing reports within the cohort supplies no peer observation. All records of the subject CCN are excluded. The interface supports additional matches for rurality, bed scale, control and approved teaching FTE evidence. A requested match requires observed comparable categories.

At least 20 valid measurements are required by default. This project threshold is a descriptive safeguard. A missing measure lowers the valid denominator. Documented unusual values remain in the primary sample. Nearest-rank P10, P25, P50, P75 and P90 use one-based ceilings. The subject's descriptive percentile is (100(n_{less}+0.5n_{equal})/n). Selected-report differences and interquartile widths use native units, including percentage points for margins. On-screen statistics and exports show the eligibility definition and sample counts. Optional settings test 10 and 30 valid peers, 183 days, and removal of relevant margin or occupancy anomalies. [Frozen protocol](PHASE_5C_PROTOCOL.md)

## Reproduced reference comparisons

| Subject, cohort | Indicator                | Valid peers |  Peer median | Subject percentile |
| --------------- | ------------------------ | ----------: | -----------: | -----------------: |
| 450024, 2024    | Net patient revenue      |         147 | $122,625,589 |              83.67 |
| 450024, 2024    | Patient-service margin   |         147 |      7.2507% |               6.12 |
| 451323, 2024    | Net patient revenue      |          63 |  $13,848,077 |              80.95 |
| 451323, 2024    | Reported period-end beds |          63 |           24 |              76.19 |

Matching on bed scale for 450024 reduced 147 revenue observations to 46 and changed the median to $497,190,205. Matching rurality for 451323 yielded six valid revenue peers, so the benchmark was withheld. Removing flagged margin observations for 450024 reduced 147 valid margins to 140 and changed the median from 7.2507% to 7.9783%. Widening the end-date tolerance to 183 days did not change either example's revenue sample. These comparisons indicate sensitivity to modeling decisions. They provide no sampling confidence intervals or quality ratings.
