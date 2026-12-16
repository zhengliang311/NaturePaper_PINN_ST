# Paper 1 `5dc1e45`（`v20.0`）→ `v21.0` 完整推进、修改、零仿真深度核查与前后复现对比可追溯报告（2026-12-16 归档）

- **报告生成时间**：`2026-12-16 14:35:00 +0800`
- **审阅基线版本（`v20.0` 本地锚点）**：
  - **`5dc1e45`**（`5dc1e45f1918ac1b9cf50d83c1b87ece88c36b03`，`2026-12-15 10:26:50 +0800`，`feat(paper1-v20.0): Paris Rue Danton 800-run fix & time-by-approach mechanism closure (M01-M14, 3-city 1-to-1 movement conservation, Paris 360s 8/8 strictly positive +7.50%-+15.81%, Table S4b OLD vs FIXED, BCN single-probe time x approach +0.006/+5.111 vs +1.304/+2.744, 4-class sum +13.96 & unified +50.76, CA 1.68-1.98x / Paris 4-state Table S2b / SLC 2x2, 50/50 refs incl. Haidar-Wehbe 2025, Lean 29/29, pytest 111/111, offline 15/15+7/7+2/2 receipt, TOTAL_ERRORS=0)`）
  - 分支：`codex/v2.2-t1-integrated-v8`（**严格本地 commit，从未执行 `git push`**）
- **触发独立审阅来源**：GPT-6.3 Astra 对 `5dc1e45` 的 24 章独立系统审阅与定向修订方案（Markdown：[`paper1_v20_independent_review_and_revision_plan_20261215.md`](paper1_v20_independent_review_and_revision_plan_20261215.md)，`sha256:2c7503ea26f7e3fa`，`46,778 B`；24 页 PDF：[`paper1_v20_independent_review_and_revision_plan_20261215.pdf`](../../output/pdf/paper1_v20_independent_review_and_revision_plan_20261215.pdf)，`sha256:765f6e75f17c2885`，`715,655 B`；四维评分 **`8.5 / 8.5 / 8.0 / 8.0 = 8.25/10`**，其中“创新与贡献”由 `8.0` 提升至 `8.5`；总体裁定：“保留研究方向和核心发现，进行一次有针对性的实质修订后，再冲击《Nature Cities》。不建议原样投稿，也不建议立即扩大仿真实验。”）
- **本轮执行方案**：[`first_paper_v21_targeted_pre_submission_revision_plan_2026-12-15.md`](../first_paper_v21_targeted_pre_submission_revision_plan_2026-12-15.md)（`sha256:e297139346b59004`，`15,608 B`，完整闭环 **`N01–N12`**；**全程零新增 SUMO 仿真**，所有新增数值均来自对既有 60 份 HPC 归档历史记录、既有 `v20/v10_1` 巴黎基准文件及完整 69 条 `scheduleurm` 派发记录的只读精确提取）
- **历史保全声明**：经 `git diff --name-only 5dc1e45` 与复跑 [`verify_v20_scientific_integrity.py`](../../scripts/paper_v20/verify_v20_scientific_integrity.py) 核实，全部既有 `v10–v20` 主文、SI、图件、Source Data、脚本与历史方案**零改动原样保留**，`v20.0` 仍保持 **`TOTAL_ERRORS=0`**。
- **有界核验门禁与独立盲审范围声明**：[`verify_v21_scientific_integrity.py`](../../scripts/paper_v21/verify_v21_scientific_integrity.py) 返回 **`TOTAL_ERRORS=0`** 仅代表脚本内置的有界内部技术一致性断言全部通过（Lean 4 `29/29` 有限代数恒等式零警告/零 `sorry`/零自定义公理、pytest `121/121`、格式与字数上限、`50/50` 顺排全 DOI 参考文献、禁用行话与回归正则、`5,760` 项 Source Data 逐点校验、Fig. 6 嵌入 PDF 全非下标字号 `>= 6.01 pt`、SI PDF 第 30 页实嵌 Fig. S1 矢量对象 `drawings=484` 与零占位符、双 PDF 零右溢且零稀疏内页），并叠加独立只读盲审子代理（`cfaf4c1a-e654-4e15-9529-6258d984c6ee`）两轮逐项核查并最终裁定 **`PASS (8/8)`**；**不等同于外部独立同行评审、50 篇文献逐句全文核验，或真实城市走廊现场控制闭环验证**。

---

## 一、总览与推进动因：`5dc1e45`（`v20.0`）→ `v21.0`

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
| **`5dc1e45`** | **`2026-12-15 10:26:50`** | **v20.0 巴黎重算与机制重构（本轮基线）** | `M01–M14`、巴黎 Rue Danton 800 次有界修正重算（360 s 8/8 严格为正）、时间×方向单次探测机制重构、4 类精确求和 `+13.96` 与统一 `+50.76`、`Haidar-Wehbe 2025`、`111/111` 单测、`5,532` 项 Source Data |
| **本轮 `v21.0` 本地提交** | **`2026-12-16`** | **v21.0 零新仿真投稿前精准定稿** | 闭环 Astra `v20` 全部 24 章审稿意见（**`N01–N12`**）+ 独立只读盲审两轮验收（**`PASS 8/8`**）：零仿真只读提取 60 份 HPC 历史归档产出探索性 20 历史配对时间×方向交互 **$I = +3.66\ [+0.77, +6.56]$**（$P_t = 0.0157, P_W = 0.0230$，`15/4/1`，LOO `[+3.03, +4.16]`）与无后续阻塞末槽 4 vs 1–3 槽（`90.7%`）拆分；严格区分延误发生时段（`+9.86`）与出发批次（`+7.00` + `+2.86`）；并列披露盐湖城同终点（`+48.52 / -54.49`）；修复主表 1 巴黎/巴塞罗那 0% 旁路混行并精简主文至 7 项核心展示项（原证据清单移入 `SI Table S1a`）；实证核实巴黎固定配时基准 `40/40 + 200/200` 严格 `0.0` 车·时全等并补齐 69 条完整派发谱系；精确对齐 NGSIM 6 帧最大值、加州 5 月整数比 `2.721..2.677` 及 31 格全计数、UDOT 南行 2 车道与巴黎 1-h 等长窗；升级 Fig. 6 至原生 `6.93 in` 且全部非下标字号 `≥ 6.01 pt`；`50/50` 全 DOI 文献引入 `Keyvan-Ekbatani 2021 / Jia 2023 [Preprint]`；Lean `29/29`、`pytest 121/121`、`5,760` 项 Source Data、离线重算 `15/15 + 7/7 + 2/2`、`TOTAL_ERRORS=0` |

### 1.2 推进动因与源码/归档逐项核实（为什么 `v20` 之后仍需做一次精准零仿真收口？）

GPT-6.3 Astra 对 `5dc1e45`（`v20.0`）的 24 章独立评审将本稿“创新与贡献”由 `8.0` 提升至 `8.5`（总均分 `8.25/10`），确认巴黎 800 次重算完整覆盖、巴塞罗那 `+13.96` 核心结果可独立复算且无故意造假/篡改证据；但同时识别出此前技术门禁未能捕捉的 **7 类实质科学、统计与呈现缺口**，经本仓库与 HPC/gpu1 原始归档逐项核查后 **100% 证实**：

1. **主表 2 巴黎 0% 行误填 20% 旁路数值（最高优先级）**：`v20` 主表 2 的 `Paris 0% static replay` 行将 20% 旁路软保持结果 **`+3.43%`**（`b20_SA_WH_Causal`）误填入 0% 旁路行，而同旁路 0% 实测为 **`+2.00% [-0.67, +4.65]%`**（区间跨零）、Ref. `{1}` 为 `+0.90% / +1.57` 车·时、不保持为 `+0.53%`。
2. **“窗后发生的延误”与“窗后出发车辆承担的延误”发生表述混同（最高优先级）**：`v20` 局部将窗后 $(t_2, 5400]$ 全方向新增延误 **`+9.86`** 车·时/班笼统描述为“窗后出发车辆承担”，实测拆分显示其中 **`+7.00`** 车·时/班（`61.6%` of `+11.37`）由窗后计划出发车辆承担，其余 **`+2.86`** 车·时/班由窗内及更早计划出发车辆承担。
3. **缺少直接的 20 历史配对时间×方向交互检验，且未拆分无后续阻塞的末槽（最高优先级）**：`v20` 仅展示 4 个时间×方向单元各自的边际显著性（`+0.006` 不显著、`+1.304 / +5.111 / +2.744` 显著），统计上“一个显著、一个不显著”本身不能自动证明交互存在，且“分居 $t_2$ 两侧”的措辞弱化了窗后横街同样显著增耗（`+2.744`）的事实；同时需回答“若后面不再出现阻塞（末槽 4），窗后延误是否仍持续”。
4. **盐湖城同终点（`Probe − Censored`）披露不对称**：巴塞罗那主对照（`+13.96`）置顶呈现，但盐湖城同一终点的点估计与宽区间（0% **`+48.52 [-58.85, +155.88]`**、20% **`-54.49 [-175.41, +66.42]`**）未在摘要、Results §6、Fig. 6a 与主表并列显式呈现，容易被审稿人质疑选择性突出单一城市。
5. **加州、NGSIM、UDOT 与巴黎 1-h 实证定义细节与代码存在 4 处微小错位**：
   - 加州 5 个月传播比此前由展示百分比二次相除，精确整数计数应为 **`2.721, 2.769, 2.666, 2.395, 2.677`**，且 31 格导出网格与 67,249 对总数的差额（`16/13` 稀疏 $\Phi < 1$ 格 + `5/3` $\Phi \ge 100$ 超界）未在正文说明；
   - NGSIM 保留周期的实际代码筛选规则为“**放行前 0.5 s 至放行帧共 6 帧的最大队尾距离 $\ge 10\,\mathrm{m}$**”，原稿误简写为“放行时刻队尾”，且 `Fig. 1b` Lankershim 计数存在硬编码；
   - UDOT 2 车道敏感性仅降低**南行**容量（`22/46` 共同支撑类）未在正文点明；巴黎 1-h 四态未明确等长窗 `[t_s, t_c)` vs `[t_c, t_c+\Delta)` 及预未击中条件后击率 **`9/101 vs 22/135`**。
6. **巴黎派发谱系遗漏后续 27 条记录 & 基准比对未提供逐例全等核证**：`v20` 仅归档首批 42 条派发记录，遗漏后续 27 条（合计 `69` 条：`16 done@gpu1 / 12 failed@gpu2 / 41 cancelled@unassigned`），且需验证全部 `40/40` 逐种子与 `200/200` 逐事件固定配时基准误差是否为严格 `0.0` 车·时，并将 `Table S4b` 升格为规范的“流向定义敏感性”（明确限定 25 条已配置横街路径-流向、补充胜率与探索性 Holm $P$ 值）。
7. **版面展示项偏多、Fig. 6 嵌入字号偏小与文献谱系缺口**：主文原有 8 个展示项（6 图 + 2 表），`Fig. 6` 局部字号低至 `5.1 pt`，导言缺少周边边界均衡（`Keyvan-Ekbatani et al. 2021`）与时空干扰聚类切换实验（`Jia, Kallus & Yu 2023`）两篇最邻近文献。
8. **独立只读盲审子代理（`cfaf4c1a-e654-4e15-9529-6258d984c6ee`）首轮精准拦截**：在首版 `v21` 通过技术校验后，独立盲审额外查出 **8 项手术级尾项**——包括 Table 1 `BCN 1,875 static (0%)` 第 6 列混入 20% 旁路数值（`+5.4%` 与 `cap 37% vs 2%`）、SI 首段残余未加字母的 `Table S1`、`Table S2b` 排在 `Table S2` 之前、`Table S14` 符号方向与主文相反、Ref. 4（`Han et al. 2024`）被并入 `field switchbacks`、24/50 文献缺少统一 DOI/URL 及 Ref. 18 主文 DOI 位于勘误之后、3 处双重否定及若干残余内部词（`shards / danton_fixed / P_old / fix re-verification / locked` 等）。全部 8 项立即一次性闭环并通过盲审二轮复验 **`PASS (8/8)`**。

---

## 二、`N01–N12` 逐项推进记录、具体修改、科学依据与核验证据

### 2.01 `N01, N04, N05`：零仿真 60 份 HPC 逐历史只读核查——探索性配对交互、出发批次拆分、末槽持久化与盐湖城对称披露

- **基线 (`v20.0`) 问题**：缺少直接配对的时间×方向交互统计检验；未严格区分延误发生时段与车辆出发批次；未拆分末槽 4 与非末槽 1–3；盐湖城同终点 `Probe − Censored` 未对称置顶。
- **修改依据与科学理由**：依据统计推断基本原则，两单元边际显著性差异不能替代直接配对交互检验；将发生时段与出发批次、末槽与非末槽分开，能把“残留队列自发持续”与“跨阻塞队列耦合放大”的物理份额诚实量化；对称披露盐湖城宽区间与跨旁路反号结果，防止将单城条件性机制过度外推为普适定律。
- **本轮具体修改**：
  1. 编写只读提取脚本 [`scripts/paper_v21/extract_v21_hpc_v14_interaction.py`](../../scripts/paper_v21/extract_v21_hpc_v14_interaction.py)，经 `ProxyJump` 只读扫描 HPC 既有 60 份 `v14` 逐历史归档（与既有 `v14_c1` 汇总最大绝对误差 $\le 5 \times 10^{-7}$ 车·时），生成 [`v21_time_approach_interaction_audit.json`](../../artifacts/remote_evidence/v21_closure_20261215/v21_time_approach_interaction_audit.json)（`192,648 B`）。
  2. 在主文摘要、Results §6、Fig. 6b、讨论及新增 **`Table S16e`** 中正式报告全部经精确复核的探索性配对指标：
     - 巴塞罗那 0% 探索性 20 历史配对交互 $I = (\text{Post}-\text{In})_{\text{main}} - (\text{Post}-\text{In})_{\text{crit}} = \mathbf{+3.66\ [+0.77, +6.56]}$ 车·时/班（$t_{19}$ $P = 0.0157$，精确双侧 Wilcoxon $P_W = 0.0230$，`15/4/1` 历史，LOO `[+3.03, +4.16]`）；
     - 窗内关键横街减受损主向 **`+1.298 [+0.592, +2.004]`**（$P_W = 2.10 \times 10^{-4}$，`18/1/1`）；窗后受损主向减关键横街 **`+2.367 [-0.400, +5.134]`**（跨零，$P_W = 0.123$）；受损主向窗后减窗内 **`+5.10`**（$P_W = 0.0014$），关键横街窗后减窗内 **`+1.44`**（跨零）；
     - 发生时段 vs 出发批次：窗后全方向 `+9.86` = 窗后计划出发 **`+7.00`**（`61.6%` of `+11.37`）+ 窗内及更早计划出发 **`+2.86`**；
     - 末槽 4（12 次探测，无后续阻塞）单次平均 **`+6.11` 窗后 vs `+1.86` 窗内**（`8/12 > 0`，班均 `+0.92 [-0.24, +2.07]`），而 **`90.7%`**（`+8.94 [+2.95, +14.94]`）来自非末槽 1–3（32 次探测，`+22.36 vs +3.08`）；
     - 盐湖城同终点对称并列：0% **`+48.52 [-58.85, +155.88]`**（$I = +11.04$ 跨零），20% **`-54.49 [-175.41, +66.42]`**（$I = -5.36$ 跨零）。
- **核验证据**：[`test_v21_scientific_contracts.py`](../../tests/test_v21_scientific_contracts.py) `test_01–test_02`、`Source_Data_Fig6.csv`（导出 `6b_paired_interaction` 7 行与 `6b_hist20_time_class` 100 行）及盲审 Check 3 `PASS` 逐项确认误差 `< 1e-6`。

### 2.02 `N02, N03`：主表 1 同旁路纠偏、7 展示项减脂、巴黎 `0.0` 全等与 69 条派发全谱系

- **基线 (`v20.0`) 问题**：主文含 8 个展示项；原主表 2 巴黎 0% 行混入 20% 旁路 `+3.43%`；仅归档 42 条巴黎派发记录；未核对逐种子/逐事件固定配时基准是否严格等于 `0.0` 车·时；`Table S4b` 仍使用工程化 `OLD/FIXED` 标签。
- **修改依据与科学理由**：符合 *Nature Cities* 精炼展示项规范（7 项核心展示项），消除跨旁路数值混行这一最高优先级错误，以零误差逐例基准全等与 100% 完整任务谱系杜绝计算溯源盲区。
- **本轮具体修改**：
  1. 将原 11 行证据清单整体移入 **`SI Table S1a`**（原 29 条 Lean 命题表顺编为 **`Table S1b`**），主文压缩为 **Figs. 1–6 + 政策权衡 Table 1** 共 7 项核心展示项。
  2. **Table 1 严格同旁路纠偏**：巴黎 0% 静态回放改由 `v10_1` 动态读取（软保持 **`+2.00%`** 跨零、Ref. `{1}` `+0.90% / +1.57` 车·时、不保持 `+0.53%`、压力 `+1.62%` 至 `+10.25%`）；经盲审 Check 2 拦截后同步收口巴塞罗那 1,875 0% 静态行第 6 列（严格 0% 旁路：不保持 **`+7.3%–+13.0%`**，cap **`46% vs 3%`**）。
  3. 只读比对 `gpu1` `v20` 巴黎分片与历史 HPC 基准，核实全部 **`40/40` 逐种子**（种子 501–520）及 **`200/200` 逐事件**（事件 201–300）固定配时基准误差严格为 **`0.0` 车·时**。
  4. 编写 [`export_v20_paris_69_task_manifest.py`](../../scripts/paper_v21/export_v20_paris_69_task_manifest.py) 导出完整 69 条巴黎派发谱系 [`v20_paris_fix_complete_69_task_manifest.json`](../../artifacts/remote_evidence/v21_closure_20261215/manifests/v20_paris_fix_complete_69_task_manifest.json)（`t46197–t46265`：`16 done@gpu1` 覆盖全部 800 次、`12 failed@gpu2` 零残片、`41 cancelled@unassigned`）；将 `Table S4b` 改写为规范的“流向定义敏感性”（`turn excluded vs turn included`），明确限定 25 条配置横街路径-流向（`10+7+8`），补齐 `15%–25%` 胜率与探索性 8 检验 Holm `P = 0.0047–0.061`（`4/8 < 0.05`）。
- **核验证据**：`test_v21::test_03–test_05` 及盲审 Checks 2 & 5 `PASS`。

### 2.03 `N06`：四项实证定义与代码 1-to-1 对齐

- **本轮具体修改**：
  1. **NGSIM**：正文 Methods、SI Note 4 精确写明**放行前 0.5 s 至放行帧共 6 帧最大队尾距离 $\ge 10\,\mathrm{m}$**的周期保留规则（以及共享放行帧的增长定义）；`Fig. 1b` 彻底去除硬编码，动态读取 `Lankershim` 计数（`246 / 12 / 20 / 16 / 0`）。
  2. **加州 5-min**：5 个月整体传播比改由精确月度整数计数统一复算为 **`2.721, 2.769, 2.666, 2.395, 2.677`**；正文、Fig. 2 图注与 `Source_Data_Dictionary.csv` 明确 31 格网格计数（事故 `67,228 + 16 稀疏格 + 5 超界 = 67,249`，对照 `67,233 + 13 + 3 = 67,249`），Fig. 2a 标注改为 LaTeX `$\Phi \in [3, 100)$`（零缺字警告）。
  3. **UDOT Signal 7181**：正文与 Methods 明确 2 车道敏感性仅降低**南行**容量（`691` 南行楔区、`4,776` 亚临界、`4` 超临界，`22/46` 共同支撑类）。
  4. **巴黎 1-h**：正文、Methods 与 `Table S2b` 明确等长窗 `[t_s, t_c)` vs `[t_c, t_c + \Delta)`（1–24 h）及预未击中条件后击率 **`9/101 vs 22/135`**。
- **核验证据**：`test_v21::test_06` 及盲审 Check 4 `PASS`。

### 2.04 `N07`：`50/50` 全 DOI 聚焦文献升级与引用范围纠偏

- **本轮具体修改**：
  1. 在 [`build_v21_bibliography_and_archive.py`](../../scripts/paper_v21/build_v21_bibliography_and_archive.py) 中以经官方元数据与摘要核验的 **`Keyvan-Ekbatani, M., Carlson, R. C., Knoop, V. L. & Papageorgiou, M. (2021)`**（*Control Eng. Pract.* **110**, 104762, DOI `10.1016/j.conengprac.2021.104762`，Ref. 5）与 **`Jia, S., Kallus, N. & Yu, C. L. (2023)`**（`Preprint at https://arxiv.org/abs/2312.15574`，Ref. 17）替换 `gentile2010` 与 `loder2019`，保持精确 **`50/50`** 顺排。
  2. 统一为全部 **`50/50`** 条参考文献补齐经核验的 DOI / URL（`0` 条遗漏），将 Ref. 18（`Arora et al. 2026`）主文 DOI 置于 `; author correction` 之前；在导言行文对 3 篇预印本对称标注（`preprints [14, 15]` 与 `clustered preprint [17]`），并将讨论中对 Ref. 4（`Han et al. 2024`）的引用范围修正为 `rather than field trials or switchbacks [4, 18]`。
- **核验证据**：`test_v21::test_08`、[`v21_bibliography_verification_archive.md`](v21_bibliography_verification_archive.md) 及盲审 Check 7 `PASS`。

### 2.05 `N08–N10`：Fig. 6 `≥ 6.01 pt` 排版升级、SI 升序/符号统一与去黑话精炼

- **本轮具体修改**：
  1. **Fig. 6 原生版宽与字号升级**：[`v21_fig56_panels.py`](../../scripts/paper_v21/v21_fig56_panels.py) 将 Fig. 6 升级至原生 `6.93 in` 版宽，经 PyMuPDF 逐文本 span 核查嵌入主文 PDF 后**全部非下标字号 ≥ 6.01 pt**（显著高于 `v20` 的 `5.1 pt`），并在 Panel 6a 并列盐湖城同终点、Panel 6b 标注探索性交互 $I = +3.66\ [+0.77, +6.56]$。
  2. **SI 编排与符号统一**：修复 SI 首段引用为 `Supplementary Table S1a` / `Table S1b` / `Tables S1a–S20`；将 `### Table S2`（加州）置于 `### Table S2b`（巴黎四态）之前实现严格升序与同级标题；将 `Table S14` 第 5 列统一为 **`Aug. IPW20 − Always`**（`+50.76 [+42.72, +58.81]`）与主文/Fig. 6d/Table S17b 符号完全一致；修复 `Table S4b` `P =< 10^{-16}` 渲染笔误及 `Table S17a-2` 页尾孤题。
  3. **去黑话、去双重否定与排版收口**：主文压缩至 **14 页**（Abstract `148 w <= 150`，Intro `260 w`，Discussion `396 w`，MainProse `3,329 w <= 3,500`，Methods `1,744 w`，`0` 右溢，`0` 稀疏内页），SI **32 页**（`0` 右溢，`0` 稀疏内页，第 30 页实嵌 Fig. S1）；彻底清除 3 处双重否定、补齐 `t_1/t_2/ECE/LOO` 首次定义、统一 11 处数学负号、消除正文/SI/CSV 内全部工程与审计黑话（`shards / v21_..._audit.json / zero new SUMO / locked / frozen unified / fix re-verification / danton_fixed / P_old / P_new`）并写入永久自动拦截正则。
- **核验证据**：`test_v21::test_07, test_09, test_10`、`verify_v21_scientific_integrity.py`（`TOTAL_ERRORS=0`）及盲审 Checks 1, 6, 8 `PASS`。

### 2.06 `N11–N12`：独立只读盲审两轮验收、121 项单测与离线全等复现

- **独立盲审闭环**：启动独立只读盲审子代理（`cfaf4c1a-e654-4e15-9529-6258d984c6ee`）执行 8 项无上下文冷读审阅；首轮检出 8 项精细收口点（零重大科学/数值错误），全部手术级修复并全量重建后，二轮逐行复验裁定 **`PASS (8/8 checks closed; 0 open issues)`**。
- **全量技术门禁与离线复现**：`verify_v21_scientific_integrity.py` 通过 **`TOTAL_ERRORS=0`**（Lean 4 `29/29`、pytest `121/121`、`5,760` Source Data 项零差），`verify_v20_scientific_integrity.py` 同步 **`TOTAL_ERRORS=0`**（零回退）；[`run_v21_offline_reproduction_check.py`](../../scripts/paper_v21/run_v21_offline_reproduction_check.py) 实测 **`text/csv(byte)=15/15`、`png(byte)=7/7`、`pdf(text+pages+drawings)=2/2`**。

---

## 三、`v20.0`（`5dc1e45`）vs `v21.0` 全维度前后对比表

| 对比维度 | `v20.0` 基线（`5dc1e45`） | **`v21.0` 终稿（本轮）** | 实质变化与科学依据 |
| :--- | :--- | :--- | :--- |
| 新增 SUMO 仿真 | 800 次巴黎有界重算 | **0 次（纯只读深度核查）** | 严格遵循 Astra 建议不扩算例，聚焦统计支撑与口径精准度 |
| 时间×方向交互与末槽机制 | 仅报 4 单元边际显著性；“窗后发生”与“窗后出发”混同；未拆末槽 | **探索性 20 历史配对交互 $I = +3.66\ [+0.77, +6.56]$（$P_t=0.0157, P_W=0.0230$，`15/4/1`，LOO `[+3.03, +4.16]`）；严格分轨 `+9.86 = +7.00`（窗后出发）`+ +2.86`（更早出发）；末槽 4 `+6.11 vs +1.86`（`8/12`）vs 1–3 槽 `90.7%`；新增 `Table S16e`** | 直接以配对检验支撑核心交互机制，区分队列自发持续与跨阻塞放大 |
| 跨城对称披露 | 摘要/Fig. 6a 以巴塞罗那为主，盐湖城同终点披露不充分 | **摘要、Results §6、Fig. 6a、Table 1 与 `Table S16e` 全面并列盐湖城同终点（0% `+48.52 [-58.85, +155.88]`, 20% `-54.49 [-175.41, +66.42]`）** | 诚实界定为条件性走廊机制而非普适定律 |
| 主文展示项与 Table 1 纠偏 | 8 展示项（6 图 + 2 表）；Table 2 巴黎 0% 行误填 20% `+3.43%` | **精简为 7 展示项（Figs. 1–6 + Policy Table 1，证据总览移入 `SI Table S1a`）；巴黎 0% 修正为 `+2.00%` 跨零（同旁路 `+0.53%–+2.00%`），BCN 1,875 0% 严格收口至 `+7.3%–+13.0%` 与 `cap 46% vs 3%`** | 根除跨旁路混行，主文结构更符合 *Nature Cities* 规范 |
| 巴黎基准全等与任务谱系 | 基准误差报告 $\le 4.7\times 10^{-5}$；仅归档 42 条派发记录；`OLD/FIXED` 标签 | **逐例核实 `40/40` 逐种子 + `200/200` 逐事件固定配时严格 `0.0` 车·时误差；完整导出 `69` 条派发谱系（`16/12/41`）；`Table S4b` 升格为流向定义敏感性（25 路径、胜率 `15%–25%`、探索性 Holm `0.0047–0.061`）** | 彻底消除基准漂移疑虑与调度谱系缺口 |
| 四项实证代码口径 | NGSIM 写“放行时”；CA 月比二次相除且缺 31 格计数解释；UDOT 未点明仅南行；巴黎缺等长窗与 `9/101` | **NGSIM 6 帧最大值规则 + 动态 Lankershim；CA 整数月比 `2.721, 2.769, 2.666, 2.395, 2.677` + 31 格全计数（`+16+5 / +13+3`）；UDOT 仅南行 2 车道与 `22/46`；巴黎 1-h 等长窗与 `9/101 vs 22/135`** | 实证方法描述与底层生产代码 1-to-1 对齐 |
| Fig. 6 字号与 SI 编排 | Fig. 6 最低 `5.1 pt`；`Table S2b` 位于 `Table S2` 前；`Table S14` 符号相反 | **Fig. 6 原生 `6.93 in` 且嵌入 PDF 非下标全字号 `≥ 6.01 pt`；`Table S2` 严格先于 `Table S2b`；`Table S14` 统一为 `Aug. IPW20 − Always` (`+50.76`)** | 出版级可读性与全稿跨表符号零冲突 |
| 文献谱系与 DOI 一致性 | `50/50` 含 `gentile2010 / loder2019`；24/50 缺尾缀 DOI；Ref. 18 DOI 次序倒置 | **`50/50` 新增 `Keyvan-Ekbatani 2021` & `Jia 2023 [Preprint]`；`50/50` 全统一官方 DOI/URL；Ref. 18 主文 DOI 置于勘误前；Ref. 4 准确界定为 `field trials`** | 文献谱系更精准，格式与链接完全统一 |
| 合约单测与 Source Data | `pytest 111/111`；`116` 系列 / `2,503` 行 / `5,532` 项 | **`pytest 121/121`；`122` 系列 / `2,610` 行 / `4,699` 数值格 + `1,061` 文本标签 = `5,760` 项零差** | 全面固化 `N01–N12` 回归防线 |
| 主文与 SI 篇幅与卫生 | MS `16 pp`（Abs `149 w`, Prose `3,421 w`, Meth `1,569 w`）；SI `31 pp`；含残余双重否定与 `shards/danton_fixed` | **MS `14 pp`（Abs `148 w`, Intro `260 w`, Disc `396 w`, Prose `3,329 w`, Meth `1,744 w`）；SI `32 pp`（Fig. S1 实嵌 p. 30）；`0` 右溢 `0` 稀疏内页；盲审复验 `PASS 8/8`** | 篇幅更紧凑，语言与源数据彻底去工程化 |

---

## 四、`50/50` 聚焦参考文献双轴核验台账

完整 50 篇逐条记录归档于 [`v21_bibliography_verification_archive.md`](v21_bibliography_verification_archive.md) 与 [`v21_verified_bibliography.json`](../../paper/v21_verified_bibliography.json)。

- **本轮精确替换（`+2 / -2`，保持 `50/50` 顺排且全员带官方核验 DOI/URL）**：
  - **新增**：
    1. `keyvanekbatani2021_perimeter`（Ref. 5）— `Keyvan-Ekbatani, M., Carlson, R. C., Knoop, V. L. & Papageorgiou, M. Optimizing distribution of metered traffic flow in perimeter control: Queue and delay balancing approaches. *Control Eng. Pract.* **110**, 104762 (2021). https://doi.org/10.1016/j.conengprac.2021.104762`
    2. `jia2023_clustered_switchback`（Ref. 17）— `Jia, S., Kallus, N. & Yu, C. L. Clustered switchback designs for experimentation under spatio-temporal interference. Preprint at https://arxiv.org/abs/2312.15574 (2023).`
  - **移除**：`gentile2010`、`loder2019`（保留上游核心方法文献 `yperman2007`、`daganzo1994/1995/2007`、`geroliminis2013`、`kouvelas2017`、`boeing2025`）。
- **双轴独立计数（实时读取 `paper/v21_verified_bibliography.json`，总计 `50`）**：
  - **`verification_tier`（文献阅读核验层级）**：`official_metadata_and_abstract = 40`、`fulltext_relevant_sections = 6`、`repository_record_and_metadata = 2`、`official_metadata_only = 1`、`author_manuscript_and_metadata = 1`；
  - **`claim_support_status`（论点支撑审计状态）**：`carried_forward_not_fulltext_audited = 23`、`primary_source_verified = 4`、`abstract_verified = 4`、`verified_for_specific_claim_in_v13 = 3`、`verified_for_specific_claim_in_v14 = 3`、`verified_for_specific_claim_in_v19 = 3`、`abstract_and_intro_verified = 2`、`verified_for_specific_claim_in_v16 = 2`、`verified_for_specific_claim_in_v21 = 2`、`verified_for_specific_claim_in_v15 = 1`、`verified_for_specific_claim_in_v17 = 1`、`verified_for_specific_claim_in_v18 = 1`、`verified_for_specific_claim_in_v20 = 1`。

---

## 五、与三篇已发表 *Nature Cities* 论文的客观四维对标（严格沿用 Astra 原标尺）

严格沿用 Astra 原始四列标尺与三篇已发表论文精确分项锚点（编辑/同行判断标尺，非录用概率；本轮不自评新分，明确陈述真实补齐项与客观剩余差距）：

| 论文 / 版本 | 重要性与深度 | 创新与贡献 | 可读性 | 期刊匹配度 | 均分 | 客观定位与剩余差距 |
| :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| Arora et al. (*Nat. Cities*, 2026) 十城导航干预 | 9.0 | 8.5 | 8.5 | 9.5 | **8.88** | 强在十城真实在线导航交替试验与实测邻近外溢 |
| Wang, Saiz & Li (*Nat. Cities*, 2024) 全球城市自然分割 | 8.5 | 8.5 | 8.5 | 9.0 | **8.63** | 强在全球大规模跨城统一实证指标 |
| Fang et al. (*Nat. Cities*, 2026) 306 城洪水级联损失 | 8.5 | 8.0 | 8.0 | 9.0 | **8.38** | 同属模型反事实，强在广域跨城覆盖与本地/外溢损失清晰分离 |
| 本稿 `v20.0`（Astra 独立实评） | 8.5 | **8.5** | 8.0 | 8.0 | **8.25** | 创新贡献已获认可提升至 `8.5`；扣分点集中在 Table 2 巴黎混行、缺直接交互检验、出发批次表述混同、Fig. 6 字号及 8 展示项密度 |
| **本稿 `v21.0`（本轮修订后，待独立复评）** | **已补齐核心机制直接检验与基准全等** | **探索性配对交互 + 末槽拆分 + 跨城条件边界** | **7 展示项 / 14 页 / Fig. 6 `≥ 6.01 pt` / 盲审 `8/8`** | **四步评估协议与三城证据边界高度聚焦** | **待独立复评** | **已彻底闭环 Astra `v20` 全部最高/高优先级统计、口径与版面缺口；客观剩余差距仍在“完整闭环控制后果来自三城高保真映射仿真而非多城真实道路随机切换干预”，不宣称四维全面领先，诚实以城市交通机制与评估协议论文冲击 *Nature Cities*** |

---

## 六、三级复现边界、诚实离线重算回执与 `v21.0` 本地提交 SHA-256 存证清单

### 6.1 三级复现边界

- **Tier A（完整 Git 仓库离线重算 `v21.0` 全部交付物）**：基于完整本地检出（含 `v8..v16` 与 `v20` 冻结证据 JSON、`v21_time_approach_interaction_audit.json`、`v20_paris_fix_complete_69_task_manifest.json`、`ne_110m_land.geojson`、真实三城 `.net.xml`、`tests/test_v10..v21`、`CascadeWaveTheorems.lean` 与 `scripts/paper_v21/`），一键离线重跑以下命令即可 100% 重算并校验全部 `v21.0` 交付物：
  ```powershell
  python scripts/paper_v21/run_v21_offline_reproduction_check.py
  ```
- **Tier B（上游远程只读审计与微观仿真再生）**：复现 `v21` HPC 逐历史交互提取与巴黎基准比对需只读访问归档 HPC/gpu1 分片并运行 [`extract_v21_hpc_v14_interaction.py`](../../scripts/paper_v21/extract_v21_hpc_v14_interaction.py)；重跑底层微观仿真需安装 Eclipse SUMO 1.25.0 并运行 `scripts/remote/v8..v15` 及 `scripts/remote/v20_closure/`。
- **Tier C（上游公开现场档案）**：NGSIM（FHWA 2016）、UDOT Signal 7181、California TraffiDent（NeurIPS 2025 + XTraffic GitHub + 作者 Kaggle 入口，5 个实评月份）、Paris Open Data、Austin Open Data、Barcelona 2024 流量计与 40 城 OpenStreetMap 原始输入均来自公开官方档案。

### 6.2 实测前后复现对比回执（[`v21_reproduction_verification_receipt.json`](../../artifacts/remote_evidence/v21_closure_20261215/manifests/v21_reproduction_verification_receipt.json)）

- 文本 / CSV / JSON 产物：**`15/15` SHA-256 字节全等**；
- 图件 PNG 产物：**`7/7` SHA-256 字节全等**；
- 主文与 SI PDF 抽取全文 SHA-256、页数与 PyMuPDF 矢量绘图对象总数：**`2/2` 一致**（`manuscript_v21_nature_cities.pdf`: `14 pp`, `drawings=2,633`, `extracted_text_sha256:88f1c75e37cefefa`; `supplementary_information_v21.pdf`: `32 pp`, `drawings=655`, `extracted_text_sha256:088e42cbda460517`；**显式声明不宣称 PDF 原始字节或逐像素全等**）；
- 全流程子步骤 `6/6` 返回码 `0`，末端 `verify_v21_scientific_integrity.py` 通过 **`TOTAL_ERRORS=0`**（Lean 4 `29/29`、pytest `121/121`、`5,760` Source Data 项零差），且 `verify_v20_scientific_integrity.py` 同步 **`TOTAL_ERRORS=0`**（零回退）。

### 6.3 本轮 `v21.0` 新增及更新文件 SHA-256 存证清单（全部纳入本次本地提交）

| 类别 | 文件路径 | SHA-256 前 16 位 | 字节数 |
| :--- | :--- | :--- | ---: |
| 触发独立审阅（Markdown，24 章） | `docs/audits/paper1_v20_independent_review_and_revision_plan_20261215.md` | `2c7503ea26f7e3fa` | 46,778 |
| 触发独立审阅（24 页 PDF） | `output/pdf/paper1_v20_independent_review_and_revision_plan_20261215.pdf` | `765f6e75f17c2885` | 715,655 |
| 锁定执行方案（`N01–N12`） | `docs/first_paper_v21_targeted_pre_submission_revision_plan_2026-12-15.md` | `e297139346b59004` | 15,608 |
| 20 历史交互/末槽/巴黎全等只读审计 JSON | `artifacts/remote_evidence/v21_closure_20261215/v21_time_approach_interaction_audit.json` | `33b8e68909625268` | 192,648 |
| 巴黎 69 条完整派发谱系清单 | `artifacts/remote_evidence/v21_closure_20261215/manifests/v20_paris_fix_complete_69_task_manifest.json` | `79e833dc9f9d3e1e` | 96,634 |
| 离线确定性重算回执 | `artifacts/remote_evidence/v21_closure_20261215/manifests/v21_reproduction_verification_receipt.json` | `1925c8407c09cc3d` | 4,403 |
| 书目库（`50/50`，含 `Keyvan-Ekbatani 2021 / Jia 2023`） | `paper/v21_verified_bibliography.json` | `3c1640fd51ccbca6` | 31,956 |
| 书目核验档案 | `docs/audits/v21_bibliography_verification_archive.md` | `48ee9393a09f2c16` | 16,687 |
| 主文终稿 Markdown | `paper/manuscript_v21_nature_cities.md` | `b61873dacc3fdbeb` | 62,444 |
| 主文终稿 LaTeX | `paper/manuscript_v21_nature_cities.tex` | `baeaad60dd2841cc` | 69,601 |
| 主文终稿 PDF（14 pp） | `paper/manuscript_v21_nature_cities.pdf` | `6c65ccae7f24f428` | 784,801 |
| SI 终稿 Markdown | `paper/supplementary_information_v21.md` | `aed083be9255506e` | 148,917 |
| SI 终稿 LaTeX | `paper/supplementary_information_v21.tex` | `1ba28f1c401616f7` | 169,735 |
| SI 终稿 PDF（32 pp） | `paper/supplementary_information_v21.pdf` | `2c29831b5235b265` | 514,736 |
| 合同回归单测（10 项，`v10..v21` 共 121 项） | `tests/test_v21_scientific_contracts.py` | `73497e4b1cdc8ee3` | 15,234 |
| 证据台账（`21.0.0`） | `evidence_ledger/claim_evidence_ledger.yaml` | `f8a379906dcf17fe` | 12,334 |
| 项目工作记录 | `AGENTS.md` | `be44f5d4cbce8bab` | 175,662 |
| 本溯源与前后对比总报 | `docs/audits/paper1_v20_to_v21_comprehensive_traceability_and_comparison_report_20261216.md` | 本文件（随本次提交入库） | New |
| 构建、提取与校验脚本（10 个） | `scripts/paper_v21/{extract_v21_hpc_v14_interaction,export_v20_paris_69_task_manifest,build_v21_bibliography_and_archive,generate_nature_v21_figures,v21_fig56_panels,build_si_v21,build_manuscript_v21,build_nature_v21_pdfs,verify_v21_scientific_integrity,run_v21_offline_reproduction_check}.py` | `8af5efa6` / `b395a964` / `fd0c0e68` / `17f482c8` / `5694f46c` / `22676477` / `13db7b06` / `10e36f13` / `81bebcb9` / `1a7f79e0` | 10 files |
| 图件终稿（14 个） | `paper/figures_v21/Fig{1..6,S1_osm40}.{png,pdf}` | PNG `7/7` 离线重算 SHA-256 字节全等 | 14 files |
| Source Data（9 个） | `paper/source_data_v21/{Source_Data_Fig1..6,Source_Data_FigS1_osm40,Source_Data_Dictionary}.csv` + `plotted_series_manifest.json` | `122` 系列 / `2,610` 行 / `5,760` 项零差 | 9 files |
| 既有跨版本核心依赖 | `artifacts/remote_evidence/v8..v20`、`artifacts/local_data/real_osm_v4/*.net.xml`、`artifacts/local_data/global_osm_v9/ne_110m_land.geojson`、`scripts/remote/v8..v20`、`formal_proofs/CascadeWaveTheorems.lean`、`tests/test_v10..v20` | 已全部位于基线提交 `5dc1e45` 及前序提交中且零改动 | Verified tracked |

---

## 七、投稿系统上线前作者端待确认项

以下项目须由通讯作者及全体作者于 *Nature Cities* 投稿系统填写签署，本轮未代填：

1. 作者姓名、署名顺序、所属单位、通讯作者邮箱与 CRediT 贡献声明；
2. 基金资助编号、利益冲突声明与按期刊政策如实填写的 AI 辅助工具使用披露；
3. 审稿期可实测打开的只读代码与数据仓库链接（含软件开源许可证及录用后公开 DOI 归档计划），并核实不含受限第三方原始数据的未授权再分发。
