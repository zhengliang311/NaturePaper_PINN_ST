# Extended Data Table 1 | Numerical errors in the signalized-road reference

## a, First-red queue-front comparison

| Cell length (m) | Time step (s) | Maximum position error (m) | Speed error (m s⁻¹) | Maximum full-profile L¹ error (vehicles) |
| ---: | ---: | ---: | ---: | ---: |
| 25 | 1 | 2.10596 | 0.416050 | 1.33100 |
| 12.5 | 0.5 | 0.697392 | 0.108302 | 0.890323 |
| 6.25 | 0.25 | 0.583045 | 0.0554202 | 0.407033 |

Position and profile errors are maxima at 50, 54 and 58 s. Speed is estimated between 50 and 58 s. The continuous-reference speed is −25/19 m s⁻¹. The two scenarios share this initial traffic evolution; their identical early values are shown once. Log₂ error ratios for successive refinements are 1.594/0.258 for position, 1.942/0.967 for speed and 0.580/1.129 for the full profile. Individual-time position errors need not decrease: at 54 s they are 0.4803, 0.5275 and 0.4973 m.

## b, Whole-period comparisons

| Downstream service | Cell length (m) | Maximum projected-density L¹ error (vehicles) | Maximum entrance-count error (vehicles) | Maximum discharge-count error (vehicles) | Unadmitted demand at 5,400 s (vehicles) | First admission-rate restriction (s) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Unchanged | 25 | 1.54308 | 1.14 × 10⁻¹³ | 0.107934 | 0 | None |
| Unchanged | 12.5 | 1.39788 | 1.14 × 10⁻¹³ | 0.0649483 | 0 | None |
| Unchanged | 6.25 | 1.12124 | 1.14 × 10⁻¹³ | 0.0403401 | 0 | None |
| Reduced and restored | 25 | 20.49799 | 2.98436 | 2.98072 | 105.31853 | 1,639 |
| Reduced and restored | 12.5 | 16.77784 | 2.55777 | 2.55761 | 105.74512 | 1,643 |
| Reduced and restored | 6.25 | 12.52358 | 1.95244 | 1.95244 | 106.35044 | 1,645.75 |

Whole-period maxima use common 10-s observation times from 0 to 5,400 s. Projected-density error compares numerical cell densities with exact cell-average densities; it is not the full continuous-density L¹ error. Admission-rate restriction uses a demand-minus-admission rate exceeding 10⁻¹⁰ vehicles s⁻¹ and is a numerical diagnostic, not a spatial queue-front observation. Continuous-reference receiving restriction begins at 1,650 s, with final unadmitted demand 22527/208 vehicles (108.30288 vehicles). Numerical discharge before the 36-s free-flow arrival is 2.89925 × 10⁻³, 9.27929 × 10⁻⁵ and 2.11667 × 10⁻⁷ vehicles across the three grids, identically for the two scenarios. These deterministic scenarios and grid refinements are not independent statistical replicates.
