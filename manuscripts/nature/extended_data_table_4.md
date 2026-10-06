# Extended Data Table 4 | Finite-candidate inference of road inventory, supply-loss severity and recovery

## a, Marginal predictive scores

| Issue time (s) | Observation design | State CRPS | Severity CRPS | Recovery CRPS | Equal-weight overall CRPS | Available observations | Effective atoms |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 1,270 | Uniform prior | 0.0103064328 | 0.0625000000 | 0.1263020833 | 0.0663695054 | 0 | 8.000000 |
| 1,270 | Boundary counts | 0.0058746991 | 0.0319992450 | 0.1271482483 | 0.0550073975 | 15 | 7.401094 |
| 1,270 | Boundary counts + two spatial-mean density zones | 0.0058746991 | 0.0319992450 | 0.1271482483 | 0.0550073975 | 24 | 7.401094 |
| 1,470 | Uniform prior | 0.0637252362 | 0.0625000000 | 0.1263020833 | 0.0841757732 | 0 | 8.000000 |
| 1,470 | Boundary counts | 0.0012252723 | 3.613293 × 10⁻⁸ | 0.1302043739 | 0.0438098941 | 23 | 4.003043 |
| 1,470 | Boundary counts + two spatial-mean density zones | 0.0012252362 | 3.780316 × 10⁻¹¹⁰ | 0.1302083333 | 0.0438111898 | 37 | 4.000000 |
| 2,170 | Uniform prior | 0.0600995943 | 0.0976562500 | 0.1263020833 | 0.0946859759 | 0 | 8.000000 |
| 2,170 | Boundary counts | 0.0027232581 | 0.0099764432 | 0.0332547430 | 0.0153181481 | 51 | 1.802781 |
| 2,170 | Boundary counts + two spatial-mean density zones | 0.0027232581 | 0.0099764432 | 0.0332547430 | 0.0153181481 | 84 | 1.802781 |

CRPS is the continuous ranked probability score; lower values are better. State scores average the three road inventories normalized by their respective jam storage of 37.5 vehicles. Severity is one minus the internal passage-capacity fraction at the issue time. Recovery scores average this same normalized supply loss at 2,250, 2,450 and 2,650 s. The overall score assigns one-third weight to each component. All scores are dimensionless. The uniform prior contains eight candidates, comprising two initial supply-loss severities and four recovery profiles. Effective atoms are $1/\sum_j w_j^2$, where $w_j$ are the normalized candidate weights; this quantity describes finite candidate support.

Boundary counts are temporally retained 15-s passage counts at signals J1 and J2 and the downstream exit. The density observations are spatial means over the fixed 100–125 m zone in the second road and the 75–100 m zone in the third road, measured from each road entrance. Available observations include only measurements received by the corresponding issue time. Synthetic observations are taken from the 6.25 m/0.25 s cell transmission model without added sensor noise; the observation likelihood uses fixed working variances.

## b, Truth containment within central 95% marginal intervals

| Issue time (s) | Observation design | State targets contained / 3 | Severity targets contained / 1 | Recovery targets contained / 3 |
| --- | --- | ---: | ---: | ---: |
| 1,270 | Uniform prior | 0 / 3 | 1 / 1 | 3 / 3 |
| 1,270 | Boundary counts | 0 / 3 | 1 / 1 | 3 / 3 |
| 1,270 | Boundary counts + two spatial-mean density zones | 0 / 3 | 1 / 1 | 3 / 3 |
| 1,470 | Uniform prior | 1 / 3 | 1 / 1 | 3 / 3 |
| 1,470 | Boundary counts | 0 / 3 | 1 / 1 | 3 / 3 |
| 1,470 | Boundary counts + two spatial-mean density zones | 0 / 3 | 1 / 1 | 3 / 3 |
| 2,170 | Uniform prior | 3 / 3 | 1 / 1 | 3 / 3 |
| 2,170 | Boundary counts | 2 / 3 | 1 / 1 | 3 / 3 |
| 2,170 | Boundary counts + two spatial-mean density zones | 2 / 3 | 1 / 1 | 3 / 3 |

Intervals use weighted candidate-CDF quantiles and may be degenerate. Containment is evaluated strictly against the original numerical road inventories and prescribed capacity fractions, without a numerical tolerance. The counts describe marginal containment in one deterministic scenario, not population calibration or independent traffic replications.

At 1,270 and 1,470 s, the four recovery profiles have identical available observation prefixes conditional on initial severity; their conditional weights remain exactly 1/4 under both observation designs. The density observations produce no additional overall score reduction at 1,270 or 2,170 s. At 1,470 s, they slightly increase the overall score from 0.0438098941 to 0.0438111898, despite reducing the state and severity scores. Before recovery begins, the recovery score exceeds its prior value under both designs.
