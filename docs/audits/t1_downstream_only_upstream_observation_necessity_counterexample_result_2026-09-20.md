# T1 downstream-only observation counterexample result (2026-09-20)

## Outcome

Source commit `d32658ddf6513e5a92deb0a85576629f491cbef7` completed on
GPU1 in one Linux CPU process. The fixed downstream-only design retained the
PRIMARY and BYPASS sink discharges and the PRIMARY diverge movement while
removing merge inflow and source admission. The original delayed-mask
realisation was sliced without resampling.

Stage A produced target singletons for both mechanisms, so the two authorised
25 m CTM references ran. The realised budget exactly matched the maximum:
54 LTM candidates, two CTM references, 201,600 solver steps, 720,000 CTM cell
updates and 67,392 candidate--observation-cell checks. All LTM and CTM runs had
zero hard violations. The largest LTM relative vehicle-ledger residual was
`2.45e-14`; the CTM values were `7.03e-14` for supply loss and `4.75e-15` for
demand contraction.

## Information result

For both internal LTM targets and both external CTM references, sparse and full
downstream-only compatibility sets had sizes `9/6/1/1` at 1500, 2100, 2700 and
3600 s. Every set contained only the correct mechanism from 1500 s onward; the
correct recovery profile became a singleton at 2700 s.

At 1500 s under the sparse design, the nearest wrong-mechanism residual was
`2.8846 veh` for the supply-loss reference and `3.0048 veh` for the demand-
contraction reference, both well outside the fixed `0.5 veh` envelope. At the
terminal full-information time, target residuals were `0.39931 veh` and
`0.07876 veh`, leaving fixed-envelope slacks of `0.10069 veh` and `0.42124 veh`,
respectively. The larger supply-arm slack than in the five-channel result is a
mathematical consequence of taking a maximum over fewer observed channels; it
is not improved physical agreement.

## Interpretation

This experiment falsifies the proposed necessity of the two upstream channels
within this fixed problem. The three declared downstream count channels are
sufficient to separate this finite supply-loss/demand-contraction family and
identify the on-grid target profiles for the known event location and onset.

It does not establish downstream-only identifiability for unknown incidents,
continuous or off-grid parameters, other network topologies, noisy field
measurements or real urban traffic-signal systems. It neither motivates PINN
training nor changes the project's `DRAFT / P0` publication status. The single
machine and fixed mask are computational conditions, not scientific replicates.
