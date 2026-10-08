# Extended Data Table 8 | Learned traffic-state and road-supply prediction

## a, Component scores across four synthetic tuning events

| Dimensionless target component | Direct marginal regression CRPS | Conservative learned-supply CRPS |
| --- | ---: | ---: |
| Normalized physical-road inventory | 0.0904762 | 0.0449220 |
| Current capacity-loss fraction | 0.1444212 | 0.0694336 |
| Future capacity-loss fractions | 0.2574682 | 0.2324196 |
| Equal-weight composite | 0.1641219 | 0.1155917 |

The three semantic components receive equal weight. Each score first averages the three prediction times and two observation schemes within one event, then equally over four events. Each road inventory is divided by its 37.5-vehicle jam storage. Both estimators use the same available measurements, missingness, clocks and executed signal history, with supervision from the same eight training events.

## b, Event-averaged composite and recovery scores

| Synthetic tuning event | Direct composite CRPS | Conservative composite CRPS | Direct recovery CRPS | Conservative recovery CRPS |
| --- | ---: | ---: | ---: | ---: |
| Event 1 | 0.1524914 | 0.0784163 | 0.2629643 | 0.2102408 |
| Event 2 | 0.1271536 | 0.0941154 | 0.2122637 | 0.1596612 |
| Event 3 | 0.2435621 | 0.1986327 | 0.4401699 | 0.4128904 |
| Event 4 | 0.1332804 | 0.0912024 | 0.1144748 | 0.1468858 |

Events are displayed in generation order. The conservative estimator improves every event's composite score but worsens Event 4's recovery component. Future targets are the local capacity-loss fractions at 2,250, 2,450 and 2,650 s.

## c, All predictions at 2,170 s

| Event | Observations | Direct composite CRPS | Conservative composite CRPS | Conservative effective sample size | Inventory containment | Current-loss containment | Future-loss containment |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Event 1 | Counts | 0.1716089 | 0.1618059 | 1.128216 | 3/3 | 1/1 | 1/3 |
| Event 1 | Counts and density | 0.1579721 | 0.0971799 | 1.000000 | 0/3 | 0/1 | 0/3 |
| Event 2 | Counts | 0.1317704 | 0.0686192 | 1.874111 | 3/3 | 1/1 | 2/3 |
| Event 2 | Counts and density | 0.1640458 | 0.2994458 | 1.000000 | 0/3 | 0/1 | 1/3 |
| Event 3 | Counts | 0.2196443 | 0.5768972 | 1.000000 | 0/3 | 0/1 | 0/3 |
| Event 3 | Counts and density | 0.1770417 | 0.0167869 | 2.251342 | 3/3 | 1/1 | 3/3 |
| Event 4 | Counts | 0.1214009 | 0.0492518 | 1.004640 | 1/3 | 1/1 | 3/3 |
| Event 4 | Counts and density | 0.1430777 | 0.2466511 | 1.000000 | 1/3 | 0/1 | 2/3 |

Containment columns refer to the conservative estimator's central 95% marginal intervals, with inclusive endpoints. Effective sample size is $1/\sum_i w_i^2$ for the normalized importance weights. Each panel has 32 distinct proposed supply histories; distinct proposals do not establish sufficient posterior support. Count-only Event 3 and density-augmented Event 1 exclude all seven truths. The proposal draws differ between the observation schemes, so these rows do not isolate the effect of density measurements alone.

The four events were used for method development, not independent calibration or final evaluation. Repeated times, targets and observation schemes do not increase the number of events. Marginal scores and containment do not identify a joint predictive distribution or establish an advantage for physics-informed neural networks.

Source data: [Marginal scores, intervals, effective support and event averages](figures/source_data_extended_data_table_8.json).
