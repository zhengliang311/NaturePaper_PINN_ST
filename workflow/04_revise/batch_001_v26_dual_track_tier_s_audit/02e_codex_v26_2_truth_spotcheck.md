**VERDICT** — `DEFECTS_FOUND`

**P0_DEFECTS** — `NONE`

**P1_DEFECTS**

| File and line | Claimed | Verified ground truth |
|---|---|---|
| Manuscript:14 | Barcelona \(G-A\) range +39.92 to +52.99 | **+31.12 to +52.99** across all three strata, including diversion. |
| Manuscript:59 | SLC calibration prevalence 30.5% | Primary calibration **41/100**. The 30.5% represents pooled 5-s sensitivity outcomes (61/200). Primary pooled prevalence is 63/200. |
| SI:13 | 8 shifts | **8 target events** with changed subsequent actions (0+4+4). Distinct shifts are unreported. |
| SI:30 | Each corridor fitted logistic regression | Only Barcelona and SLC fitted models. Paris failed eligibility and has no fitted model. |
| Manuscript:126; SI:54,186; `si_algorithms_v26.py`:151–157,206–207 | Five-decimal score parity across 63 reference histories and both replay types | The 63 comparisons verified actions and delays, with zero delay error. Score parity applied to online forks only. Fixed branches used action vectors. The 3,388 earlier Table S7 replays continued through the horizon. |
| Manuscript:112; SI:18,28 | \(U_i\perp D_i\mid(\mathcal F_i,H_i)\) | \(D_i\) and \(H_i\) are undefined throughout the audited files. |
| SI:37–39,48–54; `si_algorithms_v26.py`:29,50–51,139,181 | \(y_{\mathrm{pre}}\) denotes pre-issue contact in S1 and pre-actuation contact in S2 | Production gating uses the latter window, \((t_i+60,t_i+70]\), designated \(y_{\mathrm{pre-act}}\) in S1. |
| Manuscript:106 | SUMO counterfactuals attributed to [5,50] | [5] is a field-tested controller study and [50] a routing-app field experiment. SUMO is reference [36]. |

**VERIFICATION_SUMMARY**

| Check | Status | Verified result |
|---|---|---|
| 1. Thresholds and feedback | PASS | +0.047270 and +0.014329, \(j=9\), maximum six draws. All three coverage pairs and 195→198 alerts match. |
| 2. Movement burdens | PASS | **24/24 cells, 96/96 numeric fields** match. Both adverse burdens and all simultaneous-inference counts confirmed. |
| 3. Comparator accounting | P1 | All requested ratios, paired tests, coverage differences and win/tie/loss counts reproduce. Three reporting discrepancies above. |
| 4. Specifications and algorithms | P1 | Features, eligible 100/100 splits, shift generation, control equations and feedback weights match. Eligibility, replay and symbol discrepancies remain. |
| 5. Citations | P1 | **50/50** registry matches in sequential first-citation order, zero unresolved tokens. One attribution mismatch. |

`V261_B3_Checks.py` completed successfully. The audit was strictly read-only, with no simulations or file modifications.