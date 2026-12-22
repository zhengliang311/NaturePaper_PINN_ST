# Origin Genesis — First-Principles Sparks & Intellectual Lineage

Distilled from the earliest project design documents, decision logs, and multi-round human–AI review dialogues so the manuscript retains its authentic scientific soul rather than degrading into patch-log bookkeeping.

## 1. Guiding First-Principles Sparks (with Provenance)

1. **The Three-Boundary Triad (`local_doc`: `极端扰动下城市路网级联_机制-物理智能测量双核心科学研究方案_v2.2.md`, Oct 2026; `README.md`)**
   - *Core intuition*: A localized urban road blockage cannot be understood in three isolated silos (physics vs ML prediction vs signal control). The governing question connects **Q1 Propagation Boundary** (when finite storage + signal switching carry a queue across an upstream junction, even after reopening), **Q2 Information Boundary** (what is strictly identifiable from real-time observable measurements at decision time), and **Q3 Intervention Boundary** (whether lawful signal reallocation genuinely lowers *full attempted demand* delay without silently exporting harm to cross-streets).
   - *Discipline born at genesis*: Refusing to treat PINNs or complex controllers as pre-ordained winners (`DEC-002`: "PINN不必胜出"), and requiring full-demand conservation (including unentered and unfinished trips) plus per-approach harm accounting (`DEC-003`, `DEC-011`).

2. **From "Learning Algorithm Beats Baseline" to "The Hidden Cost of Learning Itself" (`antigravity_chat` + `chatgpt_web`, v10–v14)**
   - *Co-created conceptual leap*: In real urban control, withholding protection to observe counterfactual unmetered spillback ("probing") is NOT a free statistical experiment. Even when a probe looks innocuous inside the short label-observation window, the delay accrues *after* the monitor stops watching—turning a data-collection choice into an intertemporal and cross-approach burden transfer.

3. **Clock Decoupling: Knowability Time vs Accrual Time vs Spatial Incidence (`antigravity_chat` + `chatgpt_web`, v19–v23)**
   - *Co-created conceptual leap*: Short-horizon evaluations conflate three physically distinct clocks: (a) when an outcome becomes physically knowable (pre-actuation threshold crossing during $(t_0+60, t_0+70]$ s), (b) when the observation window closes ($t_2$), and (c) when downstream cohorts and cross-streets actually pay the delay ($t_{\mathrm{dep}} > t_2$, alongside non-resynchronizing signal phase offsets).

4. **From Diagnosis to Mechanism Isolation & Operational Boundary (`antigravity_chat` + `chatgpt_web`, v24–v25)**
   - *Co-created conceptual leap*: Discovering that 37/44 Barcelona probes were already knowable before metering enablement turned an observational critique into a falsifiable closed-loop mechanism: **pre-actuation-gated probing** ($G$) plus the **cancel-only intermediate arm** ($B$) mathematically and empirically separates physical probe removal ($B-P$) from online feedback reweighting ($G-B = 0.00$), while Salt Lake City reveals the structural boundary where **lagged upstream storage guards saturate** so gating cannot alter executed green time.

5. **Nature-Grade Editorial Clarity Over Lab-Notebook Exhaustiveness (`antigravity_chat`, v26)**
   - *User-driven synthesis spark*: Reframing the entire paper around a single executive visual entry point (a bespoke 3-tier Nature Portfolio Figure 1) and a curated 13-page Supplementary Information led by an Executive Evidence Dossier, eliminating developmental excavation while keeping every raw vector auditable in Source Data.

## 2. Explicit Boundary Separation (Intuition vs Verified Claims)
- **Conceptual intuition / framing**: Adaptive urban control faces a generalizable tension between information acquisition, clock decoupling, and distributional equity across approaches and cohorts.
- **Empirically & formally verified scope**:
  - Link-level triangular-FD kinematic bounds & single-step conditional IPW unbiasedness (30 Lean 4 algebraic checks).
  - Observational propagation components & retrospective detection across 5 real-city archives (NGSIM Peachtree/Lankershim, UDOT Signal 7181, California 5-min loops, Paris 1-h loops, Austin 15-min Bluetooth) + 40-city OSM geometric context.
  - Common-seed SUMO counterfactuals on 3 mapped corridors, including SHA-256 pre-registered cancel-only isolation (60 histories) and unseen 40-history out-of-sample transfer (new traffic, 5-s noisy sensing, 20% real-OSM diversion).
  - **Explicit non-claims**: Not a field signal-intervention trial; not a claim that gated probing beats always-metering ($G - A > 0$ in Barcelona); not a causal separation of signal-offset drift vs queue carryover (established strictly as 43/44 co-occurrence).
