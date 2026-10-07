# Causal marginalization of future traffic supply recovery

Status: the bounded comparison was completed on 2026-10-07; see `docs/audits/t1_recovery_marginalization_result_2026-10-07.md`. Its prospective specification is retained in `configs/physics/t1_recovery_marginalization_development_design.json`; no new traffic calculation was included.

The objective is to integrate unobserved restoration parameters before assessing a stronger conservation-based probability estimator. This is a new algorithmic comparison, not a modification of the completed 32-particle results.

## Early observation likelihood

Let the onset be 1200 s, initial capacity fraction be \(a_0\), and initial loss be \(q=1-a_0\).
Under the ideal continuous generating law, independently draw \(D_1\sim U[180,1200]\), \(D_2\sim U[120,900]\), and \(U_1\sim U[0,1]\).
The intermediate capacity is \(a_0+(1-a_0)U_1\); complete restoration occurs at onset plus \(D_1+D_2\).
The initial-capacity prior remains a zero-capacity atom of probability one-quarter and otherwise uniform capacity on \([0,1]\).

At issue time 1270 s, the earliest possible first restoration is 1380 s. Causality therefore makes every available traffic observation independent of \((D_1,D_2,U_1)\), conditional on \(a_0\).
Consequently, for the available panel \(y\),

\[
p(D_1,D_2,U_1\mid a_0,y)=p(D_1,D_2,U_1),\qquad
p(a_0\mid y)\propto p(y\mid a_0)p(a_0).
\]

This factorization is restricted to the early issue. At 1470 or 2170 s, restoration can already affect observed traffic, so the unchanged restoration prior cannot be substituted for its conditional distribution.

## Restoration probabilities

For a future time onset plus \(\delta\), let \(x_+=\max(x,0)\). Integrating the uniform density over its interval gives

\[
p_{\rm first}(\delta)=\frac{(\delta-180)_+-(\delta-1200)_+}{1020}.
\]

Integrating the joint density over the rectangle \([180,1200]\times[120,900]\) below \(D_1+D_2=\delta\) gives

\[
p_{\rm full}(\delta)=
\frac{(\delta-300)_+^2-(\delta-1080)_+^2-(\delta-1320)_+^2+(\delta-2100)_+^2}
{2\cdot1020\cdot780}.
\]

Define \(w_N=1-p_{\rm first}\), \(w_I=p_{\rm first}-p_{\rm full}\), and \(w_F=p_{\rm full}\). These nonnegative weights sum to one.
Finite hand calculations at the existing future target times are:

| Future time s | \(\delta\) s | \(p_{\rm first}\) | \(p_{\rm full}\) | \(w_I\) |
| --- | --- | --- | --- | --- |
| 2250 | 1050 | \(29/34\) | \(625/1768\) | \(883/1768\) |
| 2450 | 1250 | \(1\) | \(28/51\) | \(23/51\) |
| 2650 | 1450 | \(1\) | \(899/1224\) | \(325/1224\) |

## Conditional marginal loss distribution

For \(q>0\), the future loss is \(q\) before first restoration, zero after complete restoration, and \(q(1-U_1)\sim U[0,q]\) otherwise. Its distribution is

\[
L_\delta\mid q,y\ \sim\ w_N\,\delta_q+w_I\,U[0,q]+w_F\,\delta_0.
\]

Here \(\delta_z\) denotes a point mass, not a time offset. The CDF is zero for \(z<0\), equals \(w_F+w_Iz/q\) for \(0\le z<q\), and equals one for \(z\ge q\).
When \(q=0\), all three components merge into \(\delta_0\), without division by zero. At time offset \(\delta=0\), the loss is the point mass \(\delta_q\).

Let \(\{(q_i,\pi_i)\}\) approximate the early initial-loss posterior, with nonnegative weights summing to one. The marginalized predictive CDF is

\[
H_\delta(z)=\sum_i\pi_i F_\delta(z\mid q_i).
\]

Combine repeated \(q_i\) and retain the zero-loss atom. Between the finite distinct breakpoints \(0,q_i,1\), this CDF is affine; its jumps are retained exactly as atoms. The initial-capacity posterior approximation is still a separate source of integration error.

## Marginal scores and quantiles

For known future loss \(r\in[0,1]\), CRPS is \(\int_0^1[H_\delta(z)-\mathbf1\{z\ge r\}]^2\,dz\). Add \(r\) to the breakpoints.
On each open segment of width \(h\), write the CDF minus the observed step as \(A+Bu\), where \(0<u<h\). Its integral is \(A^2h+ABh^2+B^2h^3/3\).
Thus a fixed finite sequence of polynomial integrals suffices; no additional future particles, time mesh or gain threshold is needed.
The marginal quantile is \(\inf\{z:H_\delta(z)\ge p\}\): return an atom when its jump crosses \(p\), otherwise solve the affine segment. Use the already specified levels 0.025 and 0.975.
Compute each future marginal separately and average the three recovery CRPS values; this operation does not replace the common-history dependence by independent restoration draws.

## Minimum prospective comparison

Use the ideal continuous restoration law as an explicitly labelled analytic benchmark, conditional on the same fixed initial-capacity approximation and early observation likelihood.
In a separately specified development allocation, compare direct restoration sampling with conditional marginalization using identical issue-visible panels, initial-capacity proposals and component weights. Prespecify generator representation, independent events, integration accuracy and computational budgets before execution.
State and current severity measurements remain unchanged by integrating future restoration variables. Report recovery scores, marginal containment, initial-capacity effective support and actual computational work without selecting favourable events.

The allocated comparison uses the completed four development histories, their original 32 initial-capacity proposals, and the original prior/posterior weights at 1270 s. Only the two existing observation schemes are included, giving eight dependent panels; no new observations, event generation, traffic evolution or old independent physical analysis is performed. The completed sampled recovery scores and current components are copied unchanged. New ideal-law marginal scores and central 95% intervals are computed with finite affine-CDF integrals, compared separately for the prior and conditioned weights, and folded first within each event. This is an algorithmic development comparison on used histories, not confirmation.

Construction and independent readout each have a fixed 60 s/512 MiB allocation on the same single-thread CPU23 server environment. Input JSON is bounded at 128 MiB; the combined local transfer is bounded at 256 KiB. The independent reader uses clipped-rectangle areas for restoration probabilities and exact quadratic integration from interval endpoint values, not the construction functions. Its fixed absolute comparison tolerance is 1e-11. A failed or unfavorable comparison is retained without changing its inputs or budget.

## Limitations

The existing sampler uses U53 numerical-grid uniforms converted to exact fractions. The formulas above concern ideal continuous uniforms and are not exact probabilities of that finite numerical law; any comparison with its samples is an explicitly numerical approximation, not an identical-law identity.
The four already used development histories cannot become a confirmation set. No new event allocation or holdout is supplied here.
This preparation neither establishes a strong baseline by itself nor supports calibration, operational generalization, formal GP3 or PINN benefit. It does not repair the completed finite-particle forecasts or justify marginalizing restoration variables at later issues.
