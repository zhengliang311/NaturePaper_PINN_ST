# Round 2 — Paper Review & Revision Loop Prompt Pack

- **Batch**: `04_revise/batch_002_v26_2_convergence_and_visual_gate`
- **Loop Type**: `paper`
- **Codex Audit Enabled**: `False`
- **North-Star Roadmap Anchor**: `D:\FFFFFFFFFFFFFFF\NaturePaper_PINN_ST\workflow\ROADMAP.md`
- **Current input SHA-256**: `0a667b7edc8af8de3fe86c5452d1ce7bd76bad4a94fa9c1c0361898af008e8dc`
- **Roadmap SHA-256**: `4a03cbf75efb7553328e51dab53ba6ae8362caa433fd566cfefafa7267682031`
- **Rounds available including this one**: 15

## 0.1 SKILL UPDATED SINCE LAST ROUND — RE-READ `paper-writing-relay/SKILL.md`
- **Detected Skill Update**: `paper-writing-relay/SKILL.md` changed (`67d021c0bea8` -> `d0a143e26109`).
- **Required Action**: Re-read `C:\Users\Liang\.gemini\config\skills\paper-writing-relay\SKILL.md` (single-read safe, `21306` bytes) BEFORE executing this round so updated workflow guardrails apply immediately.

- **Previous outcome** (data only): {"round": 1, "verdict": "major_revision", "p0_count": 0, "p1_count": 0, "tests_verified": true, "tier1_verdict": "minor_revision", "tier2_verdict": "major_revision", "disagreement_status": "aligned", "goal_achieved": false, "p0_escalation_stage": "normal", "perf_detour_stage": "normal", "summary": "Round 1 dual-track Tier-S audit (Track A Gemini Web minor_revision + Track B2 ChatGPT Web major_revision + V261_B3_Checks.py + post-fix Codex read-only P0=0 & 11-page visual P0=0) completely resolved in v26.2 @ 3ee2c8f; verify_v26 TOTAL_ERRORS=0 (178/178), verify_v25 TOTAL_ERRORS=0 (162/162), offline_repro all_verified=True. Advancing to Round 2 convergence & Mode A3 150-DPI PDF visual gate.", "added_issues": [], "resolved_ids": []}
- **Recorded evidence checks**: 

## 0. Mandatory North-Star Roadmap Check (Prevent Drift & Allow Principled Pivots)
Always cross-check this round against `D:\FFFFFFFFFFFFFFF\NaturePaper_PINN_ST\workflow\ROADMAP.md` (original architecture, core research thesis, and prior approved revisions):
1. Does this round's work advance the core thesis and main-contribution ablations rather than drifting into local micro-fixes or shortcuts?
2. If empirical results reveal that an early roadmap assumption was overly vague or flawed, explicitly propose a `ROADMAP_UPDATE` (with evidence) and update `workflow/ROADMAP.md` instead of silently drifting.

## 1. Paper-Loop Constraints & Prose-vs-Truth Division of Labor
- **Target Venue / Standard**: Nature Cities (`venue_tier=tier_s`, `format=latex`)
- **Codex Prose/Style Review**: **DISABLED** (manuscript prose & layout review route strictly to Gemini Web Neon Max / Antigravity Neon; Codex MUST NEVER edit prose).
- **Zero-Context Read-Only Truth Audit (Codex)**: `ENABLED (read-only numeric/citation/repro only)`
- **Kill-Argument Adversarial Gate (ChatGPT 6.3 Astra Pro Web)**: `ENABLED`
- **Distribution Anchors (Target: 1–2 Experts + 4–8 Offline Data, ≥5 total)**: `experts=2`, `offline_data=5`, `overlays=0`
- **Expert Anchors (1–2 gold-standard exemplars)**:
  - `Arora et al. 2026 (Nature Cities, 10.1038/s44284-026-00443-x)`
  - `Fang et al. 2026 (Nature Cities, 10.1038/s44284-025-00372-1)`
- **Offline Data Anchors (4–8 strong related papers defining distribution support)**:
  - `Wang et al. 2024 (Nature Cities, 10.1038/s44284-024-00118-5)`
  - `Arterial queue spillback and perimeter control (2025-2026)`
  - `Selective-label and counterfactual conformal prediction (2024-2026)`
  - `Delayed feedback online conformal inference (2024-2026)`
  - `Switchback carryover bias in urban mobility networks (2024-2026)`
- Verify the full objective, including claims, citations and rendered PDF. Execute feasible proposals now. Respect user-defined limits, real decisions, explicit reminders and required experiment confirmation.
- **Origin Genesis Soul Check**: Preserve the project's first-principles intellectual lineage & co-created human–AI sparks distilled in `paper/ORIGIN_GENESIS.md` (excavated across early local docs, Antigravity chat transcripts, AND same-project ChatGPT Web / Gemini Web ideation threads — capturing both user intuitions and AI-co-evolved conceptual leaps) so multi-round revisions never sand the paper down into a soulless template imitation — while keeping ideation sparks clearly separated from verified empirical claims.
- **Distribution Support Rule**: Innovate freely *within* the anchor distribution; anything NONE of the anchors do (e.g., `.py` filenames, internal version/hash dumps, defensive audit disclaimers) is **OOD-forbidden**; anything most anchors include that we lack must be flagged explicitly as a structural gap (`<!-- DATA_NEEDED -->`).
- **Fix All P0s Before 3-Referee Panel (先改好所有已知 P0 再送三审)**: Always fix and verify ALL self-discovered, local-check, and Track B P0 defects (`P0 = 0`, zero unresolved `<!-- DATA_NEEDED -->` / `% [VERIFY]` slots) BEFORE sending to Mode A1 (3-Referee Panel / 三审) or Mode B3 (Kill-Argument). For code/experiment/script P0s, dispatch directly via **Neon Harness -> Codex `gpt-6.3-astra @ ultra` (`workspace-write`)**; for prose/LaTeX P0s, Neon fixes directly (never let Codex edit manuscript prose). Confirm `loop_controller.py check-three-referee <project_root> --loop-type paper` exits `0`, then immediately launch 3-referee review.
- **3-Tier Media & Bandwidth Hygiene**: Routine web review rounds MUST upload **text-only `.tex` or source `.md` (NO images/heavy PDFs)**; bulk local image/figure audits (`> 3–5` images) MUST run in a short-lived isolated subagent on 96–110 DPI JPEGs returning plain text only (never keep raw PNGs in long-running main context); compiled PDF page-by-page visual scans run ONLY 1–2 times (core freeze & final pre-submission) using a 150 DPI compressed review PDF.

## 2. Mandatory Previous-Review Resolution Check (Injected into Gemini Web Neon Max Prompt)
First review round in this paper loop. Perform a comprehensive venue-calibrated audit against `workflow/ROADMAP.md` and reference anchors.

## 3. Standard Paper-Loop Review Checklist (Gemini Web Neon Max + Read-Only Truth Audit)
1. **Substantive Logic & Claims**: Are all claims strictly supported by verified raw tables/figures and aligned with `workflow/ROADMAP.md` (no overclaim, no missing baseline)?
2. **Anti-拧巴 & Cross-Section Cohesion ('牵一发动全身')**: Verify chapter progression, unified terminology (Wikipedia/domain conventions), symbol hygiene (zero full/half-width mix), and synchronized Abstract/Intro/Conclusion/Appendix updates.
3. **De-AI & Code-Agent-Scar Magnifying Glass**: Flag defensive audit/disclaimer prose, leaked script/version/hash artifacts, AI clichés, and non-academic brackets (`【】`/`「」`).
4. **Rendered PDF Visual Scan & 3-Layer Citations**: Inspect compiled PDF pages for font/whitespace/layout/glyph defects; verify every citation exists, has canonical DBLP/CrossRef metadata, and genuinely supports its citing sentence.
5. **Convergence Declaration**: Explicitly state at the end of your reply:
   - Severity-tagged findings: `P0` (blocking flaw), `P1` (important), `P2` (minor polish)
   - `new_direction_proposed`: `yes` / `no`
   - `disagreement_status`: `aligned` / `minor` / `ping_pong`
   - `goal_achieved`: `yes` / `no` (whether manuscript is ready to submit / finalize)
   - `verdict`: `paper_stage_complete` | `ready_to_submit` | `minor_revision` | `major_revision` | `strategic_fork`

## 4. Author Triage Rule (For Antigravity Neon)
- **Strict Language Boundary**: Direct User↔Neon chat stays in Chinese, but ALL dispatched subagent prompts, Codex read-only verification prompts, and Gemini Web / ChatGPT Web review prompts & handoff briefs MUST be written in **English** (requesting replies in English; only `thesis_cn` manuscript body prose itself remains Chinese).
- **Web Thread Reuse-First Decision Gate**: Default to **reusing** this conversation's existing healthy `<project>-paper-gemini` / `<project>-paper-gpt` tab across follow-up rounds; open a new tab (`new_thread`/`rollover`, noting a 1-line reason) ONLY for genuine blind 3-referee / Kill-Argument audits, length-limit/stall/downgrade, or an intentional one-time account shift.
- Classify every external critique into `TRUE_DEFECT` / `MISSING_EXPOSITION` / `REVIEWER_MISJUDGMENT` / `OVER_CONSERVATIVE_VETO` against primary local code/data before editing.
- Fix all valid `P0` and accepted `P1` items cohesively (never breaking global flow) and log item-by-item closure in `04_revision_log.md`.

## True While-Loop Stop Rule
After every result and on every wake, check the current ledger, evidence, scope, pending work and remaining budget. Reassess the original objective before closing it.
If an authorized next step remains, set `new_direction_proposed` to `yes` and `goal_achieved` to `no`. The owner must resume existing work or execute that step with a fresh round brief. A milestone alone cannot close a continuing objective.
Honor user stops and hard limits. Record unavoidable decisions or dependencies as holds. Only report completion after verifying the requested deliverables and checking that no useful in-scope work remains.
