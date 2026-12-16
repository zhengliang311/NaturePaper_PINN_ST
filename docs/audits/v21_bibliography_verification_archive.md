# Internal Bibliography Provenance & Reading-Scope Archive (v21.0)

> **Editorial Status**: Non-submission internal provenance record (strictly outside submission SI). Separates (A) `verification_tier` (reading depth) from (B) `claim_support_status`. Sequential numbering (`50/50`) does NOT claim sentence-by-sentence full-text reading of every entry. In v21.0, `gentile2010` and `loder2019` were replaced with two verified nearest-neighbor works: `keyvanekbatani2021_perimeter` (*Control Eng. Pract.* **110**, 104762, 2021, DOI `10.1016/j.conengprac.2021.104762`) and `jia2023_clustered_switchback` (Preprint `arXiv:2312.15574`, 2023). All three arXiv preprints (`elhalabi2026_preprint`, `wang2026_preprint`, `jia2023_clustered_switchback`) remain explicitly labeled as preprints.

## Exact Counts (Two Separate Axes)

- Total entries in `paper/v21_verified_bibliography.json`: **50** (50 cited sequentially in `manuscript_v21_nature_cities.md`)

### Axis A: Reading-Scope Tier (`verification_tier`)
- `official_metadata_and_abstract`: **40**
- `fulltext_relevant_sections`: **6**
- `repository_record_and_metadata`: **2**
- `author_manuscript_and_metadata`: **1**
- `official_metadata_only`: **1**

### Axis B: Specific Claim-Support Audit Status (`claim_support_status`)
- `carried_forward_not_fulltext_audited`: **23**
- `abstract_verified`: **4**
- `primary_source_verified`: **4**
- `verified_for_specific_claim_in_v13`: **3**
- `verified_for_specific_claim_in_v14`: **3**
- `verified_for_specific_claim_in_v19`: **3**
- `abstract_and_intro_verified`: **2**
- `verified_for_specific_claim_in_v16`: **2**
- `verified_for_specific_claim_in_v21`: **2**
- `verified_for_specific_claim_in_v15`: **1**
- `verified_for_specific_claim_in_v17`: **1**
- `verified_for_specific_claim_in_v18`: **1**
- `verified_for_specific_claim_in_v20`: **1**

## Per-Entry Ledger

| # | Key | Metadata | Reading tier | Claim-support status | Preprint | DOI / URL | Scope / usage note |
|---:|---|---|---|---|---|---|---|
| 1 | `geroliminis2011_spillover` | yes | `official_metadata_and_abstract` | `verified_for_specific_claim_in_v16` | no | `10.1109/TITS.2011.2141991` | IEEE T-ITS 12(4):1107-1115, DOI 10.1109/TITS.2011.2141991. Identifies occurring queue spillovers on signalized urban arterials from sub-saturation discharge rates, loop counts and occupancy; does not price the downstream delay of actively withholding metering to observe an unmetered counterfactual. |
| 2 | `wu2010_oversaturated` | yes | `official_metadata_and_abstract` | `verified_for_specific_claim_in_v16` | no | `10.1016/j.trc.2010.01.003` | Transp. Res. Part C 18(4):626-638, DOI 10.1016/j.trc.2010.01.003. Uses high-resolution signal phase and advance-detector event logs to diagnose residual queues and intersection oversaturation; does not evaluate counterfactual holdout probing costs. |
| 3 | `noaeen2021_spillback` | yes | `official_metadata_and_abstract` | `verified_for_specific_claim_in_v19` | no | `10.1016/j.trc.2021.103407` | Transp. Res. Part C 133:103407 (2021), DOI 10.1016/j.trc.2021.103407. Decentralized real-time signal control mitigating queue spillback in congested networks; contrasted against our cross-window, cross-approach accounting of withholding protection to observe feedback. |
| 4 | `han2024_field_spillover` | yes | `official_metadata_and_abstract` | `verified_for_specific_claim_in_v19` | no | `10.1111/mice.13144` | Comput.-Aided Civ. Infrastruct. Eng. 39(9):1354-1369 (2024), DOI 10.1111/mice.13144. Field-tested trajectory-driven spillover mitigation across 13 intersections (before-after field study, distinct from randomized switchbacks); prevents overclaiming novelty in linking trajectories to spillover control and sharpens our focus on the cross-window and cross-approach cost of withholding protection for feedback. |
| 5 | `keyvanekbatani2021_perimeter` | yes | `official_metadata_and_abstract` | `verified_for_specific_claim_in_v21` | no | `10.1016/j.conengprac.2021.104762` | Control Eng. Pract. 110:104762 (2021), DOI 10.1016/j.conengprac.2021.104762. Balances boundary queues and delays across competing perimeter approaches during metering; contrasted with our timing-and-approach accounting of temporarily withholding metering to observe unmetered queue feedback. |
| 6 | `huang2016_dualcontrol` | yes | `official_metadata_and_abstract` | `verified_for_specific_claim_in_v17` | no | `10.1002/atr.1407` | J. Adv. Transp. 50(7):1386-1412, DOI 10.1002/atr.1407. Establishes dual traffic control for repeated anticipatory signal optimization with simultaneous probing/estimation of network flow sensitivities; our incremental object is specifically quantifying, on the same exogenous history with queue carryover, which counterfactual label withholding metering alters, when full-demand delay accrues (in-window vs post-window), and which competing approaches bear it. |
| 7 | `heydecker2004_feedback` | yes | `official_metadata_and_abstract` | `verified_for_specific_claim_in_v18` | no | `10.1080/15472450490437762` | J. Intell. Transp. Syst. 8(2):63-76 (2004), DOI 10.1080/15472450490437762. Explicitly separates detector stimulus, state estimation, feedback and control objectives in traffic signal control—anchoring our separation between withholding metering and actually observing an unmetered queue tail. |
| 8 | `lakkaraju2017_selective` | yes | `official_metadata_and_abstract` | `verified_for_specific_claim_in_v13` | no | `10.1145/3097983.3098066` | KDD 2017 DOI 10.1145/3097983.3098066; open-access author copy PMC5958915. Establishes selective label censoring and the cost of randomizing decisions to acquire labels; cited to anchor our distinct conservation-coupled traffic-state dynamics and queue carryover. |
| 9 | `wei2021_selective_labels` | yes | `official_metadata_and_abstract` | `verified_for_specific_claim_in_v19` | no | `https://proceedings.mlr.press/v139/wei21a.html` | ICML 2021, PMLR 139:11035-11046, https://proceedings.mlr.press/v139/wei21a.html. Analyzes online decision policies balancing exploration under selective labels against utility; contrasted with coupled arterial queues where withholding protection alters post-window arrivals and competing approaches. |
| 10 | `haidarwehbe2025_holdout` | yes | `official_metadata_and_abstract` | `verified_for_specific_claim_in_v20` | no | `10.1214/24-AOAS1982` | Ann. Appl. Stat. 19(2):1190-1213 (2025), DOI 10.1214/24-AOAS1982 (Project Euclid). Analyzes randomized holdout sets and cost trade-offs for safe predictive model updating after intervention; cited as a methodological analogue (not a road-traffic field study) contrasted with coupled arterial queues where holdout alters later departures and competing approaches. |
| 11 | `perdomo2020_performative` | yes | `official_metadata_and_abstract` | `verified_for_specific_claim_in_v13` | no | `https://proceedings.mlr.press/v119/perdomo20a.html` | ICML 2020 PMLR 119:7599-7609. Defines stateless performative prediction and performative stability when deployed predictions shift the target distribution; contrasted with stateful queue memory. |
| 12 | `brown2022_stateful` | yes | `official_metadata_and_abstract` | `verified_for_specific_claim_in_v13` | no | `https://proceedings.mlr.press/v151/brown22a.html` | AISTATS 2022 PMLR 151:6045-6061 (arXiv:2011.03885). Extends performative prediction to state-dependent distribution dynamics and repeated risk minimization; contrasted with finite-horizon traffic conservation and costly holdout probing. |
| 13 | `bao2025_cap` | yes | `official_metadata_and_abstract` | `abstract_verified` | no | `https://www.jmlr.org/papers/v26/24-0452.html` | Online selective conformal prediction controlling FCR (distinct from PPV and movement-level control delay; guarantee not transferred). |
| 14 | `elhalabi2026_preprint` | yes | `official_metadata_and_abstract` | `abstract_verified` | yes | `https://arxiv.org/abs/2609.07251` | Preprint arXiv:2609.07251: fixed-horizon delayed ACI (distinct from stopping-time censored updates; guarantee not transferred). |
| 15 | `wang2026_preprint` | yes | `official_metadata_and_abstract` | `abstract_verified` | yes | `https://arxiv.org/abs/2611.17059` | Preprint arXiv:2611.17059: already introduces stochastic tracking and IPW updates for delayed/missing feedback; directly contrasted against our action-censored traffic probing where holdouts incur physical delay. |
| 16 | `bojinov2023_switchback` | yes | `official_metadata_and_abstract` | `verified_for_specific_claim_in_v14` | no | `10.1287/mnsc.2022.4583` | Management Science 69(7):3759-3777, DOI 10.1287/mnsc.2022.4583. Analyzes optimal randomization designs and estimation under specified finite carryover order in switchback experiments (finite carryover order, not general mixing). |
| 17 | `jia2023_clustered_switchback` | yes | `official_metadata_and_abstract` | `verified_for_specific_claim_in_v21` | yes | `https://arxiv.org/abs/2312.15574` | Preprint arXiv:2312.15574 (2023). Analyzes clustered switchback randomization for estimating network-level treatment effects under spatio-temporal interference; contrasted with our movement- and window-specific delay attribution during adaptive traffic probing. |
| 18 | `arora2026_nc` | yes | `fulltext_relevant_sections` | `primary_source_verified` | no | `10.1038/s44284-026-00443-x` | Nat. Cities 3:591-598 (2026), DOI 10.1038/s44284-026-00443-x; Author Correction DOI 10.1038/s44284-026-00480-6 (corrects Atlanta highway number only; does not affect trial findings). Ten-city routing-app switchback trial (not signal control) showing why evaluations must pair targeted-segment changes with surrounding-area impacts. |
| 19 | `lighthill1955` | yes | `official_metadata_and_abstract` | `carried_forward_not_fulltext_audited` | no | `10.1098/rspa.1955.0089` |  |
| 20 | `richards1956` | yes | `official_metadata_and_abstract` | `carried_forward_not_fulltext_audited` | no | `10.1287/opre.4.1.42` |  |
| 21 | `newell1993` | yes | `official_metadata_only` | `carried_forward_not_fulltext_audited` | no | `10.1016/0191-2615(93)90038-C` |  |
| 22 | `liu2009` | yes | `official_metadata_and_abstract` | `abstract_and_intro_verified` | no | `10.1016/j.trc.2009.02.003` | Publisher abstract & intro preview: real-time queue estimation when long queues cover detectors and current arrivals are unobservable (not full text). |
| 23 | `wu2011` | yes | `official_metadata_and_abstract` | `abstract_and_intro_verified` | no | `10.1016/j.trb.2011.07.013` | Publisher abstract & intro preview: multi-front shockwave profiles with spillback breaking steady cycles across 6 signalized junctions (not full text). |
| 24 | `han2015` | yes | `official_metadata_and_abstract` | `abstract_verified` | no | `10.1016/j.trb.2015.03.005` | Institutional & publisher abstract: continuum junction model with offsets, complex spillback, and multiple phases (not full text). |
| 25 | `taylor2017` | yes | `fulltext_relevant_sections` | `primary_source_verified` | no | `10.1007/s12544-017-0265-5` | Open-access full text §3.1 & Fig. 4: post-clearance two-front release wave meeting; classical basis for our operational contact criterion. |
| 26 | `ngsim2017` | yes | `fulltext_relevant_sections` | `carried_forward_not_fulltext_audited` | no | `10.21949/1504477` | FHWA ITS DataHub recommended dataset year 2016 (portal record created 2017), DOI 10.21949/1504477. Supports dataset provenance and year only; the Lankershim stop-to-move release heuristic is an author analysis rule, not endorsed by the dataset citation. |
| 27 | `smaglik2007` | yes | `official_metadata_and_abstract` | `carried_forward_not_fulltext_audited` | no | `10.3141/2035-11` |  |
| 28 | `samandar2023` | yes | `repository_record_and_metadata` | `carried_forward_not_fulltext_audited` | no | `10.5281/zenodo.8229485` |  |
| 29 | `daganzo1994` | yes | `official_metadata_and_abstract` | `carried_forward_not_fulltext_audited` | no | `10.1016/0191-2615(94)90002-7` |  |
| 30 | `daganzo1995` | yes | `official_metadata_and_abstract` | `carried_forward_not_fulltext_audited` | no | `10.1016/0191-2615(94)00022-R` |  |
| 31 | `yperman2007` | yes | `repository_record_and_metadata` | `carried_forward_not_fulltext_audited` | no | `https://www.mech.kuleuven.be/cib/verkeer/dwn/pub/P2007A.pdf` |  |
| 32 | `skabardonis2003` | yes | `official_metadata_and_abstract` | `carried_forward_not_fulltext_audited` | no | `10.3141/1856-12` |  |
| 33 | `knoop2008` | yes | `official_metadata_and_abstract` | `carried_forward_not_fulltext_audited` | no | `10.3141/2071-03` |  |
| 34 | `gou2025_traffident` | yes | `official_metadata_and_abstract` | `carried_forward_not_fulltext_audited` | no | `10.52202/085713-2796` | NeurIPS 38 (2025), DOI 10.52202/085713-2796; project repository https://github.com/XAITraffic/XTraffic and author dataset portal https://www.kaggle.com/datasets/gpxlcj/xtraffic/ (evaluated months: May & Oct 2023; May, Oct & Nov 2024). Supports source-dataset provenance only—does not validate our derived shadow proxies or establish real-time arrival timestamps for catalog incident type. |
| 35 | `guo2017` | yes | `official_metadata_and_abstract` | `carried_forward_not_fulltext_audited` | no | `https://proceedings.mlr.press/v70/guo17a.html` | Cited strictly for expected calibration error (ECE) / probability calibration metric only. |
| 36 | `vovk2005` | yes | `official_metadata_and_abstract` | `carried_forward_not_fulltext_audited` | no | `10.1007/b106715` |  |
| 37 | `angelopoulos2023` | yes | `official_metadata_and_abstract` | `carried_forward_not_fulltext_audited` | no | `10.1561/2200000101` |  |
| 38 | `gibbs2021` | yes | `fulltext_relevant_sections` | `carried_forward_not_fulltext_audited` | no | `https://proceedings.neurips.cc/paper_files/paper/2021/file/0d441de75945e5acbc865406fc9a2559-Paper.pdf` |  |
| 39 | `lei2021_conformal_ite` | yes | `official_metadata_and_abstract` | `verified_for_specific_claim_in_v15` | no | `10.1111/rssb.12445` | JRSS-B 83(5):911-938, DOI 10.1111/rssb.12445. Constructs weighted conformal prediction intervals for counterfactual potential outcomes under i.i.d./exchangeable designs without sequential queue carryover or dynamic policy interference. |
| 40 | `sumo2018` | yes | `fulltext_relevant_sections` | `carried_forward_not_fulltext_audited` | no | `10.1109/ITSC.2018.8569938` |  |
| 41 | `papageorgiou2003` | yes | `official_metadata_and_abstract` | `carried_forward_not_fulltext_audited` | no | `10.1109/JPROC.2003.819610` |  |
| 42 | `kouvelas2017` | yes | `official_metadata_and_abstract` | `carried_forward_not_fulltext_audited` | no | `10.1016/j.trb.2016.10.011` |  |
| 43 | `geroliminis2013` | yes | `official_metadata_and_abstract` | `carried_forward_not_fulltext_audited` | no | `10.1109/TITS.2012.2216877` |  |
| 44 | `varaiya2013` | yes | `official_metadata_and_abstract` | `carried_forward_not_fulltext_audited` | no | `10.1016/j.trc.2013.08.014` |  |
| 45 | `gregoire2015` | yes | `author_manuscript_and_metadata` | `carried_forward_not_fulltext_audited` | no | `10.1109/TCNS.2014.2378871` |  |
| 46 | `daganzo2007` | yes | `official_metadata_and_abstract` | `carried_forward_not_fulltext_audited` | no | `10.1016/j.trb.2006.03.001` |  |
| 47 | `boeing2025` | yes | `fulltext_relevant_sections` | `primary_source_verified` | no | `10.1111/tgis.70037` | Open-access full text §3.1-3.2: degree-2-simplified cluster-induced subgraph WCC consolidation (902 simplified components vs 911 under 40-m full-graph path; raw unsimplified vertex-induced WCC = 5,941). |
| 48 | `horvitz1952` | yes | `official_metadata_and_abstract` | `primary_source_verified` | no | `10.1080/01621459.1952.10483446` | JASA 47:663-685, DOI 10.1080/01621459.1952.10483446. Finite-population inverse-probability sampling estimator; does not make claims about physical traffic-probing costs. |
| 49 | `murphy2003_dtr` | yes | `official_metadata_and_abstract` | `verified_for_specific_claim_in_v14` | no | `10.1111/1467-9868.00389` | JRSS-B 65(2):331-355, DOI 10.1111/1467-9868.00389. Distinguishes history-dependent dynamic treatment regimes from fixed action vectors, directly paralleling our distinction between adaptive policy evaluation and realized action-vector contrasts. |
| 50 | `shapley1953_value` | yes | `official_metadata_and_abstract` | `verified_for_specific_claim_in_v14` | no | `10.1515/9781400881970-018` | Princeton Univ. Press 1953, DOI 10.1515/9781400881970-018. Original symmetric allocation across player subsets; cited so the two-order averaging formula is credited properly while our contribution is restricted to the traffic action-vector construction. |
