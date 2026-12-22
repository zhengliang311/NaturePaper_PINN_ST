# Research & Paper Relay Roadmap — NaturePaper_PINN_ST (Paper 1)

- **Project**: `NaturePaper_PINN_ST` (`D:\FFFFFFFFFFFFFFF\NaturePaper_PINN_ST`)
- **Remote**: `https://github.com/zhengliang311/NaturePaper_PINN_ST.git` (baseline `HEAD = 1deeed9`)
- **Active Loop**: `paper` (handed off from completed `code` stage upon `v25.0`/`v26.0` closure)
- **Target Venue**: *Nature Cities* (`venue_tier = tier_s`, `manuscript_format = latex`)
- **Current Manuscript Draft**: `v26.0` (`paper/manuscript_v26_nature_cities.{md,tex,pdf}` — 14 pp, 2,913 words MainProse, 147-word Abstract, 50 sequential refs; `paper/supplementary_information_v26.{md,tex,pdf}` — curated 13 pp with Page-1 Executive Evidence Dossier; `paper/figures_v26/` — bespoke Nature Portfolio Fig. 1 + upgraded Figs. 2–6 + Fig. S1; `paper/source_data_v26/` — 175 series / 3,286 rows / 7,210 entries).

## 1. First-Principles North Star
- **Core Scientific Spine**: Local road supply losses couple **propagation kinematics (Q1)**, **selective-label / pre-actuation observability (Q2)**, and **closed-loop signal intervention & probing costs (Q3)**.
- **Decisive Contribution**: Unconditional probing to overcome selective censoring decouples *when a spillback outcome becomes knowable* (often before metering can act: 37/44 probes in Barcelona) from *when and where travellers pay* (post-cutoff later departures $+7.00$ veh-h/shift alongside persistent 43/44 signal-offset drift). Cancelling confirmed pre-actuation probes isolates pure physical removal ($G-P = B-P = -10.84$, $G-B = 0.00$), transfers out-of-sample onto 40 unseen Barcelona histories (new traffic, 5-s noisy sensor, 20% real-OSM diversion), and exposes a two-regime operational boundary (active headroom vs lagged-guard saturation, plus honest strong-baseline comparison $G-A$).

## 2. Hard Invariants
1. **Zero mutation of frozen history**: `v10–v25` committed deliverables, Lean 4 `30/30` proofs, and SHA-256 pre-dispatch frozen protocol files (`artifacts/remote_evidence/v25_closure_20261219/manifests/pre_dispatch_protocol_freeze.json`) remain byte-identical.
2. **Role separation**: Gemini Neon owns prose drafting, cross-section cohesion ("牵一发动全身"), and reviewer triage; Codex (`gpt-6.3-astra @ ultra`) runs strictly `--sandbox read-only` for truth/citation/reproducibility audits (and only touches plotting/build scripts if a verified script defect is triaged). Zero `/swarm` workers of any model.
3. **Calibrated truth**: Never claim internal checks equal peer review; keep all unfavorable/null/strong-baseline results intact ($G-A$, SLC guard saturation, Paris stop, Austin null, UDOT CTM #1).

## 3. Active Stage-5 / Stage-6 Convergence Plan
- **Batch 001 (Audit-First Dual-Track `tier_s` Audit on `v26.0` @ `1deeed9`)**:
  - Pass 1: Read-only Distribution Gap Audit (`01_distribution_gap_audit.md`) against `paper/DISTRIBUTION_PROFILE.md`.
  - Track B1 (`Codex read-only`, zero-context): Numeric ledger vs MS/SI/Source Data reconciliation, 3-layer DBLP/CrossRef/arXiv citation audit (`50/50`), plotting/build script relative-path & zero-hardcode audit (`02_truth_audit.md`).
  - Track A (`Gemini Web Neon Max`, thread `NaturePaper_PINN_ST-paper-gemini`): Mode A1 (*Nature Cities* 3-Referee Panel + AE synthesis) + Mode A2 (De-AI, OOD & Code-Agent-Scar Magnifying Glass) on flattened text-only bundle (`03_web_review_gemini.md`).
  - Track B2 (`ChatGPT Web 6.3 Astra Pro Max`, thread `NaturePaper_PINN_ST-paper-gpt`): Mode B3 Independent Blind *Nature Cities* 3-Referee Soundness & 200-word Hostile Kill-Argument on `1deeed9` (`03_web_review_gpt.md`), explicitly auditing whether `v25.0`/`v26.0` closed the prior `v24.0` review gaps and evaluating the new Fig. 1 and 13-page curated SI.
- **Stage 6 (Triage, Cohesive Revision, Mode A3 Visual PDF Scan & Release Gate)**:
  - Triaging every finding into `04_revision_log.md` (`TRUE_DEFECT` / `MISSING_EXPOSITION` / `REVIEWER_MISJUDGMENT` / `OVER_CONSERVATIVE_VETO`).
  - Applying cohesive fixes (preserving zero regression on `verify_v26_scientific_integrity.py`, `verify_v25_scientific_integrity.py`, `run_v26_offline_reproduction_check.py`, `pytest`, and Lean 4).
  - Running Mode A3 (150 DPI compressed visual PDF scan of compiled MS + SI) and the 5-item Pre-Submission Release Checklist until `loop_controller` reaches `status == "completed"`.
