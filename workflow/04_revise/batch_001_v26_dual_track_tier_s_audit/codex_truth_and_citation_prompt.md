You are performing a **ZERO-CONTEXT READ-ONLY TRUTH, CITATION & REPRODUCIBILITY AUDIT** of a *Nature Cities* manuscript (`v26.0`, commit `1deeed9`) in `D:\FFFFFFFFFFFFFFF\NaturePaper_PINN_ST`.

**STRICT ROLE BOUNDARIES**:
- You are strictly **READ-ONLY**. Do NOT edit any files and do NOT rewrite or critique prose style.
- Do NOT rely on `paper/PAPER_PLAN.md` or `paper/DISTRIBUTION_PROFILE.md`. Audit strictly against primary local raw artifacts, scripts, formal proofs, and compiled sources.
- Be ruthlessly factual: cite exact file paths, line numbers, JSON keys, and computed values for every finding.

## Audit Scope (Four Mandatory Checks)

### 1. Numeric, Statistical & Ledger Consistency (Main Text + SI + Source Data vs Frozen Raw Artifacts)
Inspect:
- `paper/manuscript_v26_nature_cities.md` and `paper/manuscript_v26_nature_cities.tex`
- `paper/supplementary_information_v26.md` and `paper/supplementary_information_v26.tex`
- `paper/source_data_v26/*.csv`
- Frozen primary evidence artifacts under `artifacts/remote_evidence/v25_closure_20261219/`, `artifacts/remote_evidence/v24_closure_20261219/`, `artifacts/remote_evidence/v23_closure_20261217/`, and `evidence_ledger/claim_evidence_ledger.yaml`.

Verify:
1. Every headline number, 95% CI, Fieller CI, Wilcoxon/Holm P-value, sample size, probe count, lagged-guard saturation count, executed green shift, and approach breakdown in `v26.0` Main Text, Table 1, SI Executive Dossier, Tables S1–S11, and `source_data_v26/` matches the raw frozen JSONs/CSVs (spot-check and programmatically cross-verify ALL tables via Python one-liners if helpful).
2. Verify `manuscript_v26_nature_cities.md` and `manuscript_v26_nature_cities.tex` (and `supplementary_information_v26.md` vs `.tex`) have ZERO drift in numbers, formulas, table cells, or citations.
3. Verify `Table S11` run totals (`12,120` primary core runs + separate audit/counterfactual/OOS rows) match Methods and raw logs with zero double-counting or discrepancy.
4. Check `Algorithm S1` and `Algorithm S2` line-by-line against the actual frozen production/evaluation Python scripts (`scripts/paper_v25/` and `scripts/paper_v24/` / `src/`) for any subtle parameter, clock, weight, or edge-case mismatch!

### 2. 3-Layer Citation & Attribution Audit (All 50 References)
Inspect all 50 numbered references in `paper/manuscript_v26_nature_cities.md` (and `.tex`) plus `paper/v25_verified_bibliography.json`:
1. **Sequential Integrity & Formatting**: Confirm 1–50 appear strictly in order of first citation in Main Text + Methods, with zero missing/orphan/duplicate references, valid DOI/URL structure, and consistent journal formatting.
2. **Bibliographic Metadata Check**: Audit `paper/v25_verified_bibliography.json` and check whether any reference has suspicious/mismatched authors, years, volumes, pages, DOIs, or retracted/superseded status. Explicitly note what was locally verified vs what requires live CrossRef/DBLP lookup.
3. **Claim-to-Citation Attribution Audit**: For every citation `[k]` in Main Text and Methods, verify that the cited paper actually supports the specific claim in that sentence (flag any stretched, inverted, or misplaced citation!).

### 3. Reproducibility & Active Build/Plotting Script Hygiene
Inspect `scripts/paper_v26/*.py` and `scripts/paper_v25/run_v25_udot_ltm_fixed_audit.py` + `scripts/paper_v25/extract_v25_zero_sim_and_readonly_audits.py`:
1. Check for hardcoded absolute paths (`D:\`, `C:\`, `/home/`, `/tmp/`), hand-typed hardcoded result arrays that bypass frozen JSON/CSV inputs, silent fallback masks, or non-deterministic seeds.
2. Verify `verify_v26_scientific_integrity.py` and `run_v26_offline_reproduction_check.py` do NOT hide defects via overly loose tolerances or circular self-reads.

### 4. Formal Verification Scope Audit (`Lean 4`)
Inspect `formal_proofs/CascadeWaveTheorems.lean` and `formal_proofs/PreActGatedProbingTheorems.lean`:
1. Confirm exact theorem/proposition count (30), zero `sorry`, zero custom `axiom`, and check whether any claim in Main Text, Methods, or Table S1 overstates what the 30 Lean 4 propositions actually prove (especially Proposition 30's conditioning assumptions and `U_i \perp D_i | (F_i, H_i)`).

## Required Output Format
Structure your Markdown report clearly with:
- **Executive Verdict**: `PASS` | `MINOR_ISSUES` | `BLOCKING_DEFECTS`
- **Severity-Tagged Findings Table**: Classify every issue strictly as `P0` (factual/numeric/algorithmic/citation/code bug that MUST be fixed), `P1` (important precision/reproducibility gap), or `P2` (minor hygiene). Include exact file paths, line numbers, expected vs observed values.
- **Verification Coverage Table**: Explicit ledger of what scripts/checks you actually executed in this read-only pass (do NOT claim checks you did not run).
