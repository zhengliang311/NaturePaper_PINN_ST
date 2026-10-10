# Causal initial state and signal trace representation

This bounded mathematical preparation addresses the actual initial-state, road-side flux and vehicle-balance defects of the first known-supply neural forward case. No new traffic solution or training is authorized by this design. The original roads, triangular fundamental diagram, demand, two signal clocks, point-capacity stages and data roles remain unchanged. Only finite artificial states and coordinates are examined locally.

## Empty domain without an amplitude ramp

For the initially empty serial corridor with no lateral entries, define distance from its external source as

$$s_A=x,\quad s_B=250+x,\quad s_{C_{UP}}=500+x,\quad s_{C_{DOWN}}=625+x.$$

The maximum forward characteristic speed is $v=125/9$ m/s. Consequently $t<s_i(x)/v$ is an empty causal region; signals or capacity restrictions can delay arrivals but cannot advance them. Setting density to zero there gives exactly empty initial road interiors. At the source corner, use the initial interior condition and the right-time boundary trace separately. For every $t>0$, the source boundary remains able to represent $d/v=27/2080$ veh/m, for example with sigmoid logit $\log(9/95)$. No smooth global amplitude ramp is introduced.

This cutoff is a necessary support restriction, not a conservation construction. Along its forward boundary $s=vt$, the Rankine–Hugoniot condition against vacuum is

$$f(\rho^+)=v\rho^+.$$

For the prescribed triangular diagram it holds only on the free-flow branch $0\le\rho^+\le k_c=9/260$ veh/m. An arbitrary bounded sigmoid value on that boundary can violate it and introduce a distributional mass source. The artificial comparison includes both the free-flow inlet state and a congested counterexample. No measured queue front, fitted arrival time or later reference label is substituted for this causal lower bound.

## Actual traces at signal changes

Consider a local artificial signal with full upstream demand and downstream receiving capacity. Its admissible one-sided trace pair is $(k_c,k_c)$ while open and $(k_j,0)$ while closed; both physical-side fluxes equal the same $q=C$ or zero. For empty roads, the closed-signal canonical pair is instead $(0,0)$. Red permission alone does not identify a jammed upstream trace.

A globally continuous time-dependent density field has continuous physical flux $f(\rho(t,x_{end}))$. It cannot represent the local $C\to0$ trace-flow jump exactly: on the two open time intervals adjacent to the switch its supremum flux error is at least $C/2=25/104$ veh/s. Integrated errors may still shrink in a narrowing transition layer. This is a representation statement for that artificial nonzero jump, not a claim that every signal switch in the observed run has amplitude $C$ or that smooth networks cannot approximate traffic in integral norms.

Changing only the value at $x=x_{end}$ leaves the actual one-sided spatial trace unchanged. Likewise, multiplying a whole road field by a permission switch creates an instantaneous interior density jump unless the two interior states agree; a boundary wave must propagate at a physically admissible speed. An endpoint overwrite or a global phase gate is therefore not a solution to the observed flux defect.

## Minimal next implementation

First implement a finite artificial free-flow source-front patch and one signal opening/closing Riemann patch, with separately represented one-sided states and outgoing wave domains. Verify their actual spatial traces, front Rankine–Hugoniot balances, finite entropy inequalities, empty initial interiors and finite propagation; include the empty-road closed-signal case. These are mathematical representation fixtures, not another TRAIN_00 trajectory or a replacement traffic reference.

Only a representation that passes those checks should receive a new bounded neural-forward configuration. Its full-domain control-volume, initial, actual-side/shared-flow, canonical-trace, entropy and continuous-reference readouts must remain separate. A corrected initial mask alone must not be presented as a remedy for the observed global vehicle imbalance. No loss-weight sweep, extra old steps, seed change, old-label rescue or relaxed physical tolerance is proposed. Conservation, admissibility, shock accuracy and inverse uncertainty remain separate obligations.

The initial necessary-condition fixtures in `tests/physics/test_neural_representation_feasibility.py` passed 13 artificial tests in 2.75 s. They establish the rational cutoff examples, free-flow and congested Rankine–Hugoniot contrasts, instantaneous canonical branches and endpoint-neighbourhood distinction. They do not yet implement or certify the complete outgoing-wave patches, neural expressibility, a trained solution or a new executable experiment budget.
