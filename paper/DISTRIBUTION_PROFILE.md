# Target Venue Distribution Profile — *Nature Cities* (`tier_s`)

Calibrated from **Dual-Source Anchors**: 3 published *Nature Cities* benchmark articles (2024–2026) plus 5 fresh 2024–2026 sub-category literature anchors spanning arterial queue spillback/perimeter control, selective-label/interventional/delayed conformal prediction, and switchback carryover in urban mobility networks.

## 0. Multi-Anchor Reference Set
### Expert / Published *Nature Cities* Benchmarks
1. **Arora et al. (2026)**, *Urban congestion relief experiments through routing-app interventions*, *Nature Cities* **3**, 591–598 (`10.1038/s44284-026-00443-x`) — Gold standard for clear urban-governance framing, concise mechanism-to-policy narrative, crisp visual hierarchy, and honest magnitude reporting (~2% bottleneck speed gain, ~0.69% travel-time reduction across 10 US cities).
2. **Wang et al. (2024)**, *Global urban geography / fragmentation and traffic efficiency*, *Nature Cities* (`10.1038/s44284-024-00118-5`) — Gold standard for cross-city metric consistency, global contextual framing, and clean multi-scale Figure 1.
3. **Fang et al. (2026)**, *Cascading urban flood transport losses across 306 cities*, *Nature Cities* (`10.1038/s44284-025-00372-1`) — Gold standard for separating direct local shocks from indirect/spillover network losses and translating complex multi-stage models into actionable urban risk insights.

### Fresh 2024–2026 Sub-Category Literature Anchors (Web-Grounded)
4. **Arterial Queue Spillback & Perimeter Control (2025–2026)**: Dynamic cluster/perimeter gating, generalized multi-hop downstream pressure, and connected-vehicle/kinematic queue-tail tracking for mitigating "de facto red" spillbacks on signalized arterials. *Expectation*: Clear physical link to kinematic wave theory and explicit accounting for cross-street / boundary transfer effects.
5. **Conformal Prediction under Selective Labels & Counterfactuals (2024–2026)**: Conformal labeling / FDR control under selective observation, privileged/reweighted corrupted labels, and causal/counterfactual conformal sets (`conformalCf`, counterfactually fair CP). *Expectation*: Crystal-clear separation of target estimands ($Y(\bar{0})$, fixed-holdout $\pi_0$, live continuation $\pi_{>i}$) and why exchangeability fails under interventional feedback.
6. **Delayed Feedback in Online Conformal Inference (2024–2026)**: Interleaved-sequence analysis of $\tau$-delayed ACI (delay-to-memory ratio $r=\tau/L$) and capacity-aware online conformal risk control (CA-OCRC) using randomized tracking + IPW. *Expectation*: Distinguish statistical delay from *physical control-coupled* censoring and state exact finite-sample vs single-step assumptions.
7. **Switchback Experiments & Carryover Bias in Urban Mobility (2024–2026)**: Markovian carryover degrading convergence from $T^{-1/2}$ to $T^{-1/3}$, burn-in spacing, Poisson switchbacks, and lag-misspecification tests for spatiotemporal network interference. *Expectation*: Connect signal probing cleanly to the broader urban-experimentation carryover literature while highlighting physical cohort/phase-offset persistence.
8. **Nature Cities Empirical Urban Mobility & Resilience (2025–2026)**: Empirical multi-city infrastructure/mobility risk studies (e.g., heat-related traffic mortality across 272 cities; mobility network equity) emphasizing transparent data scope, uncluttered main prose, and direct relevance to urban agencies.

---

## 1. Structural Backbone & Page/Word Budget (*Nature Cities* Article)
- **Title**: $\le 75$ characters (no punctuation fluff, active substantive noun phrase). Current: `Avoidable costs of probing for urban queue spillback` (52 chars).
- **Abstract**: Strictly $\le 150$ words (unreferenced, self-contained, Farquhar 5-part arc, **only 2–4 memorable headline anchor numbers** rather than dense statistical lists).
- **Main Text (Intro + Results + Discussion)**: Target **2,800–3,200 words** (upper journal guideline ~3,500 words).
  - **Opening / Introduction (~200–300 words, 3 crisp paragraphs)**: Unforgettable real-world hook → concrete scientific & operational gap → structured preview of framework and headline discovery (no subheading "Introduction" in Nature style).
  - **Results (~2,000–2,400 words, 4–5 thematic subsections)**: Progressive mechanism arc (**Q1** propagation & 5 field archives → **Q2** observation grain, conformal recall & break-even → **Q3a** corridor geometry & pressure → **Q2→Q3** pre-actuation observability & 3-world coverage → **Q3b** avoidable probing costs, cancel-only isolation & unseen 40-history transfer).
  - **Discussion (~350–450 words, 3 concise subsections)**: Mechanism & boundary synthesis → actionable 4-step evaluation rule for urban signal agencies → crisp, non-defensive Evidence Scope.
- **Display Items**: **6 Figures + 1 compact Headline Table** (total 7; *Nature Cities* standard ceiling is 6–8). **Figure 1** MUST function as a visual executive summary readable at a glance by an editor.
- **Methods**: Concise, complete, reproducible (1,200–1,600 words), moving heavy tables/proofs/algorithms to curated SI.
- **Supplementary Information**: **Compact, editor-friendly (12–18 pages)** led by a Page-1 Executive Evidence Dossier mapping claims → numbers → main display items → SI tables/algorithms → Source Data CSVs.
- **References**: ~45–55 sequential numbered citations, uniformly verified (DOIs/official URLs).

---

## 2. Common-Support Gap Checklist (High-Priority Checks for `v26.0`)
1. **Abstract & Prose Number-Density Fatigue (Human WHY vs AI HOW)**: Does `v26.0` cram too many inline numbers, parenthetical CIs, p-values, and slashes into Abstract and Results paragraphs compared to Arora et al. (2026) / Fang et al. (2026)? Can prose flow more smoothly by letting Table 1 and Figures carry secondary statistics?
2. **Conceptual Hook vs Technical Compression**: Does the 218-word Introduction give broad *Nature Cities* editors enough conceptual breathing room to grasp *why* selective censoring in traffic control matters to cities globally (not just signal engineers)?
3. **Narrative Bridge Across the 5 Field Archives and SUMO Mechanism**: Do Sections 1–3 (`Propagation kinematics`, `Observation grain`, `Corridor geometry`) seamlessly funnel into Sections 4–5 (`Pre-actuation observability`, `Avoidable probing costs`), or do early sections still feel slightly encyclopedic/dense?
4. **Terminology Uniformity & Acronym Load**: Are all acronyms (`UDOT`, `NGSIM`, `CTM`, `LTM`, `OSM`, `PPV`, `ECE`, `LOO`, `IPW`, `ACI`, `OOS`, `SLC`, `BCN`) defined at first use and kept minimal? Are `BCN`/`SLC` abbreviations appropriate in prose vs full city names?
5. **Visual Polish & Typography**: Are all 6 main figures + Fig. S1 publication-clean at 100% zoom (readable labels $\ge 6$ pt, uncluttered panels, zero overlapping text, clear colorblind-safe hierarchy)?
6. **Citation & Literature Positioning**: Do all 50 citations verify cleanly across DBLP/CrossRef/arXiv with exact titles/years/authors/DOIs, and is our positioning relative to 2024–2026 switchback carryover, dual control, and delayed/selective conformal prediction crisp and accurate?

---

## 3. OOD Forbidden Zone (Immediate Elimination Rules)
*Litmus test: Would Arora et al. (2026), Wang et al. (2024), or Fang et al. (2026) ever print this in a Nature Cities manuscript?*
- **FORBIDDEN**: Internal code/milestone nicknames (`v10..v26`, `S01..S10`, `R01..R09`, `Tier-2`, `Stage-1/Stage-2` if unexplained, `M-Core/S-Core`, `SA_WH`, `batch_001`, `p10b`).
- **FORBIDDEN**: Script filenames (`.py`), JSON keys, SHA-256 hex strings, or git commits in main-text prose (even "SHA-256 pre-registered" in Fig. 1b should read naturally as "pre-registered" unless in Methods/SI!).
- **FORBIDDEN**: Defensive audit-report boilerplate ("honest scope boundary", "without overclaiming", "reconciled to $6.25\times 10^{-10}$", "zero violations", "exact 63/63 parity" stacked inside main Results prose — move numerical QA tolerances cleanly to Methods/SI!).
- **FORBIDDEN**: Raw shorthand slashes or compressed telegraphic notation in main prose (`17/2/1`, `pre1–3/pre4/unr1–3/unr4`, `37/44` without units on first mention, `pos./neg.`, `BCN`/`SLC` in running prose instead of Barcelona / Salt Lake City).
- **FORBIDDEN**: Meta-revision confessions ("after fixing the 1-step lag", "replaces earlier definition"). State the correct physical model directly! (Wait: check whether "1-step-fixed Newell LTM" in `v26.0` reads like a meta-revision scar — YES! That is a classic Code-Agent/Revision Scar to flag in Pass 1!)

---

## 4. Canonical Terminology & Style Notes
- **Style**: Crisp, active-voice Nature Portfolio prose; Gopen & Swan stress-position clarity; zero AI clichés (`delve`, `pivotal`, `tapestry`, `underscores`, `nuanced`, `paramount`, `holistic`, `seamlessly`, `leverage`, `It is worth noting`).
- **Two-Way Calibration**: State evidence-backed findings directly without stacked hedges; report unfavorable/null/strong-baseline numbers plainly (`G - A = +39.92`, Salt Lake City guard saturation, Paris stop) without apologetic narration.
- **Unicode Math & Typography**: Proper en-dashes (`–`), Unicode minus (`−`) or LaTeX math minus (`$-$`), never ASCII hyphens for negative signs; consistent units (`veh-h per shift` or `veh-h/shift`, `m s$^{-1}$`, `veh h$^{-1}$`).
