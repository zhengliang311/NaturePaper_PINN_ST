# Tier-S *Nature Cities* Pre-Submission Audit (`v26.1`, Commit `422bc30`)

## PART 1 — MODE A1: Simulated *Nature Cities* 3-Referee Panel + Associate Editor

### Referee 1 — Traffic Flow Physics, Signal Control & Urban Operations

This manuscript tackles a genuinely original operational problem: when an adaptive signal controller withholds upstream metering to observe unmetered spillback labels, the physical cost of that experiment spills past the monitoring window onto later cohorts and cross-streets. The analytical two-front kinematics ($\Phi, \Psi, \tau_{\mathrm{obs}}, \bar{w}_{\mathrm{sec}}$) are sound, the multi-archive empirical grounding (NGSIM, UDOT Signal 7181, California TraffiDent, Paris, Austin) is unusually thorough, and the candid reporting of negative and strong-baseline results ($G - A > 0$, Paris termination, Salt Lake City guard saturation) is rare and commendable. Nevertheless, several operational and physical interpretation gaps must be addressed before publication.

#### Major Points (P0 / P1)

1. **[P0 — Operational Framing] Unexplained Dominance of Always Metering ($A$) Over Every Adaptive Arm (Results §5, Table 1, Discussion).**
  - **Issue:** Across every continuous-shift stratum—Barcelona in-sample ($G - A = +39.92$ veh-h/shift), unseen 0% bypass ($+52.99$), unseen 20% bypass ($+31.12$), Salt Lake City 0% ($+49.80$), and Salt Lake City 20% ($+143.53$)—dumb "always meter upon detected blockage" ($A$) outperforms every conformal and gated arm. A municipal traffic engineer will immediately ask: *if always metering wins everywhere by 31–144 veh-h/shift, why study probing at all?*
  - **Root cause hidden in the numbers:** In Barcelona 0%, Always Metering saves $-93.16$ veh-h/shift while Censored selective alerting ($C$) saves $-56.35$, meaning **$C - A = +36.81$ veh-h/shift** (92% of the $+39.92$ gap) comes from conformal abstention/missed spillbacks, whereas residual probing ($G - C$) adds only $+3.12$ veh-h/shift.
  - **Actionable fix:** Explicitly state this decomposition ($G - A = (C - A) + (G - C)$) in Results §5 and Discussion §1. Clarify the exact operational domain: in high-prevalence blockage regimes (Barcelona 88.5% spillback), always metering dominates because abstention is costly; selective triggering is only economically justified when false-positive costs are substantial (e.g., low-prevalence incident-free shifts, Fig. 3d / Table S5). Whenever an agency *does* run an adaptive selective trigger, unconditional probing layers an avoidable surcharge on top of abstention.
2. **[P1 — Physical Realism] Fixed 10-Second Pre-Actuation Gap and Real-Time Connected-Queue Sensing (Results §4–5, Discussion §2–3, Algorithm S1).**
  - **Issue:** Pre-actuation gating depends on (a) a uniform 10-s gap between alert issue ($t_0 + 60$ s) and metering enablement ($t_0 + 70$ s), and (b) 1-s observation of a downstream-seeded slow-vehicle chain ($\le 15$-m inter-vehicle gaps across 151–402 m). In real actuated/coordinated controllers, wait-to-actuate is phase-dependent (0–45 s depending on active minimum green and clearance), and standard inductive loops cannot detect inter-vehicle gaps along an entire block (as the authors themselves prove in Fig. 3a).
  - **Actionable fix:** In Discussion §2–3, explicitly connect the 10-s pre-actuation window to real controller transition/clearance latency (noting that longer field latencies would *increase* the share of pre-actuation hits) and specify the real sensing hardware implied by Step (i) of the agency rule (overhead camera/radar/LiDAR or high-penetration connected-vehicle trajectories, rather than legacy 6-m loops).
3. **[P1 — Signal Control Mechanism] Persistent 43/44 Phase-Offset Drift vs Missing Offset-Resynchronization Logic (Results §5, Methods, Table S8b).**
  - **Issue:** The manuscript carefully frames 43/44 persistent phase-offset shifts across ~30 post-cutoff cycles as observational co-occurrence rather than separated causality. However, signal engineers will note that real coordinated arterials invoke explicit transition-to-coordination routines (dwell, shortway, add-only [9, 10]) after preemption or metering ends; the simulated controller simply returns to nominal 52/28 s splits without re-locking offset.
  - **Actionable fix:** State explicitly in Results §5 and Evidence Scope that the simulated controller returns to nominal splits without an active offset-resynchronization routine, and note that while field resynchronization eliminates permanent clock drift, transition cycles themselves carry documented delay penalties [9, 10]—reinforcing Step (iii) of the agency rule.
4. **[P1 — Empirical-to-Simulation Bridge] Diversion Definition Mismatch and Synthetic Demand Scaling (Abstract, Results §3 & §5, Methods).**
  - **Issue:** The Abstract calls the unseen Barcelona transfer `"20%-diversion"`, whereas Results §5 and Methods reveal that only 20% of *disruption-window-eligible* arterial departures divert onto Carrer de Rosselló—just **5.53% of full-shift arterial departures**. Similarly, none of the five field archives is Barcelona (where 2-lane daily counts are scaled by $K = 0.070$ onto 4 lanes with synthetic cross-streets).
  - **Actionable fix:** Qualify the Abstract phrasing (e.g., `"diversion"` or `"window-eligible diversion"` rather than bare `"20%-diversion"`) so it never overstates shift-wide rerouting, and add one sentence in Results §3 explicitly reminding readers that corridor demands are realistic stress-test scenarios rather than calibrated full-city OD matrices.

#### Minor Points (P2)

- **[P2]** Results §1 (`California 5-min loops`) and Fig. 2d caption cite `"35.65%/34.37% of all 67,249 pairs in Phi in [3, 100)"` without stating what the two percentages represent (incidents vs matched comparison pairs; currently buried in SI §2). Spell them out in one phrase.
- **[P2]** Results §3 cites `"directional soft hold (-23.9%)"` alongside two-decimal values (`+13.95%`, `+49.53%`, `-5.30%`, `-38.62%`). Standardize to two decimals (`-23.90%` or exact value).
- **[P2]** Results §3 shifts denominators from `2/5` and `1/5` (Salt Lake City 0%) to `3/6` and `5/6` (Salt Lake City 20%) without mentioning that the 20% scenario adds a 6th approach class (`bypass diverted`). Add a 4-word parenthetical clarification.

### Referee 2 — Causal Inference, Selective-Label Conformal Prediction & Experimental Design

The methodological architecture is unusually disciplined: separating external ($Y(\bar{0})$), fixed-holdout ($\pi_0$), and true online continuation ($\pi_{>i}^{\mathrm{online}}$) estimands; constructing the exact additive cancel-only decomposition $(G - P) = (B - P) + (G - B)$; verifying exact $2^{29}$ missing-label recall bounds on California; pre-registering 40 unseen out-of-sample histories; and mechanically checking 30 algebraic identities in Lean 4 with transparent non-claim boundaries. However, three core statistical/causal mechanisms are reported numerically without explaining *why* they behave as observed.

#### Major Points (P0 / P1)

1. **[P0 — Methodological Explanation] Unexplained ~20 Percentage-Point Conformal Undercoverage on Salt Lake City Continuous Shifts (Results §4, Fig. 5d, Table S7).**
  - **Issue:** The conformal target is $\alpha = 0.10$ (90% nominal coverage), and static IPW probing achieves 90.1% negative coverage in single-event replays (Table S5). Yet in continuous shifts on Salt Lake City, negative coverage falls to **67.0%–73.0%** across all three worlds *even with* IPW probing ($P$) and gated probing ($G$). The text merely notes `"Unlike semi-bandit assumptions [47], observability here couples physical metering to monitoring clocks"`, which does not explain a 20-pp miss!
  - **Actionable fix:** Add 2–3 crisp sentences in Results §4 diagnosing the concrete statistical causes already evident in the design: (i) domain shift between single-event calibration and multi-event continuous shifts with residual queue carryover; (ii) short 16-slot horizon per history relative to delayed maturation and $\gamma = 0.04$ (finite-sample ACI burn-in cannot recover a sharp initial shift in ~5–6 negative slots); and (iii) high-variance $w_i = 5$ IPW updates under sparse probing. This also connects directly to El Halabi & Brandt's delay-to-memory diagnostic [34].
2. **[P0 — Causal Isolation Interpretation] Structural Reason Behind Exact $G - B = 0.00$ Across All 100 Histories (Results §5, Table S9a, Table S10a).**
  - **Issue:** Finding $G - B = 0.00$ on 100/100 histories (60 in-sample + 40 unseen) is presented as proving `"physical probe removal"` is the sole driver. A sharp causal/conformal reader will ask: *Wait—$G$ updates on all pre-70 s hits at $w = 1$, whereas $B$ updates only on drawn pre-70 s probes at $w = 5$; why did $\alpha_{t,1}$ divergence produce literally zero action flips across 1,600 slots?*
  - **Mechanism:** Every pre-70 s hit has $y = 1$ and $\hat{C}_i = \{1\}$, so $\mathrm{err}_i = 0$ and updates affect **only class-1 $\alpha_{t,1}$**, never class-0 $\alpha_{t,0}$. Because the singleton alert rule $\hat{C}_i = \{1\}$ requires excluding `0` ($\hat{p}_i > Q(\mathbf{s}^{(0)}, \alpha_{t,0})$) while high-score events sit far inside the class-1 acceptance region ($1 - \hat{p}_i \ll Q(\mathbf{s}^{(1)}, \alpha_{t,1})$), moving $\alpha_{t,1}$ alone rarely flips $I_{\mathrm{alert},i}$ over a 16-slot shift!
  - **Actionable fix:** Explicitly state this structural boundary in Results §5 and Discussion §1. Otherwise, referees may suspect a coding bug (`G` and `B` accidentally sharing identical code paths) or over-generalize $G - B = 0$ to longer horizons where $\alpha_{t,1}$ drift could induce empty sets $\emptyset$.
3. **[P1 — Selective Reporting & Statistical Precision] Unseen 0% Residual Cost ($G - C = +6.67, P = 0.0078$) Omitted from Main Text, Plus Pooled vs Paired Mean Discrepancy (Results §4–5, Table S7, Table S10a).**
  - **Issue (a):** In Results §5, the authors highlight that in-sample Barcelona `G - C = +3.12 (spans zero)`—yet on unseen 0% bypass, Table S10a shows **`G - C = +6.67` (`[+1.70, +11.64]`, $P = 0.0078$)**, and unseen 20% bypass shows `G - C = +3.21` (`[+0.41, +6.01]`, $P = 0.0547$). Omitting the statistically significant unseen `G - C` residual from the Main Text looks inadvertently selective.
  - **Issue (b):** In Results §4, SLC 20% probed fixed-$\pi_0$ coverage is `71.4%` vs censored `64.9%` (a `6.5 pp` difference of pooled rates), yet the text reports `"+5.6 pp paired mean, W = 2, P = 0.0469"`. This is presumably the unweighted history-level paired mean across $n = 20$ histories with varying negative counts, but it reads like an arithmetic typo unless labeled `"history-level paired mean"`.
  - **Actionable fix:** Report unseen `G - C = +6.67` ($P = 0.0078$) alongside the unseen recovery numbers in Results §5, and add `"history-level"` before `"paired mean"` in Results §4.
4. **[P1 — Bound & Ratio Clarification] Undefined Overlap Parameter $r$ and Fieller Upper Bound $> 100\%$ (Results §2 & §5).**
  - **Issue:** Results §2 writes `"across all feasible overlaps r in {0..3} (strictly positive everywhere; attained at r = 0)"` without ever defining $r$ in the Main Text (it is only defined later in Methods). Similarly, `"77.7% (Fieller 95% CI 48.3%–125.9%)"` will confuse non-statistician readers who expect recovery shares to cap at 100%.
  - **Actionable fix:** Replace the undefined $r$ clause in Results §2 with plain English (`"across all feasible joint assignments of the 29 censored cases; Methods"`), and add a brief parenthetical in Methods noting that Fieller recovery CIs can exceed 100% due to denominator sampling variance ($P - C$) when $G$ can outperform $C$.

#### Minor Points (P2)

- **[P2]** Results §4 drops `(identical-prefix 24/37: +7.31)` without stating why an identical-prefix subset check matters (confirming that earlier-slot divergence between $P$ and $C$ trajectories did not bias the $+7.37$ attribution). Add a 6-word gloss.
- **[P2]** Results §2 cites `"(delayed; 3.24%/3.23% empty)"` without specifying issued vs observed empty-set rates.
- **[P2]** Proposition 30's distinction between mechanically checked finite algebraic identities in Lean 4 and the external probabilistic independence assumption $U_i \perp D_i \mid (\mathcal{F}_i, H_i)$ is commendably transparent in Methods and Table S1—keep that exact clarity.

### Referee 3 — *Nature Cities* Broad Urban-Science Editor & Cross-Disciplinary Reader

The core idea of this paper—that "learning by letting queues fail" in adaptive urban traffic control is not a free statistical experiment, but an invisible tax shifted across time and across street approaches—is genuinely *Nature Cities*-caliber. It speaks directly to urban governance, algorithmic accountability in smart cities, and infrastructure resilience. **However, as currently written, the manuscript reads like a hyper-compressed systems-verification dossier rather than a flagship *Nature Cities* article.**

#### Major Points (P0 / P1)

1. **[P0 — Editorial Gate] Extreme Number-Density Fatigue in the Abstract and Results Prose.**
  - **Issue:** The 149-word Abstract packs **25 numerical values, confidence intervals, and parenthetical sub-breakdowns** (`+13.96`, `+6.42`, `+21.49`, `37/44`, `64.8%`, `+7.37`, `+9.86`, `+7.00`, `+4.08`, `+1.60`, `43/44`, `77.7%`, `-10.84`, `-10.84`, `-10.70`, `-8.82`, `-6.49`, `+39.92`). Compare this to Arora et al. (2026) in *Nature Cities* (`~100 segments`, `10 US cities`, `2% speed`, `0.7% travel time`, `1,000 tons CO2`—just 5 memorable anchors). At the *Nature Cities* editorial desk, an Abstract that reads like a table row risks immediate desk rejection for impenetrability. The same fatigue pervades Results §1–5, where every sentence nests two to three parenthetical CIs, $P$-values, and slashes instead of letting Table 1 and Figs. 2–6 carry secondary statistics.
  - **Actionable fix:** Rewrite the Abstract around **4–5 headline anchor numbers** (see Mode A2 rewrite below), and prune secondary parenthetical stats (exact CIs for secondary arms, LOO ranges, raw subgroup counts) from running Results prose into Table 1 / SI Tables S2–S10.
2. **[P1 — Narrative Cohesion & Opening Hook] Compressed Introduction and "Bolted-On" Feel Between Sections 1–3 and Sections 4–5.**
  - **Issue:** Opening paragraph 1 has a strong first sentence (`"Drivers who depart after a traffic monitor stops watching can still pay the delay of an earlier signal decision"`), but immediately pivots into jargon (`selective censoring`, `label cutoff`). Paragraph 2 is a classic 1-sentence citation laundry list (`Prior work identifies [1, 2] and mitigates [3–6]...`) followed by three hyper-technical questions (`pre-actuation hits`, `isolates physical removal from feedback updates`) that presuppose the entire Results section. Furthermore, Results §1–3 (kinematics + 5 archives + loop washout + California conformal + SLC break-even + Varaiya/Grégoire pressure + Barcelona $2\times 2$ factorial + 40-city OSM) read like three standalone transportation papers stapled in front of the main discovery in Results §4–5.
  - **Actionable fix:** Expand the Introduction to ~260–290 words with broader urban-governance framing (why cities adopting AI/adaptive infrastructure face an accountability trap when learning costs are deferred). Add a **one-sentence narrative bridge at the start of Results §1, §2, §3, and §4** explicitly naming how each empirical/corridor block establishes one required premise of the probing dilemma (Q1: queues outlast blockages so short windows miss tail dynamics → Q2: coarse loops force selective conformal alerting → Q3a: metering value hinges on corridor storage and movement pressure → Q2→Q3: putting the pieces together exposes pre-actuation observability and avoidable probing cost).
3. **[P1 — Acronym Overload & Jargon Barrier] Unintroduced Acronyms and Internal Stage Labels.**
  - **Issue:** The Main Text introduces `UDOT`, `NGSIM`, `FHWA`, `CTM`, `LTM`, `OSM`, `SUMO`, `AUROC`, `ECE`, `PPV`, `FPR`, `FNR`, `IPW`, `ACI`, `LOO`, and `OOS`—most without expansion at first use. Worse, Fig. 1b promises a `"Four-stage research design"`, yet Results §4–5 abruptly refer to `"Stage-1"` and `"Stage-2"` (internal labels for single-event calibration vs continuous-shift simulation) that contradict the four stages of Fig. 1b!
  - **Actionable fix:** Spell out essential terms at first use, drop unnecessary acronyms (`LOO` → `"leave-one-history-out"`, `OOS` → `"out-of-sample"`, `ECE` → move to Table S2), and eliminate `"Stage-1"` / `"Stage-2"` entirely in favor of self-explanatory prose (`"single-event calibration episodes"` and `"continuous 90-minute shifts"`).

#### Benchmark Calibration Against Published *Nature Cities* Articles (4 Dimensions)

| Dimension | Arora et al. (2026) (*Nat. Cities* **3**, 591–598) | Wang et al. (2024) (*Nat. Cities*) | Fang et al. (2026) (*Nat. Cities*) | **Current Manuscript (`v26.1`)** | **Gap to Close for Submission** |
| --- | --- | --- | --- | --- | --- |
| **Importance & Depth** | 10-city field routing experiments; direct urban sustainability impact | Global multi-city traffic fragmentation benchmark | 306-city cascading flood-transport loss separation | Deepest causal/mechanistic rigor of the four (kinematics + 5 archives + common-seed counterfactuals + OOS transfer) | **Already Tier-S**; clarify $G - A$ abstention vs probing split so urban agencies grasp operational stakes immediately |
| **Innovation & Contribution** | First large-scale empirical routing-intervention proof | Unified global spatial-efficiency metric | Direct vs indirect network-spillover accounting | Novel clock-decoupling & pre-actuation gating mechanism; rare cancel-only isolation | **Already Tier-S**; explain *why* $G - B = 0$ and SLC undercoverage occur so the innovation is theoretically airtight |
| **Readability & Clarity** | Crisp 5-number Abstract; effortless policy narrative | Clean cross-city flow; uncluttered Fig. 1 | Translates complex multi-stage models into intuitive urban risk prose | **Currently lags significantly**: 25-number Abstract, telegraphic Results prose, 8 symbol collisions, code-agent QA scars | **Primary bottleneck (P0/P1)**: de-compress prose, clean symbols/acronyms, move QA tolerances out of main text |
| **Journal Fit (*Nature Cities*)** | Flagship urban mobility & governance fit | Flagship urban form & transport fit | Flagship urban resilience & cascading-risk fit | High thematic fit (smart-city adaptive governance & distributional delay equity), currently dressed in engineering-dossier prose | Shift framing tone from "verification audit report" to "urban systems & algorithmic governance discovery" |

#### Minor Points (P2)

- **[P2]** The Title (`Avoidable costs of probing for urban queue spillback`, 52 chars) is crisp, active, and strictly within the 75-character ceiling—keep it unchanged.
- **[P2]** Figure 1's 3-panel executive summary architecture is conceptually strong, but its caption currently packs 185 words and raw statistical fragments; trim the Fig. 1 caption by ~25% so editors can read Fig. 1 at a glance.

### Associate Editor Synthesis & Decision

**Editorial Decision: `Minor Revision` (Mandatory Exposition, Mechanistic Interpretation & De-Compression Pass — Zero New Simulations Required)**

The underlying science, verification discipline, empirical breadth, and candid boundary reporting in `v26.1` meet the technical bar for *Nature Cities*. Crucially, **no new microscopic rollouts, archive re-pulls, or methodological redesigns are needed**. However, the manuscript cannot be sent out to review (or accepted) in its current prose form because of two blocking submission-gate issues:

1. **Editorial readability & compression (P0):** The 25-number Abstract, dense Results prose, undefined acronyms, internal `"Stage-1/Stage-2"` jargon, and engineering QA scars in Methods will trigger negative desk/referee reactions despite the excellence of the science.
2. **Three missing mechanistic explanations (P0):** You must explicitly explain (a) why $G - A = +39.92$ is 92% abstention loss ($C - A = +36.81$) rather than residual probing ($+3.12$), (b) why Salt Lake City continuous-shift negative coverage sits ~20 pp below the 90% nominal target, and (c) why $G - B = 0.00$ structurally in a 16-slot Mondrian ACI loop (class-1 $\alpha_1$ updates vs $\alpha_0$-bottlenecked `{1}` alerts).

Completing these targeted text, notation, and explanation revisions in a single clean pass (`v26.2`) will bring the manuscript fully to *Nature Cities* submission readiness.

## PART 2 — MODE A2: De-AI, OOD Distribution & Code-Agent-Scar Magnifying Glass

*OOD Litmus Test: Would Arora et al. (2026), Wang et al. (2024), or Fang et al. (2026) ever print this phrasing in Nature Cities?*

### 1. Revision, Code-Agent & Engineering QA Scars (Verbatim Inventory + Clean Rewrites)

| Location | Verbatim Scar in `v26.1` | Why It Fails the OOD Litmus Test | Clean *Nature Cities* Replacement |
| --- | --- | --- | --- |
| **Results §4, §5; Fig. 5b; Methods; Tables S6, S9a, S11** | `"Stage-1 single-event calibration fallback"`, `"Stage-1 baselines"`, `"In Stage-2 shifts"`, `"60 Stage-2 histories"` | Internal pipeline nicknames that directly collide with Fig. 1b's `"Four-stage research design"`. | Replace with `"single-event calibration episodes"` and `"continuous-shift experiments"` (or `"90-minute shift histories"`). |
| **Methods (§3)** | `"protocol freeze record locked on 19 December 2026, 09:25 UTC recording SHA-256 content identities of the three protocol and worker scripts, with compact execution manifests archiving completed task identities and exit status without raw scheduler start timestamps"` | Classic code-agent defensive audit boilerplate; no *Nature Cities* Methods section discusses `"worker scripts"` or `"raw scheduler start timestamps"`. | `"The transfer protocol and frozen model parameters were pre-registered and cryptographically hashed on 19 December 2026 prior to running the 40 unseen histories (manifests archived in the repository)."` |
| **Methods (§3) & Table S9a** | `"verifying exact 0.0 fork parity on 5-decimal logged predictions"`, `"zero violations and exact 63/63 reference parity"`, `"Reference parity checks (12 shifts)"` (Table S11) | Unexplained internal regression-test count (`63/63`) and software QA jargon (`fork parity`). | Move to a one-line SI reproducibility note: `"Replay consistency was verified by reproducing baseline predictions and trajectories prior to each counterfactual intervention (zero safety violations; exact trajectory agreement)."` |
| **Methods (§3), Table S3, Table S8a–b** | `"telescoping <= 4.6 x 10^-13, approach sum <= 9.1 x 10^-13, unrounded raw-archive reconciliation <= 6.3 x 10^-10 veh-h"`, `"mass err <= 3.7 x 10^-10"` | Floating-point machine-epsilon sanity checks cited as if they were empirical measurements. | Replace in Methods with `"Delay accounting satisfied exact conservation across time windows and approaches (numerical error < 10^-9 veh-h)"`; keep specific bounds in one SI footnote. |
| **Results §4** | `"1,920 augmented arm-events in Table S7 plus 960 archived capped events"` | Leftover patch scar referencing `"capped"` quantile mode, which is never defined or analyzed in the Main Text. | `"1,920 shift-level decision events across the primary arms (Table S7; quantile-capping sensitivity in Supplementary Information)"`. |
| **Results §5** | `"8/960 detected action shifts before early hit termination"` | Exposes a simulation speed-up shortcut (`early hit termination`) inside Main Results prose. | `"later-slot actions shifted on 8 of 960 events prior to label resolution, yet produced zero binary label disagreements"`. |
| **Fig. 4b caption; Table S4; Table S10a** | `"Barcelona 1,350 seeds 601–620"`, `"seeds 9001–9020"`, `"trajectory IDs 21–40, disjoint seed offsets 97,100 and 97,600"` | Raw PRNG seed integers belong in code configs/repository manifests, never in a Main Figure caption. | Delete `"seeds 601–620"` from Fig. 4b caption; in Table S10a write `"20 independent unseen 4-shift histories using disjoint random seeds"`. |
| **Table S1 (SI)** | `"(separate file: PreActGatedProbingTheorems.lean)"`; Methods: `"zero warnings, zero sorry, zero custom axioms"` | Raw `.lean` filename and Lean compiler flag log (`zero warnings, zero sorry`) in main Methods/SI table. | In Methods: `"mechanically verified in Lean 4 using only standard foundational axioms"`; omit `.lean` filename from Table S1 (put in Code Availability / repo README). |
| **SI §2** | `"five zero-control bins export NA_zero_ctrl"` | Raw CSV sentinel string leaked into prose. | `"five bins with zero control observations are marked unavailable in Source Data"`. |
| **Table S11 (SI)** | `"Archived gated pilot (480 shifts + 1,176 br.) & reference parity checks (12 shifts)"` | Internal developmental history ("pilot", "parity checks") does not belong in the publication's simulation summary table. | Remove the archived pilot/parity row from Table S11 (or fold into repository documentation). |
| **Methods (§4)** | `"post-recovery hold (60 s SLC, 28 s Barcelona)"` | Undefined `SLC` abbreviation mixed with full `Barcelona` in the same parenthesis. | `"(60 s in Salt Lake City, 28 s in Barcelona)"`. |
| **Table 1 & SI Tables S8a, S10a** | `"pre1–3/pre4/unr1–3/unr4"`, `"00/01/10/11"`, `"140 TP / 14 lag-FN / 14 FN / 31 TN / 0 FP w/ y=0"`, `"win.-elig."`, `"conf. adapt."`, `"can."`, `"unent./unfin."` | Extreme telegraphic compression that forces readers to decode ad hoc abbreviations. | Expand Table 1 footnote to define `BCN` / `SLC`; split `pre1–3/pre4/unr1–3/unr4` into clean sub-columns or readable text (`Slots 1–3: 25; Slot 4: 12`); move raw confusion-matrix counts (`140 TP...`) to a compact table footnote. |
| **Results §1 & §5** | `"35.65%/34.37% of all 67,249 pairs"`, `"medians 19 / 10 / 13 / 12 s for first, cross-cycle, final and relative shifts"` | Stacked slash notation obscures which figure maps to which metric. | Write `"35.7% of incidents and 34.4% of matched controls"` and `"median shifts of 19 s on the first post-cutoff cycle, 10 s across cycles, and 13 s on the final cycle"`. |

### 2. Human WHY vs AI HOW — Number-Density Audit & Publication-Ready Rewrites

#### Density Hotspots in `v26.1`

- **Abstract (Critical):** 25 numbers in 149 words. Reads like a compressed executive spreadsheet; buries the urban-governance thesis under parenthetical decimals.
- **Results §1 (Moderate–High):** Sentences pack 7–10 numbers each (e.g., Peachtree's `"111 shorten, 2 stay flat and 35 grow (median -0.84 m, range -23.31 to +44.72 m; outward bounds [26, 27] >= 5 m and [16, 18] >= 10 m; 0/148 first post-release crossings)"`). Let Table S3 carry the range and outward-bound intervals; keep median and post-release crossing count in prose.
- **Results §5 (High):** Paragraph 2 (`Per-vehicle alignment...`) and Paragraph 4 (`Pre-registered testing...`) inline every CI, Wilcoxon $P$, Fieller CI, and probe count sequentially. Keep headline effects and $P$-values in prose; offload secondary CIs, LOO ranges, and multi-arm sub-contrasts to Fig. 6, Table 1, and Tables S8–S10.

#### Publication-Ready Abstract Rewrite (**144 words**, strictly $\le 150$ words; 5 clean headline anchors)

> Adaptive traffic-signal controllers meter upstream intersections to stop localized queues from spilling back across urban corridors. Yet controllers that learn only from unmetered episodes face selective censoring: withholding protection (probing) reveals counterfactual outcomes but exposes travellers to extra congestion. Combining kinematic bounds, five municipal traffic archives and paired corridor counterfactuals, we show that unconditional 20% probing in a simulated Barcelona corridor adds 13.96 vehicle-hours per 90-minute shift over censored updating. Most probed queues (37 of 44) already cross the spillback threshold before metering can activate yet drive 65% of single-probe delay, while post-observation congestion shifts onto later departures alongside persistent signal-offset drift. Cancelling confirmed probes recovers 78% of the probing surcharge solely via physical probe removal—transferring to unseen traffic, diversion and noisy sensors—yet still trails always metering and yields no reliable gain where upstream storage guards saturate, as in Salt Lake City.

*(Preserves 100% factual fidelity to `v26.1`, follows Farquhar's 5-part arc, drops 20 secondary inline numbers, and matches Arora et al. 2026 editorial cadence.)*

#### Publication-Ready Introduction Rewrite (**276 words**, 3 crisp paragraphs; zero citation laundry lists)

> Drivers who leave home after a traffic monitor stops watching can still pay the price of an earlier signal decision. Across dense cities, adaptive controllers increasingly restrict upstream green time—metering inflow—to stop localized blockages from triggering queue spillback, in which a connected line of slow vehicles reaches an upstream junction and blocks cross-street flow. When such controllers update their predictors only from unmetered episodes, however, protection itself censors the data needed to evaluate risk. To learn what would have happened without intervention, controllers must periodically withhold metering—or probe. Yet on signalized streets, three clocks fall out of alignment: a queue can reach the spillback threshold before metering even activates, the monitoring window closes before congestion clears, and displaced queues together with shifted signal offsets continue imposing delay long afterward (Fig. 1a).
>
>
>
> Three strands of research illuminate parts of this dilemma without resolving its operational cost. Traffic-flow and signal-control studies diagnose spillover [1, 2], design metering and pressure strategies [3–6], and document signal-transition penalties [9, 10], while dual-control and causal-prediction frameworks formalize selective labels and interventional updating [7, 8, 11–14]. Separately, urban experimentation theory shows that switchback designs suffer spatiotemporal carryover [15–17]. What remains unresolved for city agencies is how much of the delay caused by probing comes from spillbacks already knowable before control acts, whether cancelling those probes recovers delay through physical protection rather than online reweighting, and whether that recovery survives new traffic, route diversion and imperfect sensors.
>
>
>
> Here we address these questions by integrating kinematic wave bounds, five municipal traffic archives and paired microscopic corridor counterfactuals across four analytical stages (Fig. 1b; Table S1), including pre-registered cancel-only isolation and unseen 40-history transfer tests. We show that under active metering headroom—as in Barcelona—cancelling pre-actuation probes recovers most of the probing surcharge strictly through physical probe removal, including under diversion and noisy sensing, yet still trails always metering because of selective-alerting abstention. Conversely, where upstream storage guards already saturate—as in Salt Lake City—gating yields statistically null or zero change, defining a clear two-regime operational boundary for urban agencies (Fig. 1c).

#### Concrete Results Prose De-Compression Template (Results §5, Unseen Transfer Paragraph — Before vs After)

- **Before (`v26.1`, 148 words, 26 numbers/symbols):**
  > Pre-registered testing on **40 unseen Barcelona histories** (1,040 shifts plus 646 counterfactual branch replays, frozen 0% model, zero refitting; Fig. 6a; Tables S10a–b) confirms transfer under new traffic, noisy sensing and diversion. On **unseen 0% bypass** ($n = 20$), probing added **$+17.37$** ($[+8.78, +25.95]$) and gating cancelled **33** probes for **$-10.70$** ($[-16.86, -4.54]$, $P_W = 6.10 \times 10^{-4}$; $B-P = -10.70$, $G-B = 0.00$; recovery 61.6% (Fieller 95% CI 39.1%–85.8%); vs always **$+52.99$**). A **5-s noisy sensor** (10% FN, 2% FP; 28 cancelled, 0 FP on $y=0$) saved **$-8.82$** ($[-14.67, -2.97]$, $P_W = 8.54 \times 10^{-4}$; recovery 50.8% (Fieller 95% CI 24.9%–76.7%); $G_{\mathrm{noisy}} - G = +1.88$). On **unseen 20% OSM diversion** (20% of window-eligible arterial departures—5.53% of shift arterial departures—onto Carrer de Rosselló, $n = 20$), probing added **$+9.70$** and gating cancelled **34** probes for **$-6.49$** ($[-9.81, -3.17]$, $P_W = 5.34 \times 10^{-5}$; $B-P = -6.49$, $G-B = 0.00$; recovery 66.9% (Fieller 95% CI 48.3%–93.1%); vs always $+31.12$).
- **After (124 words, crisp *Nature Cities* prose; full CIs in Fig. 6a & Table S10a):**
  > Pre-registered out-of-sample tests across 40 unseen Barcelona histories using the frozen no-diversion model confirm that recovery persists under new traffic, imperfect sensing and route diversion (Fig. 6a; Tables S10a–b). On 20 unseen no-diversion histories, unconditional probing added $+17.37$ veh-h/shift and gating recovered 61.6% ($-10.70$ veh-h/shift, $P_W = 6.1 \times 10^{-4}$), again entirely through physical probe removal ($B - P = -10.70$; $G - B = 0.00$), while leaving a significant $+6.67$ veh-h/shift residual over censored updating ($P_W = 0.0078$) and trailing always metering by $+52.99$ veh-h/shift. Replacing exact sensing with a 5-s-lagged noisy detector (10% false negatives, 2% false positives) still recovered 50.8% ($-8.82$ veh-h/shift, $P_W = 8.5 \times 10^{-4}$). When 20% of disruption-window arterial departures (5.5% of shift departures) diverted onto Carrer de Rosselló, gating recovered 66.9% ($-6.49$ of $+9.70$ veh-h/shift, $P_W = 5.3 \times 10^{-5}$; $+31.12$ versus always metering).

### 3. Anti-拧巴 Cohesion, Symbol-Collision & Terminology Audit

#### A. Eight-Symbol Collision Table (High Priority — Fix Before Submission)

| Overloaded Symbol | Colliding Meanings in `v26.1` | Recommended Clean Disambiguation |
| --- | --- | --- |
| **$C$** | (1) False-positive cost in $B(p) = (G+C)p - C$ (Results §2); (2) Censored arm $C$ (Results §5, Table 1); (3) Signal cycle $C = 90$ s (Methods, SI §1); (4) Conformal set $\hat{C}_i$ (Methods) | Use **$\mathsf{C}$** (sans-serif) or **`Cens`** for the Censored arm, **$c_{\mathrm{FP}}$** (and $c_{\mathrm{cal}}$) for false-positive cost, **$T_{\mathrm{cyc}}$** for cycle length, and **$\hat{\mathcal{C}}_i$** for conformal prediction sets. |
| **$G$** | (1) True-positive gain in $B(p)$ (Results §2); (2) Gated arm $G$ (Results §5); (3) Total green $G_{\mathrm{tot}}$ (SI §1) | Use **$g_{\mathrm{TP}}$** (and $g_{\mathrm{cal}}$) for true-positive gain, **$\mathsf{G}$** for the Gated arm, and **$G_{\mathrm{tot}}$** only in SI §1. |
| **$B$** | (1) Net benefit $B(p), B_A$ (Results §2); (2) Cancel-only arm $B$ (Results §5) | Use **$\mathrm{NB}(p), \mathrm{NB}_A$** for net benefit and **$\mathsf{B}$** for the Cancel-only arm. |
| **$P$** | (1) Statistical $P$-value ($P, P_W$); (2) Unconditional probing arm $P$ ($G - P, P - C$) | Italic ***P*** strictly for $P$-values; sans-serif **$\mathsf{P}$** (and **$\mathsf{A}, \mathsf{B}, \mathsf{C}, \mathsf{G}, \mathsf{S}$**) for all policy arms! |
| **$\gamma$** | (1) Effective green ratio $\gamma \in (0,1)$ (Results §1); (2) ACI step size $\gamma = 0.01, 0.04$ (Methods, Alg. S2) | Keep **$\gamma$** for effective green ratio; use **$\eta$** for the ACI learning rate ($\eta = 0.01$ / $0.04$). |
| **$q$** | (1) Traffic flow $q_{\mathrm{in}}, q_{\mathrm{res}}, q_{\mathrm{cap}}$ (Results §1); (2) Conformal quantile $q$ (Methods); (3) Probing rate $q = 0.20$ (Results §4) | Keep **$q$** for traffic flow; use **$\pi_{\mathrm{probe}} = 0.20$** (or **$p_{\mathrm{probe}}$**) for probing rate and **$Q_\alpha$** for quantiles. |
| **$w$** | (1) Backward wave speed $w$ (Results §1); (2) IPW weight $w_i = 5$ (Results §5); (3) Hop weight $w_{\mathrm{hop}}$ (SI §1) | Keep **$w$** for backward wave speed; use **$\omega_i$** for IPW weights and **$\beta_{\mathrm{hop}}$** for hop weights. |
| **$L$** | (1) Link length $L$ (Results §1); (2) Lane counts `2L / 3L / 4L` (Results §3, Table 1) | Spell out `2-lane / 3-lane / 4-lane` in prose and Table 1; reserve **$L$** strictly for link length. |

#### B. Undefined Acronyms at First Use (Main Text)

Spell out on first appearance (or eliminate if used $< 3$ times):

- **Must spell out once in Main Text:** `FHWA` (Federal Highway Administration), `UDOT` (Utah Department of Transportation), `NGSIM` (Next Generation Simulation), `CTM` (Cell Transmission Model), `LTM` (Link Transmission Model), `OSM` (OpenStreetMap), `SUMO` (Simulation of Urban MObility), `AUROC` (area under the receiver operating characteristic curve), `PPV` (positive predictive value), `IPW` (inverse-probability weighting), `ACI` (adaptive conformal inference).
- **Eliminate from Main Text prose (use plain words):** `LOO` → `"leave-one-history-out"`, `OOS` → `"out-of-sample"`, `ECE` → spell out `"expected calibration error"` or keep in Table S2, `FPR`/`FNR` → `"false-positive / false-negative rate"`, `WCC` → `"weakly connected components"` (Fig. S1 caption), `DEV`/`CONF` → `"Development / Confirmation"` (Table S3).
- **Table 1:** Add footnote defining `BCN` (Barcelona), `SLC` (Salt Lake City), `OOS` (out-of-sample), `Ref.` (reference alerting).

#### C. Cross-Section Narrative Bridges (Eliminating the "Bolted-On" Feel)

Add a single **signpost sentence** opening Results §1–4 so the four empirical/simulation blocks read as one causal chain:

- **Start of Results §1:** *"To test whether queues physically outlast blockages and signal phases—the first precondition for post-window probing costs—we combine two-front kinematic bounds with five municipal archives."*
- **Start of Results §2:** *"Because real agencies observe those queues through coarse detectors rather than vehicle trajectories, we next evaluate how measurement grain shapes alert precision, conformal recall and break-even control thresholds."*
- **Start of Results §3:** *"Before testing online probing, we map three signalized corridors to establish where upstream metering genuinely outperforms fixed timing and movement-level pressure baselines."*
- **Start of Results §4:** *"Bringing kinematics, sensing and corridor control together in closed-loop shifts reveals why withholding protection becomes costly: most spillbacks are already physically observable before metering activates."*

#### D. Subtle Cross-Document Inconsistencies Found in `v26.1`

1. **Results §4 (`+5.6 pp paired mean`) vs Table S7 (`71.4% - 64.9% = 6.5 pp`):** Clarify as `"history-level paired mean (+5.6 pp; pooled difference +6.5 pp)"`.
2. **Abstract (`20%-diversion`) vs Results §5 / Methods (`20% of window-eligible arterial departures, 5.53% of shift departures`):** Align Abstract wording so it does not imply 20% of all corridor traffic diverts.
3. **Results §5 omits unseen `G - C = +6.67` ($P = 0.0078$):** Include alongside in-sample `G - C = +3.12` (spans zero) for strict two-way calibration.
4. **Results §5 uses undefined `C_cal` and `G_cal`:** Tie directly to the break-even cost/gain definitions in Results §2 (using $c_{\mathrm{cal}}$ and $g_{\mathrm{cal}}$ after disambiguating $C$ and $G$).

### 4. AI Cliché & Stylistic Sweep

The manuscript is **remarkably clean of standard LLM buzzwords**—zero instances of `delve`, `pivotal`, `tapestry`, `underscores`, `nuanced`, `paramount`, `holistic`, `seamlessly`, `leverage`, or `It is worth noting`. Good discipline!

Residual AI/systems-agent stylistic habits to polish:

1. **Parenthetical Matryoshka nesting:** e.g., `(95% CI +6.42 to +21.49; 20 histories)`, `(recovery 61.6% (Fieller 95% CI 39.1%–85.8%); vs always +52.99)` — nested parentheses `(... (...) ...)` appear 4 times in Results §5; eliminate all nested parentheses.
2. **Audit-defensive hedging stacks:** `"establishing persistent co-occurrence of queue carryover and non-resynchronizing signal-offset drift [9, 10] without separating causal shares"` appears verbatim in Results §5, Discussion §3, and Table S8b. State it cleanly once in Results §5 and once briefly in Evidence Scope; don't copy-paste the exact defensive phrase three times.
3. **Hyper-compressed noun stacks:** `"Pre-actuation-gated probing"`, `"disruption-window-eligible affected-arterial departures"`, `"single-target all-event negative coverage"`, `"5-s-lagged noisy sensing"`. Break 4-modifier stacks using prepositions (`"arterial departures during the disruption window"`, `"negative-class coverage across all events"`).

## Mandatory Convergence Block

- **Severity Summary:**
  - **`P0` (2 blocking submission-gate issues — zero new simulations required):**
    1. **Editorial readability & compression failure:** 25-number Abstract, hyper-dense parenthetical Results prose, unexplained internal `"Stage-1/Stage-2"` jargon, and code-agent QA boilerplate in Methods (`worker scripts`, `without raw scheduler start timestamps`, `63/63 reference parity`) risk *Nature Cities* desk rejection or immediate rewrite demand.
    2. **Three missing mechanistic explanations:** Manuscript reports without explaining (a) the $G - A = +39.92$ split into abstention loss ($C - A = +36.81$) vs residual probing ($+3.12$), (b) why Salt Lake City continuous-shift negative coverage drops ~20 pp below the 90% nominal target, and (c) the structural reason $G - B = 0.00$ across 100 histories (class-1 $\alpha_1$ updates not shifting an $\alpha_0$-bottlenecked `{1}` alert boundary).
  - **`P1` (7 important structural, notation & exposition improvements):**
    1. Resolve the **8-symbol collision table** (`C`, `G`, `B`, `P`, `L`, $\gamma$, $q$, $w$) and define all 11 essential acronyms at first use.
    2. Expand the Introduction (~275 words) to replace the 1-sentence citation dump and add 1-sentence narrative bridges opening Results §1–4.
    3. Explicitly discuss field actuation-latency realism, real-time queue sensing hardware, and absence of offset-resynchronization transition logic in the simulated controller.
    4. Align Abstract `"20%-diversion"` wording with the actual `"20% window-eligible (5.5% full-shift)"` diversion scope.
    5. Report unseen 0% residual cost `G - C = +6.67` ($P = 0.0078$) in Results §5 and clarify `"+5.6 pp history-level paired mean"` vs `6.5 pp` pooled difference in Results §4.
    6. Replace undefined `r in {0..3}` in Results §2 with plain language and briefly explain why Fieller recovery CIs can exceed 100%.
    7. Strip raw PRNG seed IDs, `.lean` filenames, `NA_zero_ctrl`, and archived pilot/parity rows from Main Captions, Methods, and SI Tables S1/S11.
  - **`P2` (5 minor polish items):**
    1. Spell out `"35.65%/34.37%"` (incidents vs controls) in Results §1 / Fig. 2d caption and `"3.24%/3.23%"` (issued vs observed empty sets) in Results §2.
    2. Explain why the denominator changes from `/5` to `/6` in Results §3 (bypass-diverted class) and standardize `-23.9%` to two decimals.
    3. Add a 6-word gloss for `(identical-prefix 24/37: +7.31)` in Results §4.
    4. Trim Figure 1 caption by ~25% and remove nested parentheses across Results §5.
    5. Define `BCN`/`SLC` in Table 1's footnote and expand telegraphic shorthand (`pre1–3/pre4/unr1–3/unr4`, `win.-elig.`) in SI Tables S8a/S10a.
- `new_direction_proposed`: `no`
- `disagreement_status`: `aligned`
- `goal_achieved`: `no`
- `verdict`: `minor_revision`
