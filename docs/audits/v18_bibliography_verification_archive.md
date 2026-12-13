# Internal Bibliography Provenance & Reading-Scope Archive (v18.0)

> **Editorial Status**: Non-submission internal provenance record (strictly outside submission SI). Explicitly separates two independent axes: (A) `verification_tier` (reading depth) and (B) `claim_support_status` (whether specific in-text claims were freshly audited versus carried forward). Sentence-by-sentence full-text verification of all 53 references is explicitly not claimed, nor is exhaustive coverage of every adjacent paper claimed. In v18.0, `heydecker2004_feedback` (DOI `10.1080/15472450490437762`) was added to anchor detector stimulus versus feedback/control separation, `ngsim2017` was updated to FHWA's recommended 2016 dataset year (portal record 2017), and the historical v17 traceability report line-153 title typo for `huang2016_dualcontrol` is logged as corrected (exact verified title: *A dual control approach for repeated anticipatory traffic control with estimation of network flow sensitivity*).

## Exact Counts (Two Separate Axes — Never Conflated)

- Total entries in `paper/v18_verified_bibliography.json`: **53** (53 cited sequentially in `manuscript_v18_nature_cities.md`)

### Axis A: Reading-Scope Tier (`verification_tier`)
- `official_metadata_and_abstract`: **36**
- `fulltext_relevant_sections`: **10**
- `author_manuscript_and_metadata`: **3**
- `repository_record_and_metadata`: **3**
- `official_metadata_only`: **1**

### Axis B: Specific Claim-Support Audit Status (`claim_support_status`)
- `carried_forward_not_fulltext_audited`: **31**
- `primary_source_verified`: **5**
- `abstract_verified`: **4**
- `verified_for_specific_claim_in_v13`: **3**
- `verified_for_specific_claim_in_v14`: **3**
- `abstract_and_intro_verified`: **2**
- `verified_for_specific_claim_in_v16`: **2**
- `verified_for_specific_claim_in_v15`: **1**
- `verified_for_specific_claim_in_v17`: **1**
- `verified_for_specific_claim_in_v18`: **1**

## Per-Entry Ledger

| # | Key | Metadata | Reading tier | Claim-support status | Preprint | DOI / URL | Scope / usage note |
|---:|---|---|---|---|---|---|---|
| 1 | `daganzo2007` | yes | `official_metadata_and_abstract` | `carried_forward_not_fulltext_audited` | no | `10.1016/j.trb.2006.03.001` |  |
| 2 | `geroliminis2008` | yes | `author_manuscript_and_metadata` | `carried_forward_not_fulltext_audited` | no | `10.1016/j.trb.2008.02.002` |  |
| 3 | `mahmassani2013` | yes | `official_metadata_and_abstract` | `carried_forward_not_fulltext_audited` | no | `10.1016/j.trc.2013.07.002` |  |
| 4 | `loder2019` | yes | `fulltext_relevant_sections` | `carried_forward_not_fulltext_audited` | no | `10.1038/s41598-019-51539-5` |  |
| 5 | `ambuhl2020` | yes | `author_manuscript_and_metadata` | `carried_forward_not_fulltext_audited` | no | `10.1016/j.trb.2018.10.013` |  |
| 6 | `boeing2019` | yes | `fulltext_relevant_sections` | `carried_forward_not_fulltext_audited` | no | `10.1007/s41109-019-0189-1` |  |
| 7 | `boeing2025` | yes | `fulltext_relevant_sections` | `primary_source_verified` | no | `10.1111/tgis.70037` | Open-access full text §3.1-3.2: degree-2-simplified cluster-induced subgraph WCC consolidation (902 simplified components vs 911 under 40-m full-graph path; raw unsimplified vertex-induced WCC = 5,941). |
| 8 | `geroliminis2011_spillover` | yes | `official_metadata_and_abstract` | `verified_for_specific_claim_in_v16` | no | `10.1109/TITS.2011.2141991` | IEEE T-ITS 12(4):1107-1115, DOI 10.1109/TITS.2011.2141991. Identifies occurring queue spillovers on signalized urban arterials from sub-saturation discharge rates, loop counts and occupancy; does not price the downstream delay of actively withholding metering to observe an unmetered counterfactual. |
| 9 | `wu2010_oversaturated` | yes | `official_metadata_and_abstract` | `verified_for_specific_claim_in_v16` | no | `10.1016/j.trc.2010.01.003` | Transp. Res. Part C 18(4):626-638, DOI 10.1016/j.trc.2010.01.003. Uses high-resolution signal phase and advance-detector event logs to diagnose residual queues and intersection oversaturation; does not evaluate counterfactual holdout probing costs. |
| 10 | `lighthill1955` | yes | `official_metadata_and_abstract` | `carried_forward_not_fulltext_audited` | no | `10.1098/rspa.1955.0089` |  |
| 11 | `richards1956` | yes | `official_metadata_and_abstract` | `carried_forward_not_fulltext_audited` | no | `10.1287/opre.4.1.42` |  |
| 12 | `newell1993` | yes | `official_metadata_only` | `carried_forward_not_fulltext_audited` | no | `10.1016/0191-2615(93)90038-C` |  |
| 13 | `taylor2017` | yes | `fulltext_relevant_sections` | `primary_source_verified` | no | `10.1007/s12544-017-0265-5` | Open-access full text §3.1 & Fig. 4: post-clearance two-front release wave meeting; classical basis for our operational contact criterion. |
| 14 | `liu2009` | yes | `official_metadata_and_abstract` | `abstract_and_intro_verified` | no | `10.1016/j.trc.2009.02.003` | Publisher abstract & intro preview: real-time queue estimation when long queues cover detectors and current arrivals are unobservable (not full text). |
| 15 | `wu2011` | yes | `official_metadata_and_abstract` | `abstract_and_intro_verified` | no | `10.1016/j.trb.2011.07.013` | Publisher abstract & intro preview: multi-front shockwave profiles with spillback breaking steady cycles across 6 signalized junctions (not full text). |
| 16 | `han2014` | yes | `fulltext_relevant_sections` | `primary_source_verified` | no | `10.1016/j.trb.2014.01.001` | Author arXiv PDF §4-6: continuum signal approximation bounds and §6 transient-spillback counterexamples. |
| 17 | `han2015` | yes | `official_metadata_and_abstract` | `abstract_verified` | no | `10.1016/j.trb.2015.03.005` | Institutional & publisher abstract: continuum junction model with offsets, complex spillback, and multiple phases (not full text). |
| 18 | `huang2016_dualcontrol` | yes | `official_metadata_and_abstract` | `verified_for_specific_claim_in_v17` | no | `10.1002/atr.1407` | J. Adv. Transp. 50(7):1386-1412, DOI 10.1002/atr.1407. Establishes dual traffic control for repeated anticipatory signal optimization with simultaneous probing/estimation of network flow sensitivities; our incremental object is specifically quantifying, on the same exogenous history with queue carryover, which counterfactual label withholding metering alters, when full-demand delay accrues (in-window vs post-window), and which competing approaches bear it. |
| 19 | `papageorgiou2003` | yes | `official_metadata_and_abstract` | `carried_forward_not_fulltext_audited` | no | `10.1109/JPROC.2003.819610` |  |
| 20 | `varaiya2013` | yes | `official_metadata_and_abstract` | `carried_forward_not_fulltext_audited` | no | `10.1016/j.trc.2013.08.014` |  |
| 21 | `gregoire2015` | yes | `author_manuscript_and_metadata` | `carried_forward_not_fulltext_audited` | no | `10.1109/TCNS.2014.2378871` |  |
| 22 | `kouvelas2017` | yes | `official_metadata_and_abstract` | `carried_forward_not_fulltext_audited` | no | `10.1016/j.trb.2016.10.011` |  |
| 23 | `geroliminis2013` | yes | `official_metadata_and_abstract` | `carried_forward_not_fulltext_audited` | no | `10.1109/TITS.2012.2216877` |  |
| 24 | `heydecker2004_feedback` | yes | `official_metadata_and_abstract` | `verified_for_specific_claim_in_v18` | no | `10.1080/15472450490437762` | J. Intell. Transp. Syst. 8(2):63-76 (2004), DOI 10.1080/15472450490437762. Explicitly separates detector stimulus, state estimation, feedback and control objectives in traffic signal control—anchoring our separation between withholding metering and actually observing an unmetered queue tail. |
| 25 | `lakkaraju2017_selective` | yes | `official_metadata_and_abstract` | `verified_for_specific_claim_in_v13` | no | `10.1145/3097983.3098066` | KDD 2017 DOI 10.1145/3097983.3098066; open-access author copy PMC5958915. Establishes selective label censoring and the cost of randomizing decisions to acquire labels; cited to anchor our distinct conservation-coupled traffic-state dynamics and queue carryover. |
| 26 | `perdomo2020_performative` | yes | `official_metadata_and_abstract` | `verified_for_specific_claim_in_v13` | no | `https://proceedings.mlr.press/v119/perdomo20a.html` | ICML 2020 PMLR 119:7599-7609. Defines stateless performative prediction and performative stability when deployed predictions shift the target distribution; contrasted with stateful queue memory. |
| 27 | `brown2022_stateful` | yes | `official_metadata_and_abstract` | `verified_for_specific_claim_in_v13` | no | `https://proceedings.mlr.press/v151/brown22a.html` | AISTATS 2022 PMLR 151:6045-6061 (arXiv:2011.03885). Extends performative prediction to state-dependent distribution dynamics and repeated risk minimization; contrasted with finite-horizon traffic conservation and costly holdout probing. |
| 28 | `bao2025_cap` | yes | `official_metadata_and_abstract` | `abstract_verified` | no | `https://www.jmlr.org/papers/v26/24-0452.html` | Online selective conformal prediction controlling FCR (distinct from PPV and movement-level control delay; guarantee not transferred). |
| 29 | `elhalabi2026_preprint` | yes | `official_metadata_and_abstract` | `abstract_verified` | yes | `https://arxiv.org/abs/2609.07251` | Preprint arXiv:2609.07251: fixed-horizon delayed ACI (distinct from stopping-time censored updates; guarantee not transferred). |
| 30 | `wang2026_preprint` | yes | `official_metadata_and_abstract` | `abstract_verified` | yes | `https://arxiv.org/abs/2611.17059` | Preprint arXiv:2611.17059: already introduces stochastic tracking and IPW updates for delayed/missing feedback; directly contrasted against our action-censored traffic probing where holdouts incur physical delay. |
| 31 | `bojinov2023_switchback` | yes | `official_metadata_and_abstract` | `verified_for_specific_claim_in_v14` | no | `10.1287/mnsc.2022.4583` | Management Science 69(7):3759-3777, DOI 10.1287/mnsc.2022.4583. Analyzes optimal randomization designs and estimation under specified finite carryover order in switchback experiments (finite carryover order, not general mixing). |
| 32 | `murphy2003_dtr` | yes | `official_metadata_and_abstract` | `verified_for_specific_claim_in_v14` | no | `10.1111/1467-9868.00389` | JRSS-B 65(2):331-355, DOI 10.1111/1467-9868.00389. Distinguishes history-dependent dynamic treatment regimes from fixed action vectors, directly paralleling our distinction between adaptive policy evaluation and realized action-vector contrasts. |
| 33 | `vovk2005` | yes | `official_metadata_and_abstract` | `carried_forward_not_fulltext_audited` | no | `10.1007/b106715` |  |
| 34 | `angelopoulos2023` | yes | `official_metadata_and_abstract` | `carried_forward_not_fulltext_audited` | no | `10.1561/2200000101` |  |
| 35 | `gibbs2021` | yes | `fulltext_relevant_sections` | `carried_forward_not_fulltext_audited` | no | `https://proceedings.neurips.cc/paper_files/paper/2021/file/0d441de75945e5acbc865406fc9a2559-Paper.pdf` |  |
| 36 | `lei2021_conformal_ite` | yes | `official_metadata_and_abstract` | `verified_for_specific_claim_in_v15` | no | `10.1111/rssb.12445` | JRSS-B 83(5):911-938, DOI 10.1111/rssb.12445. Constructs weighted conformal prediction intervals for counterfactual potential outcomes under i.i.d./exchangeable designs without sequential queue carryover or dynamic policy interference. |
| 37 | `horvitz1952` | yes | `official_metadata_and_abstract` | `primary_source_verified` | no | `10.1080/01621459.1952.10483446` | JASA 47:663-685, DOI 10.1080/01621459.1952.10483446. Finite-population inverse-probability sampling estimator; does not make claims about physical traffic-probing costs. |
| 38 | `arora2026_nc` | yes | `fulltext_relevant_sections` | `primary_source_verified` | no | `10.1038/s44284-026-00443-x` | Nat. Cities 3:591-598 (2026), DOI 10.1038/s44284-026-00443-x; Author Correction DOI 10.1038/s44284-026-00480-6 (corrects Atlanta highway number only; does not affect trial findings). Ten-city routing-app switchback trial (not signal control) showing why evaluations must pair targeted-segment changes with surrounding-area impacts. |
| 39 | `skabardonis2003` | yes | `official_metadata_and_abstract` | `carried_forward_not_fulltext_audited` | no | `10.3141/1856-12` |  |
| 40 | `knoop2008` | yes | `official_metadata_and_abstract` | `carried_forward_not_fulltext_audited` | no | `10.3141/2071-03` |  |
| 41 | `smaglik2007` | yes | `official_metadata_and_abstract` | `carried_forward_not_fulltext_audited` | no | `10.3141/2035-11` |  |
| 42 | `ngsim2017` | yes | `fulltext_relevant_sections` | `carried_forward_not_fulltext_audited` | no | `10.21949/1504477` | FHWA ITS DataHub recommended dataset year 2016 (portal record created 2017), DOI 10.21949/1504477. Peachtree uses official FHWA signal logs; our Lankershim analysis did not use cycle-by-cycle executed phase logs and inferred release from stop-to-move transitions. |
| 43 | `samandar2023` | yes | `repository_record_and_metadata` | `carried_forward_not_fulltext_audited` | no | `10.5281/zenodo.8229485` |  |
| 44 | `gou2025_traffident` | yes | `official_metadata_and_abstract` | `carried_forward_not_fulltext_audited` | no | `10.52202/085713-2796` | NeurIPS 38 (2025), DOI 10.52202/085713-2796; author-provided dataset portal https://www.kaggle.com/datasets/gpxlcj/xtraffic/ (evaluated months: May & Oct 2023; May, Oct & Nov 2024). |
| 45 | `daganzo1994` | yes | `official_metadata_and_abstract` | `carried_forward_not_fulltext_audited` | no | `10.1016/0191-2615(94)90002-7` |  |
| 46 | `daganzo1995` | yes | `official_metadata_and_abstract` | `carried_forward_not_fulltext_audited` | no | `10.1016/0191-2615(94)00022-R` |  |
| 47 | `yperman2007` | yes | `repository_record_and_metadata` | `carried_forward_not_fulltext_audited` | no | `https://www.mech.kuleuven.be/cib/verkeer/dwn/pub/P2007A.pdf` |  |
| 48 | `gentile2010` | yes | `official_metadata_and_abstract` | `carried_forward_not_fulltext_audited` | no | `10.4337/9781781000809.00015` |  |
| 49 | `godunov1959` | yes | `repository_record_and_metadata` | `carried_forward_not_fulltext_audited` | no | `https://www.mathnet.ru/eng/sm4873` |  |
| 50 | `nie2008` | yes | `fulltext_relevant_sections` | `carried_forward_not_fulltext_audited` | no | `10.1111/j.1467-8667.2007.00525.x` |  |
| 51 | `guo2017` | yes | `official_metadata_and_abstract` | `carried_forward_not_fulltext_audited` | no | `https://proceedings.mlr.press/v70/guo17a.html` | Cited strictly for expected calibration error (ECE) / probability calibration metric only. |
| 52 | `sumo2018` | yes | `fulltext_relevant_sections` | `carried_forward_not_fulltext_audited` | no | `10.1109/ITSC.2018.8569938` |  |
| 53 | `shapley1953_value` | yes | `official_metadata_and_abstract` | `verified_for_specific_claim_in_v14` | no | `10.1515/9781400881970-018` | Princeton Univ. Press 1953, DOI 10.1515/9781400881970-018. Original symmetric allocation across player subsets; cited so the two-order averaging formula is credited properly while our contribution is restricted to the traffic action-vector construction. |
