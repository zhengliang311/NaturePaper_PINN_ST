# Paper 1 `83d3248`（`v23.0`）→ `v24.0` 完整推进、修改、决定性机制验证与前后复现对比可追溯报告（2026-12-19 归档）

- **报告生成时间**：`2026-12-19 16:30:00 +0800`
- **审阅基线版本（`v23.0` 本地锚点）**：
  - **`83d3248`**（`83d3248989cdf1cc8b1309ba9939fca964b80f09`，`2026-12-18 19:27:15 +0800`，`feat(paper1-v23.0): zero-new-sim pre-submission closure (Q01-Q12, pre-actuation 37/44 & 176/208=84.6% observability vs probing delay, deterministic zero-ref_p Wilcoxon & Paris 69 exact 16/20/5 overlap + clean SI, CA dual windows & rank 92/91 + singleton {1} recall 40.22%/36.94% + prod tests, BCN departure cohort +7.00 [+1.86,+12.15] & slot-4 dual numerators 8/12 & 7/12, Yang retraction + Table 1 fix + Natural Earth 1:110M, Fig1a timeline/Fig5b/Fig6 >=6.10pt zero bbox overlap, 50/50 refs 38 DOI+12 URL incl. van Geloven 2020, blind audit PASS 8/8, Lean 29/29, pytest 141/141, offline 15/15+7/7+2/2 receipt, TOTAL_ERRORS=0)`）
  - 分支：`codex/v2.2-t1-integrated-v8`（**严格本地 commit，从未执行 `git push`**）
- **触发独立审阅来源**：GPT-6.3 Astra 对 `83d3248` 的 23 节独立系统评审与修订方案（Markdown：[`paper1_v23_independent_review_and_revision_plan_20261219.md`](paper1_v23_independent_review_and_revision_plan_20261219.md)，`sha256:4e6683a1c4cff90d`，`47,638 B`；23 页 PDF：[`paper1_v23_independent_review_and_revision_plan_20261219.pdf`](../../output/pdf/paper1_v23_independent_review_and_revision_plan_20261219.pdf)，`sha256:11e188e350858130`，`731,226 B`；四维评分 **`8.5 / 8.5 / 8.0 / 8.0 = 8.25/10`**；总体裁定：“v23 有真实可信的科学进步，建议优先解决决定性问题：37 次在动作生效前已经可以确定结果的探测，究竟贡献了多少不必要的后续交通代价？并同步修正物理模型时标、统计检验及稿件表述。”）
- **本轮执行方案**：[`first_paper_v24_decisive_mechanism_and_revision_plan_2026-12-19.md`](../first_paper_v24_decisive_mechanism_and_revision_plan_2026-12-19.md)（`sha256:5b1242cc75cf31c1`，`15,230 B`，完整闭环 **`R01–R09`**；包含零仿真只读核验与两项严格有界、由 `scheduleurm` 派发至校内 HPC `node004`/`node005` 执行的决定性机制验证试验，非无差别扩城或扩算例）
- **历史保全声明**：经 `git diff --name-only 83d3248` 与复跑 [`verify_v23_scientific_integrity.py`](../../scripts/paper_v23/verify_v23_scientific_integrity.py) 核实，全部既有 `v10–v23` 主文、SI、图件、Source Data、脚本、历史方案以及 [`formal_proofs/CascadeWaveTheorems.lean`](../../formal_proofs/CascadeWaveTheorems.lean)（`29` 条声明）**零改动原样保留**，`v23.0` 仍保持 **`TOTAL_ERRORS=0`**。
- **有界核验门禁与独立冷盲审范围声明**：[`verify_v24_scientific_integrity.py`](../../scripts/paper_v24/verify_v24_scientific_integrity.py) 返回 **`TOTAL_ERRORS=0`** 仅代表脚本内置的有界内部技术一致性断言全部通过（Lean 4 `30/30` [`29` 基线 + `1` 新增单步条件 IPW 无偏性 Proposition 30] 零告警/零 `sorry`/零自定义公理、pytest `151/151` [`v10..v24` 全套]、Title/Abstract/MainProse 双口径字数与格式上限、`50/50` 顺排参考文献 [`37` DOI + `13` 官方非 DOI URL，零 Axis A/B 矛盾]、禁用行话与回归正则、`6,042` 项 Source Data 逐点校验、全部 `7` 幅图件 PyMuPDF 零文字框重叠、`Fig6` 嵌入 PDF 非下标字号 `>= 6.25 pt`、SI 第 35 页实嵌矢量 Fig. S1 `drawings=484`、双 PDF 零右溢且零稀疏内页），并叠加独立只读冷盲审子代理（`0c15a5e4-56a7-410f-92a8-ffd6aec90b85`）首轮精准拦截 6 项阻断缺陷与 5 项细节打磨、全部闭环后二次冷复验裁定 **`PASS (8/8)`**；**不等同于外部独立同行评审、50 篇文献逐句全文核验，或真实城市走廊现场闭环信号控制试验**。

---

## 一、总览与推进动因：`83d3248`（`v23.0`）→ `v24.0`

### 1.1 完整本地 Git 演化链（严格本地提交，从未执行 `git push`）

| 提交哈希 | 本地提交时间（+08:00） | 里程碑 | 核心演化摘要 |
| :--- | :--- | :--- | :--- |
| `ee28e29` | `2026-12-05 12:06:32` | v8.0 科学闭环 | 关闭 `F01–F24`、巴塞罗那零调参迁移与 H2→H3 共形耦合 |
| `40b2cf1` / `3c0960c` | `2026-12-05 15:04–17:04` | v9.0 定稿与归档 | 全球 40 城 OSM 形态学图谱 + 1,000 次动态多事件 SUMO |
| `8f1f564` / `1111b6a` / `a6dd1eb` | `2026-12-05–06` | v10.0 / v10.1 | 同钟在线回放、转向级压力基准、IPW 探测与官方 BCN 2024 线圈（`8,540` 次） |
| `145d5a1` / `5ef0e93` | `2026-12-06 21:11–22:05` | v11.0 交付与归档 | `R01–R30` 修订、Lean `22/22`、BCN 2×2 单因素析因（`11,212` 次） |
| `daa9ec9` / `4012f55` / `2b6122d` | `2026-12-07–08` | v12.0 事前锁定与交付 | `V12-C1a/C1b` 连通队列端点与连续 90-min 班次（`13,992` 次主试验） |
| `ff5e27b` / `830e15f` / `a2bcf07` | `2026-12-08 12:09–16:44` | v13.0 精确因果收口 | `t=0` 同前缀重放门禁、三纯世界无混合覆盖与 `5,400 s` Shapley 分解 |
| `e7096e2` / `e2cb2f3` / `22f859d` / `fa8f649` | `2026-12-08–09` | v14.0 同账本精修 | 撤回 92.7% 标签；`V14-C1` 严格同口径 $J(h)$ 分时与空间队列分解；6 主图 + 2 表 |
| `f113386` / `6883caf` / `88b2b35` / `063dc69` | `2026-12-10 10:46–12:02` | v15.0 定点收口 | `V15-C2` 排除巴黎死端 + 路口内链敏感性、9 行 `Table S7b`、精确符号翻转 $P$、Lean `28/28`、`61/61` 单测 |
| `fa2274c` | `2026-12-10 16:58:27` | v16.0 投稿就绪收口 | `H01–H12`、Lean `29/29`、`71/71` 单测、Farey(16) `Table S15`、SI Fig. S1 实嵌、`algorithm2e` S1/S2、独立盲读验收 |
| `15e6a0d` | `2026-12-11 16:09:02` | v17.0 最终口径对齐 | `J01–J10`、NGSIM 双时钟分离、加州变窗 $2\Delta$、撤限流与观测解耦、恢复后保持期、`Huang 2016` 与 `52/52` 文献、`81/81` 单测 |
| `0cf75ee` | `2026-12-13 11:49:09` | v18.0 科学口径对齐 | `K01–K10`、BCN Fig. 4b 七臂分离、加州报警率/PPV/表 1 拆行与精确 `2.91` 楔区比、生产级 20-s 尾随均值检测器、`Heydecker 2004`、`91/91` 单测 |
| `0e05bcb` | `2026-12-14 11:36:09` | v19.0 零新仿真修订 | `L01–L12`、单对照核心发现重构、Fig. 1b/1c/2a/4a 与 Table S5 四象限纠偏、1-s 绿时执行映射与生产直测、`Noaeen/Han/Wei` 与 `50/50` 文献、`101/101` 单测 |
| `5dc1e45` | `2026-12-15 10:26:50` | v20.0 巴黎重算与机制重构 | `M01–M14`、巴黎 Rue Danton 800 次有界修正重算（360 s 8/8 严格为正）、时间×方向单次探测机制重构、4 类精确求和 `+13.96` 与统一 `+50.76`、`Haidar-Wehbe 2025`、`111/111` 单测、`5,532` 项 Source Data |
| `da97361` | `2026-12-16 14:37:29` | v21.0 零新仿真精准定稿 | `N01–N12`、20 历史配对时间×方向交互 $I = +3.66\ [+0.77, +6.56]$ 与末槽 4 vs 1–3 槽拆分、主表 1 巴黎/BCN 0% 同旁路纠偏与 7 展示项精简、巴黎 `40/40 + 200/200` 严格 `0.0` 全等与 69 条派发、Fig. 6 `>= 6.01 pt`、`Keyvan-Ekbatani 2021 / Jia 2023`、`121/121` 单测、`5,760` 项 Source Data |
| `b9a0acd` | `2026-12-17 09:15:42` | v22.0 零新仿真精准定稿 | `P01–P12`、5 处精确未舍入 Wilcoxon/Holm $P$ 值与 `S391` 修复、1 s 主端点 vs 5 s 敏感性与动作前 `(t_0+60, t_0+70]` 命中披露、加州同信息 2×2 共形对照与 NGSIM 10-s PPV、末槽配对检验 `+0.64 [-0.12, +1.40]` 与缺失不误零、`Wen 2025 / Yang 2026`、`131/131` 单测、`5,808` 项 Source Data |
| **`83d3248`** | **`2026-12-18 19:27:15`** | **v23.0 零新仿真定稿（本轮基线）** | `Q01–Q12`、动作前可观测性与探测延误分离（`37/44` 与 `176/208 = 84.6%`）、确定性零 `ref_p` Wilcoxon 与巴黎 69 条精确 `16/20/5` 重叠、加州双窗与秩 92/91 及明确 `{1}` 召回 `40.22% / 36.94%`、`van Geloven 2020`、`141/141` 单测、`5,890` 项 Source Data |
| **本轮 `v24.0` 本地提交** | **`2026-12-19`** | **v24.0 决定性机制深化与闭环动作前门控条件探测定稿** | 闭环 Astra `v23` 全部 23 节审阅意见（**`R01–R09`**）+ 独立冷盲审两轮复验（**`PASS 8/8`**）：(1) 逐探测精确连接证实巴塞罗那 **`37` 次动作前探测贡献 `+7.37 [+2.19, +12.56]`（`64.8%`, `P_W = 0.0028`，含 `12/12` 末槽 4）**、**`7` 次未决探测 `+4.00 [-0.63, +8.62]` 但单次高 `2.87×`**，盐湖城 20% `8/8` 动作前探测精确 `0.000`；(2) 巴塞罗那 74 次精确同源复现证明 `+7.0027` 晚出发批次拆分为 **受损主干道 `+4.0783`（`58.2%`, 晚批次 `+191/+958`）+ 关键横街 `+1.5970`（`22.8%`）+ 上游横街 `+1.3264`（`18.9%`）**，且 **`43/44` 探测伴随持续性窗后信号相位失同步漂移（中位数 `19.0 s`）**；(3) 60/60 历史闭环门控（`480` 新班次 + `1,176` 三世界分支，`6/6` `v12` 误差 `0.0`，Lean 4 **Proposition 30** 单步条件 IPW 无偏性）证实巴塞罗那取消 `36` 次冗余探测净省 **`-10.84 [-16.64, -5.05]`（挽回 `77.7%`，`P_W = 1.07 × 10^{-4}`）**、相对删失缩至 `+3.12 [-2.19, +8.43]` 跨零，而上游护栏饱和的盐湖城 0%/20% 呈不精确或精确零变化（`-29.40` [`2/20` 非零] / **`0.00`** [`0/20` 非零]）并保持 $\pi_0$ 阴性覆盖（`68.9% / 71.4%`）；(4) 修复 UDOT Newell LTM 1-step 时标（`0.4853 / 0.5665`，**CTM 双口径第一 `0.4484 / 0.5662`**，全 `5,471` 周期 $R$ vs $\Psi$ 零分歧）、加州 29 缺测严格不交紧界（`39.47%–40.46%` vs `36.19%–37.09%`，`+2.38 pp`）、Peachtree `90` 绿/黄 vs `100` 红、`Table S9` 44/44 实时重算、`Table S17b` 全 4/5/6 类及统一 4 类 Bonferroni 同时区间；`50/50` 文献（`37 DOI + 13 URL`）引入 **`Liu & Chang (2011)`** 与 **`Hu & Wager (2022)`**；Lean `30/30`、`pytest 151/151`、`6,042` 项 Source Data、全 7 图 PyMuPDF 0 重叠、`Fig6 >= 6.25 pt`、MS `14 pp`（`3,428 w / ws 3,470 <= 3,500`）/ SI `37 pp`、离线重算 `15/15 + 7/7 + 2/2`、`TOTAL_ERRORS=0` |

### 1.2 推进动因与逐项源码/数据核实（为什么在 `v23` 之后推进本轮 `v24.0`？）

GPT-6.3 Astra 对 `83d3248`（`v23.0`）的 23 节独立评审认为 `v23` 具备可信科学进步且未发现故意造假或作弊证据，同时指出了将稿件从“仅揭示延迟代价现象”提升为“**可操作机制闭环**”的 **3 个决定性机制缺口 + 4 项硬性技术纠偏**，经逐行核对原始代码与归档数据后 **100% 证实**：

1. **决定性缺口 1：37 次动作前已定结果的探测究竟贡献多少后续延误？（Astra §§07, 19–20）**：`v23` 仅报告了计数 `37/44`，未能回答这些冗余探测到底占 `+11.37` 单探测增耗的多大比例。跨档案逐探测连接证实：巴塞罗那 `37` 次动作前探测恰好贡献 **`+7.37 [+2.19, +12.56]`（`64.8%`）**（含全部 `12/12` 末槽 4 探测），而仅剩的 `7` 次真未决探测单次平均代价高达 `2.87×`（`+45.68` vs `+15.94`）；盐湖城 20% 的 `8/8` 动作前探测代价精确为 `0.000`。
2. **决定性缺口 2：窗后晚出发批次 `+7.00` 究竟由哪些方向承担？窗后代价是否纯属队列物理延续？（Astra §§08, 19）**：`v23` 中 `+7.00` 是全方向合计，不能直接归因给主干道晚出发者，且引用了跨对照占比 `50.2%`。通过 74 次精确同源重放逐车对齐并记录 1 s 绿启相位，不仅把 `+7.0027` 精确拆成 **受损主干道 `+4.0783`（`58.2%`）+ 关键横街 `+1.5970`（`22.8%`）+ 上游横街 `+1.3264`（`18.9%`）**，更意外揭示了 **`43/44` 非零代价探测均伴随持续性窗后信号相位失同步漂移（中位数 `19.0 s` / 90 s 周期）**——补齐了长期遗漏的信号协调物理机制。
3. **决定性缺口 3：在闭环中取消已确认的动作前探测能否真正挽回延误、适用边界在哪里？（Astra §§19–21）**：如果仅在事后分解声称 `64.8%` 属于可避免代价，审稿人会质疑闭环重耦合后是否依然成立。在全部 `60/60` 独立历史上完成闭环动作前门控条件探测（配 Lean 4 Proposition 30 单步无偏性）后，结果清晰划定适用边界：**具限流余量的巴塞罗那 0%（仅 `3/36` 护栏饱和）净省 `-10.84 [-16.64, -5.05]`（挽回 `77.7%`）**，而**上游护栏已饱和的盐湖城 0%/20%（`5/7` 与 `7/8` 护栏饱和）呈不精确或精确零变化（`-29.40` / `0.00`）**，且无探测动作前感知对照在全部 60 历史精确 `0.00`，100% 锁定因果归因。
4. **四项硬性物理、信息与统计纠偏（Astra §§06, 09–14）**：(i) UDOT Newell LTM 原代码发流读取 `t - tau_ff` 而停线库存读取 `t + 1 - tau_ff` 导致 1-step 时标错位（案例 1 自由流脉冲虚增 `0.50` 辆），修正后 **Godunov CTM 在停线区与全段均排名第一**，且全 `5,471` 周期验证 $R$ 与 $\Psi$ 零分歧；(ii) 加州 29 缺测下固定预测集遍历 $2^{29}$ 补全，给出静态分层与延迟分层严格不交的 `{1}` 召回率紧界（`39.47%–40.46%` vs `36.19%–37.09%`）及双口径空集率、无掩码 `0.0` 编码；(iii) Peachtree Int5 NB 12:45–13:00 原文本写反红绿帧数，修正为 **`90` 绿/黄帧 vs `100` 红帧 / `190` 总帧 / `25` 车**；(iv) 校内 HPC 恢复在线后，对 `Table S9` 全部 44/44 格实时确定性重算（零承继，修正 `min n_eff = 194/195`）并补全 `Table S17b` 全 4/5/6 类对照与 `downstream_cross` 并列渐近正态检验。
5. **独立只读冷盲审（`0c15a5e4-56a7-410f-92a8-ffd6aec90b85`）首轮精准拦截**：初版 `v24` 通过技术门禁后，盲审进一步揪出 6 项阻断缺陷（`Fig. 5b` 标注框残留 `BCN Path C:` 与源数据字典 `Path A/B/C`/`V24-2`、`Source_Data_Fig6.csv` `6b_path_a_offset`；主文/SI 晚出发段落混入全批次 `+163/+985` 而非晚批次 `+191/+958`；`Fig. 6d`/主文与 `Table S17b` 同时区间方法未统一及旧 `P_W=1.0000`；`Fig. 6a` 盐湖城图例压误差棒及 `Fig. 6c` 缺 2 根新臂误差棒；`6a_cond_probing` 探测元数据串臂；`Table S18b` `101/152` 二次舍入 `66.5%`）及 5 项打磨项，全部源头修复重编后二次冷复验裁定 **`PASS (8/8)`**。

---

## 二、`R01–R09` 逐项推进记录、具体修改、科学依据与核验证据

### 2.01 `R01`：零仿真只读物理、信息、统计与逐探测归因全口径纠偏

- **核心脚本与输出**：[`scripts/paper_v24/extract_v24_zero_sim_and_udot_audits.py`](../../scripts/paper_v24/extract_v24_zero_sim_and_udot_audits.py) → [`artifacts/remote_evidence/v24_closure_20261219/v24_zero_sim_and_udot_audit.json`](../../artifacts/remote_evidence/v24_closure_20261219/v24_zero_sim_and_udot_audit.json)（`135,025 B`）。
- **具体修改与科学依据**：
  1. **UDOT 1-step Newell LTM 时标修正与全 5,471 周期 $R$ vs $\Psi$ 核验**：在 `gpu2` 原始 May 2018 ATSPM 生产管线上将 Newell LTM 边界读取统一为 `N_dn[max(0, t+1-tau_bw)]` / `N_up[max(0, t+1-tau_ff)]`，通过 3 个解析验证算例（案例 1 自由流 `0.5` 辆脉冲峰值由 `0.50 -> 0.00`；案例 2 饱和放行残留 `+0.40 -> 0.00`；案例 3 反向波释放提前 1 步入流），并导出完整修正前后 May 1–18 (`DEV`) / May 21–31 (`CONF`) 匹配 CTM 入流 RMSE（`Table S6b`）：修正后 Newell LTM 为 **`0.4853`**（停线区，`-26.2%`, $r = 0.6018$）/ **`0.5665`**（全段），**Godunov CTM 在停线区（`0.4484`, `-31.8%`, $r = 0.6341$）与全段（`0.5662`）均居首位**（同时保留未修正 1-step 滞后参考行 `0.4590 / 0.5598` 供溯源对照）；复刻生产脚本逐周期逻辑遍历全部 **5,471** 个工作日傍晚周期，验证 $R = \Phi/(1-s/w)$ 与 $\Psi = \Phi+s/w$ 在名义配置（`0` 楔形）和南向 2 车道敏感性（`691` 楔形 / `4,776` 亚临界 / `4` 超临界）上均保持 **0 精确分歧、0 四位舍入分歧**。
  2. **加州 29 缺测严格 $2^{29}$ 紧界与 Peachtree 相位纠正**：固定 2024-11 预测集，在全部 $2^{29}$ 种缺测补全上以精确闭式 `[T/(1248+29-h), (T+h)/(1248+h)]` 核定 `{1}` 单元素报警召回率紧界：静态分层（$h=5$）为 **`39.47%–40.46%`**（`502/1,272`–`507/1,253`），延迟分层（$h=3$）为 **`36.19%–37.09%`**（`461/1,274`–`464/1,251`），**任意补全下严格不交高出 `+2.38 pp`**；并列披露延迟不分层空集率 **`3.24%`**（全发布）/ **`3.23%`**（可观测）与无独立缺失掩码的 `0.0` 编码；核查归档 JSON 修正 Peachtree Int5 NB 12:45–13:00 为 **`90` 绿/黄帧 vs `100` 红帧 / `190` 总帧 / `25` 车**（相位映射诊断，非闯红灯）。
  3. **逐探测精确归因与未决受控报警双向翻转（`Table S16f`）**：直接关联 `v12` 逐事件动作前命中与 `v14` 逐探测单扰动增量，精确得到巴塞罗那 44 次探测的 2×2 分布（`25` 1–3 槽动作前、`12` 末槽 4 动作前、`7` 1–3 槽未决、`0` 末槽 4 未决）：**`37` 次动作前探测贡献 `+7.37 [+2.19, +12.56]`（`64.8%`, `P_W = 0.0028`）**（同前缀 24 次探测 `+7.31`），**`7` 次未决探测贡献 `+4.00 [-0.63, +8.62]`（`35.2%`）但单次均值高 `2.87×`（`+45.68` vs `+15.94`）**；配对窗后晚减早出发批次差 `+4.15 [-0.68, +8.98]`（`P_W = 0.0401`）；盐湖城 20% 全部 **`8/8`** 动作前探测均在 `+1 s` 命中且单探测代价精确 **`0.0000`**；并完整导出三层 `metered` 未决报警的 `0->0 / 0->1 / 1->0 / 1->1` 双向翻转表。
  4. **`Table S9` 44/44 实时确定性重算与 `Table S17b` 全 4/5/6 类对照**：从 `zndx` 原始 `results_r3_c1/r3_c3` 逐事件对向量实时确定性重算全部 **44/44** 格（零旧值承继，修正 `b20 Dir. Always downstream_cross` `n_eff = 194`、`b20 FixedHold Always` `n_eff = 195` 及并列格渐近正态标注）；补全 `Table S17b` 全 4/5/6 类对照（含盐湖城 20% `main_opposing +40.71` 与 `bypass_diverted +1.79`，并修复巴塞罗那 `downstream_cross` 并列格为 `asymptotic normal`, `P_W = 0.9679`）。
- **核验证据**：[`tests/test_v24_scientific_contracts.py`](../../tests/test_v24_scientific_contracts.py) `test_01–test_04` 及盲审 Dimensions 1, 2, 3, 6 `PASS`。

### 2.02 `R02`：巴塞罗那精确 4×3 方向×出发批次交叉表与 43/44 信号相位失同步漂移审计

- **核心脚本与输出**：[`scripts/remote/v24_closure/run_v24_path_ab_bcn_worker.py`](../../scripts/remote/v24_closure/run_v24_path_ab_bcn_worker.py) + [`launch_v24_pipeline.py`](../../scripts/remote/v24_closure/launch_v24_pipeline.py) → [`artifacts/remote_evidence/v24_closure_20261219/v24_1_bcn_path_ab_summary.json`](../../artifacts/remote_evidence/v24_closure_20261219/v24_1_bcn_path_ab_summary.json)（`24,234 B`）。
- **具体修改与科学依据**：通过 `scheduleurm` 在 `node004`/`node005` 上重跑 20/20 巴塞罗那历史的 74 次精确同源 5,400 s 班次（`44/44` 探测、`0` 碰撞/传送/违例、`v12` 误差 `0.0`，全五项归档边缘同时重建误差 $\le 2.9 \times 10^{-8}$ 车·时）：
  1. **精确 4×3 方向×出发批次交叉表（`Table S16g`, `Fig. 6b`）**：严格按相同车辆 ID、计划出发时刻与移动类对齐每一辆计划出发车，证明窗后晚出发批次 `+7.0027` 车·时/班拆分为：**受损主干道 `+4.0783 [+1.1786, +6.9781]`（`58.2%`, `P_W = 0.0023`，占窗后主干道 `79.8%`，晚批次 `+191` 未进 / `+958` 未完，全批次 `+163 / +985`）**、**关键横街 `+1.5970 [+0.3365, +2.8575]`（`22.8%`, `P_W = 0.0108`）**、**上游横街 `+1.3264 [-1.4018, +4.0546]`（`18.9%`，跨零）**与下游横街 `+0.0010`；主文与 SI 全面清除跨口径 `50.2%`。
  2. **1 s 绿启相位失同步审计**：记录本口与上游限流口每秒主向绿启时刻并按周期 $C = 90\text{ s}$ 计算圆周相移，揭示 **`43/44` 次探测**（100% 非零代价探测；`41/44` 本口、`43/44` 限流口、`43/44` 相对路口相位差，偏移 `1–45 s`，**中位数 `19.0 s`**）出现持续至窗后的信号相位失同步漂移，而唯一零漂移探测（`1/44`）窗后代价精确 **`0.0000` 车·时**。
- **核验证据**：`test_v24::test_05` 及盲审 Dimension 4 `PASS`。

### 2.03 `R03–R04`：闭环动作前门控条件探测（60/60 历史）与 Lean 4 Proposition 30

- **核心脚本、形式化证明与输出**：[`scripts/remote/v24_closure/run_v24_cond_probing_worker.py`](../../scripts/remote/v24_closure/run_v24_cond_probing_worker.py) → [`artifacts/remote_evidence/v24_closure_20261219/v24_2_cond_probing_summary.json`](../../artifacts/remote_evidence/v24_closure_20261219/v24_2_cond_probing_summary.json)（`102,370 B`）；[`formal_proofs/PreActGatedProbingTheorems.lean`](../../formal_proofs/PreActGatedProbingTheorems.lean)（`2,198 B`）。
- **具体修改与科学依据**：
  1. **严格因果闭环规则与单步条件 IPW 无偏性（Proposition 30）**：在 $t_0+70$ s（限流最早使能前）核查单调 1 s 连通队列是否已命中；若已命中，则取消挂起探测抽签、执行限流并以单位权重 $w_i = 1$ 记录确定性结果 $y_i = 1$，仅对真未决报警保留 $q = 20\%$ 抽样探测与 $w_i = 1/q = 5$。`PreActGatedProbingTheorems.lean` 中的 `theorem_8a_preact_gated_ipw_unbiased_step` 经 Lean 4 `v4.37.0` 零告警编译验证单步条件期望无偏性（累计 Lean 4 **`30/30`**，且严格不向多步序贯覆盖越界）；同时设置“无探测动作前感知对照”（永不探测但以 $w_i = 1$ 记录动作前命中）以完全隔离信息更新与取消探测两种效应。
  2. **全三层 60/60 独立历史闭环验证**：在 `node004`/`node005` 上完成 480 次新 5,400 s 班次 + **1,176** 次精确三世界分支重演（`0` 碰撞/传送/违例，3 层 `t01` 共 `6/6` 组 `v12` 校验误差 `0.0` 且动作序列逐项全等）：
     - **巴塞罗那 0%（具限流余量：`3/36` 取消探测护栏饱和）**：取消 **`36`** 次冗余探测（保留 `8` 次未决探测），相对无条件探测净省 **`-10.84 [-16.64, -5.05]` 车·时/班**（`P_W = 1.07 × 10^{-4}`, `17/20` 历史改善，LOO `[-11.58, -9.18]`），**挽回 `77.7%` 无条件探测代价**（关键横街 `-4.25` Holm `P=0.0010`；受损主向 `-3.98` Holm `P=0.036`），相对删失更新降至 `+3.12 [-2.19, +8.43]`（跨零；仍高于始终限流 `+39.92`），$\pi_0$ 阴性覆盖维持 `100.0%`。
     - **盐湖城 0% / 20%（护栏饱和：`5/7` 与 `7/8` 取消探测达 $\rho_{\mathrm{up}} \ge 0.65$）**：取消 `7` / `8` 次冗余探测后分别产生 `-29.40 [-76.27, +17.46]`（仅 `2/20` 历史非零）与 **精确 `0.00`**（`0/20` 历史非零），固定 $\pi_0$ 阴性覆盖完整保持在 **`68.9%`** 与 **`71.4%`**。
     - **无探测动作前感知对照**：全部 60/60 历史精确 **`0.00`**（因 `{1}` 报警已覆盖 $y=1$，单位权重更新不引发任何动作翻转），100% 证明巴塞罗那 `-10.84` 收益源自取消冗余撤控探测。
- **核验证据**：`test_v24::test_06, test_07` 及盲审 Dimensions 5, 8 `PASS`。

### 2.04 `R05–R09`：50 篇文献精准增补、出版级图件与统一统计区间、双册 PDF、两轮冷盲审与离线复现

- **`50/50` 文献（`R06`）**：[`build_v24_bibliography_and_archive.py`](../../scripts/paper_v24/build_v24_bibliography_and_archive.py) → [`v24_verified_bibliography.json`](../../paper/v24_verified_bibliography.json)（`37` DOI + `13` 官方非 DOI URL，含 `4` 篇标注 `Preprint` 的预印本，零 Axis A/B 矛盾），新增干线防溢流经典文献 **`Liu, Y. & Chang, G.-L. (2011)`**（Ref. 1, DOI `10.1016/j.trc.2010.04.005`）与切换试验几何混合理论 **`Hu, Y. & Wager, S. (2022)`**（Ref. 14, arXiv `2209.00197`），替换边缘 `skabardonis2003` 与 `geroliminis2013`。
- **出版级图件与 Source Data（`R07`）**：[`generate_nature_v24_figures.py`](../../scripts/paper_v24/generate_nature_v24_figures.py) + [`v24_fig56_panels.py`](../../scripts/paper_v24/v24_fig56_panels.py) 生成全部 7 幅图件（PyMuPDF 全部 **`0` 文字框重叠**）：`Fig. 1a` 升级为双行事件时钟 vs 全班次策略总览、`Fig. 1e` 更新为修正后 LTM/CTM；`Fig. 3c` 叠画 29 缺测严格紧界误差棒；`Fig. 5b` 展示分母分离的动作前占比与逐探测代价拆分；`Fig. 6a` 展示两城闭环门控对照（右上图例零遮挡）、`Fig. 6b` 叠画精确晚出发斜线层与 43/44 信号漂移标注、`Fig. 6c` 补全全部 6 臂精确 $t_{19}$ 95% 误差棒、`Fig. 6d` 统一采用 4 类 Bonferroni 同时 95% 区间（嵌入字号 **`>= 6.25 pt`**）；`paper/source_data_v24/` 共 **`145` 系列、`2,712` 行、`4,879` 数值格 + `1,163` 文本标签 = `6,042` 项**，彻底清除 `Path A/B/C` 与 `V24-2` 等全部内部名称。
- **主文、SI、双核验门禁、两轮冷盲审与离线复现（`R05, R08–R09`）**：主文 [`manuscript_v24_nature_cities.pdf`](../../paper/manuscript_v24_nature_cities.pdf)（**14 页**，`0` 右溢，`0` 稀疏内页，Title `58` ch，Abstract `140` w `<= 150`，Intro `191` w，Discussion `401` w，MainProse `3,428` w [原始空白分词 `3,470` w] 双口径 `<= 3,500`，Methods `1,409` w，`50/50` 顺排）与补充材料 [`supplementary_information_v24.pdf`](../../paper/supplementary_information_v24.pdf)（**37 页**，`0` 右溢，`0` 稀疏内页，新增 `Tables S6b, S16f, S16g, S18b, S18c`，第 35 页实嵌矢量 Fig. S1）；[`verify_v24_scientific_integrity.py`](../../scripts/paper_v24/verify_v24_scientific_integrity.py) 通过 **`TOTAL_ERRORS=0`**（Lean `30/30`、`pytest 151/151`、`6,042` Source Data 项）、[`verify_v23_scientific_integrity.py`](../../scripts/paper_v23/verify_v23_scientific_integrity.py) 同步 **`TOTAL_ERRORS=0`**、[`run_v24_offline_reproduction_check.py`](../../scripts/paper_v24/run_v24_offline_reproduction_check.py) 通过 **`15/15 + 7/7 + 2/2`**，独立只读盲审子代理（`0c15a5e4-56a7-410f-92a8-ffd6aec90b85`）闭环 6 项阻断与 5 项打磨后冷复验通过 **`PASS (8/8)`**。

---

## 三、`v23.0`（`83d3248`）vs `v24.0` 全维度前后对比表

| 对比维度 | `v23.0` 基线（`83d3248`） | **`v24.0` 终稿（本轮）** | 实质变化与科学依据 |
| :--- | :--- | :--- | :--- |
| 37 次动作前探测的代价归因 | 仅报告计数 `37/44`，未知其代价份额 | **精确归因：`37` 动作前探测占 `+7.37 [+2.19, +12.56]`（`64.8%`, `P_W=0.0028`，含 `12/12` 末槽 4）；`7` 未决探测 `+4.00` 但单次高 `2.87×`；盐湖城 20% `8/8` 精确 `0.000`** | 正面回答 Astra 决定性审稿问题，量化冗余探测与真未决探测的代价结构 |
| 窗后晚出发归因与信号机制 | `+7.00` 为全方向合并且残留跨对照 `50.2%`；未检视窗后信号相位 | **精确 4×3 交叉表证明 `+7.0027 = +4.08` 主干道（`58.2%`, 晚批次 `+191/+958`）`+ 1.60` 关键横街（`22.8%`）`+ 1.33` 上游横街（`18.9%`）；清除 `50.2%`；发现 `43/44` 持续信号相位漂移（中位数 `19.0 s`）** | 补齐方向归因与物理-信号双驱动机制，彻底堵住跨口径漏洞 |
| 闭环可操作方案与边界 | 仅停留在现象揭示与四步口头评价建议 | **60/60 历史闭环门控 + Lean 4 Proposition 30：巴塞罗那（`3/36` 护栏饱和）净省 `-10.84 [-16.64, -5.05]`（挽回 `77.7%`, `P_W=1.07e-4`），相对删失降至 `+3.12` 跨零；盐湖城（`5/7` 与 `7/8` 饱和）不精确或精确 `0.00` 且保覆盖；无探测感知对照精确 `0.00`** | 完成从“揭示代价”到“有界可操作闭环机制验证”的跃升，以限流余量清晰界定适用边界 |
| UDOT LTM 与 $R$ vs $\Psi$ | Newell LTM 存在 1-step 滞后（`0.4590 / 0.5598`）；全段 RMSE 排第一 | **对齐发流与停线时钟（案例 1 脉冲 `0.50->0.00`）；修正 LTM 为 `0.4853 / 0.5665`，Godunov CTM 在停线区（`0.4484`）与全段（`0.5662`）双第一；全 `5,471` 周期 $R$ vs $\Psi$ 零分歧** | 彻底修复物理模型实现偏差，结论更符合双曲守恒律直觉 |
| 加州 29 缺测与 Peachtree | 仅报可观测召回率 `40.22% / 36.94%`；Peachtree Int5 NB 红绿帧数写反 | **遍历 $2^{29}$ 补全证严格不交紧界 `39.47%–40.46%` vs `36.19%–37.09%`（`+2.38 pp`）、双口径空集率 `3.24% / 3.23%` 与无掩码 `0.0` 编码；修正 Peachtree 为 `90` 绿/黄 vs `100` 红 / `190` 总帧 / `25` 车** | 消除缺测敏感性漏洞与现场日志反写错误 |
| `Table S9` / `S17b` 与 `Fig. 6d` | `Table S9` 部分承继旧元数据；`S17b` 缺盐湖城对向/旁路；`Fig. 6d` 混合 max-$|t|$ | **`Table S9` 44/44 全格实时重算（`min n_eff = 194/195`）；`S17b` 补齐全 4/5/6 类及 `downstream_cross` `asym P_W=0.9679`；主文、`Fig. 6d`、`CSV` 与 `Tables S17b/S18c` 统一 4 类 Bonferroni 同时区间** | 跨表跨图统计口径 100% 一致，零历史承继 |
| 文献、形式化、单测与篇幅 | `50/50`（`38 DOI + 12 URL`）；Lean `29/29`；`pytest 141/141`；`5,890` Source Data；MS `16 pp`（`3,431 w / ws 3,497`），SI `35 pp` | **`50/50`（`37 DOI + 13 URL`，增 `Liu & Chang 2011` 与 `Hu & Wager 2022`）；Lean `30/30`；`pytest 151/151`；`6,042` Source Data 零术语；全 7 图 PyMuPDF 0 重叠（`Fig6 >= 6.25 pt`，`6c` 全 6 臂误差棒）；MS `14 pp`（`3,428 w / ws 3,470 <= 3,500`, `Methods 1,409 w`），SI `37 pp`；冷盲审 `PASS 8/8`** | 篇幅更精炼紧凑，证据密度与图文一致性全面提升 |

---

## 四、`50/50` 聚焦参考文献三轴核验台账

完整 50 篇逐条记录归档于 [`v24_bibliography_verification_archive.md`](v24_bibliography_verification_archive.md) 与 [`v24_verified_bibliography.json`](../../paper/v24_verified_bibliography.json)。

- **本轮精确替换（`+2 / -2`，维持 `50/50` 顺排）**：
  - **新增**：
    1. `liu2011_spillback`（Ref. 1）— `Liu, Y. & Chang, G.-L. An arterial signal optimization model for intersections experiencing queue spillback and lane blockage. *Transp. Res. Part C* 19, 130–144 (2011). https://doi.org/10.1016/j.trc.2010.04.005`（直接回应干线排队回溢与车道阻塞信号控制前沿谱系）。
    2. `hu2022_switchback_mixing`（Ref. 14）— `Hu, Y. & Wager, S. Switchback experiments under geometric mixing. Preprint at https://arxiv.org/abs/2209.00197 (2022)`（明确标明 `Preprint`，补齐切换试验残留混合与误差界理论谱系）。
  - **移除**：`skabardonis2003` 与 `geroliminis2013`（相关基础观测与宏观图谱由 `geroliminis2011_spillover`、`daganzo2007` 与 `keyvanekbatani2021_perimeter` 承载）。
- **三轴独立计数（实时读取 `paper/v24_verified_bibliography.json`，总计 `50`，Axis A 与 Axis B 零矛盾）**：
  - **标识符轴**：**`37` 条 `doi.org` DOI + `13` 条官方非 DOI 规范 URL**（含 `4` 篇显式标明 `Preprint` 的 arXiv 预印本）；
  - **Axis A (`verification_tier`，文献阅读深度)**：`official_metadata_and_abstract = 44`、`fulltext_relevant_sections = 2`、`repository_record_and_metadata = 2`、`official_metadata_only = 1`、`author_manuscript_and_metadata = 1`；
  - **Axis B (`claim_support_status`，论点支撑审计状态)**：`carried_forward_not_fulltext_audited = 19`、`abstract_verified = 4`、`primary_source_verified = 3`、`verified_for_specific_claim_in_v13 = 3`、`verified_for_specific_claim_in_v14 = 3`、`verified_for_specific_claim_in_v19 = 3`、`abstract_and_intro_verified = 2`、`verified_for_specific_claim_in_v16 = 2`、`verified_for_specific_claim_in_v21 = 2`、`verified_for_specific_claim_in_v22 = 2`、`verified_for_specific_claim_in_v24 = 2`、`verified_for_specific_claim_in_v15 = 1`、`verified_for_specific_claim_in_v17 = 1`、`verified_for_specific_claim_in_v18 = 1`、`verified_for_specific_claim_in_v20 = 1`、`verified_for_specific_claim_in_v23 = 1`。

---

## 五、与三篇已发表 *Nature Cities* 论文的客观四维对标（严格沿用 Astra 原标尺）

严格沿用 GPT-6.3 Astra 在 [`paper1_v23_independent_review_and_revision_plan_20261219.md`](paper1_v23_independent_review_and_revision_plan_20261219.md) 中的固定四列标尺与外部三篇精确原分（独立编辑/同行判断标尺，非录用概率；**本轮不对 `v24.0` 自评分数，亦不宣称四维全面领先**）：

| 论文 / 版本 | 重要性与深度 | 创新与贡献 | 可读性 | 期刊匹配度 | 均分（Astra 基准） | 客观定位与剩余差距 |
| :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| Arora et al. (*Nat. Cities*, 2026) 十城导航干预 | 9.0 | 8.5 | 8.5 | 9.5 | **8.88** | 强在十城真实导航干预与现场外溢验证；本稿闭环控制后果仍基于走廊微观仿真，不宣称现场控制已部署 |
| Wang, Saiz & Li (*Nat. Cities*, 2024) 全球城市自然分割 | 8.5 | 8.5 | 8.5 | 9.0 | **8.63** | 强在全球大规模跨城一致实证分母；本稿 40 城 OSM 为静态几何背景，非跨城动态外推 |
| Fang et al. (*Nat. Cities*, 2026) 306 城洪涝级联损失 | 8.5 | 8.0 | 8.0 | 9.0 | **8.38** | 同属有界模型反事实，强在清晰的本地与外溢分解；本稿 `v24` 在精确 4×3 方向×出发批次拆账、相位漂移机制与闭环门控回收对比上进一步夯实可比性 |
| 本稿 `v23.0`（`83d3248`，Astra 2026-12-19 独立实评） | 8.5 | 8.5 | 8.0 | 8.0 | **8.25** | 肯定主发现与动作前可观测性分离；建议核明 37 次动作前探测究竟贡献多少代价并修正 UDOT LTM 时标、统计与稿件表述 |
| **本稿 `v24.0`（本轮修订完成，待独立复评）** | **待独立复评** | **待独立复评** | **待独立复评** | **待独立复评** | **不自评分数** | **已全面闭环 Astra `v23` 报告各项决定性机制与技术检出项：37/7 逐探测归因（`64.8%` vs `2.87×`）、精确 4×3 与 `43/44` 相位漂移、闭环门控回收巴塞罗那 `77.7%` vs 盐湖城护栏饱和边界；客观剩余差距仍是无真实城市走廊现场闭环信号干预试验** |

---

## 六、三级复现边界、前后离线重算回执与 `v24.0` 本地提交 SHA-256 存证清单

### 6.1 三级复现边界

- **Tier A（完整 Git 仓库离线重算 `v24.0` 全部交付物）**：基于完整本地检出（含 `v8..v23` 冻结证据 JSON、`v24_zero_sim_and_udot_audit.json`、`v24_1_bcn_path_ab_summary.json`、`v24_2_cond_probing_summary.json`、`ne_110m_land.geojson`、真实三城 `.net.xml`、`tests/test_v10..v24`、`CascadeWaveTheorems.lean`、`PreActGatedProbingTheorems.lean` 与 `scripts/paper_v24/`），一键离线重跑以下命令即可 100% 重算并校验全部 `v24.0` 交付物：
  ```powershell
  python scripts/paper_v24/run_v24_offline_reproduction_check.py
  ```
- **Tier B（上游远程只读审计与两项有界 SUMO 机制仿真再生）**：复现 `v24_zero_sim_and_udot_audit.json` 需只读访问 `zndx`（`v12/v13/v14/r3_c1/r3_c3`）与 `gpu2`（UDOT May 2018 ATSPM）并运行 [`extract_v24_zero_sim_and_udot_audits.py`](../../scripts/paper_v24/extract_v24_zero_sim_and_udot_audits.py)；复现两项有界 SUMO 1.25.0 机制实验（74 次巴塞罗那精确 4×3 与相位漂移审计、60/60 历史闭环门控 480 班次 + 1,176 分支重演）需安装 Eclipse SUMO 1.25.0 并通过 `scheduleurm` 运行 [`scripts/remote/v24_closure/launch_v24_pipeline.py`](../../scripts/remote/v24_closure/launch_v24_pipeline.py)（调用 [`run_v24_path_ab_bcn_worker.py`](../../scripts/remote/v24_closure/run_v24_path_ab_bcn_worker.py) 与 [`run_v24_cond_probing_worker.py`](../../scripts/remote/v24_closure/run_v24_cond_probing_worker.py)）。
- **Tier C（上游公开现场档案）**：NGSIM（FHWA）、UDOT Signal 7181、California TraffiDent（5 个实评月份）、Paris Open Data、Austin Open Data、Barcelona 2024 流量计与 40 城 OpenStreetMap 原始输入均来自公开官方档案。

### 6.2 实测前后复现对比回执（[`v24_reproduction_verification_receipt.json`](../../artifacts/remote_evidence/v24_closure_20261219/manifests/v24_reproduction_verification_receipt.json)）

- 文本 / CSV / JSON 产物：**`15/15` SHA-256 字节全等**；
- 图件 PNG 产物：**`7/7` SHA-256 字节全等**；
- 主文与 SI PDF 抽取全文 SHA-256、页数与 PyMuPDF 矢量绘图对象总数：**`2/2` 一致**（`manuscript_v24_nature_cities.pdf`: `14 pp`, `drawings=2,734`, `extracted_text_sha256:2efcecfbe6dd844c`; `supplementary_information_v24.pdf`: `37 pp`, `drawings=685`, `extracted_text_sha256:3d4126aeaa358a04`；**显式声明不宣称 PDF 原始字节或逐像素全等**）；
- 全流程子步骤全部返回码 `0`，末端 [`verify_v24_scientific_integrity.py`](../../scripts/paper_v24/verify_v24_scientific_integrity.py) 通过 **`TOTAL_ERRORS=0`**（Lean 4 `30/30`、pytest `151/151`、`6,042` Source Data 项零差），且 [`verify_v23_scientific_integrity.py`](../../scripts/paper_v23/verify_v23_scientific_integrity.py) 同步 **`TOTAL_ERRORS=0`**（零回退）。

### 6.3 本轮 `v24.0` 新增及更新文件 SHA-256 存证清单（共 55 个文件，全部纳入本次本地提交）

| 类别 | 文件路径 | SHA-256 前 16 位 | 字节数 |
| :--- | :--- | :--- | ---: |
| 触发独立审阅（Markdown，23 节） | `docs/audits/paper1_v23_independent_review_and_revision_plan_20261219.md` | `4e6683a1c4cff90d` | 47,638 |
| 触发独立审阅（23 页 PDF） | `output/pdf/paper1_v23_independent_review_and_revision_plan_20261219.pdf` | `11e188e350858130` | 731,226 |
| 锁定执行方案（`R01–R09`） | `docs/first_paper_v24_decisive_mechanism_and_revision_plan_2026-12-19.md` | `5b1242cc75cf31c1` | 15,230 |
| 零仿真物理/信息/统计与逐探测审计 JSON | `artifacts/remote_evidence/v24_closure_20261219/v24_zero_sim_and_udot_audit.json` | `fa5fa561d9dd31c5` | 135,025 |
| 巴塞罗那精确 4×3 与相位漂移审计 JSON | `artifacts/remote_evidence/v24_closure_20261219/v24_1_bcn_path_ab_summary.json` | `c34e4b0a7455fa17` | 24,234 |
| 闭环动作前门控条件探测汇总 JSON（60 历史） | `artifacts/remote_evidence/v24_closure_20261219/v24_2_cond_probing_summary.json` | `9b8a419fd86689ec` | 102,370 |
| 离线确定性重算回执 | `artifacts/remote_evidence/v24_closure_20261219/manifests/v24_reproduction_verification_receipt.json` | `5a31540a8453e5dc` | 3,395 |
| 新增 Lean 4 形式化证明（Proposition 30） | `formal_proofs/PreActGatedProbingTheorems.lean` | `934c0bb77ae42c11` | 2,198 |
| 书目库（`50/50`，`37 DOI + 13 URL`，含 `Liu 2011 / Hu 2022`） | `paper/v24_verified_bibliography.json` | `bf57864eaf0a1f90` | 33,510 |
| 书目三轴核验档案（零 Axis A/B 矛盾） | `docs/audits/v24_bibliography_verification_archive.md` | `6b02b035fc29c686` | 18,935 |
| 主文终稿 Markdown | `paper/manuscript_v24_nature_cities.md` | `1d592c40ce3f9e30` | 59,887 |
| 主文终稿 LaTeX | `paper/manuscript_v24_nature_cities.tex` | `d3ec9abbf1bcb745` | 67,159 |
| 主文终稿 PDF（14 pp） | `paper/manuscript_v24_nature_cities.pdf` | `90f00959683aaad5` | 789,956 |
| SI 终稿 Markdown | `paper/supplementary_information_v24.md` | `3101d550e3db0ab5` | 182,038 |
| SI 终稿 LaTeX | `paper/supplementary_information_v24.tex` | `350679482ecefe7d` | 206,087 |
| SI 终稿 PDF（37 pp） | `paper/supplementary_information_v24.pdf` | `0a23b3b316e98cc4` | 557,838 |
| 合同与科学一致性单测（10 项，`v10..v24` 共 151 项） | `tests/test_v24_scientific_contracts.py` | `272672a0207eb006` | 20,722 |
| 证据台账（`24.0.0`） | `evidence_ledger/claim_evidence_ledger.yaml` | `11f0b5e96e1f8446` | 14,337 |
| 项目工作记录 | `AGENTS.md` | `fa708b480d934f08` | 197,012 |
| 本溯源与前后对比总报 | `docs/audits/paper1_v23_to_v24_comprehensive_traceability_and_comparison_report_20261219.md` | 本文件（随本次提交入库） | New |
| 本地构建、提取与校验脚本（9 个） | `scripts/paper_v24/{extract_v24_zero_sim_and_udot_audits,build_v24_bibliography_and_archive,generate_nature_v24_figures,v24_fig56_panels,build_si_v24,build_manuscript_v24,build_nature_v24_pdfs,verify_v24_scientific_integrity,run_v24_offline_reproduction_check}.py` | `3c594e5c` / `0cb0c028` / `17660bed` / `b96be9a7` / `f05d2be4` / `780d81d1` / `480cc530` / `73662058` / `2fdc4f0d` | 9 files |
| 远程有界机制试验与调度脚本（3 个） | `scripts/remote/v24_closure/{launch_v24_pipeline,run_v24_path_ab_bcn_worker,run_v24_cond_probing_worker}.py` | `de073d32` / `b57f1c19` / `9749feed` | 3 files |
| 图件终稿（14 个） | `paper/figures_v24/Fig{1..6,S1_osm40}.{png,pdf}` | PNG `7/7` 离线重算 SHA-256 字节全等 | 14 files |
| Source Data（9 个） | `paper/source_data_v24/{Source_Data_Fig1..6,Source_Data_FigS1_osm40,Source_Data_Dictionary}.csv` + `plotted_series_manifest.json` | `145` 系列 / `2,712` 行 / `6,042` 项零差 | 9 files |
| 既有跨版本核心依赖 | `artifacts/remote_evidence/v8..v23`、`artifacts/local_data/real_osm_v4/*.net.xml`、`artifacts/local_data/global_osm_v9/ne_110m_land.geojson`、`scripts/remote/v8..v20`、`formal_proofs/CascadeWaveTheorems.lean`、`tests/test_v10..v23` | 已全部位于基线提交 `83d3248` 及前序提交中且零改动 | Verified tracked |

---

## 七、投稿系统上线前作者端待确认项

以下项目须由通讯作者及全体作者于 *Nature Cities* 投稿系统填写签署，本轮未代填：

1. 作者姓名、署名顺序、所属单位、通讯作者邮箱与 CRediT 贡献声明；
2. 基金资助编号、利益冲突声明与按期刊政策如实填写的 AI 辅助工具使用披露；
3. 审稿期可实测打开的只读代码与数据仓库链接（含软件开源许可证及录用后公开 DOI 归档计划），并核实不含受限第三方原始数据的未授权再分发。
