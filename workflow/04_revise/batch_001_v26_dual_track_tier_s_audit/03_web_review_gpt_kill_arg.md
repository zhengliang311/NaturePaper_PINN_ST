v26_paper_full_textonly(2).txt文档

You are acting as a **Tier-S Independent Blind *Nature Cities* Senior Referee & Adversarial Soundness Auditor (Mode B3: Blind 3-Referee Soundness + Hostile Kill-Argument)** evaluating the current submission candidate **`v26.1` (Git commit `422bc30`)** at `https://github.com/zhengliang311/NaturePaper_PINN_ST.git`.

Attached is `v26_paper_full_textonly.txt`, containing the complete text of `paper/manuscript_v26_nature_cities.md` (Main Text — 2,984 words MainProse, 149-word Abstract, 1,364-word Methods, 15-page rendered PDF, Table 1, Figure 1–6 captions, 50 References) and the curated 14-page `paper/supplementary_information_v26.md` (Executive Evidence Dossier, Tables S1–S11, unified mathematical Algorithms S1–S2).

Be completely independent, adversarial, and unsparing. Do NOT be polite or overly generous.

## Required Evaluation Sections

### 1. The 200-Word Hostile Kill-Argument (Fatal Desk-Reject / Referee-2 Attack)
Write the single sharpest, most lethal ~200-word rejection argument that the most skeptical *Nature Cities* referee could construct to kill this paper—attacking its weakest scientific link, external validity, control-baseline positioning ($G - A = +39.92$ vs $G - P = -10.84$), single-city dominance of the positive gating effect (Barcelona vs guard-saturated Salt Lake City), simulation-vs-field gap, or conceptual framing. Then state bluntly: **is this kill-argument fatal as written, or neutralizable purely via framing/analysis without new experiments?**

### 2. Independent Soundness Audit of Core `v25.0` / `v26.1` Advances
Strictly evaluate whether the core claims hold up under adversarial scrutiny (do NOT assume prior checks caught everything):
1. **Cancel-Only Mechanism Isolation $(G-P)=(B-P)+(G-B)$**: Does $G - B = 0.00$ across both in-sample (20 histories) and unseen OOS (40 histories) genuinely isolate physical probe removal, or does it reveal something trivial/degenerate about online conformal updating in Barcelona (where negatives are only 3–6/320)? Probe this hard!
2. **True Online Policy Continuation vs Fixed-Future Replay (`0/960` label disagreements)**: Is this verification genuine and meaningful, and are there edge cases where `8/960` action shifts still matter?
3. **Lagged Upstream Guard Saturation & Executed Metering Green (`4/36` BCN vs `5/7` & `7/8` SLC)**: Does this cleanly explain the two-regime Barcelona vs Salt Lake City divergence, or is Salt Lake City's wide CI (`-29.40 [-76.27, +17.46]`, $n_{\mathrm{nz}}=2$, $P_W=0.5000$) underpowered to rule out a real effect?
4. **40 Unseen Barcelona Out-of-Sample Histories (0% bypass, 5-s noisy sensor $G_{\mathrm{noisy}}$, 20% window-eligible / 5.53% shift real-OSM Carrer de Rosselló diversion)**: How strong is this external transfer test, and what limitations remain (e.g., still same Barcelona corridor geometry, frozen 0% model, synthetic cross-streets, $G-A$ still $+52.99$ / $+31.12$)?
5. **Curated 14-Page SI, Page-1 Executive Dossier, Slimmed 2,984-Word MainProse & New Figure 1 Framing**: Did Option B slim-down introduce any hidden omissions, logical jumps, dense jargon, or readability problems?
6. **Field Archives (NGSIM, UDOT Newell LTM vs CTM, CA 29-missing outer recall bounds, Paris 1-h reversal, Austin null)**: Are any statistical, physical, or scope statements overstated or awkwardly coupled to the SUMO probing story?

### 3. Four-Dimension Benchmark vs Published *Nature Cities* Papers
Score `v26.1` on the standard 10-point editorial scale (*Importance & Depth*, *Innovation & Contribution*, *Readability & Clarity*, *Journal Fit*) alongside:
- **Arora et al. (2026)**, *Nature Cities* (`10.1038/s44284-026-00443-x`)
- **Wang et al. (2024)**, *Nature Cities* (`10.1038/s44284-024-00118-5`)
- **Fang et al. (2026)**, *Nature Cities* (`10.1038/s44284-025-00372-1`)

State candidly what concrete, zero-new-simulation (or minimal-scope) revisions would raise `v26.1`'s *Readability* and *Journal Fit* the highest, and whether any new simulation is warranted or strictly unnecessary.

### 4. Actionable Prioritized Checklist & Mandatory Convergence Block
Provide a crisp severity-tagged list (`P0` fatal/blocking soundness or submission flaws; `P1` high-impact framing/readability/evidence-gap improvements; `P2` minor polish) and end with:
- `new_direction_proposed`: `yes` | `no`
- `disagreement_status`: `aligned` | `minor` | `ping_pong`
- `goal_achieved`: `yes` | `no`
- `verdict`: `paper_stage_complete` | `ready_to_submit` | `minor_revision` | `major_revision` | `strategic_fork`

# Tier-S Independent Blind Review — v26.1

**Target journal:** *Nature Cities*
**Submission candidate:** v26.1 · Git commit [422bc30](https://github.com/zhengliang311/NaturePaper_PINN_ST/commit/422bc30da33feab80d97c8bc90e18ea52b070b91)
**Recommendation:** **Major Revision — do not submit the current version.**

I independently checked the attached text against the pinned repository, inspected both rendered manuscripts, examined the simulation workers and calibration arrays, and recalculated the paired policy contrasts and selected field statistics. The three referee perspectives covered control and identification, statistical inference and transfer, and empirical transportation science.

I did not rerun SUMO or reconstruct the raw field archives. The numerical findings below come from independent calculations using the frozen evidence.

**Full review and reproducible audit**

- V261_B3_Referee_Report.pdf — seven-page independent referee report.
- V261_B3_Checks.py — executable numerical checks against the pinned repository.

My most important finding is considerably more serious than a conventional framing objection.

**The zero feedback residual $G-B=0$ is mathematically forced by the calibration thresholds and experimental horizon in Barcelona. The same conclusion holds for the actual Salt Lake City probe schedules.** This substantially changes the interpretation of the headline mechanism experiment.

The underlying delay findings survive. The current interpretation requires substantial revision.

---

# 1. The 200-word hostile kill-argument

> The manuscript offers a remedy for a cost it has chosen to impose, without establishing why an urban traffic agency should incur it. In Barcelona, cancelling exploratory holdouts saves 10.84 vehicle-hours per shift against unconditional probing, yet costs 39.92 against always metering. Always metering beats gating in every one of the 60 Barcelona histories, including both unseen groups. The claimed mechanism test is weaker still. With the frozen calibration scores and sixteen decisions, the positive-class update cannot change the alert decision. A zero delay difference between the two cancellation rules follows before a single vehicle moves. The authors have measured the cost of withholding control from an already classified queue, while leaving the value of learning unresolved. The proposed two-regime explanation also fails its strongest test. Salt Lake City’s no-diversion estimate is larger in magnitude than Barcelona’s, concentrated in two histories, and compatible with substantial savings. A snapshot of storage cannot identify mediation through a green-time window that includes the next decision. Five observational archives never test the intervention. Forty unseen histories retain one corridor, assumed demand and synthetic cross-streets. The defensible finding concerns when a simulated observation procedure imposes delay on later travellers. The general urban control prescription exceeds the evidence.

### Is this fatal?

| Intended contribution | Judgment |
| --- | --- |
| An empirically established adaptive-control improvement | **Fatal under the present design** |
| A demonstrated general mechanism separating physical cancellation from useful online learning | **Fatal under the present design** |
| A universal two-regime explanation of gating effectiveness | **Unsupported** |
| A study of avoidable information-acquisition costs and their distribution across urban travellers | **Defensible without additional simulation** |
| An operational audit for agencies already contemplating exploratory holdouts | **Defensible after revision** |

The hostile argument can be neutralized through existing-data analysis and a disciplined contraction of the claims.

A cosmetic rewrite will be insufficient. The scientific interpretation of the mechanism experiment must change.

---

# 2. Independent soundness audit

## 2.1 Referee 1 — Cancel-only mechanism isolation

**Verdict: numerical result reproduced, scientific interpretation overstated. P0.**

The decomposition

$$
G-P=(B-P)+(G-B)
$$

is algebraically exact for any intermediate policy $B$. Its scientific value depends entirely on whether the two contrasts isolate mechanisms capable of independently changing the outcome.

The current experiment has a structural limitation that the manuscript misses.

### A. The positive feedback update cannot change Barcelona's alert decision

The implemented singleton-positive rule is

$$
\widehat p>Q_0,\qquad \widehat p\geq 1-Q_1.
$$

Whenever

$$
Q_0+Q_1\geq1,
$$

the negative-class threshold alone determines the alert.

I examined the [frozen calibration scores](https://github.com/zhengliang311/NaturePaper_PINN_ST/blob/422bc30/artifacts/remote_evidence/v12_closure_20261207/v12_c1a_connected_endpoint_bundles.json), [feedback weights](https://github.com/zhengliang311/NaturePaper_PINN_ST/blob/422bc30/scripts/remote/v25_closure/run_v25_1_armB_and_true_cont_worker.py#L98-L137) and [threshold implementation](https://github.com/zhengliang311/NaturePaper_PINN_ST/blob/422bc30/scripts/remote/v25_closure/run_v25_1_armB_and_true_cont_worker.py#L669-L710).

Each history contains 16 decisions. Before any decision, at most 15 previous feedback observations can have matured.

A correctly covered negative receives unit weight. A negative receiving weight five from a positive singleton constitutes a coverage error, which decreases its adaptive significance level.

Consequently,

$$
\alpha_0\leq0.10+15(0.04)(0.10)=0.160.
$$

Even granting every previous positive a correct weight-five update,

$$
\alpha_1\leq0.10+15(0.04)(5)(0.10)=0.400.
$$

The resulting worst-case calibration thresholds are as follows.

| Class | Calibration size | Minimum quantile rank | Minimum threshold |
| --- | --- | --- | --- |
| Negative | 11 | 11 | 0.984915 |
| Positive | 89 | 54 | 0.062355 |

Therefore,

$$
Q_0+Q_1-1\geq
0.984915+0.062355-1
=\boxed{0.047270}.
$$

Every alert satisfying the negative threshold automatically satisfies the positive threshold.

This holds **even under the most favourable conceivable sequence of positive updates within the experimental horizon**.

Under common seeds, $B$ and $G$ consequently share the same initial traffic, singleton alerts, physical decisions and negative-class feedback. Their differing positive feedback cannot change the next singleton decision. Induction establishes identical physical trajectories.

The same reasoning establishes $S=C$ in actions and delay.

### B. Salt Lake City also passes the structural redundancy test

I regenerated the frozen probe draws for all 40 Salt Lake City histories.

At most six of the first fifteen draws in any history fall below the probing probability of 0.20.

Allowing $j$ negative updates and allocating every remaining opportunity to positive updates gives

$$
\begin{aligned}
\alpha_0&\leq0.10+0.004j,\\
\alpha_1&\leq0.10+0.004(15-j)
+0.016\min(6,15-j).
\end{aligned}
$$

Enumerating $j=0,\ldots,15$ against the frozen calibration arrays yields a minimum threshold margin of **0.014329** in both Salt Lake City strata.

This conclusion is conditional on the sampled schedules and horizon.

### C. Feedback changes prediction sets despite identical delay

The archived positive coverage results confirm that the different updating rules actually alter predictions.

| Barcelona group | Cancel-only $B$ | Gated $G$ | $G-B$ delay |
| --- | --- | --- | --- |
| Original | 291/314 | 292/314 | 0.00 |
| Unseen 0% | 291/314 | 289/314 | 0.00 |
| Unseen diversion | 285/314 | 286/314 | 0.00 |

The feedback difference exists. Its influence on the physical decision is structurally blocked.

This is a stronger criticism than simply observing that Barcelona contains very few negatives.

### D. What remains scientifically valid?

The $B-P$ comparison genuinely estimates the closed-loop effect of introducing cancellation while preserving the probing feedback rule.

However, even that effect includes endogenous subsequent changes. In unseen Barcelona 0%, $P$ generates 195 alerts and 43 probes, whereas $G$ generates 198 alerts, cancels 33 draws and executes 11 probes.

The comparison therefore measures the total policy change. It cannot be interpreted as mechanically deleting 33 predetermined events.

**Required replacement claim**

> Under the frozen calibration and decision horizon, positive-feedback updates could change prediction sets without changing singleton alerts. The observed delay reduction therefore arose from changing the physical holdout rule, including its downstream traffic and decision consequences.

This is scientifically defensible and stronger than the current unexplained zero residual.

---

## 2.2 Referee 1 — True online continuation versus fixed-future replay

**Verdict: genuine implementation advance, limited empirical discrimination. P1.**

The [online continuation worker](https://github.com/zhengliang311/NaturePaper_PINN_ST/blob/422bc30/scripts/remote/v25_closure/run_v25_1_armB_and_true_cont_worker.py#L790-L855) reconstructs the traffic prefix, forces the target action off and recomputes subsequent features, feedback and decisions.

I accept the implementation as a meaningful improvement over replaying a previously realized future action vector.

The problem is the interpretation of 0/960.

| Stratum | Total targets | Maximum unresolved, metered targets | Changed subsequent actions | Binary disagreements |
| --- | --- | --- | --- | --- |
| Barcelona 0% | 320 | 26 | 0 | 0 |
| SLC 0% | 320 | 115 | 4 | 0 |
| SLC 20% | 320 | 95 | 4 | 0 |
| **Total** | **960** | **236** | **8** | **0** |

At least 724 targets were already resolved or unmetered. Terminal decisions and early stopping further reduce the number capable of exposing a policy-continuation disagreement.

Moreover, the next metering enablement occurs approximately 910–1,030 seconds after target onset. Only 170–290 seconds remain before the target's 1,200-second observation horizon.

The ever-hit endpoint is intrinsically insensitive to changes after the first threshold crossing.

**The eight action shifts still matter.** They could affect queue duration, clearance, maximum queue extent, subsequent travellers and downstream delay while preserving the binary label.

I would retain the verification, with three corrections.

- Report the effective opportunities for disagreement alongside 960 total evaluations.
- Separate realized fixed-future replay, all-later-off continuation and the external no-control world.
- Describe the 63 reference checks accurately as 60 probing histories and three censored histories, with five-decimal logged-score parity.

The manuscript can establish exact observed binary agreement under these schedules. General equivalence of continuation policies remains unestablished.

---

## 2.3 Referee 2 — Lagged guard saturation and executed green

**Verdict: convincing descriptive mechanism evidence, insufficient causal identification. P0 for the two-regime claim.**

The relevant results are internally consistent.

| Scenario | Saturated at enablement | Changed green | $G-P$, veh-h/shift | Nonzero histories |
| --- | --- | --- | --- | --- |
| Barcelona 0% | 4/36 | 35/36 | −10.84 [−16.64, −5.05] | 18/20 |
| SLC 0% | 5/7 | 2/7 | −29.40 [−76.27, +17.46] | 2/20 |
| SLC 20% | 7/8 | 1/8 | 0.00 in sample | 0/20 |

### A. The SLC 0% result is severely underpowered

I recovered the two nonzero history differences.

$$
-426.166225,\qquad -161.909025.
$$

The remaining 18 differences equal zero.

The resulting mean of −29.40 is correct. With two nonzero untied observations, **0.5000 is the smallest attainable two-sided exact signed-rank $P$-value**.

Removing the single largest saving changes the mean to −8.52.

An exploratory independent-history comparison gives

$$
(G-P)_{\mathrm{SLC}}
-
(G-P)_{\mathrm{Barcelona}}
=-18.56
$$

with a Welch interval of approximately

$$
[-65.69,\,+28.57].
$$

That interval is itself fragile under extreme sparsity.

The paper has established that the intervention changes delay much less frequently in Salt Lake City. It has failed to establish that its expected saving is smaller.

Those are distinct scientific propositions.

### B. The green-time evidence does not identify mediation

The [green-time calculation](https://github.com/zhengliang311/NaturePaper_PINN_ST/blob/422bc30/scripts/remote/v25_closure/run_v25_1_armB_and_true_cont_worker.py#L1193-L1212) accumulates affected-main green across two upstream junctions.

Four qualifications matter.

- The storage guard is reevaluated every second.
- The reported saturation indicator describes one decision instant.
- The green comparison extends through +1,200 seconds and can include the next metering decision.
- The measure omits the local controller and does not require identical preceding traffic histories.

There is also a simple logical counterexample in the reported counts. Barcelona has four initially saturated cancellations and 35 changed-green windows among 36 cancellations. At least three initially saturated cancellations must therefore have experienced different subsequent green totals.

Initial saturation cannot be treated as a deterministic physical veto.

**Recommended interpretation**

> Cancellation altered executed upstream green much more frequently in Barcelona. Salt Lake City exhibited sparse delay responses consistent with storage constraints, with substantial uncertainty about their mean magnitude.

Delete “statistically null” from the abstract. Retain exact zero as a sample description for SLC 20%.

---

## 2.4 Referee 2 — The 40 unseen Barcelona histories

**Verdict: valuable within-corridor replication and stress testing. Limited external validity.**

My recalculation from [Figure 6 history-level source data](https://github.com/zhengliang311/NaturePaper_PINN_ST/blob/422bc30/paper/source_data_v26/Source_Data_Fig6.csv) produced the following results.

All amounts are vehicle-hours per 90-minute shift. Negative differences favour the first policy.

| Barcelona scenario | $P-C$ | $G-P$ | $G-C$ | $G-A$ | $G-F$ |
| --- | --- | --- | --- | --- | --- |
| Original 0% | +13.96 | −10.84 | +3.12 | +39.92 | −53.24 |
| Unseen 0% | +17.37 | −10.70 | +6.67 | +52.99 | −52.20 |
| Unseen 0%, noisy | +17.37 | −8.82 | +8.55 | +54.87 | −50.31 |
| Unseen diversion | +9.70 | −6.49 | +3.21 | +31.12 | −37.95 |

Here $C$ denotes censored updating, $A$ always enabling the guarded metering controller, and $F$ fixed timing.

### A. The strongest conclusion survives replication

Gating improves mean delay relative to unconditional probing in both unseen groups.

- Unseen 0% produces **−10.70 [−16.86, −4.54]**.
- Unseen diversion produces **−6.49 [−9.81, −3.17]**.
- Noisy sensing produces **−8.82 [−14.67, −2.97]**.

These are credible replicated simulation effects.

### B. The strongest comparator substantially weakens the operational claim

Across all 60 independent Barcelona histories, excluding the duplicate noisy arm, I obtain the following counts.

| Comparator | Gating wins | Ties | Gating loses |
| --- | --- | --- | --- |
| Unconditional probing | 47 | 10 | 3 |
| Censored updating | 6 | 35 | 19 |
| Always metering | **0** | **0** | **60** |

The unseen 0% comparison against censored updating is particularly damaging.

$$
G-C=+6.67\ [1.70,11.64].
$$

Gating loses eight histories and ties twelve. It improves none.

Under diversion,

$$
G-C=+3.21\ [0.41,6.01],
$$

although the signed-rank sensitivity gives $P_W=0.0547$. The difference between the mean and rank-based conclusions should be reported explicitly.

### C. The 77.7% recovery claim is denominator-dependent

I computed an additional exploratory ratio using the operational comparator.

$$
R_C=\frac{P-G}{P-C},
\qquad
R_A=\frac{P-G}{P-A}.
$$

| Scenario | Surcharge recovered relative to $C$ | Delay gap closed relative to $A$ |
| --- | --- | --- |
| Original | 77.7% | **21.4%** |
| Unseen 0% | 61.6% | **16.8%** |
| Unseen diversion | 66.9% | **17.3%** |

The original 77.7% estimate is correct, although its Fieller interval of 48.3%–125.9% does not establish majority recovery at the 95% confidence level.

The manuscript should retain the scientifically meaningful probing-surcharge denominator while displaying both operational comparisons prominently.

### D. The diversion test is correctly implemented but narrowly scoped

I independently regenerated the departure and diversion assignments.

| Quantity | Reproduced value |
| --- | --- |
| Affected arterial departures | 237,244 |
| Eligible-window departures | 65,453 |
| Diverted departures | 13,120 |
| Diversion among eligible departures | 20.04% |
| Diversion across the entire shift | **5.530%** |

The Carrer de Rosselló perturbation is meaningful. However, the test retains the corridor geometry, synthetic cross-streets, assumed demand distribution, signal rules and frozen 0% model.

The separate seed groups also prevent a paired identification of diversion-induced moderation.

### E. The noisy-sensor experiment barely tests false positives

The archived noisy arm contains 140 detections, 14 lag-induced misses, 14 other misses and 31 correct non-triggers on unresolved events.

All five negative fixed-holdout outcomes were covered by the conformal predictor. Consequently, none generated an eligible singleton alert.

The claim of zero sensor false positives on negative outcomes has essentially no discriminatory value in this experiment.

Moreover,

$$
G_{\mathrm{noisy}}-G=+1.88\ [-0.55,4.32].
$$

There are 16 ties and four deteriorations.

The experiment supports partial robustness to delayed and missed detections. It provides weak evidence concerning erroneous cancellation on genuinely negative outcomes.

---

## 2.5 Referee 2 — Additional weaknesses in the delay decomposition

Two important qualifications should be restored before submission.

### The 64.8% early-hit majority is descriptive

The reported decomposition is arithmetically sound.

$$
13.96=11.37+3.08-0.49.
$$

The first term is the sum of one-at-a-time perturbations, the second captures multi-probe effects, and the third represents the remaining forward-policy difference.

Using the archived paired moments, I reconstructed the direct comparison between already-hit and unresolved contributions.

$$
7.37-4.00=+3.38
$$

with approximate paired inference

$$
95\%\ \mathrm{CI}=[-4.19,10.94],
\qquad P_t=0.362.
$$

The early-hit contribution is individually significant. Its superiority to the unresolved contribution is uncertain.

All twelve terminal-slot probes were already resolved, which also confounds the reported 2.87-fold per-probe difference with remaining exposure time.

The identical-prefix result of +7.31 across 24 early probes is valuable and should remain visible.

### The later-departure finding requires precise attribution

The +9.86 post-cutoff contribution and +7.00 later-departure contribution concern single-probe perturbations. They do not directly estimate the savings delivered by $G$.

The later-minus-earlier mean difference is approximately

$$
+4.15\ [-0.68,8.98],
$$

while the signed-rank comparison gives $P_W=0.0401$.

Report both. Avoid claiming statistically established majority incidence from the paired mean analysis.

The persistent offset evidence is compatible with a carryover mechanism. Causal attribution to signal resynchronization would require a controlled reset comparison.

---

## 2.6 Option B slim-down, executive dossier and Figure 1

**Verdict: improved navigability, insufficient improvement in scientific readability.**

The 14-page SI and page-one dossier are useful. I would retain the format.

The main manuscript remains excessively compressed. The average *Nature Cities* reader must understand kinematic waves, selective labels, conformal calibration, counterfactual continuation, pressure control, guard saturation and paired simulation inference before reaching the central urban finding.

That is a substantial editorial liability.

### A. The most consequential omission from the slimmed evidence

I recovered two adverse movement-level outcomes from the archived policy records.

The comparisons below use simultaneous Bonferroni intervals across movement classes within each scenario.

| Unseen Barcelona | Overall $G-F$ | Traffic group experiencing additional delay | Group $G-F$, simultaneous 95% CI |
| --- | --- | --- | --- |
| No diversion | −52.20 | Upstream cross-street | **+3.70 [1.41, 5.98]** |
| Diversion | −37.95 | Diverted traffic | **+1.21 [0.52, 1.89]** |

Both adverse findings also survive the historical max-$|t|$ bootstrap.

These comparisons were contemplated in the [frozen protocol](https://github.com/zhengliang311/NaturePaper_PINN_ST/blob/422bc30/docs/first_paper_v25_pre_registered_protocol_and_revision_plan_2026-12-19.md#L48-L63), yet the condensed S9b/S10b tables omit the corresponding $G-F$ movement-level results.

**This is a P0 reporting issue.**

Ironically, these results are among the manuscript's strongest opportunities to improve *Nature Cities* relevance. Aggregate savings conceal additional burdens on specific traffic streams.

### B. Simultaneous inference changes an existing headline

The Salt Lake City claim concerning improvements across all five approaches is reproducible using the original max-$|t|$ bootstrap.

Applying the Bonferroni procedure used elsewhere in v26.1 produces different counts.

| SLC 0% comparison against fixed timing | Historical max-$|t|$ | Bonferroni |
|---|---:|---:|
| Censored updating | 5/5 | 0/5 |
| Unconditional probing | 5/5 | 0/5 |
| Gating | 5/5 | 3/5 |

Neither interval procedure is automatically invalid. The manuscript must identify the inference family and method supporting each count.

### C. Figure 1 still attempts too much

I inspected the rendered figure. Several labels are approximately 4.6–4.7 pt at manuscript scale.

More seriously, Figure 1 mixes distinct clocks.

| Clock | Meaning |
| --- | --- |
| $t_0+60$ s | Prediction issue and beginning of the subsequent label window |
| $t_0+70$ s | Earliest metering enablement |
| $t_0+660$ s | Recovery timeout, followed by the specified hold |
| $t_0+1,200$ s | Label horizon |
| 5,400 s | Absolute shift horizon |

The figure should distinguish the possible actuation interval from the observation interval.

I would replace the current three-part research-program overview with one incident timeline, one paired policy comparison and one indication of where subsequent costs accrue.

### D. Restore essential reproducibility details

The SI should recover concise specifications of the 20-feature logistic model, training/calibration split, shift-specific demand ranges, blocked-lane probabilities and local signal-control rule.

These details deserve space ahead of formal proof inventories and auxiliary geometric context.

---

## 2.7 Referee 3 — Field archives and physical soundness

**Verdict: substantial empirical work, weak integration with the intervention claim.**

| Evidence | Independent judgment | Required correction |
| --- | --- | --- |
| Kinematic wedge | Correct under the stipulated two-wave complete-blockage model | Emphasize first contact beginning after reopening. The averaged signal-service approximation remains an idealization. |
| NGSIM | Official-boundary results reproduced | Report the at-risk denominator and release-clock limitations. |
| UDOT | Detector timing and numerical model comparison are useful | Separate occupancy detection from physical queue-tail arrival. |
| California | Missing-label bounds withstand scrutiny | State their conditional, fixed-issued-set interpretation. |
| Paris | Reversal is statistically genuine | Remove the unsupported causal explanation. |
| Austin | Inconclusive | Avoid interpreting $P=1$ as evidence of equivalence. |

### NGSIM

At the official boundary I recovered zero new crossings among 148 Peachtree observations and 226 at-risk Lankershim observations. Twenty of the 246 Lankershim observations had already crossed.

Moving the threshold 25 m inward produces two new crossings in each archive, with respective at-risk denominators of 147 and 201.

That sensitivity is relevant because the simulated endpoint itself uses a 25-m criterion. The differing clocks and lane definitions prevent direct calibration of the SUMO endpoint from these counts.

### UDOT and corrected Newell LTM

The 202 post-green detections among 464 detections and 5,471 cycles are correctly reported.

The nominal specification places every cycle in the subcritical region. The alternative specification produces 691 wedge, 4,776 subcritical and four supercritical cycles.

The equivalence of $R$ and $\Psi$ under the stipulated conditions is algebraic. It cannot serve as independent empirical validation.

The Newell inventory-clock correction is justified. It also worsens the stop-zone RMSE from 0.4590 to 0.4853, compared with CTM's 0.4484.

Whole-link proxy errors of 0.5665 and 0.5662 are essentially indistinguishable, but the shared inflow and observation proxies limit the strength of the validation claim.

### California's 29 missing outcomes

This component passes the mathematical audit.

With $r\in\{0,1,2,3\}$ denoting the overlap of missing-label alarms, the fixed-set recall difference lies within

$$
\left[
\frac{38+r}{1272+r},
\frac{46-r}{1253-r}
\right].
$$

The outer envelope of **+2.99 to +3.67 percentage points** is correct.

These are partial-identification bounds conditional on the issued predictions. They exclude sampling uncertainty and the alternative adaptive trajectories that could arise from different realized feedback.

The observed singleton counts also require nuance.

- At $\alpha=0.10$, static, immediate-oracle adaptive and delayed adaptive rules recover 502, 467 and 461 positives.
- At $\alpha=0.05$, static and delayed recover 315 and 316.

A general claim that delayed adaptation necessarily reduces recall would exceed the evidence.

### Paris and Austin

Paris's narrow first-hit reversal is genuine. I reproduced seven versus twenty discordant pairs and $P=0.0192$. The archived day-cluster interval is −15.48 to −1.46 percentage points.

However, even conditioning descriptively on the remaining risk sets leaves

$$
9/101\quad\text{versus}\quad22/135.
$$

Earlier congestion changes the populations at risk, but the manuscript has not demonstrated that this completely explains the reversal.

Replace “because” with a qualified interpretation.

Austin contains six versus seven discordances, with all 50 directions inferred from sensor chains. Its evidence is simply inconclusive.

### Overall field-evidence judgment

The five archives demonstrate that queue measurement depends on observation grain, timing, spatial thresholds and endpoint construction.

None directly observes the consequences of cancelling a probe.

The manuscript already acknowledges this boundary in its scope paragraph. The abstract and opening research narrative should respect it equally.

---

# 3. Four-dimensional benchmark against published *Nature Cities* papers

These are independent editorial assessments on a ten-point scale. They are subjective comparative judgments.

| Paper | Importance & depth | Innovation & contribution | Readability & clarity | Journal fit | Mean |
| --- | --- | --- | --- | --- | --- |
| Arora et al. (2026) | 9.0 | 8.5 | 9.0 | 9.5 | **9.00** |
| Wang et al. (2024) | 9.0 | 8.5 | 8.5 | 9.5 | **8.88** |
| Fang et al. (2026) | 9.0 | 8.5 | 8.0 | 9.0 | **8.63** |
| **v26.1** | **7.5** | **7.0** | **5.5** | **6.0** | **6.50** |

Wang's readability score is provisional because the accessible publisher overview, figure descriptions and companion materials provided less complete access than Arora's full article.

## 3.1 Arora et al. (2026)

[Urban congestion relief experiments through routing-app interventions](https://doi.org/10.1038/s44284-026-00443-x) evaluates operational routing interventions across approximately 100 congested segments in ten US cities, with measured segment and travel-time outcomes. [nature.com](https://www.nature.com/articles/s44284-026-00443-x.pdf?utm_source=chatgpt.com#page=1)

Its principal advantage is the direct connection between an implementable intervention, urban travellers and observed consequences.

Your manuscript contains greater technical complexity in several dimensions. Arora has substantially stronger external intervention evidence and a much clearer decision problem.

## 3.2 Wang et al. (2024)

[Natural fragmentation increases urban density but impedes transportation and city growth worldwide](https://doi.org/10.1038/s44284-024-00118-5) organizes its contribution around three interpretable geographic measures across four global city-boundary definitions. [nature.com](https://www.nature.com/articles/s44284-024-00118-5?utm_source=chatgpt.com)

The important editorial lesson is conceptual economy.

Wang's reader can understand the central exposure, outcome and urban implications before encountering the technical details.

Your reader currently encounters multiple measurement systems and mathematical frameworks before discovering the principal intervention result.

## 3.3 Fang et al. (2026)

[Stress-testing the cascading economic impacts of urban flooding across 306 Chinese cities](https://doi.org/10.1038/s44284-025-00372-1) evaluates six flood return periods while separating direct losses, local indirect losses and propagated losses elsewhere. [nature.com](https://www.nature.com/articles/s44284-025-00372-1?utm_source=chatgpt.com)

**Fang is the most useful editorial model for your revision.**

Its relevance demonstrates that simulated counterfactual evidence can support a strong *Nature Cities* contribution when the displaced consequences are central, interpretable and systematically quantified.

Your equivalent opportunity lies in separating:

- Delay borne during information acquisition.
- Delay persisting beyond the observation horizon.
- Delay borne by later departures.
- Delay displaced onto cross-streets and bypass traffic.

The existing archive already supports much of this narrative.

---

## 3.4 Highest-return revisions without new simulations

I recommend retaining the current title, **Avoidable costs of probing for urban queue spillback**.

The title is appropriately bounded. The manuscript beneath it should become equally disciplined.

### Recommended main-text structure

| Section | Scientific question | Approximate prose allocation |
| --- | --- | --- |
| Introduction | Why can observing traffic impose a cost after the answer is known? | 350 |
| Result 1 | When does a queue label become observable? | 400 |
| Result 2 | How much delay does exploratory withholding impose? | 500 |
| Result 3 | Which later travellers and movements bear that delay? | 500 |
| Result 4 | How much cost can cancellation remove, and against which comparator? | 550 |
| Result 5 | How robust are the findings across unseen histories and sensing conditions? | 350 |
| Discussion | Agency implications, identification limits and transfer | 350 |
| **Total** |  | **3,000** |

Move the pressure-controller factorial, extended conformal comparison, formal verification inventory and 40-city geometric context into the SI.

Preserve the underlying evidence. Reduce the number of competing principal discoveries.

### Suggested replacement abstract

> Traffic controllers may temporarily withhold protection against queue spillback to observe what would happen without intervention. In a simulated Barcelona corridor, withholding metering on 20% of eligible alerts added 13.96 vehicle-hours of delay per 90-minute shift relative to updating without exploratory holdouts. Of 44 holdouts, 37 concerned queues that had already reached the observation threshold before metering could begin. Single-holdout counterfactuals attributed 9.86 vehicle-hours of delay to the period beyond observation, including 7.00 borne by later departures. Cancelling already-resolved holdouts reduced delay by 10.84 vehicle-hours per shift, with savings of 6.49–10.70 across two unseen Barcelona scenarios. Always metering nevertheless incurred less delay in all 60 Barcelona histories. Responses were sparse in Salt Lake City, where upstream storage frequently constrained metering. These findings identify a potential cost of urban traffic monitoring and motivate accounting for its consequences across subsequent travellers and intersecting streets.

This version keeps the empirical contribution, the strongest comparator and the transfer limitation together. It avoids asking the abstract to double as a supplementary results table.

### Is additional simulation warranted?

**No additional simulation is required for the bounded cost-of-probing paper.**

Additional simulation becomes scientifically necessary only if the authors insist on retaining stronger claims.

| Desired claim | Minimum additional evidence |
| --- | --- |
| Positive feedback materially improves adaptive decisions | A prespecified setting where both class thresholds can influence action, with matched information objectives |
| Guard saturation causally determines the city difference | Within-corridor variation of the guard rule or storage constraint |
| Signal-offset drift causally generates the subsequent delay | Controlled phase-reset counterfactuals |
| Broad operational superiority | A credible comparison incorporating the value of acquired information and strong operational alternatives |

Running additional seeds under the existing frozen thresholds would leave the principal identification problem intact.

---

# 4. Actionable prioritized checklist

## P0 — Blocking before submission

| ID | Required action | New simulation |
| --- | --- | --- |
| **P0.1** | Establish the threshold redundancy result and replace the empirical feedback-isolation interpretation throughout the manuscript and SI. | No |
| **P0.2** | Remove the identified two-regime claim and Salt Lake City null language. Report sparse response frequencies and uncertainty. | No |
| **P0.3** | Restore prespecified movement-level $G-F$ results, including the adverse upstream and bypass findings. Identify simultaneous inference methods consistently. | No |

## P1 — High-impact scientific and editorial improvements

| ID | Required action |
| --- | --- |
| P1.1 | Promote the complete $G-P$, $G-C$, $G-A$, $G-F$ comparison, including the 60/60 Barcelona result. |
| P1.2 | Present the 64.8% contribution as a sample decomposition and report the direct early-versus-unresolved contrast. |
| P1.3 | Separate single-probe accounting from closed-loop gating savings. |
| P1.4 | Report effective online-continuation opportunities and the eight changed decisions. |
| P1.5 | Rename transfer as within-corridor out-of-sample replication and stress testing. |
| P1.6 | Explicitly disclose the absence of eligible negative singleton alerts in the noisy-sensor experiment. |
| P1.7 | Reorganize the manuscript around later travellers and displaced traffic burdens. |
| P1.8 | Redraw Figure 1 with legible labels and separate observation, actuation and shift clocks. |
| P1.9 | Restore essential simulation-generation and calibration specifications. |
| P1.10 | Restrict field claims to measurement, timing and observational associations. |

## P2 — Final polish

- Reduce the density of parenthetical statistics and boldface numerical strings.
- Eliminate overlapping use of $G$, $C$ and $B$ for policies and unrelated economic quantities.
- Define the observation clocks explicitly and supply missing Algorithm S2 state definitions.
- Replace the author-information placeholder before submission.
- Retain frozen-file checksums while distinguishing content verification from independently verifiable dispatch chronology.

---

# Final editorial adjudication

**Would I recommend sending v26.1 for external review at *Nature Cities* today? No.**

The manuscript has accumulated substantial technical evidence, but its most prominent mechanism result is structurally predetermined, its geographic explanation exceeds its statistical support, and its condensed presentation obscures adverse urban consequences that deserve greater prominence.

**Would I abandon the current research direction? No.**

The most promising contribution is already present in the existing experiments.

> An urban controller can impose costs on subsequent travellers by withholding protection to acquire information that was already available before intervention became possible.

That proposition is understandable, empirically interesting and consequential for urban operations.

The threshold finding actually provides an opportunity to sharpen it. The authors can demonstrate precisely why the feedback difference was incapable of influencing the tested decisions, then concentrate the empirical contribution on the magnitude, persistence and distribution of the resulting physical cost.

I would authorize **one bounded, zero-new-simulation major revision**. I would keep the frozen experimental archive intact and close the remaining issues through mathematical clarification, existing-data analysis and editorial restructuring.

The manuscript has a credible path to submission. It has not reached the submission threshold yet.

## Mandatory convergence block

YAML

`new_direction_proposed: no
disagreement_status: aligned
goal_achieved: no
verdict: major_revision`

V261_B3_Referee_Report.pdfV261_B3_Checks.py
