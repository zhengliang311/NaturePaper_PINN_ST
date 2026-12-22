# Paper Acceptance Contract — *Nature Cities* (`tier_s`)

The paper loop may declare `status == "completed"` ONLY when **ALL** of the following verifiable gates pass simultaneously:

1. **Numeric, Statistical & Ledger Zero-Mismatch (`Codex Read-Only` + Verifiers)**
   - Every headline number, CI, P-value, sample size, and ratio across `manuscript_v26_nature_cities.{md,tex,pdf}`, `supplementary_information_v26.{md,tex,pdf}`, `figures_v26/`, and `source_data_v26/` reconciles exactly against frozen raw JSON/CSV artifacts.
   - `verify_v26_scientific_integrity.py` = `TOTAL_ERRORS=0`; `verify_v25_scientific_integrity.py` = `TOTAL_ERRORS=0`; `run_v26_offline_reproduction_check.py` = `all_verified=True`; Lean 4 = `30/30` (zero warnings, zero `sorry`); `pytest` = 100% pass (`>= 174/174`, 0 skipped).
   - Zero hardcoded absolute paths or hand-typed result arrays in active plotting/build scripts.
2. **3-Layer Citation & Attribution Cleanliness (`Codex Read-Only`)**
   - All 50 numbered references verified for bibliographic existence, author/year/venue/DOI accuracy, and exact claim-to-citation attribution (zero hallucinated, misattributed, retracted, or broken citations).
3. **De-AI, OOD & Revision-Scar Elimination (`Gemini Web Neon Max` Mode A2 + Local Sweep)**
   - Zero internal nicknames, code-walkthrough prose, defensive audit disclaimers, or revision-history scars (`1-step-fixed`, `Tier-2`, `SHA-256`, `63/63 parity`, telegraphic slashes `17/2/1`) in main prose and figure captions.
   - Human-readable narrative arc where Title, Abstract ($\le 150$ w), Introduction, Results, Figure 1, and Discussion meet *Nature Cities* editorial clarity benchmarks without losing a single verified claim or honest limitation.
4. **Tier-S Dual-Model Peer-Review & Kill-Argument Convergence**
   - `Gemini Web Neon Max` Mode A1 (*Nature Cities* 3-Referee Panel + AE) has **0 unresolved P0 blockers** and **0 unresolved major structural/framing flaws**.
   - `ChatGPT Web 6.3 Astra Pro Max` Mode B3 (Independent Blind 3-Referee Soundness + 200-word Hostile Kill-Argument on `1deeed9` / updated commit) has **0 unaddressed fatal soundness flaws**, and every triaged item is logged in `04_revision_log.md` with raw-evidence justification.
5. **Rendered PDF Page-by-Page Visual Gate (`Mode A3`) & Pre-Submission Release Checklist**
   - Compiled Main Manuscript PDF and Curated SI PDF pass 150 DPI visual inspection with zero overlapping text, zero clipped captions/axes, zero orphaned tables/headers, zero sparse/ugly pages, zero ASCII hyphens as minus signs, and legible embedded figure fonts ($\ge 6.0$ pt).
   - 5-item Pre-Submission Release Checklist (venue compliance, de-AI/OOD clean, PDF layout clean, source/repro archive clean, claim-evidence alignment complete) verified.
