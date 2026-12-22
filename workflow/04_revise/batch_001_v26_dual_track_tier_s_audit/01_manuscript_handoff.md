# Batch 001 — Pass 1 Read-Only Distribution Gap Audit & Manuscript Handoff (`v26.0` @ `1deeed9`)

- **Manuscript audited (read-only)**: `paper/manuscript_v26_nature_cities.{md,tex,pdf}` (14 pp; MainProse 2,913 w; Abstract 147 w; Methods 1,283 w; 50 refs) + `paper/supplementary_information_v26.{md,tex,pdf}` (13 pp; Page-1 Executive Evidence Dossier; Tables S1–S11; Algorithms S1–S2; Fig. S1) + `paper/figures_v26/` (Figs. 1–6 + Fig. S1).
- **Reference profile**: `paper/DISTRIBUTION_PROFILE.md` (2 Expert *Nature Cities* anchors + 5 Offline Data anchors) and `paper/ORIGIN_GENESIS.md`.
- **Gate status**: `loop_controller.py check-three-referee` = `CLEAR (open_p0_count = 0)`.

## 1. Structural Alignment Summary (Strong Foundations)
- **Word & Display Budget**: Strictly inside *Nature Cities* targets (Title 52 ch; Abstract 147 w $\le 150$; MainProse 2,913 w; 6 Figures + 1 Headline Table; curated 13-page SI with Executive Evidence Dossier on Page 1).
- **First-Principles Soul (`ORIGIN_GENESIS.md`)**: Preserves the Q1–Q2–Q3 spine cleanly, elevates the decisive clock-decoupling & avoidable-probing discovery to Abstract/Fig. 1, keeps full-demand conservation and per-approach symmetry ($G-A$), and avoids artificial "ML wins everywhere" claims.
- **Technical Baseline**: Prior internal checks passed (`TOTAL_ERRORS=0`, Lean 4 `30/30`, pytest `174/174`, offline rebuild `all_verified=True`, blind internal audit `PASS 8/8`).

## 2. Pass 1 Self-Detected Distribution Gaps & OOD Scars (No Edits Made Yet — Submitted for External Confirmation)
1. **OOD Revision & Engineering Scars in Prose/Captions (P1)**:
   - `"fixed Newell LTM"` / `"1-step-fixed Newell LTM"` / `"after aligning Newell LTM's 1-step clock"` in Main Results, Fig. 2c caption, Fig. 3a caption, and SI Table S3 reads like a meta-revision scar ("we fixed an earlier bug"). In publication prose, call it simply **Newell LTM** (with synchronized sending/inventory clocks documented cleanly in Methods/SI, dropping the uncorrected reference row or keeping it strictly as an algorithmic note in Methods/SI).
   - `"SHA-256 pre-registered"` in Fig. 1b caption (`manuscript_v26_nature_cities.md` line 14) and `"raw-archive reconciliation <= 6.3 x 10^{-10} veh-h"`, `"zero violations, exact 63/63 parity"` in Main Results lines 68 & 70 are engineering QA details that belong strictly in Methods / SI, NOT in Main Results prose!
   - `"Tier-2 unrounded raw-archive reconciliation"` in SI Table S8b caption (`supplementary_information_v26.md` line 173) leaks an internal project tier nickname (`Tier-2`).
   - `"Stage-1"` / `"Stage-2"` appear abruptly in Main Results lines 55–59 without first defining what Stage 1 (single-event static calibration) and Stage 2 (multi-shift continuous closed-loop) mean, and `BCN` / `SLC` abbreviations appear in Table 1 and running prose (`SLC` used repeatedly in Results lines 46–74) instead of full city names or a clear once-defined convention.
   - Compressed slash notation in running prose (`17/2/1`, `pre1–3/pre4/unr1–3/unr4`, `pos./neg.`) reduces editorial readability.
2. **Abstract & Main-Prose Number Density ("Human WHY vs AI HOW", P1)**:
   - The 147-word Abstract currently packs **~18 numeric expressions** (`20%`, `+13.96`, `90-minute`, `95% CI +6.42 to +21.49`, `20 histories`, `37/44`, `64.8%`, `+7.37`, `+9.86`, `+7.00`, `+4.08`, `+1.60`, `43/44`, `77.7%`, `-10.84`, `-10.84`, `0%`, `-10.70`, `-8.82`, `20%`, `-6.49`, `+39.92`). Compared to *Nature Cities* Expert anchor Arora et al. (2026) (which keeps 3–4 crisp headline numbers in the Abstract), this density can cause number fatigue for general editors.
   - Similarly, Results paragraphs 2–3 and 5–7 stack parenthetical P-values, CIs, and sub-counts densely; moving secondary diagnostics to Table 1 / SI while letting the main prose breathe around *mechanistic WHY* could substantially lift *Readability* (`8.0 -> 8.5–9.0`).
3. **Introduction Conceptual Breathing Room (P1/P2)**:
   - At 218 words, the opening three paragraphs are very tight; verify with Gemini Web Neon Max and ChatGPT Web 6.3 Astra Pro Max whether expanding the conceptual framing slightly (~260–300 words) strengthens the urban-governance hook and situates the paper even more clearly against 2024–2026 switchback carryover and selective-label conformal literature without inflating total MainProse past ~3,000 words.
4. **Unverified External Gates Pending in Batch 001 (P0/Gate)**:
   - Track B1 (`Codex read-only`): Zero-context numeric/ledger + 3-layer DBLP/CrossRef citation + plotting-script hygiene audit (`02_codex_verify.md`).
   - Track A (`Gemini Web Neon Max`): Mode A1 (3-Referee Panel) + Mode A2 (De-AI & Scar Magnifying Glass) (`03_web_review.md`), followed at gate by Mode A3 (150 DPI PDF visual scan).
   - Track B2 (`ChatGPT Web 6.3 Astra Pro Max`): Mode B3 Independent Blind 3-Referee Soundness & 200-Word Hostile Kill-Argument (`03_web_review_gpt_kill_arg.md`).
