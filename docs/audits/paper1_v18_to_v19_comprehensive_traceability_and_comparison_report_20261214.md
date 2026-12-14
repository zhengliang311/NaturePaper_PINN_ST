# Paper 1 `0cf75ee`（`v18.0`）→ `v19.0` 完整推进、修改、科学依据与前后复现对比可追溯报告（2026-12-14 归档）

- **报告生成时间**：`2026-12-14 11:34:00 +0800`
- **审阅基线版本（`v18.0` 本地锚点）**：
  - **`0cf75ee`**（`0cf75eec81046e02007a24bdc495bbc7be5f82bf`，`2026-12-13 11:49:09 +0800`，`feat(paper1-v18.0): zero-new-sim final scientific alignment closure (K01-K10, BCN 4b 7-arm split, CA rate/PPV/Table1/2.91 wedge, prod 20s-mean & v12 cross-shift tests, 53/53 refs incl. Heydecker 2004, Lean 29/29, pytest 91/91, offline 15/15+7/7+2/2 receipt, TOTAL_ERRORS=0)`）
  - 分支：`codex/v2.2-t1-integrated-v8`（**严格本地 commit，从未执行 `git push`**）
- **触发独立审阅来源**：GPT-6.3 Astra 对 `0cf75ee` 的独立系统审阅与定向修订方案（Markdown：[`paper1_v18_independent_review_and_revision_plan_20261213.md`](paper1_v18_independent_review_and_revision_plan_20261213.md)，`sha256:82ea9e36f40c1c1e`，`38,244 B`；16 页 PDF：[`paper1_v18_independent_review_and_revision_plan_20261213.pdf`](../../output/pdf/paper1_v18_independent_review_and_revision_plan_20261213.pdf)，`sha256:421ef402a6fe19a1`，`419,170 B`；历史四维评分 **`8.5 / 8.0 / 8.0 / 8.0 = 8.13/10`**，总体结论：“保留研究，作一次实质性定向修订后再投《Nature Cities》……本轮不派仿真。”）
- **本轮执行方案**：[`first_paper_v19_substantive_pre_submission_revision_plan_2026-12-13.md`](../first_paper_v19_substantive_pre_submission_revision_plan_2026-12-13.md)（`sha256:2189cd7c051b21e6`，`8,332 B`，**零新仿真**，完整闭环 **`L01–L12`**）
- **零新仿真与历史保全声明**：本轮严格遵从 Astra §01 与 §16 建议，**提交 `0` 条新 HPC/SUMO 仿真作业**；主仿真规模维持 `13,992` 次主试验（+ `1,000` 次辅助外生压力测试）及既有分列同种子反事实重放不变。经 `git diff --name-only 0cf75ee` 与复跑 `verify_v18_scientific_integrity.py` 核实，全部既有 `v10–v18` 主文、SI、图件、Source Data、脚本与历史方案**零改动原样保留**（仅对共享 [`formal_proofs/CascadeWaveTheorems.lean`](../../formal_proofs/CascadeWaveTheorems.lean) 顶部注释头做了 `15 -> 29` 纯注释同步，29 条定理代码零改动，`verify_v18_scientific_integrity.py` 仍通过 `TOTAL_ERRORS=0`）。
- **有界核验门禁范围声明**：[`verify_v19_scientific_integrity.py`](../../scripts/paper_v19/verify_v19_scientific_integrity.py) 返回 **`TOTAL_ERRORS=0`** 仅代表脚本内置的有界内部技术一致性断言全部通过（Lean 4 `29/29` 零警告零 `sorry` 零自定义公理、pytest `101/101` [含直接导入运行生产模块 `FairNEMAControllerV8`、`CausalClearanceDetector`、`_apply_sawh_step` 与 `v12` 跨班更新函数的实时断言]、格式与字数上限、`50/50` 顺排参考文献、禁用行话与 `v15/v16/v17/v18` 回归正则、`5,430` 项 Source Data 逐点校验、SI PDF Fig. S1 矢量对象 `drawings=484` 与零占位符检查、无 `figures_v17/v18` 残留引用检查、双 PDF 零右溢且零稀疏内页），并额外引入独立只读盲读审核（subagent `6ece3c5f-0afd-471d-b99c-9f402d039f01`）完成二轮实证修补；**不等同于外部独立同行评审、50 篇文献逐句全文核验，或真实城市走廊现场控制闭环验证**。

---

## 一、总览与推进动因：`0cf75ee`（`v18.0`）→ `v19.0`

### 1.1 完整本地 Git 演化链（严格本地提交，从未执行 `git push`）

| 提交哈希 | 本地提交时间（+08:00） | 里程碑 | 核心演化摘要 |
| :--- | :--- | :--- | :--- |
| `ee28e29` | `2026-12-05 12:06:32` | v8.0 科学闭环 | 关闭 `F01–F24`、巴塞罗那零调参迁移与 H2→H3 共形耦合 |
| `40b2cf1` / `3c0960c` | `2026-12-05 15:04–17:04` | v9.0 定稿与归档 | 全球 40 城 OSM 形态学图谱 + 1,000 次动态多事件 SUMO |
| `8f1f564` / `1111b6a` / `a6dd1eb` | `2026-12-05–06` | v10.0 / v10.1 | 同钟在线回放、转向级压力基准、IPW 探测与官方 BCN 2024 线圈（`8,540` 次） |
| `145d5a1` / `5ef0e93` | `2026-12-06 21:11–22:05` | v11.0 交付与归档 | `R01–R30` 修订、Lean `22/22`、BCN 2×2 单因素析因（`11,212` 次） |
| `daa9ec9` / `4012f55` / `2b6122d` | `2026-12-07–08` | v12.0 事前锁定与交付 | `V12-C1a/C1b` 连通队列端点与连续 90-min 班次（`13,992` 次主试验） |
| `ff5e27b` / `830e15f` / `a2bcf07` | `2026-12-08 12:09–16:44` | v13.0 精确因果收口 | `t=0` 同前缀重放门禁、三纯世界无混合覆盖与 `5,400 s` Shapley 分解 |
| `e7096e2` / `e2cb2f3` / `22f859d` / `fa8f649` | `2026-12-08–09` | v14.0 同账本精修 | 撤回 92.7% 标签；`V14-C1` 严格同账本 $J(h)$ 分时与空间队列分解；6 主图 + 2 表 |
| `f113386` / `6883caf` / `88b2b35` / `063dc69` | `2026-12-10 10:46–12:02` | v15.0 定点收口 | `V15-C2` 排除巴黎死端 + 路口内链敏感性、9 行 `Table S7b`、精确符号翻转 $P$、Lean `28/28`、`61/61` 单测 |
| `fa2274c` | `2026-12-10 16:58:27` | v16.0 投稿就绪收口 | `H01–H12`、Lean `29/29`、`71/71` 单测、Farey(16) `Table S15`、SI Fig. S1 实嵌、`algorithm2e` S1/S2、独立盲读验收 |
| `15e6a0d` | `2026-12-11 16:09:02` | v17.0 最终口径对齐 | `J01–J10`、NGSIM 双时钟分离、加州变窗 $2\Delta$、撤限流与观测解耦、恢复后保持期、Fig. S1b 4 列与 Fig. 6 20 历史差、`Huang 2016` 与 `52/52` 文献、`81/81` 单测 |
| **`0cf75ee`** | **`2026-12-13 11:49:09`** | **v18.0 科学口径对齐（本轮基线）** | `K01–K10`、BCN Fig. 4b 七臂分离、加州报警率/PPV/表 1 拆行与精确 `2.91` 楔区比、生产级 20-s 尾随均值检测器与跨班参数直测、`Heydecker 2004` 与 `53/53` 文献、`91/91` 单测 |
| **本轮 `v19.0` 本地提交** | **`2026-12-14`** | **v19.0 零新仿真投稿前实质修订定稿** | 闭环 Astra `v18` **`L01–L12`** + 独立盲读二轮实证勘误（单对照核心发现重构 `0/44` 翻转 vs `+13.96 = +5.74 + +5.19 + +3.03`、Fig. 1b 完整 148 周期含 5 条负缩退、Fig. 1c 类内加权 vs 汇总风险差拆分、Fig. 1d 全路段反转与 LTM 拒入、Fig. 2a 零对照 `NA` 与 `35.65%` zoom、加州完整次站/缺失占有率/三月份 `M=37,44,29`、Fig. 4a 均值蓄车比与全量 174 边、Fig. 4b 盐湖城冻结对称 vs 标定定向区分、Table S5 四象限 `8.95%–53.40%` 含两项反向阈值单页排版、完整 1-s 绿时执行映射与生产代码直测、`Table S10` 恢复 `q=25%`、`50/50` 最邻近文献新增 `Noaeen 2021 / Han 2024 / Wei 2021`、Lean 头注释同步至 `29` 条）、`101/101` 单测、`TOTAL_ERRORS=0` |

### 1.2 推进动因与源码逐行核实（为什么必须在 `v18` 之后再做这一轮实质修订？）

GPT-6.3 Astra 对 `0cf75ee`（`v18.0`）的 16 页独立审阅确认：`v18` 修补了 `v17` 的三处核心错归且无足以认定主观造假的证据，同时借助 20 条历史配对差复算确认巴塞罗那主发现（`+13.96 [+6.42, +21.49]`、`+5.74 + +5.19 + +3.03 = +13.96`、`0/44` 标签零翻转）真实成立；但同时揭示了此前技术门禁（`TOTAL_ERRORS=0`）未能发现的 **8 项深层数据-图表-统计对应与算法完整度缺陷**。逐行核查本仓库生产代码与冻结 JSON 后，全部 8 项问题 **100% 属实**：

1. **Fig. 1b 截断 5 条负增长周期**：核查 `Source_Data_Fig1.csv`（`1b_cycles`）证实 `148` 条 Peachtree 周期范围为 `-23.31` 至 `+44.72` m，但 `v18` 直方图起点为 `-12.5` m，漏画了全部 5 条 `<-12.5` m 队尾缩退周期（`-23.31, -21.09, -20.26, -18.05, -14.14` m），导致柱高之和仅为 `143`；同时遗漏 Lankershim $\ge 10\,\mathrm{m}$ 计数 `12/246`。
2. **Fig. 1c 点估与置信区间属于不同估计量**：核查 `v8_r1a` 冻结汇总证实，类内加权差为 `+5.36, +2.67, +2.03, +0.75` pp（置换检验 $P = 0.0005, 0.0671, 0.0188, 0.4089$，无自助法 CI），而汇总风险差为 `+5.53, +5.53, +2.07, +2.07` pp（带聚类自助 95% CI `[3.28, 7.79]`、`[3.22, 7.96]`、`[0.56, 3.64]`、`[0.50, 3.73]`）；`v18` 把 `+2.67` 与 `[3.22, 7.96]`、`+0.75` 与 `[0.50, 3.73]` 混配在同一误差棒中。
3. **Fig. 1d 未披露映射函数与全路段前二反转**：核查 `v10_r1_udot_matched_boundary_summary.json` 证实，4-h/108-s/点队列均以 $\min(1, Q/K_{\mathrm{zone}})$ 映射到停车区占有率，5 月 1–18 日 LTM 较共享入流上限额外拒入 `1.3417` 辆（`0.0012%`），且改用全路段平均占有率映射后前两名反转（LTM **`0.5598`** 优于 CTM **`0.5662`**）。
4. **Fig. 2a 人工 $\varepsilon$ 造出虚高有限风险比 + 加州缺失占有率放宽条款未披露**：核查 `h1_pooled_5m_phase_grid_2d` 证实，5 个零对照格（均位于 $\Phi < 1.0$）因分母加极小正数 $\varepsilon$ 生成了 `79.365, 256.410, 612.245, 344.828` 等无意义有限风险比；zoom 外 $\Phi \in [3, 100)$ 占 `35.65%`（`23,976` 对）；同时加州次站规则（首站 $\le 2.4$ km、站距 $\ge 350$ m、次站 $\le 6.5$ km）、缺失占有率放宽第三条件、11 月样本漏斗（`14,333 -> 除 364 -> 13,969 [含 9 部分缺失] -> 13,940 + 29`）及三月份删失数（`M = 37, 44, 29`）尚未写全。
5. **Fig. 4a 物理量误标为“峰值占有率”且 `<0.03` 监测边染灰**：核查 `v8_r3_spatial_maps.json` 与底层工作器证实，地图存档值实为 `[t_0+180, t_c+300)` s 内 96 个 5-s 采样点的 5 种子**时间平均蓄车比** $\min(1, N_e / \max(1, L_e n_e / 7))$（合计 `76 + 33 + 65 = 174` 条严格正均值监测边，无零值），其中 `33/3/30` 条 `<0.03` 的低蓄车监测边在 `v18` 中被染成与未监测街道相同的灰色；Fig. 4b 盐湖城 0% `SA_WH` 是 `n=30, 4,000` 次重抽样的冻结对称软保持（`+13.95% [-14.27, +51.86]%`），需与 `n=20` 的标定定向软保持（`-45.88` 车·时 / `-23.9%`）区分。
6. **Table S5 上限漏报（`24.13%` vs `53.40%`）且两项反向阈值归类有误**：核查 `v11_b1_identity_and_stats_closure.json`（`v10_2b_ppv_four_quadrant_closure`）全部 40 单元证实，20 个无事件单元中 18 个有标准下阈值，跨度为 **`8.95%–53.40%`**（含 `26.39%, 28.19%, 48.46%, 53.40%`），2 个无有益区间；20 个短阻塞单元中 10 个全正、8 个标准下阈值（含 `80.34%` [`Q_++=48.8%`]）、**2 个为反向阈值**（$G < 0, C < 0$，0% 冻结对称软保持：120 s 须 **`p < 39.03%`**，180 s 须 **`p < 0.17%`**）。
7. **摘要与 Fig. 6 混合策略对照 + 缺 1-s 绿时执行映射与 `Table S10` `q=25%`**：`v18` 摘要将相对删失更新的 `+13.96` 与相对始终限流的 `+5.73` 并置，未突出巴塞罗那 **44 次实际探测零翻转（`0/44` vs $\pi_0$）却在同一对照下合计 `+5.74 + +5.19 + +3.03 = +13.96`** 这一最具城市治理穿透力的发现；生产绿时执行函数 `_apply_sawh_step` 与 `FairNEMAControllerV8` 的完整 1-s 映射公式未写入正文/SI；`Table S10` 漏列 `q = 25%` 档位。
8. **独立只读盲读审核（`L12`）二轮实证拦截**：首版 `v19` 建成后，独立只读盲读子代理（`6ece3c5f-0afd-471d-b99c-9f402d039f01`）仅凭拟投稿材料额外揪出 **3 处真实细节笔误**（MS L48 把 5 个零对照格误写到 $\Phi \in [3, 100)$ 而非 $\Phi < 1.0$；MS L161 将 Fig. 4b 的 `4,000` 次重抽样窄写为“$n=30$ v8 hold arms”而非覆盖 10 根 `n=20–30` 保持/不保持柱且暴露了草稿标签 `v8`；MS L145 把 `(mph)` 误置于无量纲占有率 $o_{90}$ 之后）及 **6 处术语/清晰度尾项**（SI `pre-registered` vs MS `pre-specified` 统一、主图注去 `SA_WH`、正文/可用性去 `legacy/shard/workers`、巴塞罗那手算样例补全保持期 2nd-hop `45/35 s`/局部 `52/28 s`/上限 `1,260 s`、盐湖城定向同时标 `-45.88 veh-h / -23.9%`）。全部 9 项已立即修补并重跑全链路复验归零。

---

## 二、`L01–L12` 逐项推进记录、具体修改、科学依据与核验证据

### 2.01 `L01`：Fig. 1b 完整 148/148 周期分布与 Lankershim `12/246`

- **基线 (`v18.0`) 问题**：直方图仅涵盖 `[-12.5, 47.5]` m（`sum = 143`），截去 5 条队尾缩退周期；缺少 Lankershim $\ge 10\,\mathrm{m}$ 计数。
- **修改依据与科学理由**：`Source_Data_Fig1.csv` `1b_cycles` 完整记录全部 148 条 Peachtree 周期（`min = -23.31` m），省略单侧负缩退会制造方向性展示偏差。
- **本轮具体修改**：在 [`generate_nature_v19_figures.py`](../../scripts/paper_v19/generate_nature_v19_figures.py) 将 `1b_hist` 扩展为 29 柱 `[-25.0, 47.5]` m 并加入硬断言 `assert sum(counts) == 148`；在正文 Results §1、Fig. 1b 图注与 SI Note 4 同步披露 `148/148`（`-23.31` 至 `+44.72` m，含 5 条 `<-12.5` m 缩退）与 Lankershim **`12/246`**（$\ge 10\,\mathrm{m}$）。
- **核验证据**：[`test_v19_scientific_contracts.py`](../../tests/test_v19_scientific_contracts.py) `test_01` 验证 `len(1b_cycles)==148`、`sum(1b_hist)==148`、5 条 `<-12.5` m 及 `12/246`；[`Fig1.png`](../../paper/figures_v19/Fig1.png) 目视零遮挡通过。

### 2.02 `L02`：Fig. 1c 双估计量严格拆分与 Fig. 1d 映射/全路段反转/LTM 拒入

- **基线 (`v18.0`) 问题**：Fig. 1c 混合类内加权点估与汇总风险差 CI；Fig. 1d 缺 $\min(1, Q/K_{\mathrm{zone}})$ 映射说明、全路段反转结果与 5 月 1–18 日 LTM 额外拒入量。
- **修改依据与科学理由**：类内加权差与汇总风险差针对不同统计目标，不可拼接为同一误差棒；停驶区 RMSE 排序同时受波动力学与状态-占有率映射影响，必须透明报告全路段映射反转。
- **本轮具体修改**：在 [`generate_nature_v19_figures.py`](../../scripts/paper_v19/generate_nature_v19_figures.py) 将 Fig. 1c 下半图与 `Source_Data_Fig1.csv` (`1c_cluster`) 拆分为 `udot_2lane_within_cluster_weighted`（柱 + 置换 $P$，CSV `ci_lo/ci_hi` 留空）与 `udot_2lane_pooled_risk_diff`（青色菱形 + 聚类自助 95% CI）；正文/Methods/SI Note 4 完整披露 $\min(1, Q/K_{\mathrm{zone}})$、5 月 1–18 日 LTM 额外拒入 `1.3417` 辆（`0.0012%`）及全路段映射反转（LTM **`0.5598`** vs CTM **`0.5662`**）。
- **核验证据**：`test_v19::test_02` 实测双序列分离、空 CI 合约与 `0.5598 / 0.5662 / 1.3417` 披露。

### 2.03 `L03`：Fig. 2a 清除人工 $\varepsilon$ 风险比与加州完整监测站/缺失占有率/三月份删失披露

- **基线 (`v18.0`) 问题**：5 个零对照格输出人为有限风险比；未写全加州次站距离规则、缺失占有率放宽条款、11 月样本漏斗与 5/10/11 月 `M`。
- **修改依据与科学理由**：零对照率下的率比数学上无定义，加 $\varepsilon$ 会制造虚假极值；加州结局定义需完整可复算。
- **本轮具体修改**：在 [`generate_nature_v19_figures.py`](../../scripts/paper_v19/generate_nature_v19_figures.py) 将 5 个零对照格全部设为 `rr=NA_zero_ctrl` 并导出完整 `n_inc, n_ctrl, inc_rate, ctrl_rate`，标注 zoom 范围与 $\Phi \in [3, 100)$ 占 `35.65%`；Fig. 3b 图例与 CSV `aux` 标全 `M = 37, 44, 29`；正文 Results §2–3、Methods §2 与 SI Note 2 补齐次站距离（`<=2.4 km, >=350 m, <=6.5 km`）、缺失占有率放宽第三条件、11 月样本漏斗（`14,333 -> 除 364 -> 13,969 [含 9 部分缺失] -> 13,940 + 29`）与传播完整度窗口 `t_c + max(60 min, Delta)`；并在盲读复核后修正 MS L48 精确区隔 `Phi in [3, 100)`（35.65%）与 `Phi < 1.0`（5 个零对照格）。
- **核验证据**：`test_v19::test_03` 验证 5 格 `NA_zero_ctrl`、彻底清除 `79.365/256.410/612.245/344.828` 并核验全部加州披露项。

### 2.04 `L04`：Fig. 4a 时间平均蓄车比全量 174 边重绘与 Fig. 4b 种子/重抽样与软保持分支区分

- **基线 (`v18.0`) 问题**：Fig. 4a 误标为“峰值占有率”且将 `<0.03` 低值监测边混入灰色底图；Fig. 4b 未区分各柱种子数与重抽样数，正文未把图上盐湖城 0% 冻结对称 `+13.95%` 与标定定向 `-23.9%` 区分开。
- **修改依据与科学理由**：存档数据为 `[t_0+180, t_c+300)` s 5 种子均值蓄车比（`174` 条严格正均值监测边），必须名实相符且不得把低蓄车监测路网伪装为未监测。
- **本轮具体修改**：在 [`generate_nature_v19_figures.py`](../../scripts/paper_v19/generate_nature_v19_figures.py) 编写 `draw_city_osm_panel_v19`，以浅天蓝 `#BAE6FD` 起始的连续色带映射全部 **`174`** 条正均值监测边（灰色严格限定为零均值或未监测街道），单位更新为 `mean_storage_fraction_0_to_1`，彻底清除全文与词典中全部 `peak edge occupancy`；Fig. 4b 每条 CSV `aux` 写明 `n_seeds` 与 `boot`（且经盲读清理移除内部标签 `source=v8/v10`），正文同步区分盐湖城 0% 冻结对称 **`+13.95% [-14.27, +51.86]%`**（`n=30`）与标定定向 **`-45.88` 车·时 / `-23.9% [-117.9, +26.4]`**（`n=20`），Methods 精确表述 `4,000` 次重抽样覆盖 Fig. 4b 中 10 根归档保持/不保持柱（`n=20–30`）。
- **核验证据**：`test_v19::test_04` 验证 `174` 条正均值边、零 `peak edge occupancy` 及盐湖城双臂数值；[`Fig4.png`](../../paper/figures_v19/Fig4.png) 目视检查通过。

### 2.05 `L05`：Table S5 四象限完整分类（`8.95%–53.40%` 含两项反向阈值）及 Table S4/S8/S10/S11/S14 补全

- **基线 (`v18.0`) 问题**：正文仅报无事件上限 `24.13%`（漏报 `26.39%–53.40%`）；Table S5 将两项 $G<0, C<0$ 反向阈值标为“无阈值”；Table S10 缺 `q = 25%` 档位；Table S11 未标全区间 `+5.40%–+12.99%`；Table S14 缺巴塞罗那动态超时次数。
- **修改依据与科学理由**：线性净收益 $B(p)=(G+C)p-C$ 具有四种精确代数象限，其中 $G<0, C<0$ 时高精确率反而代数上降低期望净收益，这是重要的机制边界，不可省略或误归类。
- **本轮具体修改**：在 SI Note 1 补全四象限代数分类，在 [`build_si_v19.py`](../../scripts/paper_v19/build_si_v19.py) 与 [`build_nature_v19_pdfs.py`](../../scripts/paper_v19/build_nature_v19_pdfs.py) 中重排 40 行 Table S5 使其完整单页呈现（SI p. 9，全部单行无折行），明确列出 18 个无事件下阈值 **`8.95%–53.40%`**、2 个无解、10 个短阻塞全正、8 个标准下阈值（含 **`80.34%`** [`Q_++=48.8%`]）及 **2 个反向阈值**（`Inv. p < 39.03%` 与 `Inv. p < 0.17%`）；在 Table S10 恢复 **`q = 25%`**（全 9 档）并补齐同 20% 名义对比（`83.3% vs 90.1%`, `90.0% vs 88.5%`, 执行率 `25.2% vs 17.5%`）；在 Table S4/S8/S11/S14 补齐基准水平 vs 差值表述、共享 0% 旁路掩码说明、全六层 `+5.40%–+12.99%` 与巴塞罗那动态安全上限退出数（`98/320, 83/207, 64/164`）。
- **核验证据**：`test_v19::test_05, test_08` 逐格重算校验全部 40 单元与 Table S10 全 9 档；SI PDF 第 9 页单页 Table S5 目视验收通过。

### 2.06 `L06–L07`：完整 1-s 绿时执行映射、巴塞罗那手算样例与生产控制器直接执行验证

- **基线 (`v18.0`) 问题**：Methods、SI Note 2 与 `Algorithm S2` 仅给出恢复检测器，缺少从滞后状态到 1-s 绿信比目标的完整执行公式，读者无法仅凭论文复现控制绿时。
- **修改依据与科学理由**：直接对齐生产源码 `_apply_sawh_step`（`run_v12_c1_causal_bifurcation_worker.py:337–368`）、`FROZEN_OPERATING_LAW_PARAMS` 与 `FairNEMAControllerV8`（`run_v8_r3_faithful_sumo_worker.py:650–815`），确保论文、伪代码、手算样例与生产代码 1-to-1 等价。
- **本轮具体修改**：
  1. 在正文 Methods §4、SI Note 2 与 `Algorithm S2`（`algorithm2e`）写全三城名义周期/绿时/清尾参数、强度公式 $h_d = \mathrm{clip}((0.65-\rho_{\mathrm{up}})/0.40, 0, 1)$、保持期 `0.35x` 衰减（当 $\rho_{\mathrm{crit}} < 0.22$）、激活门槛 $h_d > 0.02$、上游跳数权 `1.0 / 0.72` 与 `0.20 G_tot` 下限、局部 `0.75 h_d` 与 `0.45 G_tot` 下限、以及盐湖城定向（`g_aff` 经 `AFF_Y_OPP_G -> OPP_ONLY_G`）vs 巴塞罗那/巴黎对称分流公式。
  2. 在 SI Note 2 给出完整自洽的巴塞罗那手算样例（名义 `52/28` $\to$ 激活 $\rho_{\mathrm{up}}=0.35, h_d=0.75$ 得 1 跳 `25/55 s`、2 跳 `33/47 s`、局部 `43/37 s` $\to$ 退出 `t=727 s` [或名义 $t_0=600$ 上限 `t=1,260 s`] $\to$ 保持期 $\rho_{\mathrm{crit}}=0.18, h_d=0.2625$ 得 1 跳 `43/37 s`、2 跳 `45/35 s`、局部 `52/28 s` $\to$ `t=755 s` 恢复名义）。
  3. 在 [`tests/test_v19_scientific_contracts.py`](../../tests/test_v19_scientific_contracts.py) `test_06` **直接导入运行真实生产模块** `FairNEMAControllerV8`、`_apply_sawh_step` 与 `CausalClearanceDetector`，逐整数实测上述全部数值，并额外验证盐湖城定向模式完整走通 `AFF_Y_OPP_G -> OPP_ONLY_G` 且 `safety_violations == 0`。
- **核验证据**：`test_v19::test_06` 实测通过；独立只读盲读审核（§2）仅凭正文/SI 公式独立手算全部数值零差。

### 2.07 `L08`：单对照核心发现重构（摘要、导言、Results §6、Fig. 6、Table 2 与讨论）

- **基线 (`v18.0`) 问题**：摘要并列 `+13.96`（对删失更新）与 `+5.73`（对始终限流），掩盖了“二值标签 `0/44` 零翻转却在同一对照下合计 `+5.74 + +5.19 + +3.03 = +13.96`”的机制穿透力。
- **修改依据与科学理由**：遵循 Astra §09 与 §13 建议，把全文最高治理价值的核心发现聚焦在同一因果对照下，彻底杜绝对照错读风险。
- **本轮具体修改**：重写摘要（**`147` 词**，零 `+5.73` 混入）、按 Astra §13 重构导言（**`264` 词**，首句明示削减干道绿时）、升级 Fig. 6（`6a` 标 `P = 44 (0/44 vs pi_0), E = 3`、`6b` 增事件时间轴条、`6d` 醒目置顶同对照三向之和 `+5.74 + +5.19 + +3.03 = +13.96` 并在下方分列次级 `Probe − Always: +5.73`）、`Source_Data_Fig6.csv` `6d_direct_paired` 完整导出全部 4 组直接配对差，并同步更新 Results §6、Table 2 与 Discussion。
- **核验证据**：`test_v19::test_07` 与独立盲读审核 §1 确认零对照混用、精确相加 `5.7384 + 5.1894 + 3.0301 = 13.9579`（加下游横街 `+0.0004` 得精确总差 `13.9583`）及 `0/44` 翻转全稿一致。

### 2.08 `L09–L10`：`50/50` 最邻近文献聚焦、Lean 头注释同步与写作/版面精修

- **本轮具体修改**：
  1. 在 [`build_v19_bibliography_and_archive.py`](../../scripts/paper_v19/build_v19_bibliography_and_archive.py) 精简 6 篇宽泛背景文献（`ambuhl2020, mahmassani2013, boeing2019, godunov1959, nie2008, han2014`），引入 3 篇经官方出版页/PMLR 核验的最邻近核心工作（`noaeen2021_spillback`, `han2024_field_spillover`, `wei2021_selective_labels`），达成精确 **`50/50`** 顺排；两篇 2026 arXiv 显式标明 `Preprint at https://arxiv.org/abs/...`，Data Availability 增补 `https://github.com/XAITraffic/XTraffic`。
  2. 仅同步 [`formal_proofs/CascadeWaveTheorems.lean`](../../formal_proofs/CascadeWaveTheorems.lean) 顶部注释头（`15 -> 29 theorem declarations` 与现行标题），29 条定理代码零改动。
  3. 优化 XeLaTeX 排版：消除主文第 17 页单行文献孤页（收口至饱满 **16 页**，末页 `6,765` 字符）；消除 SI 第 6 页 Algorithm S2 底部孤立标题；将 40 行 Table S5 完整纳入 SI 第 9 页单页显示；视觉复检全部主图与关键 PDF 页面并删除临时预览目录 `paper/pdf_preview_v19/`。

### 2.09 `L11–L12`：独立只读盲读审核、二轮修补与诚实离线全量复现

- **独立只读盲读审核（`6ece3c5f-0afd-471d-b99c-9f402d039f01`）**：仅阅读拟投稿材料（`manuscript_v19_nature_cities.md`、`supplementary_information_v19.md`、`source_data_v19/*.csv`、`v19_verified_bibliography.json`），完成六问清晰度测试、巴塞罗那绿时手算复核、8 项数据-文本一致性点查与全稿卫生审查。
- **二轮修补全闭环**：针对盲读检出的全部 3 项事实笔误（MS L48 零对照格位点 $\Phi < 1.0$、MS L161 `4,000` 次重抽样覆盖 10 柱且去 `v8`、MS L145 `(speeds in mph)`）与 6 项术语/清晰度尾项（SI 统一 `pre-specified`、去 `SA_WH`/`legacy`/`shard`/`workers`/`source=v8`、补全手算保持期 2nd-hop/局部/安全上限数值与 `-45.88 veh-h`）全部逐行修复，加入永久正则封禁并重跑完整构建链、[`verify_v19_scientific_integrity.py`](../../scripts/paper_v19/verify_v19_scientific_integrity.py)（**`TOTAL_ERRORS=0`**）与 [`run_v19_offline_reproduction_check.py`](../../scripts/paper_v19/run_v19_offline_reproduction_check.py)（**`15/15` + `7/7` + `2/2`**）。

---

## 三、`v18.0`（`0cf75ee`）vs `v19.0` 全维度前后对比表

| 对比维度 | `v18.0` 基线（`0cf75ee`） | **`v19.0` 终稿（本轮）** | 实质变化与科学依据 |
| :--- | :--- | :--- | :--- |
| 新增 HPC/SUMO 仿真数 | `0`（零新仿真） | **`0`（零新仿真）** | 严格遵循 Astra §01 & §16 零新仿真定向修订路线 |
| 核心主发现与摘要对照 | 摘要混用 `+13.96`（对删失）与 `+5.73`（对始终限流）；未在摘要给 `0/44` 翻转 | **纯单对照聚焦**：`0/44` 实际探测零翻转 vs **`+13.96 [+6.42, +21.49]`** $= \mathbf{+5.74} + \mathbf{+5.19} + \mathbf{+3.03}$（跨零），窗后 `+9.86 vs +1.51`；`+5.73` 严格分列次级对照 | 消除对照混淆，将最具城市治理穿透力的发现置于首位 |
| Fig. 1b / 1c / 1d 实证严谨度 | 1b 漏 5 条负缩退（`143/148`）；1c 错配点估与 CI；1d 缺映射与全路段反转 | **1b 全 148/148（29 柱 `[-25.0, 47.5]` m）+ Lankershim `12/246`；1c 严格分栏双估计量；1d 披露 $\min(1, Q/K_{\mathrm{zone}})$、全路段反转 `0.5598 vs 0.5662` 与 `1.3417` 辆拒入** | 根除方向性截断、估计量错配与隐含映射假设 |
| Fig. 2a 与加州结局规则 | 5 个零对照格用 $\varepsilon$ 造有限率比；缺次站/缺失占有率放宽/三月份 `M` | **5 个 $\Phi<1.0$ 零对照格全标 `NA_zero_ctrl`；披露 $\Phi \ge 3$ 占 `35.65%`；补齐次站距离、缺失占有率放宽、11 月漏斗 `14,333->13,969->13,940+29` 与 `M=37,44,29`** | 杜绝人工 $\varepsilon$ 伪率比，结局规则可完整复算 |
| Fig. 4a / 4b 地图与软保持语义 | 4a 误称“峰值占有率”且 `<0.03` 边染灰；4b 缺种子/重抽样与双软保持区分 | **4a 纠正为时间平均蓄车比且全量映射 `174` 正均值边（灰=零均值/未监测）；4b 明示各柱 `n_seeds/boot` 并区分盐湖城冻结对称 `+13.95%` 与标定定向 `-45.88 / -23.9%`** | 消除地图物理量误标与低蓄车误判 |
| Table S5 / S10 / S11 / S14 | 正文报 `8.95%–24.13%` 漏上限，2 个反向阈值误归无解；S10 漏 `q=25%` | **Table S5 单页四象限全列（`8.95%–53.40%` + 2 反向阈值 `<39.03%, <0.17%` + `80.34%`）；S10 恢复 `q=25%` 全 9 档；S11 `+5.40%–+12.99%`；S14 补 BCN 超时 `98/320, 83/207, 64/164`** | 完整呈现四象限代数规律与全量灵敏度 |
| 控制算法可执行性与生产直测 | 仅对齐恢复检测器，缺 1-s 绿时映射与手算样例 | **补全 1-s 绿时映射（`h_d`、跳数权、下限、定向/对称）与完整手算巴塞罗那样例；`test_v19::test_06` 直接导入执行 `FairNEMAControllerV8` + `_apply_sawh_step` + `CausalClearanceDetector` 逐整数通过** | 实现论文公式、伪代码与生产代码 1-to-1 可复现 |
| Lean 4 与合同回归单测 | Lean `29/29`（头注释仍写 `15`）；`pytest 91/91` | **Lean `29/29`（头注释同步 `29` 条，零警告/零 `sorry`/零公理）；`pytest 101/101`**（`v10..v19` 全通过） | 新增 10 项 `L01–L12` 永久合同，零破坏既有 `v18` |
| 参考文献数与最邻近对话 | `53/53`（缺 `Noaeen 2021 / Han 2024 / Wei 2021`） | **`50/50` 精准顺排**（引入经核验 `Noaeen 2021`、`Han 2024`、`Wei 2021`；2026 arXiv 显式标 `Preprint`；加州补 `XTraffic` GitHub） | 严格贴合 *Nature Cities* ~50 篇建议并补齐最邻近工作 |
| 主文与 SI 版面、字数 | MS `16 pp` (`143 w` Abs, `293 w` Intro, `3,462 w` Prose, `1,632 w` Meth); SI `26 pp` | **MS `16 pp` (`796,984 B`, Title `66 ch`, Abs `147 w`, Intro `264 w`, Disc `432 w`, Prose `3,490 w`, InclCaps `4,874 w`, Meth `1,815 w`); SI `28 pp` (`485,238 B`, 单页 Table S5 p. 9, 实嵌 Fig. S1 p. 26); `0` 右溢 `0` 稀疏页** | 字数全在上限内，版面零孤页、零溢出 |
| Source Data 规模与离线复现 | `7` CSV / `109` 系列 / `2,464` 行 / `5,404` 项；`15/15 + 7/7 + 2/2` | **`7` CSV / `110` 系列 / `2,475` 行 / `4,504` 数值格 + `926` 文本标签 = `5,430` 项零差；离线重建 `15/15` + `7/7` + `2/2`** | 全量 148 周期、双估计量与 4 组直接配对差全部落盘 |

---

## 四、聚焦 `50/50` 最邻近参考文献演化与双轴核验台账

完整 50 篇逐条记录归档于 [`v19_bibliography_verification_archive.md`](v19_bibliography_verification_archive.md) 与 [`v19_verified_bibliography.json`](../../paper/v19_verified_bibliography.json)。

- **新增 3 篇经官方核验的最邻近核心工作（`+3`）**：
  1. `noaeen2021_spillback`：`Noaeen, M., Mohajerpoor, R., Far, B. H. & Ramezani, M. Real-time decentralized traffic signal control for congested urban networks considering queue spillbacks. *Transp. Res. Part C* **133**, 103407 (2021).` DOI `10.1016/j.trc.2021.103407`；
  2. `han2024_field_spillover`：`Han, Y., Han, Z., Ding, F., Li, F., Wang, H. & Wang, X. Field-tested signal controller to mitigate spillover using trajectory data. *Comput.-Aided Civ. Infrastruct. Eng.* **39**, 1354–1369 (2024).` DOI `10.1111/mice.13144`（明确标注为 13 路口轨迹驱动回溢控制前后对比实地研究，与随机交替现场试验区分）；
  3. `wei2021_selective_labels`：`Wei, D. Decision-making under selective labels: optimal finite-domain policies and beyond. *Proc. 38th Int. Conf. Mach. Learn. (PMLR)* **139**, 11035–11046 (2021).` `https://proceedings.mlr.press/v139/wei21a.html`。
- **精简 6 篇泛化背景文献（`-6`）**：移除 `ambuhl2020`, `mahmassani2013`, `boeing2019`, `godunov1959`, `nie2008`, `han2014`，使总文献数由 `53` 精准聚焦至 **`50`**。
- **元数据精确补全**：两篇 2026 arXiv（`elhalabi2026_preprint`, `wang2026_preprint`）在正文与参考文献中均显式标注 `Preprint`；`gou2025_traffident` 与 Data Availability 增补 `https://github.com/XAITraffic/XTraffic`；`ngsim2017` 明示不包含作者的 Lankershim 停转运动启发式。
- **双轴独立计数（严禁混为一轴，直接由 `paper/v19_verified_bibliography.json` 实时统计，总计 `50`）**：
  - **`verification_tier`（文献核验层级）**：`official_metadata_and_abstract = 38`、`fulltext_relevant_sections = 7`、`author_manuscript_and_metadata = 2`、`repository_record_and_metadata = 2`、`official_metadata_only = 1`；
  - **`claim_support_status`（论点支撑审计状态）**：`carried_forward_not_fulltext_audited = 26`、`primary_source_verified = 4`、`abstract_verified = 4`、`verified_for_specific_claim_in_v13 = 3`、`verified_for_specific_claim_in_v14 = 3`、`verified_for_specific_claim_in_v19 = 3`、`abstract_and_intro_verified = 2`、`verified_for_specific_claim_in_v16 = 2`、`verified_for_specific_claim_in_v15 = 1`、`verified_for_specific_claim_in_v17 = 1`、`verified_for_specific_claim_in_v18 = 1`。

---

## 五、形式化证明（Lean 4 `29/29`）、方法伪代码与合同单测（`101/101`）

1. **Lean 4 形式化证明（[`formal_proofs/CascadeWaveTheorems.lean`](../../formal_proofs/CascadeWaveTheorems.lean)，`29/29`）**：
   - 仅同步顶部注释头为 `29 theorem declarations` 与现行文题；`lean formal_proofs/CascadeWaveTheorems.lean` 返回码 `0`，零警告、零代码 `sorry`、零自定义公理。
2. **标准 `algorithm2e` 方法伪代码（SI pp. 5–6）**：
   - `Algorithm S2` 同步集成 1-s 绿时执行映射（$h_d$、保持期衰减、跳数权、上下限、定向/对称分流）与 20-s 尾随均值滞后恢复检测器及保持期流转。
3. **累计合同单测套件精确统计（`101/101` 实测全通过）**：
   - `v10 = 12` · `v11 = 10` · `v12 = 9` · `v13 = 10` · `v14 = 10` · `v15 = 10` · `v16 = 10` · `v17 = 10` · `v18 = 10` · `v19 = 10`（其中 `test_v19::test_06` 直接导入并运行生产模块 `FairNEMAControllerV8`、`_apply_sawh_step` 与 `CausalClearanceDetector`），合计 **`101/101` 全通过**。

---

## 六、四项写作纪律、视觉审图与盲读复核日志

1. **清除内部词汇与草稿标签**：在全稿正文、Methods、SI、图注与 Source Data 中清除 `v8 hold`、`source=v8/v10`、`SA_WH`（主图注）、`legacy`、`shard`、`workers`、`pre-registered` 等非出版用词，并纳入 `verify_v19` 永久正则拦截。
2. **少防御、不少报**：保留改变决策的全部核心负面与边界证据（官方开绿后 `0/148` 首次跨口、巴黎停止、盐湖城负覆盖 `67.0%–73.0%` 与 20% 事前失利 `-180.86`、巴塞罗那 `0/44` 翻转却增 `+13.96`、Table S5 两项反向阈值与 `80.34%`、巴黎 1-h 窄阴影反转 `-8.72 pp`、奥斯汀 `n=50` 无效应），删除冗余防卫与计算过程日志。
3. **结论 → 依据 → 精确条件**：重构摘要、导言与 Results §6，将“何时结账、谁承担、与谁对照”统一到单对照主线。
4. **视觉审图与排版拦截**：逐张目视检查 `Fig1–Fig6` 并修复 4 处微小标注重叠；逐页目视检查主文（p. 1, 11, 16）与 SI（p. 6, 9, 10, 26），消除主文 p. 17 单行参考文献孤页（收口为 16 页）、消除 SI p. 6 Algorithm S2 下方孤立标题、并将 40 行 Table S5 完整压缩至 SI p. 9 单页清晰显示，随后清理临时预览目录 `paper/pdf_preview_v19/`。

---

## 七、与三篇已发表 *Nature Cities* 论文的客观四维对标（严格沿用 Astra 原标尺）

严格沿用 Astra 原始四列标尺与三篇已发表论文精确分项锚点（主观学术评审标尺，非录用概率）：

| 论文 / 版本 | 重要性与深度 | 创新与贡献 | 可读性 | 期刊匹配度 | 均分 | 客观定位与剩余差距 |
| :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| Arora et al. (*Nat. Cities*, 2026) 十城导航干预 | 9.0 | 8.5 | 8.5 | 9.5 | **8.88** | 强在十城真实在线导航交替试验与实测邻近外溢 |
| Wang, Saiz & Li (*Nat. Cities*, 2024) 全球城市自然分割 | 8.5 | 8.5 | 8.5 | 9.0 | **8.63** | 强在全球大规模跨城统一实证指标 |
| Fang et al. (*Nat. Cities*, 2026) 306 城洪水级联损失 | 8.5 | 8.0 | 8.0 | 9.0 | **8.38** | 同属模型反事实，强在广域跨城覆盖与本地/外溢账本清晰 |
| 本稿 `v12.0` → `v16.0`（Astra 独立评审） | 8.0 → 8.5 | 7.5 → 8.0 | 6.5 → 8.5 | 8.0 | 7.50 → 8.25 | — |
| 本稿 `v17.0`（Astra 独立评审） | 8.5 | 8.0 | 8.5 | 8.0 | **8.25** | 存在策略错归、分母混写与 20-s 均值遗漏 |
| 本稿 `v18.0`（Astra 独立评审） | 8.5 | 8.0 | 8.0 | 8.0 | **8.13** | 识别出 Fig. 1b/1c/2a/4a、Table S5、绿时映射与单对照重构 8 项问题 |
| **本稿 `v19.0`（本轮有界自评，非独立评审）** | **8.5** | **8.0–8.5** | **8.5** | **8.0–8.5** | **8.25–8.50** | **闭环全部 8 项实质问题与盲读 9 项尾项，确立“零翻转高社会代价”单对照主发现并补全 50 篇最邻近文献；机制与外溢拆解深度可与 Fang 等正面竞争，但在真实道路大规模闭环控制试验上客观低于 Arora/Wang，不宣称四维全面领先** |

---

## 八、三级复现边界、诚实离线重算回执与 `v19.0` 核心交付 SHA-256 清单

### 8.1 三级复现边界

- **Tier A（完整 Git 仓库离线重算 `v19.0` 全部交付物）**：基于完整本地检出（含已入库的 `v8..v16` 冻结证据 JSON、`artifacts/local_data/global_osm_v9/ne_110m_land.geojson` 底图、跨版本合同测试引用的既有脚本、Lean 4 源码与 `scripts/paper_v19/`），一键离线重跑以下命令可 100% 重算并校验全部 `v19.0` 交付物：
  ```powershell
  python scripts/paper_v19/run_v19_offline_reproduction_check.py
  ```
- **Tier B（原始微观仿真再生）**：重跑 3 城走廊 SUMO 轨迹需安装 Eclipse SUMO 1.25.0 并运行仓库已归档的 3 城 `.net.xml` 场景与 `scripts/remote/v8..v15` 工作器。
- **Tier C（上游公开现场档案）**：NGSIM（FHWA 2016）、UDOT Signal 7181、California TraffiDent（NeurIPS 2025 + XTraffic GitHub + 作者 Kaggle 入口，5 个实评月份）、Paris Open Data、Austin Open Data、Barcelona 2024 流量计与 40 城 OpenStreetMap 原始输入均来自公开官方档案。

### 8.2 实测前后复现对比回执（[`v19_reproduction_verification_receipt.json`](../../artifacts/remote_evidence/v19_closure_20261213/manifests/v19_reproduction_verification_receipt.json)）

- 文本 / CSV / JSON 产物：**`15/15` SHA-256 字节全等**；
- 图件 PNG 产物：**`7/7` SHA-256 字节全等**；
- 主文与 SI PDF 抽取全文 SHA-256、页数与 PyMuPDF 矢量绘图对象总数：**`2/2` 一致**（`manuscript_v19_nature_cities.pdf`: `16 pp`, `drawings=2,602`, `extracted_text_sha256:5c5bc970d43040c1`; `supplementary_information_v19.pdf`: `28 pp`, `drawings=633`, `extracted_text_sha256:c34a96a8b4f5bc2e`；**显式声明不宣称 PDF 原始字节或逐像素全等**）；
- 全流程子步骤 `6/6` 返回码 `0`，末端 `verify_v19_scientific_integrity.py` 通过 **`TOTAL_ERRORS=0`**。

### 8.3 本轮 `v19.0` 新增及更新文件 SHA-256 存证清单（全部纳入本次本地提交）

| 类别 | 文件路径 | SHA-256 前 16 位 | 字节数 |
| :--- | :--- | :--- | :---: |
| 触发独立审阅（Markdown） | `docs/audits/paper1_v18_independent_review_and_revision_plan_20261213.md` | `82ea9e36f40c1c1e` | 38,244 |
| 触发独立审阅（16 页 PDF） | `output/pdf/paper1_v18_independent_review_and_revision_plan_20261213.pdf` | `421ef402a6fe19a1` | 419,170 |
| 锁定执行方案（`L01–L12`） | `docs/first_paper_v19_substantive_pre_submission_revision_plan_2026-12-13.md` | `2189cd7c051b21e6` | 8,332 |
| 书目库（`50/50`） | `paper/v19_verified_bibliography.json` | `3662129ef5a9ab20` | 30,928 |
| 书目核验档案 | `docs/audits/v19_bibliography_verification_archive.md` | `04b02feb81119978` | 15,768 |
| 主文终稿 Markdown | `paper/manuscript_v19_nature_cities.md` | `481df3400ae73eb4` | 66,457 |
| 主文终稿 LaTeX | `paper/manuscript_v19_nature_cities.tex` | `339db1a246522525` | 74,107 |
| 主文终稿 PDF（16 pp） | `paper/manuscript_v19_nature_cities.pdf` | `6e6e553413e87e11` | 796,984 |
| SI 终稿 Markdown | `paper/supplementary_information_v19.md` | `739286bd145025bf` | 122,343 |
| SI 终稿 LaTeX | `paper/supplementary_information_v19.tex` | `89293a0e8bea5b04` | 139,744 |
| SI 终稿 PDF（28 pp） | `paper/supplementary_information_v19.pdf` | `ce9c78462809207c` | 485,238 |
| Lean 4（纯头注释同步 `15->29`） | `formal_proofs/CascadeWaveTheorems.lean` | `117c70459addd4e7` | 42,479 |
| 合同回归单测（10 项，含生产直测） | `tests/test_v19_scientific_contracts.py` | `6e38f81991de9718` | 16,824 |
| 离线确定性重算回执 | `artifacts/remote_evidence/v19_closure_20261213/manifests/v19_reproduction_verification_receipt.json` | `704ce6b2b4b08168` | 4,278 |
| 证据台账（`19.0.0`） | `evidence_ledger/claim_evidence_ledger.yaml` | `2660f3ebab000545` | 11,717 |
| 项目工作记录 | `AGENTS.md` | `6741825a06be4615` | 163,107 |
| 本溯源与前后对比总报 | `docs/audits/paper1_v18_to_v19_comprehensive_traceability_and_comparison_report_20261214.md` | 本文件（随本次提交入库） | New |
| 构建与校验脚本（8 个） | `scripts/paper_v19/{build_v19_bibliography_and_archive,generate_nature_v19_figures,v19_fig56_panels,build_si_v19,build_manuscript_v19,build_nature_v19_pdfs,verify_v19_scientific_integrity,run_v19_offline_reproduction_check}.py` | `bde5713d` / `ff626442` / `f851ced2` / `90de6115` / `61b5882e` / `0e464a03` / `17067adb` / `ae0c703d` | 8 files |
| 图件终稿（14 个） | `paper/figures_v19/Fig{1..6,S1_osm40}.{png,pdf}` | PNG `7/7` 离线重算 SHA-256 字节全等 | 14 files |
| Source Data（9 个） | `paper/source_data_v19/{Source_Data_Fig1..6,Source_Data_FigS1_osm40,Source_Data_Dictionary}.csv` + `plotted_series_manifest.json` | `110` 系列 / `2,475` 行 / `5,430` 项零差 | 9 files |
| 既有跨版本核心依赖 | `artifacts/remote_evidence/v8..v16`、`artifacts/local_data/global_osm_v9/ne_110m_land.geojson`、`scripts/remote/v8..v15`、`tests/test_v10..v18` | 已全部位于基线提交 `0cf75ee` 及前序提交中且零改动 | Verified tracked |

---

## 九、投稿系统上线前作者端待确认项

以下项目须由通讯作者及全体作者于 *Nature Cities* 投稿系统填写签署，本轮未代填：

1. 作者姓名、署名顺序、所属单位、通讯作者邮箱与 CRediT 贡献声明；
2. 基金资助编号、利益冲突声明与按期刊政策如实填写的 AI 辅助工具使用披露；
3. 审稿期可实测打开的只读代码与数据仓库链接（含软件开源许可证及录用后公开 DOI 归档计划），并核实不含受限第三方原始数据的未授权再分发。
