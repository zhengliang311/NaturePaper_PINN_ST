# Research & Paper Relay Roadmap — NaturePaper_PINN_ST (Paper 1)

## 1. First-Principles North Star & Verbatim Anchors
- **Repository & Active Branch**: `D:\FFFFFFFFFFFFFFF\NaturePaper_PINN_ST` | Remote `https://github.com/zhengliang311/NaturePaper_PINN_ST.git` | Active branch `codex/v2.2-t1-integrated-v8` (synced to `origin/main` at each milestone; prior `v26.1` commit `422bc30`, upgrading to `v26.2`).
- **Active Loop**: `paper` (handed off from completed `code` stage upon `v25.0`/`v26.0` closure; ZERO new SUMO simulations required).
- **Target Venue**: *Nature Cities* (`venue_tier = tier_s`, `manuscript_format = latex`).
- **Original Conception & Genesis Docs**:
  - `paper/ORIGIN_GENESIS.md`, `paper/DISTRIBUTION_PROFILE.md`, `paper/PAPER_PLAN.md`, `paper/PAPER_ACCEPTANCE_CONTRACT.md`, `paper/TERMINOLOGY_AND_SYMBOLS.md`
  - Pre-registered SHA-256 frozen protocol: `docs/first_paper_v25_pre_registered_protocol_and_revision_plan_2026-12-19.md` (`artifacts/remote_evidence/v25_closure_20261219/manifests/pre_dispatch_protocol_freeze.json`)
  - Historical independent review chain: `docs/audits/paper1_v10_1_independent_review_and_revision_plan_20261206.md` through `docs/audits/paper1_v24_independent_review_and_revision_plan_20261219.md`
  - Round 1 Dual-Track `tier_s` Audits on `v26.1` (`422bc30`): Track B1 Codex (`workflow/04_revise/batch_001_v26_dual_track_tier_s_audit/02_codex_verify.md`), Track A Gemini Web Neon Max (`03_web_review.md` — `minor_revision`), Track B2 ChatGPT Web 6.3 Astra Pro Max (`03_web_review_gpt_kill_arg.md` + verified `attachments/V261_B3_Checks.py` — `major_revision`).
- **External Data / Benchmark URLs**:
  - USDOT FHWA NGSIM (Peachtree St. & Lankershim Blvd.): `https://doi.org/10.21949/1504477`
  - UDOT Signal 7181 (5,471 weekday evening cycles, May 2018): `https://doi.org/10.5281/zenodo.8229485`
  - California TraffiDent / XTraffic (5 months, 67,249 pairs, 13,969 Nov 2024 forecasts): `https://doi.org/10.52202/085713-2796`, `https://github.com/XAITraffic/XTraffic`, `https://www.kaggle.com/datasets/gpxlcj/xtraffic/`
  - Municipal Open Data: City of Paris (`https://opendata.paris.fr`), City of Austin (`https://data.austintexas.gov`), Ajuntament de Barcelona (`https://opendata-ajuntament.barcelona.cat`), OpenStreetMap Overpass API (40 cities, 14,204 directed one-way links).
- **Key Prior-Work / Benchmark Anchors (*Nature Cities* & Methodological Spine)**:
  - Arora et al. (*Nat. Cities* 2026, `https://www.nature.com/articles/s44284-026-00443-x`) — real-world 10-city navigation intervention & symmetric operational baselines.
  - Wang et al. (*Nat. Cities* 2024, `https://www.nature.com/articles/s44284-024-00118-5`) — global cross-city geographic fragmentation consistency.
  - Fang et al. (*Nat. Cities* 2026, `https://www.nature.com/articles/s44284-025-00372-1`) — 306-city cascade separation of local vs. spillover losses.
  - Control, selective-label, conformal & switchback baselines: Varaiya (2013) max-pressure, Grégoire et al. (2015) capacity-aware backpressure, Cohen et al. (2007) / Qin & Khan (2012) signal transition penalties, van Geloven et al. (2020) predictimands, Bojinov et al. (2023) / Hu & Wager (2022) switchback carryover, Yang et al. (2026) semi-bandit conformal prediction.
- **Core Scientific Spine**:
  - Local road supply losses couple **propagation kinematics (Q1)**, **selective-label / pre-actuation observability (Q2)**, and **closed-loop signal intervention & probing costs (Q3)**.
  - **Decisive Contribution (`v26.2`)**: Unconditional 20% probing to overcome selective censoring in Barcelona adds $+13.96$ veh-h/shift over censored updating, even though 37/44 probes already crossed the spillback threshold before metering could enable ($t_0+70$ s) and single-probe counterfactuals place $+9.86$ veh-h/shift beyond observation ($+7.00$ on later departures alongside 43/44 persistent signal-offset drift). Cancelling confirmed pre-actuation probes recovers 61.6%–77.7% of probing surcharge (50.8% under noisy sensing) across in-sample and 40 unseen Barcelona histories (0% bypass, 5-s noisy sensor, 20% window-eligible real-OSM diversion) — while exact zero feedback residuals ($\mathsf{G}-\mathsf{B}=0.00$ in 100/100 histories; $\mathsf{S}-\mathsf{C}=0.00$ in 60/60) are mathematically forced by threshold redundancy ($Q_0+Q_1-1 \ge +0.0473$ BCN, $+0.0143$ SLC), always metering still beats gating in all 60 Barcelona histories (87%–92% abstention), aggregate fixed-timing savings conceal adverse upstream ($+3.70$) and diverted-bypass ($+1.21$) burdens, and Salt Lake City responses are sparse (2/20 nonzero at 0%, 0/20 at 20%) under frequent upstream storage constraints.

## 2. Hard Invariants
1. **Zero mutation of frozen history**: `v10–v25` committed deliverables, Lean 4 `30/30` proofs, and SHA-256 pre-dispatch frozen protocol files (`artifacts/remote_evidence/v25_closure_20261219/manifests/pre_dispatch_protocol_freeze.json`) remain byte-identical (`verify_v25_scientific_integrity.py` stays `TOTAL_ERRORS=0`).
2. **Role separation**: Antigravity Gemini Neon owns ALL manuscript/SI prose, captions, tables, unified Algorithms S1–S2, and triage; Codex (`gpt-6.3-astra @ ultra`) runs strictly `--sandbox read-only` for truth/citation/reproducibility audits (and `--sandbox workspace-write` ONLY on non-prose figure/data scripts). ZERO `/swarm` workers while Codex has quota.
3. **Calibrated truth**: Never claim internal checks equal peer review; keep ALL unfavorable, sparse, and strong-baseline results symmetrically disclosed ($\mathsf{G}-\mathsf{A}$ in 60/60 BCN histories, adverse $\mathsf{G}-\mathsf{F}$ `+3.70`/`+1.21`, threshold redundancy $Q_0+Q_1>1$, SLC sparse responses, SLC ~20 pp undercoverage, Paris stop, Austin null, UDOT CTM #1).
4. **Canonical Web Thread Reuse**: Reuse `NaturePaper_PINN_ST-paper-gemini` (Gemini Web Neon Max, `0d82749db1ac3616`) and `NaturePaper_PINN_ST-paper-gpt` (ChatGPT Web 6.3 Astra Pro Max, `6b2a2647-7e38-83ee-b880-72266dbc145b`) sequentially on Chrome profile `prof-mxo5lumx-kh5lvy58`.

## 3. Active Stage-5 / Stage-6 Convergence Plan
- **Round 1 (`batch_001_v26_dual_track_tier_s_audit`) — COMPLETED & CLOSED IN `v26.2`**:
  - Track B1 (`Codex read-only`) + Visual Layout Subagent -> closed in `v26.1` (`422bc30`).
  - Track A (`Gemini Web Neon Max`, Mode A1+A2, `minor_revision`) + Track B2 (`ChatGPT Web 6.3 Astra Pro Max`, Mode B3 Blind 3-Referee + Kill-Argument + executable `V261_B3_Checks.py`, `major_revision`) -> ALL P0/P1/P2 findings triaged & resolved in `v26.2` (zero new simulations).
- **Round 2 (`batch_002_v26_2_convergence_and_visual_gate`) — NEXT**:
  - Final Codex `read-only` truth spot-check on `v26.2` MS + SI vs raw JSONs & `V261_B3_Checks.py`.
  - Track A (`Gemini Web Neon Max`, reusing `0d82749db1ac3616`): Round 2 delta convergence + **Mode A3 150 DPI compressed rendered PDF visual scan** (`review_ms_150dpi.pdf`, `review_si_150dpi.pdf`).
  - Track B2 (`ChatGPT Web 6.3 Astra Pro Max`, reusing `6b2a2647-7e38-83ee-b880-72266dbc145b`): Round 2 delta re-audit verifying closure of all P0s (`P0.1–P0.3`), P1s, and updated 4-dimension scores & convergence status.
  - 5-item Pre-Submission Release Checklist & true `while`-loop completion (`status == "completed"`).
