# Causal identifiability of local supply loss and recovery

Status: mathematical design only, **NOT_RUN**. No new traffic calculation, search budget or server experiment is specified or authorized by this document.

## Physical domain and observation clocks

Let $a:[0,H]\to[0,1]$ be a right-continuous, piecewise-constant internal capacity fraction with finitely many changes and $a(t)=1$ before the known onset. The admissible class $\mathcal A$ contains physically permissible histories, not just the eight existing predictive trajectories.
Geometry, initial empty traffic, demand, onset, event location, fundamental diagram and both fixed signal plans are known and identical across histories. Internal capacity is $Ca(t)$; actual passage flow remains constrained by sending, receiving and capacity, so a flow reduction is not itself the supply-loss parameter.
Additional recovery restrictions require an independently justified operational source; neither the two used events nor their fitted scores define those restrictions or a probability prior.
For each model $M$, let $\Phi^M(a)$ denote its conservative traffic solution. Keep the continuous reference and each fixed CFL-compatible CTM discretization as separate forward models and observation operators.

For issue time $\tau$, retain only scheduled observations whose own $\operatorname{available\_at}\le\tau$. Their observation times and delays remain those of the existing finite-measurement design; missing observations are absent, not zero.
The count component at node $j$ is $B_j^M(t_{\rm obs})-B_j^M(t_{\rm obs}-15\,{\rm s})$, available 5 s after the interval end.
Optional density components are spatial means over the fixed B segment 100–125 m and C_UP segment 75–100 m, available 8 s and 11 s after observation, respectively. Continuous integrals and CTM cell-overlap sums implement their own specified footprints.
The observation operator $\mathcal O_\tau^M(a)$ is the ordered vector of those available counts and, if selected, density means. The known fixed timing plan is a modelling condition, not future executed phase evidence; later observations or event revisions are excluded.

## Equivalence classes and target images

Define $a\sim_{\tau,M}b$ exactly when $\mathcal O_\tau^M(a)=\mathcal O_\tau^M(b)$, and $\mathcal E_\tau^M(y)=\{a\in\mathcal A:\mathcal O_\tau^M(a)=y\}$.
This is deterministic mathematical equivalence within one forward model, not a confidence region. A continuous class is not inferred by substituting a CTM-generated vector and concealing their discrepancy; an empty class indicates model–observation incompatibility, not successful identification.
Let $X_\tau^M(a)$ be the three physical-road inventories at issue time divided by their known jam storages, $L_\tau(a)=1-a(\tau)$, and $R(a)=(1-a(2250),1-a(2450),1-a(2650))$ at the existing future target times in seconds.
The respective attainable sets are $\mathcal X_\tau^M(y)=X_\tau^M(\mathcal E_\tau^M(y))$, $\mathcal L_\tau^M(y)=L_\tau(\mathcal E_\tau^M(y))$, and $\mathcal R_\tau^M(y)=R(\mathcal E_\tau^M(y))$.
Their joint image is $\mathcal Z_\tau^M(y)=\{(X_\tau^M(a),L_\tau(a),R(a)):a\in\mathcal E_\tau^M(y)\}$; separate marginal images do not identify their dependence.
A target is exactly identifiable on a nonempty class only if its image is a singleton. The number of observations alone does not establish this property, and a concentrated finite-candidate posterior does not establish it either.

## Minimum prospective mathematical question

Before any search, specify one finite-amplitude spillback category $\mathcal B^M(a)$ for traffic evolution up to the issue time, including ordered physical signal boundaries, blocking duration and finite-front interpretation. The category must use physical traffic propagation, not a microscopic CTM precursor or an arbitrary gain threshold. Histories differing only after the issue time do not provide a new witness for this question.
Seek a physically admissible witness $a_1,a_2$ with identical issue-visible observations but $\mathcal B^M(a_1)\ne\mathcal B^M(a_2)$. Such a witness would show that the selected observations do not determine that mechanism category in the stated domain.
If no witness is constructed and no constancy proof is obtained, report unresolved; failure of a bounded search is not a proof of identifiability. No tolerance, threshold or candidate-family scan is proposed here.
Continuous and CTM findings require their own stated domains; disagreement must remain explicit. Existing future equal-prefix/equal-conditional-odds results are already established and are not a new proof task.
The Gaussian working likelihood is neither a physical feasibility region nor a calibrated confidence set. Observed continuous–CTM differences cannot be used here to fit noise, widen intervals or rescue the used catalogue.

## Subsequent measurement development and limits

Any subsequent PINN inverse problem must compare P, H and R under the same available information, with strong CTM/LTM assimilation and data-only comparators. Pure-PINN necessity is a separate empirical question, not implied by the mathematical design.
Probability priors, discrepancy treatment and calibration require independent development and calibration events, followed by separately retained events for evaluation. The two already used histories cannot become a new confirmation set through a changed representation or likelihood.
Real-world conclusions require lawful event-revision and closure/clearance evidence linked to executed phases at two directed upstream signal sites and independent high-frequency queue or occupancy measurements.
This preparation does not initiate registration, institutional contact or data acquisition. Formal R+ findings, unused RW/2700 and the current T2 hold remain unchanged.
