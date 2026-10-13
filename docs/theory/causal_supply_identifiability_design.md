# Causal identifiability of local supply loss and recovery

Status, 2026-10-13: the observation-equivalent receiving-state pair and its scalar identification bounds have already been evaluated; their completed evidence is reused below, not recomputed. The addition here is a conditional mathematical connection from issue-time information to intervention claims, not a claim of a new robust-optimization theorem. No new traffic calculation, uncertainty-set implementation or control experiment has been run or specified by this update.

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

## Original prospective mathematical question (subsequently answered for one pair)

Before any search, specify one finite-amplitude spillback category $\mathcal B^M(a)$ for traffic evolution up to the issue time, including ordered physical signal boundaries, blocking duration and finite-front interpretation. The category must use physical traffic propagation, not a microscopic CTM precursor or an arbitrary gain threshold. Histories differing only after the issue time do not provide a new witness for this question.
Seek a physically admissible witness $a_1,a_2$ with identical issue-visible observations but $\mathcal B^M(a_1)\ne\mathcal B^M(a_2)$. Such a witness would show that the selected observations do not determine that mechanism category in the stated domain.
If no witness is constructed and no constancy proof is obtained, report unresolved; failure of a bounded search is not a proof of identifiability. No tolerance, threshold or candidate-family scan is proposed here.
Continuous and CTM findings require their own stated domains; disagreement must remain explicit. Existing future equal-prefix/equal-conditional-odds results are already established and are not a new proof task.
The original Gaussian working likelihood is neither a physical feasibility region nor a calibrated confidence set. Later finite-supply measurement uses Poisson counts and truncated-Gaussian density observations; these likelihoods also do not by themselves define such sets. Observed continuous–CTM differences cannot be used here to fit noise, widen intervals or rescue the used catalogue.

The completed 1470 s pair has the same 23 count or 37 count-plus-density observations, but loss fractions 1 and 0 and different current J2 receiving categories. The associated loss image has minimum 0 and maximum 1, and minimax absolute error 1/2. These results are recorded in `../audits/t1_causal_release_witness_result_2026-10-06.md` and `../audits/t1_observation_target_bounds_result_2026-10-06.md`; no new witness search is required. They concern that observation vector within each specified model, not the noisy TUNE_00 panels or a general calibrated estimator.

## From information uncertainty to an intervention claim

This step resolves one missing connection: which uncertainty object is needed before a claim about full-demand benefit and harm to competing traffic is meaningful? The seven existing inventory/current-loss/future-loss marginals are measurement targets, not a sufficient description of a controlled traffic evolution. Joint dependence, spatial queues and the intervening supply and demand histories remain relevant.

For one fixed issue time, let $h$ contain the spatial traffic state then and the complete subsequent exogenous supply and attempted-demand histories of every affected movement over a common horizon. Within a declared physical model, past observation-compatible histories induce possible $h$ values. A nonempty outer set $\mathcal U_\tau(y)$ must contain the true admissible $h$; in the exact, correctly specified setting it can enclose the full observation-equivalent image, not merely the available candidates. Future quantities in $h$ are alternatives over which a decision is evaluated, not features revealed to the decision rule.

Let $u$ be an action or nonanticipating programme selected from the same issue-time information and an independently justified legal action class, and $u_0$ the reference programme. For group $g$, define $\Delta J_g(u,h)=J_g(u,h)-J_g(u_0,h)$ from the same exogenous history, admission semantics, attempted-demand population and horizon. Fixed population weights define the total. Retain unadmitted and unfinished demand; if $J$ is a finite-horizon delay lower bound, all conclusions below concern that endpoint, not eventual completed-trip cost.

One conservative **sufficient**, not necessary, condition is

$$
\mathcal U_\tau(y)\ne\varnothing,\qquad
\sup_{h\in\mathcal U_\tau(y)}\Delta J_{\rm total}(u,h)\le-\delta,\qquad
\sup_{h\in\mathcal U_\tau(y)}\Delta J_g(u,h)\le\epsilon_g\quad\text{for every affected }g,
$$

with $\delta>0$ and $\epsilon_g$ specified before comparison, and all hard safety and signal constraints satisfied for every $h$ in the set. Zero $\epsilon_g$ means no increased loss on the stated group endpoint; positive values are explicit tolerances. A reduction in the total cannot compensate for a hard-constraint violation. The implication follows by substituting the true $h\in\mathcal U_\tau(y)$ into each inequality. A finite candidate maximum is not the required supremum or a proved upper bound on it.

If a noisy-observation procedure instead establishes **joint history coverage** $\Pr\{h_*\in\mathcal U_\tau(Y)\}\ge1-\alpha$, the probability of taking an action satisfying these conditions but violating its endpoint guarantee is at most $\alpha$, for the specified issue and decision procedure. This is an unconditional error bound, not automatically coverage conditional on intervention being triggered. Separate 95% target intervals, or guarantees at separate decision times, do not supply the joint property. No such history-set coverage has yet been established here.

An empty exact feasible set indicates model–observation incompatibility and cannot yield a vacuous safety claim. With a nonempty but insufficiently bounded set, inability to support any action is unresolved benefit, not proof that useful intervention is impossible. Missing competing-flow or legal-action inputs are a separate impediment. Leaving the reference programme unchanged avoids an unsupported change but does not establish that the reference is safe. Two indistinguishable states need not have different preferred actions: the existing receiving-state witness does not itself establish decision regret.

### Reuse, minimal verification and stopping point

The completed equivalent pair requires both receiving categories to remain possible at its common observation vector. Its current-loss enclosure must include both 0 and 1. In contrast, H's finite A/L/W ranges are truth-based development diagnostics, and the completed R numerical comparison is a numerical-sufficiency check; neither supplies $\mathcal U_\tau$ or calibrated coverage. The existing R result (15/42 marginal comparisons within the fixed tolerances) cannot be promoted to a sufficiently resolved decision distribution.

A finite hand calculation checks the loss-compression issue without running traffic evidence: an initially empty fluid queue with demand 1, capacity 0 until $r\in\{1,2\}$ and capacity 2 thereafter has $q_r(t)=t$ up to $r$, $q_r(t)=2r-t$ up to $2r$, and zero thereafter. Both histories have the same current queue, current loss and future losses at 5, 7 and 9 s, but total waiting is $r^2$, respectively 1 and 4 vehicle-seconds. This only shows that this kind of temporal summary is not generally sufficient; it is not a new counterexample in the fixed three-road experiment or an action-ranking result.

The implication, empty-set case, joint-coverage limitation and finite calculation have been checked independently by reasoning. This mathematical connection is now closed; do not add a controller, repeat the witness, expand the candidate library or generate calibration/holdout data to populate it. The next experimental prerequisite on Q2 is a specified observation/model-error regime and a computable, justified joint-history enclosure or probability procedure, with its own bounded comparison and independently retained evaluation. Q3 additionally needs justified competing demand, queue/storage, conflict and signal constraints. Without those inputs, no control run or safety claim follows from this document.

## Subsequent measurement development and limits

Any subsequent PINN inverse problem must compare P, H and R under the same available information, with strong CTM/LTM assimilation and data-only comparators. Pure-PINN necessity is a separate empirical question, not implied by the mathematical design.
Probability priors, discrepancy treatment and calibration require independent development and calibration events, followed by separately retained events for evaluation. The two already used histories cannot become a new confirmation set through a changed representation or likelihood.
Real-world conclusions require lawful event-revision and closure/clearance evidence linked to executed phases at two directed upstream signal sites and independent high-frequency queue or occupancy measurements.
This preparation does not initiate registration, institutional contact or data acquisition. Formal R+ findings, unused RW/2700 and the current T2 hold remain unchanged.
