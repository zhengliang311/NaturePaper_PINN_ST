# Extended Data Table 2 | Receiving restriction and finite-amplitude queue fronts in a two-signal corridor

## a, Continuous-reference receiving restriction

| Internal passage | Signal | First positive-duration restricted interval (s) | Total restricted green duration (s) | Unserved sending opportunity (vehicles) |
| --- | --- | --- | ---: | ---: |
| Unchanged | J2 | None | 0 | 0 |
| Unchanged | J1 | None | 0 | 0 |
| Closed and restored | J2 | 1,294.5–1,304 | 432.833 | 199.279 |
| Closed and restored | J1 | 1,504.5–1,526 | 366.5 | 176.202 |

J2 is the nearer upstream signal. Receiving restriction requires a zero downstream delayed receiving margin and permitted sending strictly greater than downstream receiving over a positive duration. Signal timings are identical in the two scenarios. Opportunity integrates permitted sending minus actual flow at the evolving upstream traffic state; it does not count distinct delayed vehicles. At 5,400 s, both continuous scenarios contain 2025/208 vehicles (9.73558 vehicles). The disturbed scenario has unadmitted demand and a paired cumulative exit-passage deficit of 13525/104 vehicles (130.04808 vehicles).

## b, Numerical comparisons

| Internal passage | Cell length (m) | Time step (s) | Maximum projected-density L¹ error (vehicles) | Maximum exit-count error (vehicles) | Final unadmitted demand (vehicles) | First J2 receiving-rate diagnostic (s) | First J1 receiving-rate diagnostic (s) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Unchanged | 25 | 1 | 2.60983 | 0.753953 | 0 | None | None |
| Unchanged | 12.5 | 0.5 | 2.31828 | 0.480889 | 0 | None | None |
| Unchanged | 6.25 | 0.25 | 1.75165 | 0.317359 | 0 | None | None |
| Closed and restored | 25 | 1 | 18.64386 | 3.97922 | 126.43947 | 1,233 | 1,450 |
| Closed and restored | 12.5 | 0.5 | 16.52197 | 3.06849 | 127.28160 | 1,233.5 | 1,450.5 |
| Closed and restored | 6.25 | 0.25 | 13.41101 | 2.03979 | 128.23308 | 1,235 | 1,450.75 |

Projected-density maxima compare numerical densities with exact cell averages over all four homogeneous computational segments at common 10-s times. Exit-count errors use common 1-s times. Receiving-rate diagnostics use permitted sending minus receiving above 10⁻¹⁰ vehicles s⁻¹; they are not finite-amplitude queue-front arrival times. Complete recorded step states support independent recalculation of internal Godunov flows, shared node flows and conservative cell updates. The maximum segment vehicle-balance residual across the six cases is 3.87 × 10⁻¹² vehicles. The scenarios, signals and grid refinements are deterministic comparisons, not independent statistical replicates.

## c, Stationary queue fronts

| Road segment | Observation time (s) | Cell length (m) | Exact position (m) | Numerical position (m) | Position error (m) | Full continuous-profile L¹ error (vehicles) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Upstream half of third road | 1,270 | 25 | 52.88462 | 51.55908 | 1.32554 | 0.764173 |
| Upstream half of third road | 1,270 | 12.5 | 52.88462 | 51.86701 | 1.01761 | 0.666081 |
| Upstream half of third road | 1,270 | 6.25 | 52.88462 | 52.67838 | 0.206239 | 0.465990 |
| Second road | 1,490 | 25 | 14.42308 | 13.52386 | 0.899214 | 1.88833 |
| Second road | 1,490 | 12.5 | 14.42308 | 12.77345 | 1.64963 | 0.343638 |
| Second road | 1,490 | 6.25 | 14.42308 | 13.09815 | 1.32493 | 0.346398 |

Position is measured from the corresponding segment entrance. These stationary interfaces separate an empty upstream region from jam-density traffic. Numerical position is the unique upward crossing of half the two analytical side densities, using only actual cell centres.

## d, Moving critical–congested fronts

| Road segment | Cell length (m) | Located positions / fixed positions | Maximum full continuous-profile L¹ error (vehicles) | Numerical speed (m s⁻¹) | Speed error (m s⁻¹) |
| --- | ---: | ---: | ---: | ---: | ---: |
| Upstream half of third road | 25 | 11 / 13 | 2.11505 | −3.74549 | 0.421177 |
| Upstream half of third road | 12.5 | 12 / 13 | 1.59110 | −3.88057 | 0.286096 |
| Upstream half of third road | 6.25 | 12 / 13 | 1.16992 | −3.98765 | 0.179016 |
| Second road | 25 | 0 / 3 | 1.43472 | Not located | Not located |
| Second road | 12.5 | 1 / 3 | 0.753062 | Not located | Not located |
| Second road | 6.25 | 2 / 3 | 0.488201 | −4.23124 | 0.0645742 |

Moving profiles use fixed integer times 1,282–1,294 s for the upstream half of the third road, and 1,502, 1,503 and 1,504 s for the second road. Reference side densities are 9/260 and 3/20 vehicles m⁻¹, with propagation speed −25/6 m s⁻¹. Speed uses only the fixed pairs 1,282–1,290 s and 1,502–1,503 s, respectively; both numerical positions must be located. Profile-error maxima include every specified time, including profiles without a located numerical front. All 54 grid–profile comparisons are retained in Source Data, comprising six stationary and 48 moving comparisons. Ten moving positions lack a unique upward crossing between actual centres: third-road times 1,293–1,294 s on the coarse grid and 1,294 s on the two finer grids; second-road times 1,502–1,504 s on the coarse grid, 1,503–1,504 s on the intermediate grid and 1,504 s on the fine grid.

Full-profile L¹ error integrates the absolute difference against the continuous two-state field, splitting a cell at the exact front before taking absolute differences; it is not error against cell-average reference densities. Positions are not padded with boundary states or extrapolated to infer signal-boundary arrival. The specified profiles and grids are deterministic comparisons, not statistical replicates.

Source data: [Receiving restriction and numerical comparisons](figures/source_data_extended_data_table_2.json); [Finite-amplitude queue-front comparisons](figures/source_data_extended_data_table_3.json).
