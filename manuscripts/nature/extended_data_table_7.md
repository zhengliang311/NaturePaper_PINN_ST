# Extended Data Table 7 | Probabilistic measurements for sampled road-supply histories

## a, Component scores across four synthetic supply histories

| Dimensionless target component | Unconditioned prior CRPS | Conditioned CRPS |
| --- | ---: | ---: |
| Normalized physical-road inventory | 0.1167202 | 0.0149635 |
| Current capacity-loss fraction | 0.2562790 | 0.0478584 |
| Future capacity-loss fractions | 0.1134713 | 0.1606497 |
| Equal-weight composite | 0.1621569 | 0.0744905 |

The three semantic components receive equal weight. Scores are first averaged over the three prediction times and two observation schemes within each complete supply history, then equally over the four histories. Prediction times, scalar targets and observation schemes are not additional sampled events. Each physical-road inventory is divided by its 37.5-vehicle jam storage.

## b, Composite scores for individual supply histories

| Supply history | Unconditioned prior CRPS | Conditioned CRPS |
| --- | ---: | ---: |
| Case 1 | 0.1819648 | 0.0691325 |
| Case 2 | 0.1714075 | 0.0394065 |
| Case 3 | 0.1273715 | 0.0826178 |
| Case 4 | 0.1678836 | 0.1068053 |

Each row uses the same within-history averaging as panel a. Cases 1–4 correspond to the four sampled histories in their generation order; cases 1, 3 and 4 begin with zero internal passage capacity. The 32 prior particles were sampled separately from these histories. The histories and all predictive observation means use the same continuous cumulative-flow model. Passage observations follow a Poisson law; spatial mean-density observations follow a normal law with standard deviation 0.005 vehicles m$^{-1}$, truncated to the physical density range. These are prescribed synthetic observation assumptions.

## c, Prediction and marginal-interval containment at 2,170 s

| Supply history | Count-conditioned CRPS | Density-augmented CRPS | Density-augmented effective support | Inventory interval containment | Current-loss interval containment | Future-loss interval containment |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Case 1 | 0.1260380 | 0.0369269 | 1.108213 | 0/3 | 0/1 | 0/3 |
| Case 2 | 0.0179268 | 0.0134194 | 1.000000 | 3/3 | 0/1 | 0/3 |
| Case 3 | 0.1451855 | 0.0149573 | 1.000000 | 2/3 | 1/1 | 3/3 |
| Case 4 | 0.1839673 | 0.1823312 | 3.083704 | 3/3 | 1/1 | 0/3 |

The count-only scheme has 51 available records; density augmentation gives 84. Effective support is $1/\sum_i w_i^2$ for the finite posterior particle weights. Containment columns refer to the density-augmented central 95% marginal intervals, with three inventory, one current-loss and three future-loss targets. Future targets are evaluated at 2,250, 2,450 and 2,650 s. Concentration and lower composite CRPS do not imply interval calibration. The four histories provide development evidence under an assumed generator, not held-out evaluation or measurements of real incidents.

## d, Early recovery forecasts after conditional integration

| Supply history | Sampled prior recovery CRPS | Integrated prior recovery CRPS | Sampled conditioned recovery CRPS | Integrated conditioned recovery CRPS |
| --- | ---: | ---: | ---: | ---: |
| Case 1 | 0.1664542 | 0.1826789 | 0.1605888 | 0.1488699 |
| Case 2 | 0.0998582 | 0.0516481 | 0.0353360 | 0.0279575 |
| Case 3 | 0.1037524 | 0.0488612 | 0.2096809 | 0.0791771 |
| Case 4 | 0.0838205 | 0.0461116 | 0.1658060 | 0.0671073 |
| Equal-history mean | 0.1134713 | 0.0823249 | 0.1428529 | 0.0807780 |

This comparison uses only the 1,270 s prediction, before the earliest possible restoration at 1,380 s. The initial-capacity proposals and their weights are unchanged; unobserved restoration variables are integrated under the ideal continuous uniform law. Scores are equally averaged over the two existing observation schemes within each history, then over the four used development histories. Current inventory and capacity-loss components remain unchanged; the early conditioned composite CRPS is 0.0708495 with sampled restoration and 0.0501578 after integration. Case 1's prior recovery score increases despite the lower average. All three integrated future-loss intervals contain the evaluation truth in each early panel, but their dependent containment does not establish population calibration. The ideal-law integration is not an identical-law identity for the U53 numerical-grid sampler. Panels a–c and the original later predictions are unchanged.

Source data: [Marginal scores, intervals and finite predictive support](figures/source_data_extended_data_table_7.json); [Sampled capacity histories](figures/source_data_extended_data_table_7_supply_histories.json); [Early recovery integration](figures/source_data_extended_data_table_7_early_recovery.json).
