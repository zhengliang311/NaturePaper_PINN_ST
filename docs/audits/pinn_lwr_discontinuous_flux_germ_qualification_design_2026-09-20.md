# Fixed-incident discontinuous-flux entropy-germ qualification design

Date: 2026-09-20
Status: prospective design; no traffic evolution has been executed

## Scientific question

This experiment asks whether a physically dimensioned triangular-LWR interface with a
fixed downstream capacity loss admits one unambiguous, conservative supply--demand
Riemann solution and whether the corresponding first-order Godunov solution shows the
expected refinement behaviour. It precedes any time-varying incident interface or
discontinuous-flux PINN experiment.

The coupling rule is a qualification of established discontinuous-flux entropy-germ
and traffic Riemann-solver theory, not a claim that the Riemann solver itself is new.

The upstream diagram fixes `v=13.8888888889 m/s`, `w=4.1666666667 m/s`,
`k_j=0.15 veh/m` and `Q=0.4807692308 veh/s`, with density and flow measured per
effective road cross-section. Here `alpha` is the available cross-section fraction and
densities remain expressed relative to the upstream reference cross-section. For
`alpha in {0.25,0.50,0.75}`, the downstream critical density, jam density and capacity
are multiplied by `alpha`, while both characteristic speeds remain unchanged.

## Result-blind Riemann cohort

For each `alpha`, five non-degenerate state classes are fixed before execution. Here
`Q_R=alpha Q` and `k_j,R=alpha k_j`.

| class | left state | right state | frozen interface flow |
|---|---:|---:|---:|
| demand-limited free/free steady state | `0.5 Q_R/v` | `0.5 Q_R/v` | `0.5 Q_R` |
| interface-capacity-limited free/free | `0.9 Q/v` | `0.5 Q_R/v` | `Q_R` |
| receiving-supply-limited free/congested | `0.9 Q/v` | `k_j,R-0.5 Q_R/w` | `0.5 Q_R` |
| interface-capacity-limited congested/free | `k_j-0.5 Q/w` | `0.5 Q_R/v` | `Q_R` |
| receiving-supply-limited congested/congested | `k_j-0.5 Q/w` | `k_j,R-0.5 Q_R/w` | `0.5 Q_R` |

The code derives, rather than inserts, `q*=min(D_L(rho_L),S_R(rho_R))`. It enumerates
the equal-flux roots on each triangular diagram. The entropy germ is the complete
maximal-throughput supply--demand relation; each of the 15 initial-state pairs must map
to one unique admissible trace pair. A left trace is admissible only when it
equals the initial left state or connects to it by a strictly negative entropy wave; the
right rule is symmetric with a strictly positive entropy wave. A non-trivial stationary
same-road jump is not an outgoing wave. Together with maximal throughput, conservation
and the Lax entropy direction, these rules must leave exactly one trace on each side.

## Numerical qualification

The road is `[-1000,1000] m`, with the material interface at a cell face at `x=0` and
fixed Riemann reservoir states at both external boundaries. The existing project
triangular fundamental diagram, demand, supply and CFL implementation is reused. Only
the minimal interface face differs: its numerical flux is recomputed as `min(D_L,S_R)`
from the adjacent cell states at every step. The analytical self-similar Riemann target
has the constant interface flux `q*` fixed by the initial states.

One 60 s trajectory is run for each of the 15 states and each `dx` in
`{50,25,12.5} m`; 20, 40 and 60 s are sampled from that trajectory. With `CFL<=0.8`,
the exact plans are `(40 cells,21 steps)`, `(80,42)` and `(160,84)`. The fixed total is
45 runs, 2,205 solver steps and 264,600 cell updates. Local use is restricted to JSON,
formula, trace and budget checks with a mocked forbidden solver. All 45 traffic
trajectories require the exact Linux-server acknowledgement.

Qualification requires unique admissible trace pairs for 15/15 initial states; 45/45
runs without a density-domain or mass-ledger hard failure; open-boundary relative mass
error at most 0.1%; exact preservation
of the three steady states; cumulative interface-flow error no larger than `q*` times
one finest-grid time step; and, for every non-zero-error state and sample time, an
integrated-L1 order from 50 to 12.5 m of at least 0.5. Every entropy shock must have
absolute position error at most 12.5 m.

Non-uniqueness stops the experiment before traffic evolution. A steady-state, interface-
flow, conservation or density-domain failure blocks qualification. A refinement failure
is retained as a negative result; no extra mesh and no relaxed tolerance may be added
after seeing it. Passing this experiment permits only a prospective time-varying
discontinuous-interface design. It does not authorize a SUMO experiment, GP1, empirical
traffic-system claims or publication claims.
