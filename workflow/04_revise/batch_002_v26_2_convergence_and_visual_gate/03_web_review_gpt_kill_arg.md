v26_2_delta_response.md文档v26_2_paper_full_textonly.txt文档

We are returning on this same independent Nature Cities B3 review thread (*Avoidable costs of probing for urban queue spillback*) for **Round 2 Delta Re-Audit & Convergence Verification** on revision **`v26.2`** (`commit 3ee2c8fc30f4221ba99066b6d0ff4c25a5e5a3b1`, pushed to `https://github.com/zhengliang311/NaturePaper_PINN_ST.git` on branches `codex/v2.2-t1-integrated-v8` and `main`).

First, thank you for `V261_B3_Checks.py`: we executed it locally against `D:\FFFFFFFFFFFFFFF\NaturePaper_PINN_ST` and **every single assertion passed (`exit code 0`)**, confirming all three blocking P0 discoveries (`P0.1` threshold redundancy `Q_0 + Q_1 - 1 >= +0.047270 / +0.014329`, `P0.2` Salt Lake City sparse responses & BCN initial-saturation vs executed-green nuance, and `P0.3` restored prespecified adverse movement-level `G - F` burdens `+3.70` upstream / `+1.21` bypass + Bonferroni vs max-|t| reconciliation). We also ran a post-revision read-only Codex (`gpt-6.3-astra @ ultra`) delta truth check (`P0 = 0`, 24/24 movement cells & 96/96 numeric fields verified) and fixed all 8 Codex P1 precision items prior to committing `3ee2c8f`.

Two attachments are uploaded:
1. `v26_2_delta_response.md` — concise point-by-point response memo documenting every `v26.1 -> v26.2` closure and our explicit rationale for retaining concise, signposted Results §1–3 (Figs. 2–4) inside the `2,986`-word MainProse budget rather than demoting them to SI.
2. `v26_2_paper_full_textonly.txt` — complete full-text `v26.2` Manuscript (`paper/manuscript_v26_nature_cities.md`, 2,986 MainProse words, 143-word Abstract, 1,366-word Methods, 50/50 sequential refs) and curated 14-page Supplementary Information (`paper/supplementary_information_v26.md`).

Please perform a rigorous, candid Round 2 re-audit strictly in English (zero new simulations were added, consistent with your Round 1 conclusion that the bounded cost-of-probing paper does not require new simulations if claims match evidence):

1. **Verify P0 Closure (`P0.1`, `P0.2`, `P0.3`)**: Check line-by-line in `v26_2_paper_full_textonly.txt` (and pushed commit `3ee2c8f` if helpful) whether EVERY one of your 3 blocking P0 findings is genuinely, accurately, and completely closed across Abstract, Intro, Fig. 1 caption, Results, Table 1, Discussion, Methods, and SI (Page-1 Dossier, Section 1, Algorithms S1–S2, Tables S9a–S10b).
2. **Verify P1/P2 Closure**: Check your Round 1 P1 items (4-comparator transparency & `0/60` vs Always metering, `G - A = (C - A) + (G - C)` abstention split, unseen `G - C` `P_W = 0.0078 / 0.0547`, `<= 236/960` continuation opportunities, noisy-sensor `0` eligible negative alerts, early-vs-unresolved & later-vs-earlier paired tests, within-corridor replication framing, restored Section 1 20-feature/shift/local-control specs & Algorithm S2 state definitions, `-23.91%` SLC soft hold, field-archive precision, zero `NA_zero_ctrl`/raw-seed/QA scars).
3. **Hostile Kill-Argument Stress-Test Re-Check**: Attempt to break `v26.2` again. Does ANY blocking mathematical, statistical, causal, or selective-reporting flaw still survive in `3ee2c8f`? If any real P0 or P1 flaw remains, state the exact line/claim and minimal fix.

### Required Final Convergence Block (Exact Format)
Please end your reply with this exact summary block:
- **VERDICT**: `accept` | `minor_revision` | `major_revision`
- **READY_TO_SUBMIT**: `YES` | `NO` (if `YES` pending only standard author-metadata fill-in at portal upload, note that explicitly)
- **OPEN_P0_COUNT**: `<integer>`
- **OPEN_P1_COUNT**: `<integer>`
- **P0_CLOSURE_TABLE**: `P0.1: CLOSED|OPEN`, `P0.2: CLOSED|OPEN`, `P0.3: CLOSED|OPEN`
- **FOUR_DIMENSION_SCORES (1-10 vs Arora 2026 [8.88], Wang 2024 [8.63], Fang 2026 [8.38])**: Importance & Depth / Innovation & Contribution / Readability / Nature Cities Fit / Average
- **REMAINING_ACTIONS**: Itemized list (or `NONE` if ready for submission).

# Round 2 Independent B3 Re-Audit — v26.2

**Manuscript:** *Avoidable costs of probing for urban queue spillback*
**Target journal:** *Nature Cities*
**Verified commit:** [3ee2c8fc30f4221ba99066b6d0ff4c25a5e5a3b1](https://github.com/zhengliang311/NaturePaper_PINN_ST/commit/3ee2c8fc30f4221ba99066b6d0ff4c25a5e5a3b1)

## Executive decision

**Minor Revision. All three Round 1 P0 findings are scientifically closed.**

The revision has materially improved the paper. I found no surviving mathematical, statistical, causal-identification or selective-reporting defect serious enough to invalidate the central cost-of-probing contribution.

I did identify **six localized P1 issues**, including an inaccurate interpretation of the 87–92% abstention decomposition, an overlooked numerical reconciliation discrepancy in Table S8b, and an important conditional-independence qualification for Proposition 30.

All six can be resolved using the existing frozen evidence.

**I recommend zero additional SUMO simulations, zero expansion of the experimental programme and one final surgical revision.**

### Independent audit deliverables

- V262_B3_Revision_Sheet.md — line-specific findings, evidence links and proposed replacement language.
- V262_B3_Delta_Checks.py — independently executable verification script covering the revised manuscript and SI.
- V262_B3_Movement_Contrasts.csv — 184 independently calculated movement-level comparisons, including all 106 printed comparisons.

---

# 1. Independent verification and P0 closure

## 1.1 Audit execution

I verified both GitHub branches, retrieved the exact revision, compared the supplied text with the committed sources and examined the revised evidence independently of the authors' response memo.

| Verification | Independent result |
| --- | --- |
| main and codex/v2.2-t1-integrated-v8 | Both point to 3ee2c8f |
| Uploaded manuscript versus committed Markdown | Exact match after newline normalization |
| Uploaded SI versus committed Markdown | Exact match after newline normalization |
| Frozen v10–v25 evidence and workers | Unchanged from 422bc30 |
| Round 1 V261_B3_Checks.py | **PASS**, identical output |
| v26-specific contract tests | **16/16 PASS**, executed directly |
| Abstract / MainProse / Methods | 143 / 2,986 / 1,366 words |
| Rendered manuscript / SI | 15 / 14 pages |
| Bibliography | 50 sequential references |
| Printed movement comparisons | **106/106 matched** |
| Restored $G-F$ comparisons | **24/24 cells, 96/96 numeric fields matched** |

The movement audit independently checked 106 estimates, 212 simultaneous interval endpoints, 100 adjusted $P$-values and six correctly undefined signed-rank tests.

I did not rerun the raw field processing, SUMO simulations, complete historical test suite or Lean build. The review establishes consistency with the frozen implementation and evidence, subject to those limits.

Throughout this report, MS and SI line numbers refer to the committed [manuscript](https://github.com/zhengliang311/NaturePaper_PINN_ST/blob/3ee2c8f/paper/manuscript_v26_nature_cities.md) and [supplement](https://github.com/zhengliang311/NaturePaper_PINN_ST/blob/3ee2c8f/paper/supplementary_information_v26.md). Add five and 217 lines, respectively, to locate them in the combined attachment.

## 1.2 P0.1 — Structural threshold redundancy

**CLOSED.**

The rigorous proof in SI Section 1, line 32, correctly resolves the most serious Round 1 criticism.

I independently reproduced the following bounds.

| Quantity | Barcelona | Salt Lake City |
| --- | --- | --- |
| Calibration class sizes | 11 / 89 | 59 / 41 |
| Maximum prior feedback opportunities | 15 | 15 |
| Maximum qualifying probe draws used in bound | 15, worst case | 6, sampled schedules |
| Minimum $Q_0+Q_1-1$ | **0.047270** | **0.014329** |
| Positive threshold redundant for alerting | Yes | Yes, sampled schedules |
| $G-B$ delay residual | 0/60 nonzero | 0/40 nonzero |

The revised manuscript now correctly distinguishes three propositions.

1. Positive feedback can change prediction sets.
2. The frozen thresholds prevent these changes from affecting physical singleton alerts.
3. The cancellation contrast includes subsequent endogenous traffic and decision changes.

The observed positive coverage results also reproduce.

| Barcelona scenario | $B$ | $G$ |
| --- | --- | --- |
| Original | 291/314 | 292/314 |
| Unseen 0% | 291/314 | 289/314 |
| Unseen diversion | 285/314 | 286/314 |

This is a successful scientific correction. The authors have transformed a potentially fatal degeneracy into an explicit analytical property of their experimental design.

**One P2 mathematical precision correction remains.** MS lines 70 and 124 and SI line 13 write

$$
Q_0+Q_1-1\geq0.0473.
$$

The established lower bound is $0.047270$. Rounding it upward does not preserve the certified inequality.

Use the six-decimal value throughout, or conservatively write $\geq0.0472$. Update the corresponding [literal-string regression test](https://github.com/zhengliang311/NaturePaper_PINN_ST/blob/3ee2c8f/tests/test_v26_scientific_contracts.py#L260-L267).

This does not reopen P0.1.

## 1.3 P0.2 — Salt Lake City sparse responses and guard saturation

**CLOSED in scientific substance.**

The central correction is compelling.

| Scenario | Initially saturated | Changed green | Nonzero delay histories | Mean $G-P$ |
| --- | --- | --- | --- | --- |
| Barcelona 0% | 4/36 | 35/36 | 18/20 | −10.84 |
| SLC 0% | 5/7 | 2/7 | 2/20 | −29.40 |
| SLC 20% | 7/8 | 1/8 | 0/20 | 0.00 |

I confirmed the two SLC 0% nonzero observations, −426.166225 and −161.909025, the leave-largest-out mean of −8.52, and the minimum attainable exact two-sided signed-rank $P_W=0.5000$.

The revised abstract appropriately emphasizes sparsity. The Results and S9a appropriately distinguish response frequency from uncertainty in expected delay.

The revised Figure 1 artwork is particularly improved because it explicitly states that the mean effect remains uncertain.

One residual wording problem survives in the Figure 1 caption, MS line 14.

> “frequent storage constraints yield sparse responses”

Replace with:

> “frequent storage constraints coincided with sparse responses”

The distinction matters because the [green-time implementation](https://github.com/zhengliang311/NaturePaper_PINN_ST/blob/3ee2c8f/scripts/remote/v25_closure/run_v25_1_armB_and_true_cont_worker.py#L1193-L1212) compares two upstream signals from enablement through cutoff, potentially including the next decision.

This is a localized P1 wording correction. The original two-regime identification overclaim has been substantively removed.

## 1.4 P0.3 — Adverse movement-level burdens and simultaneous inference

**CLOSED completely.**

Both omitted adverse outcomes have been restored accurately.

| Unseen scenario | Overall $G-F$ | Adversely affected movement | Movement $G-F$ | Holm $P_W$ |
| --- | --- | --- | --- | --- |
| Barcelona 0% | −52.20 | Upstream cross-street | **+3.70 [1.41, 5.98]** | 0.000645 |
| Barcelona diversion | −37.95 | Diverted bypass | **+1.21 [0.52, 1.89]** | 0.000410 |

Both survive the reported Bonferroni procedure and independently reconstructed historical max-$|t|$ procedure.

The Salt Lake City reconciliation also reproduces.

| SLC 0% comparison against fixed timing | Historical max-$|t|$ | Bonferroni |
|---|---:|---:|
| Always meter | 3/5 | 0/5 |
| Censored updating | 5/5 | 0/5 |
| Unconditional probing | 5/5 | 0/5 |
| Gating | 5/5 | 3/5 |

I found no evidence that the revised movement-level tables selectively suppress an adverse $G-F$ result.

This was the most consequential improvement to the paper's *Nature Cities* positioning.

---

# 2. P1/P2 closure verification

## 2.1 Round 1 closure matrix

| Round 1 issue | v26.2 assessment | Status |
| --- | --- | --- |
| Complete four-comparator transparency | Reported across Results, Table 1 and SI | **Closed** |
| Barcelona 0/60 wins against always metering | Independently reproduced | **Closed** |
| Both recovery denominators | Correctly calculated | **Closed** |
| Abstention decomposition | Arithmetic correct, attribution overinterpreted | **Partial** |
| Unseen $G-C$ residuals | Correct mean and rank inference | **Closed** |
| Early versus unresolved comparison | Correct paired difference and uncertainty | **Closed** |
| Later versus earlier departures | Correct distinction between mean and signed-rank inference | **Closed** |
| Single-probe versus closed-loop accounting | Clearly separated | **Closed** |
| Continuation opportunities | Correct upper bound and action-shift disclosure | **Closed** |
| Noisy negative alerts | Zero eligible negative singleton alerts explicitly disclosed | **Closed** |
| Within-corridor replication | Correctly bounded | **Closed** |
| 20-feature model and generation details | Restored and consistent with workers | **Closed** |
| Algorithms S1–S2 | Substantially complete | **Minor clarification** |
| SLC directional −23.91% | Correct number, comparator context incomplete | **Partial** |
| Field archive precision | Main numerical corrections verified | **Partial** |
| Figure 1 clocks | Properly separated | **Closed** |
| Engineering and QA language | Clean in MS and SI | **Closed in prose** |
| Author information | Standard placeholder remains | **Administrative** |

## 2.2 Four-comparator audit

The revised paired comparisons are sound.

| Barcelona group | $G-P$ | $G-C$ | $G-A$ | $G-F$ |
| --- | --- | --- | --- | --- |
| Original | −10.84 | +3.12 | +39.92 | −53.24 |
| Unseen 0% | −10.70 | +6.67 | +52.99 | −52.20 |
| Unseen diversion | −6.49 | +3.21 | +31.12 | −37.95 |

Across 60 unique Barcelona histories, I reproduced the following counts.

| Comparator | Gating wins | Ties | Losses |
| --- | --- | --- | --- |
| $P$ | 47 | 10 | 3 |
| $C$ | 6 | 35 | 19 |
| $A$ | **0** | **0** | **60** |

The two unseen $G-C$ results are also correct.

$$
\begin{aligned}
\text{Unseen 0\%}&:\quad +6.67\ [1.70,11.64],\quad P_W=0.0078125,\\
\text{Diversion}&:\quad +3.21\ [0.41,6.01],\quad P_W=0.0546875.
\end{aligned}
$$

The latter difference between paired-mean inference and signed-rank inference is legitimate. Both results should remain visible.

## 2.3 Continuation and noisy-sensor audit

The earlier implementation criticism is adequately resolved.

| Diagnostic | Independent result |
| --- | --- |
| Total gated targets | 960 |
| Maximum unresolved, metered targets | 236 |
| Barcelona / SLC 0% / SLC 20% | 26 / 115 / 95 |
| Events exhibiting subsequent action changes | 8 |
| Binary label disagreements | 0 |
| Noisy true-positive detections | 140 |
| Lag-induced misses | 14 |
| Random misses | 14 |
| Correct unresolved non-triggers | 31 |
| Eligible genuinely negative singleton alerts | 0 |

The manuscript now explicitly recognizes that changed actions can still alter delay and that false-positive cancellation on genuinely negative outcomes remains untested.

I accept both scope qualifications.

---

# 3. Six remaining P1 findings

## P1-A — The abstention interpretation is mathematically too strong

**Locations:** MS 11, 14, 55, 57, 72, 74 and 98; SI 13, 162 and 186; Figure 1c.

The identity

$$
G-A=(C-A)+(G-C)
$$

is correct. The three estimated shares are also correct.

| Barcelona group | $(C-A)/(G-A)$ |
| --- | --- |
| Original | 92.19% |
| Unseen 0% | 87.42% |
| Unseen diversion | 89.69% |

However, the interpretation that 87–92% is attributable to abstention is too specific.

The [original Barcelona censored-policy record](https://github.com/zhengliang311/NaturePaper_PINN_ST/blob/3ee2c8f/artifacts/remote_evidence/v12_closure_20261207/v12_c1b_decisive_causal_bifurcation.json#L6972-L6980) contains:

| Prediction set | Count |
| --- | --- |
| $\{1\}$ | 207 |
| $\{0,1\}$ | 90 |
| $\{0\}$ | **23** |
| Empty | 0 |

Consequently, 23 of the 113 non-alerts are definite negative predictions.

Furthermore, $C-A$ includes all subsequent traffic and decision changes caused by switching the policy.

**Minimal replacement**

> Switching from always metering to censored, alert-based control accounted for 87–92% of the mean delay gap between always metering and gating across the three Barcelona samples.

Update the Figure 1c graphic accordingly.

Three related sentences should be corrected simultaneously.

- MS 55. Replace “most spillbacks are observable” with “most probed Barcelona alerts were already resolved”.
- MS 57. Delete “ruling out prefix divergence bias”. The 24/37 identical-prefix subset provides a sensitivity analysis.
- MS 98. Replace “there” with “in the three Barcelona samples”. The current sentence accidentally assigns the Barcelona recovery percentages to regimes where false-positive costs are substantial.

### An existing result that would materially strengthen the paper

The frozen archive already contains the joint estimate linking early observability directly to later travellers.

| Single-probe contribution | Already resolved | Unresolved |
| --- | --- | --- |
| Full shift | +7.37 | +4.00 |
| Post-cutoff | +6.40 | +3.46 approximately |
| Later departures | **+4.25** | **+2.75** |

The [archived early-hit later-departure estimate](https://github.com/zhengliang311/NaturePaper_PINN_ST/blob/3ee2c8f/artifacts/remote_evidence/v25_closure_20261219/v25_zero_sim_and_readonly_audit.json#L202-L225) is

$$
\boxed{+4.25\ [0.54,7.95]\text{ veh-h/shift},\quad P_W=0.0182.}
$$

This directly connects the paper's two most interesting findings.

**I strongly recommend inserting this result into Results §4 or S8a.** It carries more urban scientific value than several of the auxiliary benchmarking statistics.

---

## P1-B — Negative undercoverage and IPW assumptions require qualification

**Locations:** MS 59, 72 and 112; SI 18, 28, 46–54 and 149–156.

### Undercoverage

The statement “Three causes explain this shortfall” makes a causal identification claim that the experimental design does not establish.

I reconstructed the positive counts from the [Figure 5 source data](https://github.com/zhengliang311/NaturePaper_PINN_ST/blob/3ee2c8f/paper/source_data_v26/Source_Data_Fig5.csv#L29-L46).

| SLC scenario | External all-off world | Fixed holdout | Live continuation |
| --- | --- | --- | --- |
| 0% | 169/320 (52.8%) | 165/320 (51.6%) | 144/320 (45.0%) |
| 20% | 168/320 (52.5%) | 166/320 (51.9%) | 151/320 (47.2%) |

The 52.5–52.8% range applies specifically to the external all-off world.

Moreover, a change in marginal prevalence alone cannot explain a change in class-conditional negative coverage.

Replace the causal explanation with:

> Short histories, delayed feedback and sparse high-weight updates may contribute to undercoverage. Their individual effects remain unresolved.

Retain the correctly calculated SLC 20% comparison of +5.6 pp history-paired and +6.5 pp pooled.

### Proposition 30

The [Lean theorem](https://github.com/zhengliang311/NaturePaper_PINN_ST/blob/3ee2c8f/formal_proofs/PreActGatedProbingTheorems.lean#L20-L36) correctly verifies three finite algebraic identities for fixed contributions.

The external assumption

$$
U_i\perp D_i\mid(\mathcal F_i,\mathcal H_i)
$$

alone is insufficient to establish conditional unbiasedness for an arbitrary unresolved potential update.

For example, let $D_i=0$ always and let the potential contribution be $\Delta_i=\mathbf1[U_i<0.2]$. Independence from $D_i$ holds trivially, yet

$$
E[\Delta_i]=0.2,\qquad
E[5\mathbf1(U_i<0.2)\Delta_i]=1.
$$

The needed qualification is independence of the randomized draw from the **potential unmetered contribution**, conditional on history and pre-actuation status, under a specified continuation.

Restrict the unbiasedness statement to exact sensing, a single update and the pre-clipping quantity.

This is a theorem-scope correction. The physical delay estimates remain valid.

---

## P1-C — The corrected −23.91% comparison conflates experimental suites

**Locations:** MS 46–48; SI 99–106; Figure 4b.

The −23.91% estimate is correct.

The current sentence nevertheless suggests a direct comparison among directional soft hold, symmetric soft hold and pressure policies.

The [v10 archived analysis](https://github.com/zhengliang311/NaturePaper_PINN_ST/blob/3ee2c8f/artifacts/remote_evidence/v10_closure_20261205/v10_master_statistics.json#L9525-L9560) establishes a 20-seed directional soft-hold comparison **against fixed timing**, with a 95% bootstrap interval of −49.42% to +16.99%.

Meanwhile, the [Figure 4b source data](https://github.com/zhengliang311/NaturePaper_PINN_ST/blob/3ee2c8f/paper/source_data_v26/Source_Data_Fig4.csv#L176-L209) show the symmetric +13.95% arm and other pressure variants. The quoted +49.53% and −5.30% belong to separate directional incident-aware variants.

**Minimal replacement**

> In a separate 20-seed Salt Lake City 0% comparison, directional soft hold changed mean delay by −23.91% relative to fixed timing (95% bootstrap CI −49.42% to +16.99%). Figure 4b shows symmetric soft hold (+13.95%, 30 seeds).

Additionally, the Barcelona −53.32 interaction must be described as a **demand-by-protocol interaction**.

The [factorial implementation](https://github.com/zhengliang311/NaturePaper_PINN_ST/blob/3ee2c8f/scripts/remote/v11_closure/run_v11_c2_bcn_single_factor_worker.py#L53-L57) changes minor-junction splits, sensing lag, activation time and exit rule together. The individual contribution of state-based exit is unidentified.

---

## P1-D — Field measurement precision

**Locations:** MS 26, 37, 118–120; SI 59, 61, 75 and 81–88.

The core field corrections survive scrutiny.

| Component | Assessment |
| --- | --- |
| NGSIM 0/148 and 0/226 | Verified |
| Inward 25-m sensitivity, 2/147 and 2/201 | Verified |
| UDOT detector interpretation | Corrected |
| California fixed-issued-set +2.99 to +3.67 pp bounds | Verified |
| Paris conditional risk sets, 9/101 versus 22/135 | Verified |
| Austin inconclusive interpretation | Correct |

Two substantive reporting issues remain.

**UDOT.** MS 26's “tying link-wide” risks suggesting that whole-link occupancy was independently observed.

The [scoring implementation](https://github.com/zhengliang311/NaturePaper_PINN_ST/blob/3ee2c8f/scripts/paper_v25/run_v25_udot_ltm_fixed_audit.py#L274-L305) compares both link-average and stop-zone predictions with the same stop-line detector series.

Use:

> Across 18 confirmation approach-days, link-average occupancy proxies yielded similar RMSEs against the same stop-line observations (Newell 0.5665, CTM 0.5662).

**California.** Restore the admission and observation denominators.

$$
14,333
\rightarrow 13,969\text{ issued}
\rightarrow 13,940\text{ observed}
$$

There were 364 pre-issue exclusions and 29 censored outcomes. The 8.95% prevalence is $1,248/13,940$.

SI 59 also claims that five grid cells had zero control observations. Their actual control sample sizes are **107, 118, 40, 54 and 170**. They had zero control events.

Restore the compact California, Paris and Austin detection criteria from the earlier SI. This can be accomplished in approximately 100 additional supplementary words.

---

## P1-E — Table S8b contains a genuine numerical reconciliation error

**Locations:** MS 68 and 126; SI 162 and 175–177.

This is the most concrete newly discovered verification issue.

The current SI states that per-vehicle reconciliation error is below $10^{-9}$ veh-h.

The [original v24 summary](https://github.com/zhengliang311/NaturePaper_PINN_ST/blob/3ee2c8f/artifacts/remote_evidence/v24_closure_20261219/v24_1_bcn_path_ab_summary.json#L5-L18) instead records

$$
\texttt{max\_marginal\_err}=2.9\times10^{-8}.
$$

I traced the discrepancy to the [v25 extractor](https://github.com/zhengliang311/NaturePaper_PINN_ST/blob/3ee2c8f/scripts/paper_v25/extract_v25_zero_sim_and_readonly_audits.py#L209-L222), which reads a missing per-probe field with a zero default. The original worker writes the maximum at the shard level.

The two genuine quantities are:

| Validation quantity | Correct maximum |
| --- | --- |
| Within-replay discrepancy after rounding movement/cohort cells | $2.9\times10^{-8}$ |
| Difference between archived approach-window means | $6.25\times10^{-10}$ |

The second quantity is correctly reported in the frozen archive.

Both are scientifically negligible. The distinction is important for reproducibility.

**Minimal fix:** Correct the two statements separately, and have the current verification script read the required top-level field without a zero fallback. Preserve all frozen evidence.

There is also a boundary mismatch between [the implemented cohort masks](https://github.com/zhengliang311/NaturePaper_PINN_ST/blob/3ee2c8f/scripts/remote/v24_closure/run_v24_path_ab_bcn_worker.py#L400-L427) and Table S8b.

Use:

$$
t_1=t_0+60,\qquad t_2=\min(H-1,t_0+1200),
$$

with cohorts

$$
t_{\mathrm{dep}}<t_1,\qquad
t_1\leq t_{\mathrm{dep}}\leq t_2,\qquad
t_{\mathrm{dep}}>t_2.
$$

The later-departure result remains unaffected.

---

## P1-F — Complete the prespecified reporting trail

**Locations:** SI 224–256.

The original P0.3 adverse $G-F$ reporting issue is closed.

A smaller issue remains because the [frozen protocol](https://github.com/zhengliang311/NaturePaper_PINN_ST/blob/3ee2c8f/docs/first_paper_v25_pre_registered_protocol_and_revision_plan_2026-12-19.md#L58-L63) also specifies unseen movement-level $G-C$ contrasts and noisy-minus-exact comparisons.

These results exist in the archive. S10b lacks the corresponding columns and a direct pointer to them.

For example:

| Additional contrast | Mean [95% CI] | $P_W$ |
| --- | --- | --- |
| Unseen 0%, critical cross-street $G-C$ | +3.69 [−0.32, +7.69] | 0.03125, Holm |
| Noisy minus exact gating, overall | +1.88 [−0.55, +4.32] | 0.125 |

The diversion replication also contains 136/178 early-hit alerts and 33/34 changed-green cancellation windows.

A short SI footnote linking the [complete archived contrasts and diagnostics](https://github.com/zhengliang311/NaturePaper_PINN_ST/blob/3ee2c8f/artifacts/remote_evidence/v25_closure_20261219/v25_2_oos_transfer_and_sensor_summary.json) is sufficient.

The accompanying 184-row CSV provides the broader comparison set. No additional manuscript table is necessary.

---

# 4. Hostile kill-argument re-check

The strongest remaining rejection argument would now read as follows.

> The study demonstrates that withholding an effective traffic intervention can impose delay, and that cancelling unnecessary holdouts reduces some of that delay. Its positive evidence remains concentrated in one simulated Barcelona corridor with unusually high spillback prevalence, assumed traffic demand, synthetic cross-streets and a controller without active signal resynchronization. Always metering dominates the proposed gated policy across every Barcelona history. The analytically established threshold redundancy further implies that the central experiment cannot evaluate the practical value of positive-class learning. Salt Lake City provides sparse responses with considerable uncertainty, while the five observational archives address separate measurement problems. Consequently, the paper establishes a conditional cost of a particular exploration procedure but leaves unanswered how frequently comparable procedures are deployed, whether the acquired information justifies their costs and how widely the results transport across operating urban networks.

**Is this still fatal? No.**

This remains a credible *Nature Cities* editorial objection concerning significance, generalizability and breadth of audience.

It no longer exposes a fatal contradiction in the bounded scientific contribution.

The revision now acknowledges the strong comparator, the limited external evidence, the structural redundancy and the conditional nature of cancellation savings. The remaining merits can legitimately be debated through peer review.

The most effective response to this attack is to promote the existing **+4.25 veh-h/shift joint early-hit/later-departure finding**. It makes the urban consequence of unnecessary observation considerably more concrete.

---

# 5. Editorial convergence and benchmark scores

## 5.1 Should Results §§1–3 remain in the main manuscript?

**Yes. I accept the authors' triage decision.**

The rewritten opening sentences adequately signpost the progression from propagation, through imperfect observation, to operational intervention.

Retaining the five observational archives and mapped-corridor benchmarks supports the broader urban-science argument. Their inclusion becomes defensible within the verified 2,986-word budget, provided P1-C and P1-D are resolved.

I would no longer require their wholesale relocation to the SI.

Figure 1 remains visually dense, but the separated clocks substantially improve its scientific readability. Further enlargement of small labels is desirable as production polish.

## 5.2 Four-dimensional evaluation

I use the benchmark averages supplied in your Round 2 instructions as the comparison anchors. The v26.1 and v26.2 scores below are my independent editorial judgments.

| Paper | Importance & depth | Innovation & contribution | Readability | Journal fit | Average |
| --- | --- | --- | --- | --- | --- |
| Arora et al. (2026) | — | — | — | — | 8.88 |
| Wang et al. (2024) | — | — | — | — | 8.63 |
| Fang et al. (2026) | — | — | — | — | 8.38 |
| v26.1, Round 1 | 7.5 | 7.0 | 5.5 | 6.0 | **6.50** |
| **v26.2, Round 2** | **8.0** | **7.5** | **7.0** | **7.5** | **7.50** |

### Why the score has increased

- **Importance and depth:** The adverse movement-level outcomes and explicit comparison against always metering strengthen the urban implications.
- **Innovation:** Structural threshold redundancy is now an analytically understood feature of the design. The empirical novelty remains concentrated in observation costs and delayed incidence.
- **Readability:** The abstract, introductory narrative, explicit clocks and executive dossier have improved substantially.
- **Journal fit:** The paper now gives meaningful attention to which traffic groups bear the costs of information acquisition.

The remaining gap to the three published benchmarks is principally external intervention evidence, conceptual economy and geographical breadth.

I would not recommend attempting to close that entire gap through another experimental campaign at this stage.

---

# 6. Final convergence ruling

The project has reached **scientific convergence on the bounded cost-of-probing contribution**.

It has not quite reached submission convergence because the current text still contains several correctable assertions exceeding the evidence and one genuine numerical provenance defect.

The appropriate next revision is a small v26.3 correction package using the existing frozen archive. The review should then be closed through targeted verification of the identified edits, without reopening the research design or commissioning additional simulations.

## Mandatory convergence block

- **VERDICT**: minor_revision
- **READY_TO_SUBMIT**: NO
- **OPEN_P0_COUNT**: 0
- **OPEN_P1_COUNT**: 6
- **P0_CLOSURE_TABLE**: P0.1: CLOSED, P0.2: CLOSED, P0.3: CLOSED
- **FOUR_DIMENSION_SCORES (1-10 vs Arora 2026 [8.88], Wang 2024 [8.63], Fang 2026 [8.38])**: 8.0 / 7.5 / 7.0 / 7.5 / 7.50
- **REMAINING_ACTIONS**:
  1. P1-A Correct abstention attribution, geographical scope and residual causal wording.
  2. P1-B Distinguish coverage worlds and complete the conditional IPW assumption.
  3. P1-C Correct static comparator provenance and demand-by-protocol attribution.
  4. P1-D Clarify field measurement targets, denominators and detection definitions.
  5. P1-E Correct S8b reconciliation tolerances, extractor validation and cohort boundaries.
  6. P1-F Provide direct access to remaining prespecified movement and sensor contrasts.
  7. P2 Preserve exact threshold precision, complete terminology cleanup and finalize author metadata.
  8. **No new simulations required.**

V262_B3_Revision_Sheet.mdV262_B3_Delta_Checks.pyV262_B3_Movement_Contrasts.csv
