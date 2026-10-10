# Branch-constrained neural field for a known active local supply loss

The completed unrestricted local field stayed on the free-flow branch upstream of the constrained section. A nearly vanishing upstream jump made its front residual small without forming the physically required queue. This motivates a single representation change, not further optimization of that fitted state.

Use the same 12 s, ±250 m problem, fundamental diagram, initial free states and point capacity. The point capacity is strictly below both the initial upstream demand and downstream receiving capacity. For this known active Riemann configuration, the upstream interior belongs to the congested branch and the downstream interior to the free branch. Restrict the two neural fields to

\[
\rho_-(t,r)=k_c+(k_j-k_c)\sin^2 z_-(t,r),\qquad
\rho_+(t,r)=k_c\sin^2 z_+(t,r).
\]

The far fields and exact initial states are unchanged; these bounds apply only inside the outgoing wedges at positive time. The upstream speed remains an unknown learned parameter in (−w,0), and the downstream front travels at the known free characteristic speed. No exact interior density, exact upstream speed or fitted previous weights enter training. Both neural fields still depend on time and position. The branch restrictions contain the exact local solution but neither enforce the correct state nor guarantee conservation, entropy or the point-constraint traces. They supply known local regime information, not an inference of regime from observations.

For a finite representability check, constant squared-sine outputs 13/16 and 3/16 express the exact upstream and downstream traces. The raw speed log(3/13) gives −w·3/16=−25/32 m/s. These analytical values are for manual representability and independent analysis only, never initialization or training. Branch bounds make upstream demand and downstream supply both C, so shared min(D,S,q)=q holds automatically; actual neural-side flux and canonical trace defects must still be read separately.

The comparison changes only this branch-constrained output representation. Keep seed 622101, the two 2×16 tanh fields, six equally weighted loss components, GL2 training quadrature, 600 Adam steps, field/front learning rates 0.001/0.01 and the original finite budgets. Start from the same declared raw-parameter initialization law, not the prior fitted state. The existing GL6/8 physical readout, reference and snapshots remain fixed. Inspect upstream inventory accumulation, the nonzero density jump and learned shock speed, both actual one-sided fluxes, canonical traces, fixed-volume balances, entropy and quadrature differences. A reduction in one residual does not remove the others; no new pass threshold is introduced.

One new isolated server attempt has training 600 s / 4 GiB host / 3 GiB GPU and independent readout 180 s / 2 GiB host. The model/configuration source, current CPU22/one-thread/GPU0 deterministic runtime, actual child exits and same-allocation completion are required. No additional optimization, different seed, loss reweighting, budget extension or candidate search follows a failed attempt. No CTM, train/tune data, new reference trajectory, calibration or final holdout is read or generated. Only small completion records and physical summaries are transferred locally.

The scientific comparison is exploratory and conditional on a known, strictly active supply reduction and fixed outgoing-wave topology. It does not demonstrate automatic congestion-branch selection, arbitrary signal switching or wave interactions, a complete corridor solver, inverse identification or superiority over numerical assimilation. Whether it merits a broader neural-forward design follows the physical readout, not the training objective.
