# Extended Data Table 7 | Closure duration, upstream restriction and attempted-demand time cost

## a, Continuous reference

| Closure duration (s) | Full capacity restored at (s) | Upstream restriction | First J2 restriction (s) | First J1 restriction (s) | Restricted green at J2 (s) | Restricted green at J1 (s) | Final unadmitted demand and exit-passage deficit (vehicles) |
| ---: | ---: | --- | ---: | ---: | ---: | ---: | ---: |
| 60 | 1,260 | None | None | None | 0 | 0 | 0 |
| 180 | 1,380 | J2 only | 1,294.5 | None | 47.5 | 0 | 0 |
| 300 | 1,500 | J2 before J1 | 1,294.5 | 1,504.5 | 99.5 | 51.5 | 125/52 |
| 420 | 1,620 | J2 before J1 | 1,294.5 | 1,504.5 | 151.5 | 103.5 | 625/26 |

Closure starts at 1,200 s in the same three-road corridor with fixed 60-s signal cycles and 26-s green intervals. Full passage capacity returns immediately after closure. J2 is the nearer upstream signal. Restriction requires a zero downstream delayed receiving margin and permitted sending greater than receiving over a positive-duration interval; red permission alone does not qualify. All four scenarios have final inventory 2025/208 vehicles at 5,400 s. Unadmitted demand is removed, and the paired final exit-passage deficit equals that unadmitted demand.

## b, Complete comparison of the two storage criteria

| Closure duration (s) | Signal | Continuous first restriction (s) | Mean-demand storage first restriction (s) | Phase-and-propagation-aware first restriction (s) |
| ---: | --- | ---: | ---: | ---: |
| 60 | J2 | None | None | None |
| 60 | J1 | None | None | None |
| 180 | J2 | 1,294.5 | 1,338 | 1,294.5 |
| 180 | J1 | None | None | None |
| 300 | J2 | 1,294.5 | 1,338 | 1,294.5 |
| 300 | J1 | 1,504.5 | Not predicted | 1,504.5 |
| 420 | J2 | 1,294.5 | 1,338 | 1,294.5 |
| 420 | J1 | 1,504.5 | 1,512 | 1,504.5 |

The mean-demand criterion is the reflected cumulative excess of demand over passage capacity minus remaining storage, not nominal capacity multiplied by closure duration. The cumulative-flow criterion uses undisturbed pulsed arrivals, prescribed supply and backward travel times (Supplementary equations (S17) and (S18)). Both require positive pressure over a positive-length green interval with positive undisturbed discharge. The cumulative-flow criterion matches all eight occurrence decisions, their order and all five first times. The mean-demand criterion matches seven occurrence decisions, missing J1 after the 300-s closure; its common-occurrence errors are 43.5 s at J2 and 7.5 s at J1. These are deterministic comparisons of four same-phase supply histories, not independent statistical replicates or online forecasts.

The 6.25-m/0.25-s cell transmission results are retained separately in [Source Data](figures/source_data_extended_data_table_10.json). Their small receiving-rate precursors are numerical sensitivity diagnostics, not the continuous-reference propagation categories or finite-amplitude front arrivals.

## c, Complete attempted-demand time cost

| Closure duration (s) | Unentered (vehicles) | Unfinished (vehicles) | Road vehicle-time (veh s) | Unentered exposure (veh s) | Raw lower bound (s per attempt) | Excess over no closure (s per attempt) |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| No closure | 0 | 9.735577 | 67,148.293269 | 0 | 15.242074 | 0 |
| 60 | 0 | 9.735577 | 67,503.497596 | 0 | 15.606926 | 0.364852 |
| 180 | 0 | 9.735577 | 77,134.975962 | 0 | 25.500000 | 10.257926 |
| 300 | 2.403846 | 12.139423 | 102,879.911859 | 8,941.025641 | 61.128049 | 45.885975 |
| 420 | 24.038462 | 33.774038 | 112,628.181090 | 88,094.871795 | 152.444790 | 137.202716 |

All five continuous scenarios use a 5,400-s horizon, 54-s free-flow travel time and $50625/52\simeq973.5576923$ attempted vehicles in the fluid model. Unfinished demand includes both unentered trips and admitted vehicles still on the roads. With cumulative attempted demand $A$, admission $F_0$ and exit $E$, road vehicle-time is $\int_0^H(F_0-E)\,dt$, and unentered exposure is $\int_0^H(A-F_0)\,dt$. The raw lower bound is $\int_0^H[A(t-54)-E(t)]\,dt/A(H)$, with $A(t)=0$ for $t<0$; the last column subtracts the no-closure value once. Unadmitted demand was removed without readmission: its exposure retains incomplete attempted trips in the accounting but is not simulated external waiting. Values are rounded for display; exact quantities are in the [Source Data](figures/source_data_attempted_demand_time_loss.json).

## d, Signal-service storage pressure with and without propagation memory

| Closure duration (s) | Signal | Continuous first restriction (s) | Mean-demand storage first restriction (s) | Signal-service storage without propagation memory first restriction (s) | Signal-service storage with propagation memory first restriction (s) |
| ---: | --- | ---: | ---: | ---: | ---: |
| 60 | J2 | None | None | None | None |
| 60 | J1 | None | None | None | None |
| 180 | J2 | 1,294.5 | 1,338 | 1,294.5 | 1,294.5 |
| 180 | J1 | None | None | None | None |
| 300 | J2 | 1,294.5 | 1,338 | 1,294.5 | 1,294.5 |
| 300 | J1 | 1,504.5 | Not predicted | Not predicted | 1,504.5 |
| 420 | J2 | 1,294.5 | 1,338 | 1,294.5 | 1,294.5 |
| 420 | J1 | 1,504.5 | 1,512 | 1,504.5 | 1,504.5 |

The two signal-service criteria retain the same pulsed arrivals and time-varying undisturbed prefix inventory, replacing instantaneous point departures $D_p(t)$ by delayed departures $D_p(t-b_j)$ in the storage pressure. Without propagation memory, seven of eight occurrence decisions match, but J1 restriction after the 300-s closure is missed; with propagation memory, all eight occurrences and five first times match. At 1,504.5 s in that scenario, instantaneous pressure is $-225/104$ vehicles and the departure-memory term is $225/104$ vehicles, bringing delayed pressure to the onset of its positive interval. “None” denotes absence in the reference and criterion; “Not predicted” denotes a missed reference restriction. The mean-demand and delayed-departure values reproduce part b; this is a post-hoc comparison of the same four supply histories. Exact values and the pressure decomposition are in the [Source Data](figures/source_data_propagation_memory.json).
