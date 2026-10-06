# Extended Data Table 2 | Receiving restriction across two upstream traffic signals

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
