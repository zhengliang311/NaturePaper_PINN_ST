# Zero-Context Read-Only Numeric, Symbol & Integrity Delta Audit (`v26.2`)

You are a strictly read-only forensic ground-truth auditor checking ONLY the newly revised `v26.2` manuscript (`paper/manuscript_v26_nature_cities.md`), curated Supplementary Information (`paper/supplementary_information_v26.md`), and unified Algorithms S1–S2 (`scripts/paper_v26/si_algorithms_v26.py`) against the frozen ground-truth JSON archives (`artifacts/remote_evidence/`) and the independent verification script (`workflow/04_revise/batch_001_v26_dual_track_tier_s_audit/attachments/V261_B3_Checks.py`).

**STRICT RULES:**
- Do NOT edit any files (you are strictly read-only).
- Do NOT critique prose style, narrative tone, or editorial structure. Report ONLY concrete factual, numeric, mathematical, statistical, symbol-definition, or citation mismatches.
- Reply concisely in English.

## Audit Scope (5 Concrete Checks)
1. **Threshold Redundancy & Feedback Numbers**: Verify directly from frozen arrays / `V261_B3_Checks.py` and `v25_1`/`v25_2` JSONs:
   - `Q_0 + Q_1 - 1 >= +0.047270` (`+0.0473` in MS) in Barcelona (`0.984915 + 0.062355 - 1`) and `>= +0.014329` (`+0.0143` in MS) in Salt Lake City (`j = 9`, `<= 6` of first 15 draws `< 0.20`).
   - Positive-class coverage differences between `B` and `G` (`291/314` vs `292/314` original, `291/314` vs `289/314` unseen 0%, `285/314` vs `286/314` unseen diversion) and alert count shift (`195 vs 198` in unseen 0%).
2. **Restored Prespecified `G - F` Movement Burdens & Simultaneous Inference**:
   - Check EVERY cell of the newly added `G - F` columns in SI Table S9b and Table S10b against `v25_1_armB_and_true_cont_summary.json`, `v25_2_oos_transfer_and_sensor_summary.json`, and `V261_B3_Checks.py` (especially unseen 0% upstream cross `+3.70 [+1.41, +5.98]`, unseen diversion bypass `+1.21 [+0.52, +1.89]`, and SLC 0% `5/5` max-|t| vs `3/5` Bonferroni for `G` and `0/5` for `A/C/P`, `0/6` at 20%).
3. **Complete 4-Comparator Accounting & Counts**:
   - Check `G - A = (C - A) + (G - C)` abstention shares (`92.2%`, `87.4%`, `89.7%` / `87%–92%`), win/tie/loss counts across 60 Barcelona histories (`47/10/3` vs `P`, `6/35/19` vs `C`, `0/0/60` vs `A`), unseen `G - C` (`+6.67 [+1.70, +11.64]`, `P_W = 0.0078`; `+3.21 [+0.41, +6.01]`, `P_W = 0.0547`), `(P - G)/(P - A)` ratios (`21.4%`, `16.8%`, `17.3%`), SLC 0% directional soft hold `-23.91%`, SLC 20% fixed-pi0 `+5.6 pp` history-level paired mean (`+6.5 pp` pooled), `<= 236/960` unresolved metered targets (`26`, `115`, `95`), noisy-sensor `0` eligible negative singleton alerts (`5/5` fixed-holdout negatives covered), early-vs-unresolved (`+3.38 [-4.19, +10.94]`, `P_t = 0.362`), and later-vs-earlier (`+4.15 [-0.68, +8.98]`, `P_W = 0.0401`).
4. **Restored SI Section 1 Specs & Algorithms S1–S2 Parity**:
   - Verify the restored 20-feature logistic specification, train/cal splits, shift generation, local control equations, and sans-serif policy symbols match production code (`src/` and `scripts/remote/v25_closure/`) with zero drift.
5. **Citation & Bibliography Sanity**:
   - Verify `paper/manuscript_v26_nature_cities.md` has 50/50 sequential references matching `paper/v26_verified_bibliography.json` with zero unresolved `[@...]` tokens or newly introduced misattributions.

## Required Output Format
- **VERDICT**: `CLEAN_TRUTH_PASS` or `DEFECTS_FOUND`
- **P0_DEFECTS**: Exact list (or `NONE`) with file, line, claimed value vs verified ground-truth value.
- **P1_DEFECTS**: Exact list (or `NONE`).
- **VERIFICATION_SUMMARY**: Compact 5-row table showing check status for Checks 1–5.
