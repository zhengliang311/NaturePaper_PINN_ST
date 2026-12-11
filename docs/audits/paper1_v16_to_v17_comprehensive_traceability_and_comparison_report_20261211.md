# Paper 1 `fa2274c`（`v16.0`）→ `v17.0` 完整推进、修改、科学依据与前后复现对比可追溯报告（2026-12-11 归档）

- **报告生成时间**：`2026-12-11 16:05:00 +0800`
- **审阅基线版本（`v16.0` 本地锚点）**：
  - **`fa2274c`**（`fa2274c204c698231e991a295cc9c5b1807a8b4b`，`2026-12-10 16:58:27 +0800`，`feat(paper1-v16.0): zero-new-sim submission closure (H01-H12, Lean 29/29, pytest 71/71, SI Fig S1 embedded, Farey16 S15, algorithm2e S1/S2, blind audit, TOTAL_ERRORS=0)`）
  - 分支：`codex/v2.2-t1-integrated-v8`（**严格本地 commit，从未执行 `git push`**）
- **触发独立审阅来源**：GPT-6.2 Astra 对 `fa2274c` 的独立审阅与定向修订方案（Markdown：[`paper1_v16_independent_review_and_revision_plan_20261210.md`](paper1_v16_independent_review_and_revision_plan_20261210.md)，`sha256:d20c2a1f44a9d314`，`32,619 B`；9 页 PDF：[`paper1_v16_independent_review_and_revision_plan_20261210.pdf`](../../output/pdf/paper1_v16_independent_review_and_revision_plan_20261210.pdf)，`sha256:3ff35a2280086660`，`375,802 B`；历史四维评分 **`8.5 / 8.0 / 8.5 / 8.0 = 8.25/10`**，总体判断：“建议保留现有结果，完成一次定向实质修订，再投《Nature Cities》。不建议按当前稿件直接提交，也不建议为提高评分再派仿真。”）
- **本轮执行方案**：[`first_paper_v17_final_alignment_closure_plan_2026-12-10.md`](../first_paper_v17_final_alignment_closure_plan_2026-12-10.md)（`sha256:33e285f20a1aa2fa`，`9,576 B`，**零新仿真**，逐项闭环 **`J01–J10`**）
- **零新仿真与历史保全声明**：本轮严格遵从 Astra §9 建议，**提交 `0` 条新 HPC/SUMO 仿真作业**；主仿真规模维持 `13,992` 次主试验（+ `1,000` 次辅助外生压力测试）及既有分列同种子反事实重放不变。经 `git diff --name-only fa2274c` 核实，全部既有 `v10 / v11 / v12 / v13 / v14 / v15 / v16` 主文、SI、图件、Source Data、脚本与历史方案**零改动原样保留（`0` 历史交付物被修改）**。
- **有界核验门禁范围声明**：[`verify_v17_scientific_integrity.py`](../../scripts/paper_v17/verify_v17_scientific_integrity.py) 返回 **`TOTAL_ERRORS=0`** 仅代表脚本内置的有界内部技术一致性断言全部通过（Lean 4 `29/29` 零警告零 `sorry` 零自定义公理、pytest `81/81`、格式与字数上限、`52/52` 顺排参考文献、禁用行话与 `v15/v16` 回归正则、`5,240` 项 Source Data 逐点校验、Fig. S1b 4 序列与 Fig. 6 20 条原始配对差独立 $t_{19}$ / Wilcoxon 复算、SI PDF Fig. S1 矢量对象 `drawings=484` 与零占位符检查、双 PDF 零右溢且零稀疏内页），**不等同于外部独立同行评审、52 篇文献逐句全文核验，或真实城市走廊现场控制闭环验证**。

---

## 一、总览与推进动因：`fa2274c`（`v16.0`）→ `v17.0`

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
| **`fa2274c`** | **`2026-12-10 16:58:27`** | **v16.0 投稿就绪收口（本轮基线）** | `H01–H12`、Lean `29/29`、`71/71` 单测、Farey(16) `Table S15`、SI Fig. S1 实嵌、`algorithm2e` S1/S2、独立盲读验收 |
| **本轮 `v17.0` 本地提交** | **`2026-12-11`** | **v17.0 零新仿真最终口径对齐定稿** | 闭环 Astra `v16` **`J01–J10`**（NGSIM 双时钟严格分离、加州变窗 $2\Delta$ `10–470 min` 与 $\ge 75\%$ 完备规则、撤限流与仿真器逐车标签解耦 + 阻塞/恢复/恢复后保持期全相位、可执行 `Algorithm S1/S2` 与跨班合成回归、`+7.00` 计划出发队列纠偏、Lean Table S1 行 29 整数域收窄、Fig. S1b/Table S19 第 4 列 `$L_{\mathrm{sig}}$`、Fig. 6 原始 20 历史配对差、`Huang 2016` 双重控制前作与 `52/52` 聚焦文献、`Arora 2026` 纳入导言与讨论、历史勘误透明纠偏）、`81/81` 单测、`15/15 + 7/7 + 2/2` 离线全等复现、`TOTAL_ERRORS=0` |

### 1.2 推进动因与源码逐行核实（为什么必须做这一轮定向收口？）

GPT-6.2 Astra 对 `fa2274c`（`v16.0`）的独立评审确认了 `v16` 的真实、可核验进步（`Table S15` `18/18` 组均值、区间与精确 $P$ 值独立复算全部吻合，历史评分由 `v12` `7.50` → `v13` `7.75` → `v14` `8.00` → `v15` `8.13` 稳步升至 **`8.25/10`**，未发现造假或隐藏不利结果证据），但通过直接审读源码精准暴露了 **4 项投稿前必改的“文字-代码科学口径错配”** 及 6 项统计定义、算法可执行性、交付完整性与文献定位缺口（合计 **`J01–J10`**）。经我们逐行核对本仓库源码，Astra 指出的代码事实 **100% 属实**：

1. **NGSIM 双时钟混淆（`§3.1`）**：核查 [`run_v10_ngsim_ambiguity_audit.py`](../../scripts/remote/v10_closure/run_v10_ngsim_ambiguity_audit.py)（L245–338）证实，Peachtree 读取官方 FHWA 信号相位记录（`peachtree_sigs`），而 Lankershim 缺乏相位记录，由车流停滞转运动（$\ge 85\%$ 停 10 s $\to \ge 50\%$ 动 2 s，放行后窗最长 45 s 或至下一次停滞）推定放行。`v16` 将 Lankershim 的 `0/246` 与 Peachtree 的 `0/148` 并列写成绿灯检查，且误用 `before red onset` / `remained crossed`。
2. **加州变长结局窗未披露（`§3.2`）**：核查 [`run_v8_r2_ca_stopping_time_and_sharp_bounds.py`](../../scripts/remote/v8_audit/run_v8_r2_ca_stopping_time_and_sharp_bounds.py)（L392–440）证实，加州发布时刻固定为 $t_0+10\,\mathrm{min}$，但结局窗止于 $t_0+2\Delta$（归档时长 $\Delta \in [10, 240]\,\mathrm{min}$），因此发布后实际观察窗为变长 **`10–470 min`**；阳性在首个有效跌速格 $t_{\mathrm{hit}}+1$ 不可逆确认，阴性在 $t_0+2\Delta$ 且有效格占比 $\ge 75\%$ 时确认（否则删失，$M=29$）。`v16` 未明示该变窗及 $\ge 75\%$ 完备规则，易使读者把 `AUROC` 误读为固定时距在线预报。
3. **撤限流与观测真值混淆 + 缺失阻塞/恢复/恢复后保持期物理细节（`§3.3`, `§3.4`）**：核查 [`run_v12_c1_causal_bifurcation_worker.py`](../../scripts/remote/v12_closure/run_v12_c1_causal_bifurcation_worker.py)（L91–116, L337–368, L839–1033）与 [`run_v8_r3_faithful_sumo_worker.py`](../../scripts/remote/v8_audit/run_v8_r3_faithful_sumo_worker.py)（L65–85）证实：(i) 在线反馈队列写入的是仿真器逐车真值标签 `y_obs_sim`，现实中暂不限流（$A_i=0$）并不自动获得此类传感观测；(ii) 阻塞为 `setMaxSpeed(0.001 m/s)`；(iii) 恢复检测采用约 10-s 滞后缓存（`deque(maxlen=11)`）、`7.0 m/veh` 蓄车密度比（$\rho \le 0.25$，非线圈时间占有率）、`30 s` 最短激活、`15 s` 确认或 `660 s` 上限；(iv) 恢复确认后并未立即退回名义配时，而是进入**恢复后保持期**（盐湖城 `60 s`、巴塞罗那 `28 s`、巴黎配置 `24 s`，若 `crit_rho < 0.22` 按 `0.35×` 缩放）。
4. **交付物与前人文献最后缺口（`§4.5–§4.8`, `§6`, `§7`, `§8`）**：`Algorithm S2` 缺少每条 4-班历史仅初始化一次并跨班延续、固定 $\pi_0$ 仅至 $\tau_{\mathrm{hor},i}$ 复用、强制放行探测权重 $1/q$ vs 删失跳过（$w=0$）等可执行分支；$J(h;a)$ 的 `+7.00` 实际按**计划出发（尝试进入）时刻** $t_{\mathrm{dep},i}$ 分区（含未进入车辆）；`Source_Data_FigS1_osm40.csv` 与 `Table S19` 漏掉 SI Fig. S1b 实际绘制的第 4 列间距 `L_sig_unbranched_m`；`Source_Data_Fig6.csv` 缺少巴塞罗那 `+13.96` 的 20 条原始历史配对差；`Fig. 4a` 未直接在标题/图注明示“模拟固定配时峰值”与各城不同旁路率；导言未与交通双重控制直接前作 **`Huang, Viti & Tampère (2016)`** 对话，且摘要使用 `downstream delay` 不如 `subsequent network-wide delay` 准确；Methods/SI 仍残余 `256 vs 276` / `5.01e-5` 修订日志措辞，且 `v16` 溯源报告中存在 `test_v10/v11` 分项计数笔误与对标子项分微移。

以上 `J01–J10` 已在本轮 `v17.0` 中 100% 依据源码闭环。

---

## 二、`J01–J10` 逐项推进记录、具体修改、科学依据与核验证据

### 2.01 `J01`：NGSIM 双时钟严格分离（Peachtree 官方信号日志 vs Lankershim 停滞转运动推定）

- **基线 (`v16.0`) 问题**：Peachtree 与 Lankershim 被并列作绿灯后首次跨口零结果，且 Lankershim 仍使用 `before red onset`、`remained crossed` 等与代码实现（`pre_ever_crossed` / `post_ever_crossed`）不符的措辞。
- **修改依据与科学理由**：[`run_v10_ngsim_ambiguity_audit.py`](../../scripts/remote/v10_closure/run_v10_ngsim_ambiguity_audit.py)（L245–338）显示，Peachtree 有官方 FHWA 绿/红相位时刻，而 Lankershim 无相位日志、通过停滞转运动推定放行窗口（`i_red` $\to$ `i_rel` $\to$ `i_nr`，最长 45 s），其计数为 `20/246` 放行前曾跨、`16/246` 放行后曾跨、`0/246` 放行后首次出现。两者观测时钟与证据强度不同，必须严格区分。
- **本轮具体修改**：
  1. 在 [`build_manuscript_v17.py`](../../scripts/paper_v17/build_manuscript_v17.py)（Abstract、Table 1、Results §1、Fig. 1b 图注、Discussion、Methods §2）与 [`build_si_v17.py`](../../scripts/paper_v17/build_si_v17.py)（Note 4、Table S6）明确分列两处时钟与三项精确计数（`20/246`、`16/246`、`0/246`），显式说明 Lankershim 非第二份官方绿灯日志检查。
  2. 在 [`generate_nature_v17_figures.py`](../../scripts/paper_v17/generate_nature_v17_figures.py) 更新 Fig. 1b 注释为 `Peachtree (FHWA green, n=148)` 与 `Lankershim (stop-to-move, n=246): 20 pre-release, 16 post-release, 0 first post-release`。
- **核验证据**：[`test_v17_scientific_contracts.py`](../../tests/test_v17_scientific_contracts.py) `test_01` 与 `verify_v17` 永久封禁 `before red onset` / `remained crossed` 并核对双时钟代码分支；[`Fig1.png`](../../paper/figures_v17/Fig1.png) 视觉验收通过。

### 2.02 `J02`：加州变长结局窗 $[t_0+10,\, t_0+2\Delta)$（`10–470 min`）与 $\ge 75\%$ 完备规则

- **基线 (`v16.0`) 问题**：仅说明发布时刻为 $t_0+10\,\mathrm{min}$，未披露结局观察窗随归档时长 $\Delta \in [10, 240]\,\mathrm{min}$ 变化至 $t_0+2\Delta$（`10–470 min`）以及阴性 $\ge 75\%$ 有效格门槛。
- **修改依据与科学理由**：[`run_v8_r2_ca_stopping_time_and_sharp_bounds.py`](../../scripts/remote/v8_audit/run_v8_r2_ca_stopping_time_and_sharp_bounds.py)（L392–440）中，发布时刻固定但结局时距可变；阳性在首个有效跌速格停时确认，阴性在 $t_0+2\Delta$ 且有效格 $\ge 75\%$ 时确认（否则删失 $M=29$）。同时，事后时长层（`0.7842`）在逻辑上隐含了随访窗长，绝不可解释为固定预测时距的在线预报能力。
- **本轮具体修改**：在 Table 1、Results §3、Methods §2–3 及 SI Note 2 / Tables S2–S3 完整补全 `10–470 min` 变窗定义、停时确认与 $\ge 75\%$ 阴性完备规则，并明确界定 `0.7842` 层级的归因边界。
- **核验证据**：`test_v17::test_02` 校验源码 `2 * ds`、`0.75`、`t_issue` 及 `(2*10-10, 2*240-10) == (10, 470)`。

### 2.03 `J03`：撤去限流与仿真器标签解耦 + 完整阻塞/恢复/恢复后保持期物理机制

- **基线 (`v16.0`) 问题**：未在信息结构上彻底区分“暂不限流（$A_i=0$）”与“在线观测到队列真值”，且未完整披露阻塞限速值、10-s 滞后缓存、`7 m/veh` 蓄车密度比以及确认恢复后的保持期时长。
- **修改依据与科学理由**：[`run_v12_c1_causal_bifurcation_worker.py`](../../scripts/remote/v12_closure/run_v12_c1_causal_bifurcation_worker.py)（L91–116, L337–368, L885–1033）与 [`run_v8_r3_faithful_sumo_worker.py`](../../scripts/remote/v8_audit/run_v8_r3_faithful_sumo_worker.py)（L65–85）显示，现实撤去限流并不会自动提供仿真器级逐车队列延伸标签，且运营者若要按文实施，必须知晓从阻塞（`0.001 m/s`）$\to$ 恢复检测（`deque(maxlen=11)`、30-s 激活、15-s 确认 / 660-s 上限、$7\,\mathrm{m/veh}$ 蓄车密度比 $\rho \le 0.25$）$\to$ 恢复后保持期（SLC `60 s`、BCN `28 s`、Paris 配置 `24 s`）$\to$ 恢复名义配时的完整闭环。
- **本轮具体修改**：在主文 Methods §3–4、SI Note 5、Table S7a、Table S14 及 Algorithm S2 下方物理段全面建立三层信息分类（*issue-time prediction inputs* / *online feedback measurement & availability time* / *counterfactual evaluation labels*）并落盘全部物理控制与保持期参数，同时明确独立 $\pm 30\,\mathrm{s}$ 抖动产生的 `840–960 s` 相邻起止间隔。
- **核验证据**：`test_v17::test_04` 交叉校验两份仿真工作器源码与 SI v17 文本一致。

### 2.04 `J04`：可运行 `Algorithm S1 / S2`（`algorithm2e`）升级与跨班 2 事件合成回归测试

- **基线 (`v16.0`) 问题**：`Algorithm S1` 未明示 5-s 持续窗口必须全部落在 $\mathcal{T}_{\mathrm{post}}$ 内；`Algorithm S2` 未明示每条 4-班历史仅初始化一次 $(\alpha_0,\alpha_1,\mathcal{Q}_{\mathrm{fb}})$ 并在累计绝对时间上跨班延续、固定 $\pi_0$ 仅需至 $\tau_{\mathrm{hor},i}=\min(H-1, t_i+1200\,\mathrm{s})$ 无父动作即可复用、以及强制放行 $A_i=0$ 落在预警槽时探测臂权重 $w_i=1/q$ 与删失臂跳过（$w_i=0$）的分叉。
- **修改依据与科学理由**：核查 [`run_v12_c1_causal_bifurcation_worker.py`](../../scripts/remote/v12_closure/run_v12_c1_causal_bifurcation_worker.py)（L839–846）与 [`run_v13_c_exact_causal_worker.py`](../../scripts/remote/v13_closure/run_v13_c_exact_causal_worker.py)（L827–892, L1258–1344），上述分支决定了照文编码能否复现相同轨迹，也是 Astra §4.7 / §9.2 明确要求的验收项。
- **本轮具体修改**：
  1. 在 [`build_si_v17.py`](../../scripts/paper_v17/build_si_v17.py) 与 [`build_nature_v17_pdfs.py`](../../scripts/paper_v17/build_nature_v17_pdfs.py) 补全 `Algorithm S1`（p. 5，25 行）与 `Algorithm S2`（p. 6，32 行）全部数学条件与物理保持期说明，继续采用纯数学符号 + 标准 `algorithm2e`（`ruled, lined, linesnumbered`）排版。
  2. 在 [`tests/test_v17_scientific_contracts.py`](../../tests/test_v17_scientific_contracts.py) 新增 `test_03_synthetic_two_event_cross_shift_algo_s2_and_hold_phase`，用 2 班次、2 事件（事件 1 发生于第 1 班 `t = 4500 s`、于累计时钟 `5700 s` 跨班成熟、事件 2 发生于第 2 班 `t = 900 s / T_abs = 6300 s`）完整演练并断言跨班状态延续、探测臂 $w=5.0$ 更新至 `0.005` 下界 vs 删失臂 $w=0$ 维持 `0.10`、以及恢复后保持期（`1005 s → 1033 s` BCN / `1065 s` SLC）后才回归名义配时。
- **核验证据**：SI PDF pp. 5–6 视觉验收通过；`test_v17::test_03` 永久锁定。

### 2.05 `J05`：统计队列精确化（计划出发时刻、全策略目标定义对比、约简有理值与 Fig. 6 原始 20 历史差）

- **基线 (`v16.0`) 问题**：(1) `+7.00` 被称为“departing after $t_2$”，未明示按**计划出发（尝试进入）时刻** $t_{\mathrm{dep},i}$ 分区（含未进入路网车辆）；(2) 同世界覆盖对比易被误读为同一固定阴性事件集合上的比较（实际各策略实现的可达阴性事件数可不同，如 SLC 0% $\pi_0$ 为 `153` vs `155`）；(3) Farey(16) 表述未明示还原的是约简有理值而非唯一未约简 `(num, den)`；(4) `Source_Data_Fig6.csv` 虽含汇总区间但未直接给出巴塞罗那 `+13.96` 的 20 条原始配对历史差。
- **修改依据与科学理由**：核查 [`run_v14_c_same_ledger_and_lane_worker.py`](../../scripts/remote/v14_closure/run_v14_c_same_ledger_and_lane_worker.py)（L288–307, L1232–1238）与 `v12_c1b_decisive_causal_bifurcation.json` 中 20 条 `unit_diffs`。给出原始 20 条配对差可使任何审稿人无需内部 JSON 直接独立重算 $t_{19}$ 区间与精确 Wilcoxon $P$ 值。
- **本轮具体修改**：
  1. 正文 Results §5–6、Methods §3–4 及 Tables S15–S16 全部改写为 `demand scheduled to depart after t_2 (including unentered vehicles)`、明确全策略目标定义对比与约简有理值还原语义。
  2. 在 [`v17_fig56_panels.py`](../../scripts/paper_v17/v17_fig56_panels.py) 向 [`Source_Data_Fig6.csv`](../../paper/source_data_v17/Source_Data_Fig6.csv) 写入 `6a_hist20_paired`（`bcn_probe_wt_minus_censored_hist20`, `h01..h20`），并在 [`Source_Data_Dictionary.csv`](../../paper/source_data_v17/Source_Data_Dictionary.csv) 清晰区分“原始 20 历史配对差”与“作图汇总点/区间”。
- **核验证据**：`test_v17::test_06` 直接读取 `Source_Data_Fig6.csv` 中 20 行数据，经 `scipy.stats` 独立复算得到均值 `+13.9583`、$t_{19}$ 95% 区间 `[+6.4241, +21.4925]` 与双侧精确 Wilcoxon `P = 0.0007896`，与正表完全一致。

### 2.06 `J06`：Lean 4 `Table S1` 第 29 行严格限定至整数域代数等价与数值校验

- **基线 (`v16.0`) 问题**：`Table S1` 第 29 行叙述略显宽泛，易令读者误以为 Lean 形式化证明覆盖了连续时间两波轨线与首达时刻。
- **修改依据与科学理由**：[`CascadeWaveTheorems.lean`](../../formal_proofs/CascadeWaveTheorems.lean)（L763–774）实际证明的是整数域等价 `(x0 + s*Δ < L ∧ L*(w-s) < w*(x0+s*Δ)) ↔ (x0 + s*Δ < L ∧ 0 < w*(x0+s*Δ) - L*(w-s))` 以及 `(0, 200, 1, 5, 40)` 具体数值反例，连续时间两波推导归属 SI Note 1。
- **本轮具体修改**：在 [`build_si_v17.py`](../../scripts/paper_v17/build_si_v17.py) 与 [`build_manuscript_v17.py`](../../scripts/paper_v17/build_manuscript_v17.py) 将第 29 行与正文对应句严格收窄至整数域代数等价及 `(0, 200, 1, 5, 40)` 校验，显式排除连续时间 PDE 轨线/首达谓词。
- **核验证据**：Lean 4 `29/29` 零警告通过；`test_v17::test_08` 锁定。

### 2.07 `J07`：补齐 `Fig. S1b` 与 `Table S19` 第 4 列间距、明确 `Fig. 4a` 模拟口径与 `Fig. 6` 区间类型

- **基线 (`v16.0`) 问题**：(1) SI Fig. S1b 绘制了 4 种间距，但 `Source_Data_FigS1_osm40.csv` 与 `Table S19` 仅有 3 种，缺 `L_sig_unbranched_m`（`mapped_signal_spacing.median_L_m`）；(2) S1b 仍写 `20-city representative subset`；(3) `Fig. 4a` 未在图面/图注明示“模拟固定配时峰值占有率”及三城各自展示的旁路率；(4) `Fig. 6` 区间类型与样本量 `n = 20` 可更醒目。
- **修改依据与科学理由**：冻结文件 `v10_r1_40city_boeing_morphology.json` 早已包含 39 城有效 `mapped_signal_spacing.median_L_m`（Nairobi 为 `None` → `NA`），补出即可实现图、表、CSV 100% 对应；图面直标模拟口径与旁路率可防止读者将 Fig. 4a 误读为现场实测热图或误以为三城旁路率一致。
- **本轮具体修改**：
  1. 在 [`generate_nature_v17_figures.py`](../../scripts/paper_v17/generate_nature_v17_figures.py) 向 [`Source_Data_FigS1_osm40.csv`](../../paper/source_data_v17/Source_Data_FigS1_osm40.csv) 增补 `S1a/global_40_L_sig_unbranched_m`（40 行，Nairobi 空值）与 `S1b/L_sig_unbranched_m`（20 行）；在 [`build_si_v17.py`](../../scripts/paper_v17/build_si_v17.py) 为 `Table S19`（p. 25）补全 `$L_{\mathrm{sig}}$ (m)` 列（Nairobi 标 `NA`），并将 S1b 子集改称 `20-city display subset`。
  2. 在 `Fig. 4a` 子图标题与色标栏直接标明 `SLC: 700 E (402 m, 0%, sim.)`、`Paris: St-Germain (202 m, 0%, sim.)`、`BCN: València (151 m, 20%, sim.)` 与 `Sim. peak occ.`，图注同步说明；在 `Fig. 6` 显式标明 `n = 20`、$t_{19}$ 与同时 `max-|t|` 95% 区间。
- **核验证据**：[`Fig4.png`](../../paper/figures_v17/Fig4.png)、[`Fig6.png`](../../paper/figures_v17/Fig6.png) 与 SI PDF pp. 24–25 视觉复验无重叠；`test_v17::test_05, test_07` 锁定。

### 2.08 `J08`：引入直接双重控制前作 `Huang, Viti & Tampère (2016)`、聚焦 `52/52` 文献与正文去日志化

- **基线 (`v16.0`) 问题**：(1) 导言未引用交通信号双重控制直接前作；(2) `Arora et al. (2026)` 仅在文末 Scope 出现，未融入导言/讨论对话（且档案未记录其 2026 Author Correction）；(3) 参考文献 62 篇中仍含若干宽泛背景目录引文；(4) 摘要 `downstream delay` 不够准确（巴塞罗那增延含全网与上游横街）；(5) Methods/SI 仍残余 `256 vs 276`、`5.01e-5`、`0/9` 修订过程日志措辞。
- **修改依据与科学理由**：与 **`Huang, W., Viti, F. & Tampère, C. M. J. (2016)`**（*J. Adv. Transp.* **50**, 1386–1412, DOI `10.1002/atr.1407`）直接对话，能把本稿增量精准钉在“反事实目标切换 + 探测代价何时发生（窗内 vs 窗后）与由哪一方向承担（上游横街）”，而非笼统宣称“控制也可用于学习”；聚焦 ~50 篇文献更符合 *Nature Cities* 体例，并清除所有审稿/版本迭代痕迹。
- **本轮具体修改**：
  1. 在 [`build_v17_bibliography_and_archive.py`](../../scripts/paper_v17/build_v17_bibliography_and_archive.py) 新增官方核验条目 `huang2016_dualcontrol`，为 `arora2026_nc` 补录 Author Correction (`10.1038/s44284-026-00480-6`)，退役 11 篇泛化背景条目（详见第四章），重构为 **`52/52` 顺排文献库**（[`v17_verified_bibliography.json`](../../paper/v17_verified_bibliography.json)）。
  2. 重写摘要将 `downstream delay` 改为 `subsequent network-wide delay`（**`149 w <= 150`**）；重写导言（`309 w`）围绕 4 条最直接文献脉络（含 `Huang 2016` 与 `Arora 2026`）；精简正文至 **`3,395 w <= 3,500`**（保留 105 词缓冲）；清除 Methods/SI 中的修订日志表达（`Execution-plan note:`、`256 vs 276`、`5.01e-5` 等）。
- **核验证据**：`test_v17::test_09, test_10` 与 `verify_v17` 强检通过。

### 2.09 `J09`：复现边界诚实化与历史报告勘误纠偏

- **基线 (`v16.0`) 问题**：(1) Astra §6.3 指出 `v16` 109 文件局部 SHA-256 清单无法单独离线跑通全部 `v10..v16` 历史单测（因 `v11`/`v14` 单测会检查旧脚本，真正可离线跑通的是完整 Git 检出）；(2) `v16` 溯源报告中存在两处记录笔误：`test_v10 (8) + test_v11 (14)`（实际为 `12 + 10`）与三篇对标论文子列分微移（均分不变但子列偏离 Astra 原表）。
- **本轮具体修改**：
  1. 在主文 Data/Code Availability 清晰划分三级复现边界（完整仓库离线重算 `v17` 交付物 / 原始 SUMO 1.25.0 重跑 / 上游公开档案获取），不再制作宣称独立完备的局部子集清单，改由 [`run_v17_offline_reproduction_check.py`](../../scripts/paper_v17/run_v17_offline_reproduction_check.py) 输出完整仓库检出确定性重算回执 [`v17_reproduction_verification_receipt.json`](../../artifacts/remote_evidence/v17_closure_20261210/manifests/v17_reproduction_verification_receipt.json)。
  2. 在本报告第五、七章公开勘误并恢复实测逐文件 `pytest` 计数与 Astra 原始四列分值。

### 2.10 `J10`：全量单测（`81/81`）、有界校验（`TOTAL_ERRORS=0`）、视觉验收与离线全等复现

- **本轮具体修改**：新增 10 项永久合同测试 [`tests/test_v17_scientific_contracts.py`](../../tests/test_v17_scientific_contracts.py)，升级 [`verify_v17_scientific_integrity.py`](../../scripts/paper_v17/verify_v17_scientific_integrity.py)，同步更新 [`evidence_ledger/claim_evidence_ledger.yaml`](../../evidence_ledger/claim_evidence_ledger.yaml)（`17.0.0`）与 [`AGENTS.md`](../../AGENTS.md)，清理临时预览目录 `paper/pdf_preview_v17/`。
- **核验证据**：
  - Lean 4 **`29/29`**（零警告/零 `sorry`/零自定义公理）；
  - `pytest` **`81/81`**（`v10=12, v11=10, v12=9, v13=10, v14=10, v15=10, v16=10, v17=10`）；
  - `verify_v17_scientific_integrity.py` **`TOTAL_ERRORS=0`**；
  - 确定性离线全量重算：**`15/15` 文本/CSV/JSON 字节全等、`7/7` PNG 字节全等、`2/2` PDF 提取全文/页数/矢量对象全等**；
  - 视觉逐页抽检 7 个关键改版页（主文 p. 1，SI pp. 3–6, 24–25）及 `Fig1 / Fig4 / Fig6`，零溢版、零重字、零占位符。

---

## 三、`v16.0`（`fa2274c`）vs `v17.0` 全维度前后对比表

| 对比维度 | `v16.0` 基线（`fa2274c`） | **`v17.0` 终稿（本轮）** | 实质变化与依据 |
| :--- | :--- | :--- | :--- |
| 新增 HPC/SUMO 仿真数 | `0`（零新仿真） | **`0`（零新仿真）** | 严格遵循 Astra §9 定点对齐策略 |
| Lean 4 形式化定理数与表注 | `29/29`（Table S1 行 29 范围略宽） | **`29/29`（零警告/零 `sorry`/零公理；Table S1 行 29 严限整数域 + 数值校验）** | 与 `CascadeWaveTheorems.lean:763–774` 100% 吻合 |
| 合同回归单测 (`pytest`) | `71/71`（`v10..v16`） | **`81/81`**（`v10=12, v11=10, v12=9, v13=10, v14=10, v15=10, v16=10, v17=10`） | 新增 10 项 `J01–J10` 永久合同含跨班 2 事件演练与 `scipy` 独立复算 |
| 参考文献数与核心对话 | `62/62`（缺交通双重控制直接前作，`Arora` 仅在 Scope） | **`52/52` 聚焦顺排**（引入 `Huang, Viti & Tampère 2016`；`Arora 2026` 入导言+讨论；退役 11 篇泛化目录引文） | 贴合 *Nature Cities* ~50 篇引导，精准定位增量贡献 |
| 主文字数与 PDF 版面 | 15 pp (`772,004 B`), Title `66 ch`, Abstract `148 w`, Intro `342 w`, Disc `441 w`, MainProse `3,485 w`, Methods `1,318 w` | **15 pp (`774,832 B`), Title `66 ch`, Abstract `149 w` (`<=150`), Intro `309 w`, Disc `421 w`, MainProse `3,395 w` (`<=3,500`), Methods `1,538 w` (`<=3,000`), `0` 右溢 `0` 稀疏页** | 正文缩减 90 词留足字数缓冲；Methods 补齐三层信息与完整控制相位 |
| 补充材料页数、算法与图 S1 | 25 pp (`460,184 B`), `629` 矢量图元；S2 缺跨班/强制放行权重分支；Table S19 缺第 4 列 `$L_{\mathrm{sig}}$` | **26 pp (`466,727 B`), `631` 矢量图元；`algorithm2e` S1/S2（pp. 5–6）补齐全部可执行分支与保持期；p. 24 实嵌 Fig. S1 (`drawings=484`)；p. 25 完整 4 列 `Table S19`（Nairobi `NA`）；`0` 右溢 `0` 稀疏页** | 可直接照文复现算法并完整核验 40 城 4 种间距 |
| Source Data 规模与可复算度 | `7` CSV / `103` 系列 / `2,303` 行 / `4,322` 数值格 + `759` 文本标签 = `5,081` 项 | **`7` CSV / `106` 系列 / `2,383` 行 / `4,401` 数值格 + `839` 文本标签 = `5,240` 项** | 补全 `S1a/S1b` `L_sig_unbranched_m`（+60 行）与 `6a_hist20_paired`（+20 行原始配对差） |
| 观测时钟与物理控制对齐 | NGSIM 双时钟未彻底分离；加州未报 `10–470 min` 变窗与 `75%` 规则；未披露 `0.001 m/s` 与保持期 | **100% 1-to-1 源码对齐**：PT 官方日志 vs LK 停滞转运动；CA `10–470 min` 变窗 + `>=75%`；撤限流与仿真器标签分离；`0.001 m/s` → 10-s 滞后恢复 → `60/28/24 s` 保持期 | 消除全部 4 项代码-口径错配 |
| 离线确定性前后复现回执 | `16/16 + 7/7 + 2/2`（含局部 109 文件 SHA-256 子集） | **`15/15` 文本/CSV/JSON + `7/7` PNG + `2/2` PDF 全等**（显式声明完整仓库检出范围） | 实事求是界定三级复现边界 |
| 既有 `v10–v16` 历史保全 | 零改动 | **零改动（`0` 历史交付物被修改）** | 保持完整演化可追溯链 |

---

## 四、聚焦 `52/52` 参考文献演化与双轴核验台账

完整 52 篇逐条记录归档于 [`v17_bibliography_verification_archive.md`](v17_bibliography_verification_archive.md) 与 [`v17_verified_bibliography.json`](../../paper/v17_verified_bibliography.json)。

- **新增直接前作（+1，官方出版页面元数据与摘要核验）**：
  - `huang2016_dualcontrol`：`Huang, W., Viti, F. & Tampère, C. M. J.` *Anticipatory network traffic control using a macroscopic fundamental diagram.* *J. Adv. Transp.* **50**, 1386–1412 (2016)，DOI `10.1002/atr.1407`（定位交通信号双重控制直接前作，引出本稿在“反事实目标切换 + 窗后代价 + 横街分担”上的增量贡献）。
- **重点升级文献（在位升级）**：
  - `arora2026_nc`：由原仅在 Scope 提及升级为**导言第 2 段与讨论双处引用**，并在书目核验档案中完整记录其 2026 Author Correction（DOI `10.1038/s44284-026-00480-6`）。
- **精简退役的 11 篇宽泛背景/目录引文（−11）**：
  - `barmpounakis2020`, `chung2012`, `duan2023`, `fonod2025`, `geifman2017`, `haghani2010`, `helbing2001`, `louf2014`, `saberi2020`, `wu2025_nc`, `zhang2019`（均为非核心支撑的广义综述或泛化背景条目，剔除后核心论点证据零损失，顺排 `1..52` 完整无缺口）。
- **双轴独立计数（严禁混为一轴，直接由 `v17_verified_bibliography.json` 统计）**：
  - **`verification_tier`（文献核验层级，合计 `52`）**：`official_metadata_and_abstract = 35`、`fulltext_relevant_sections = 10`、`author_manuscript_and_metadata = 3`、`repository_record_and_metadata = 3`、`official_metadata_only = 1`；
  - **`claim_support_status`（论点支撑审计状态，合计 `52`）**：`carried_forward_not_fulltext_audited = 31`、`primary_source_verified = 5`、`abstract_verified = 4`、`verified_for_specific_claim_in_v13 = 3`、`verified_for_specific_claim_in_v14 = 3`、`abstract_and_intro_verified = 2`、`verified_for_specific_claim_in_v16 = 2`、`verified_for_specific_claim_in_v15 = 1`、`verified_for_specific_claim_in_v17 = 1`。

---

## 五、形式化证明（Lean 4 `29/29`）、可执行算法与合同单测（`81/81`）

1. **Lean 4 形式化证明（[`formal_proofs/CascadeWaveTheorems.lean`](../../formal_proofs/CascadeWaveTheorems.lean)，`29/29`）**：
   - `lean formal_proofs/CascadeWaveTheorems.lean` 返回码 `0`，零警告、零代码 `sorry`、零自定义 `axiom`。
   - `Table S1` 第 29 行明确限定：仅证明整数域代数等价与 `(0, 200, 1, 5, 40)` 数值非到达检验；连续时间两波物理推导归于 SI Note 1，不夸大为连续 PDE 或真实路网控制稳定性的机器证明。
2. **标准 `algorithm2e` 伪代码（SI pp. 5–6）与合成跨班演练**：
   - `Algorithm S1`（下游锚定关键进口队列延伸与内链敏感性算子，25 行）明示 5-s 持续窗口全体采样秒必须位于 $\mathcal{T}_{\mathrm{post}}$ 内；
   - `Algorithm S2`（在线延迟反馈自适应共形探测、物理恢复/保持期控制与同前缀反事实重放，32 行）通过 `test_v17::test_03` 跨班 2 事件演练锁定每条分支的数值行为。
3. **累计合同单测套件精确统计（`81/81`，附 `v16` 历史笔误透明勘误）**：
   - 经逐文件实测运行确认各文件精确用例数为：
     - `test_v10_scientific_contracts.py`：**`12`**（*注：`v16` 溯源报告曾误记为 `8`，特此公开更正*）
     - `test_v11_scientific_contracts.py`：**`10`**（*注：`v16` 溯源报告曾误记为 `14`，特此公开更正*）
     - `test_v12_scientific_contracts.py`：**`9`**
     - `test_v13_scientific_contracts.py`：**`10`**
     - `test_v14_scientific_contracts.py`：**`10`**
     - `test_v15_scientific_contracts.py`：**`10`**
     - `test_v16_scientific_contracts.py`：**`10`**
     - `test_v17_scientific_contracts.py`：**`10`**
   - 合计：`12 + 10 + 9 + 10 + 10 + 10 + 10 + 10 =` **`81/81` 全通过**。

---

## 六、四项写作纪律与版面视觉复验记录

1. **内部词汇与修订日志彻底清除**：正文、Methods、SI 与词典中清零 `scheduleurm`、`hard gate`、`fallback`、`Static_Mondrian_1`、原始 OSM 边号、`Execution-plan note:`、`256 vs 276` / `5.01e-5` 修订日志及 `SIFIG:` / `ALGO_BLOCK` 泄漏（正则强拦截）。
2. **去防御化与“结论 → 依据 → 精确条件”行文**：保留所有实质科学边界与不利结果，删除仅为预防质疑而重复堆砌的防御句；所有关键陈述均给出精确时钟、分母与参照策略。
3. **与真实前人文献直接对话**：导言精简为 4 条直接文献主线——干道回溢/过饱和检测（`Geroliminis & Skabardonis 2011`、`Wu et al. 2010`）、交通双重控制（`Huang, Viti & Tampère 2016`）、选择性标签与反事实共形统计（`Lei & Candès 2021` 等）、多城路由试验的跨进口外溢评估（`Arora et al. 2026`）。
4. **视觉验收记录**：通过 `build_nature_v17_pdfs.py --render-previews` 生成高清预览并逐页核查主文 p. 1、SI pp. 3–6（Table S1 末段、Table S2、Algorithm S1、Algorithm S2 + 物理保持期）、SI pp. 24–25（矢量 Fig. S1、完整 4 列 Table S19）以及 `Fig1.png`、`Fig4.png`、`Fig6.png`；微调 `Fig4a` 子图标题间距消除紧凑感后，清理临时预览目录 `paper/pdf_preview_v17/`。

---

## 七、与三篇已发表 *Nature Cities* 论文的客观四维对标（严格恢复 Astra 原表分值）

严格沿用 Astra 原始四列标尺与精确子项分值（*透明勘误说明：`v16` 溯源报告曾将对标三篇论文的子列分微调为 `9.0/9.0/8.5/9.0`、`8.5/8.5/9.0/8.5`、`8.5/8.5/8.0/8.5`；本报告严格恢复 Astra 原审阅报告中的精确子列分值，均分不变*）：

| 论文 / 版本 | 重要性与深度 | 创新与贡献 | 可读性 | 期刊匹配度 | 均分 | 客观定位与剩余差距 |
| :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| Arora et al. (*Nat. Cities*, 2026) 十城导航干预 | 9.0 | 8.5 | 8.5 | 9.5 | **8.88** | 强在十城真实在线干预与实测外溢评估（附 2026 Author Correction 档案记录） |
| Wang et al. (*Nat. Cities*, 2024) 全球城市地理 | 8.5 | 8.5 | 8.5 | 9.0 | **8.63** | 强在全球尺度与统一跨城实证指标 |
| Fang et al. (*Nat. Cities*, 2026) 306 城洪水级联 | 8.5 | 8.0 | 8.0 | 9.0 | **8.38** | 强在清晰区分本地损失与网络外溢损失 |
| 本稿 `v12.0`（Astra 独立评审） | 8.0 | 7.5 | 6.5 | 8.0 | 7.50 | — |
| 本稿 `v13.0`（Astra 独立评审） | 8.5 | 7.5 | 7.0 | 8.0 | 7.75 | — |
| 本稿 `v14.0`（Astra 独立评审） | 8.5 | 8.0 | 7.5 | 8.0 | 8.00 | — |
| 本稿 `v15.0`（Astra 独立评审） | 8.5 | 8.0 | 8.0 | 8.0 | 8.13 | 受限于 SI 物理错漏、Fig. S1 占位符、时钟/归属及 Source Data 缺口 |
| 本稿 `v16.0`（Astra 独立评审） | 8.5 | 8.0 | 8.5 | 8.0 | **8.25** | 清晰度与可信度提升，但存在 NGSIM 双时钟、加州变窗、观测与撤限流解耦 4 项硬伤 |
| **本稿 `v17.0`（本轮有界自评，非独立评审）** | **8.5** | **8.0–8.25** | **8.5–8.75** | **8.0–8.25** | **8.25–8.44** | 彻底消除 4 项代码-口径错配、补全 `Huang 2016` 直接前作对话与完整可复算 Source Data，已达 *Nature Cities* 机制与反事实决策论文送审标准；**如实不宣称超越三篇已发表基准** |

**改进上限的诚实判断**：在现有机制论文定位下，进一步增加离线仿真不会缩小与 Arora (2026) 的差距；若未来拟升级为“现场已证实无害的部署规则”，唯一有效路径是开展真实城市走廊现场信号切换与横街实测验证，属于下一阶段独立实证工程。

---

## 八、三级复现边界、确定性离线重算回执与 `v17.0` 核心交付 SHA-256 清单

### 8.1 三级复现边界（回应 Astra §6.3）

- **Tier A（完整 Git 仓库离线重算 `v17.0` 全部交付物）**：基于完整本地检出（含已入库的 `v8..v16` 冻结证据 JSON、`artifacts/local_data/global_osm_v9/ne_110m_land.geojson` 底图、跨版本合同测试引用的既有脚本、Lean 4 源码与 `scripts/paper_v17/`），一键离线重跑以下命令可 100% 复现全部 `v17.0` 文稿、SI、图件与 Source Data：
  ```powershell
  python scripts/paper_v17/run_v17_offline_reproduction_check.py
  ```
- **Tier B（原始微观仿真再生）**：重跑 3 城走廊 SUMO 轨迹需安装 SUMO 1.25.0 并使用仓库已归档的 3 城 `.net.xml` 场景与 `scripts/remote/v8..v15` 工作器。
- **Tier C（上游公开现场档案）**：NGSIM、UDOT Signal 7181、California PeMS/CHP、Paris Open Data、Austin Open Data 与 40 城 OSM 原始抓取均源自对应公开官方档案（归档汇总与脚本已随库保存）。

### 8.2 实时前后复现对比回执（[`v17_reproduction_verification_receipt.json`](../../artifacts/remote_evidence/v17_closure_20261210/manifests/v17_reproduction_verification_receipt.json)）

- 文本 / CSV / JSON 产物：**`15/15` 字节全等**；
- 图件 PNG 产物：**`7/7` 字节全等**；
- 主文与 SI PDF 提取全文、页数与矢量图元总数：**`2/2` 全等**（`manuscript_v17_nature_cities.pdf`: `15 pp`, `drawings=2,560`, `text_sha256:9fd6a42b1fe5ebdd`; `supplementary_information_v17.pdf`: `26 pp`, `drawings=631`, `text_sha256:5017cde444f637ea`）；
- 全流程子步骤 6/6 返回码 `0`，末端 `verify_v17_scientific_integrity.py` 通过 **`TOTAL_ERRORS=0`**。

### 8.3 本轮 `v17.0` 新增及更新文件 SHA-256 存证摘要（全部纳入本次本地提交）

| 类别 | 文件路径 | SHA-256 前 16 位 | 字节数 |
| :--- | :--- | :--- | :---: |
| 触发独立审阅 | `docs/audits/paper1_v16_independent_review_and_revision_plan_20261210.md` | `d20c2a1f44a9d314` | 32,619 |
| 触发独立审阅 PDF | `output/pdf/paper1_v16_independent_review_and_revision_plan_20261210.pdf` | `3ff35a2280086660` | 375,802 |
| 锁定执行方案 | `docs/first_paper_v17_final_alignment_closure_plan_2026-12-10.md` | `33e285f20a1aa2fa` | 9,576 |
| 书目库与双轴档案 | `paper/v17_verified_bibliography.json` | `20516f2219319e5d` | 30,096 |
| 书目核验档案 | `docs/audits/v17_bibliography_verification_archive.md` | `fd87a3285fa5f810` | 13,853 |
| 主文终稿 | `paper/manuscript_v17_nature_cities.md` | `1b48f3d74d7efd6f` | 61,691 |
| 主文 LaTeX | `paper/manuscript_v17_nature_cities.tex` | `3c9c2051bb33b765` | 68,852 |
| 主文 PDF（15 pp） | `paper/manuscript_v17_nature_cities.pdf` | `07f508e9eac60305` | 774,832 |
| SI 终稿 | `paper/supplementary_information_v17.md` | `cd33ba1f04475f19` | 110,308 |
| SI LaTeX | `paper/supplementary_information_v17.tex` | `c60f6dfb06bb4b98` | 126,280 |
| SI PDF（26 pp） | `paper/supplementary_information_v17.pdf` | `2d236178800e9ea7` | 466,727 |
| 合同回归单测（10 项） | `tests/test_v17_scientific_contracts.py` | `dd8fe812d13aab80` | 13,986 |
| 离线确定性重算回执 | `artifacts/remote_evidence/v17_closure_20261210/manifests/v17_reproduction_verification_receipt.json` | `6bf4287433b1ef4b` | 4,048 |
| 证据台账（`17.0.0`） | `evidence_ledger/claim_evidence_ledger.yaml` | `fff2c481b6b801f1` | 8,724 |
| 构建与校验脚本（8 个） | `scripts/paper_v17/{build_v17_bibliography_and_archive,generate_nature_v17_figures,v17_fig56_panels,build_si_v17,build_manuscript_v17,build_nature_v17_pdfs,verify_v17_scientific_integrity,run_v17_offline_reproduction_check}.py` | 已全量入库（见前序校验输出） | 8 files |
| 图件终稿（14 个） | `paper/figures_v17/Fig{1..6,S1_osm40}.{png,pdf}` | 已全量入库（PNG `7/7` 重算全等） | 14 files |
| Source Data（9 个） | `paper/source_data_v17/{Source_Data_Fig1..6,Source_Data_FigS1_osm40,Source_Data_Dictionary}.csv` + `plotted_series_manifest.json` | 已全量入库（`5,240` 项零差） | 9 files |
| 既有跨版本核心依赖 | `formal_proofs/CascadeWaveTheorems.lean` (`db2f2f130231207e`)、`artifacts/remote_evidence/v8..v16`、`artifacts/local_data/global_osm_v9/ne_110m_land.geojson`、`scripts/remote/v8..v15`、`tests/test_v10..v16` | 已全部位于基线提交 `fa2274c` 中且零改动 | Verified tracked |

---

## 九、投稿系统上线前作者端待确认项

以下项目须由作者本人于 *Nature Cities* 投稿系统填写签署，本轮未代填：

1. 作者姓名、署名顺序、所属单位、通讯作者邮箱与 CRediT 贡献声明；
2. 基金资助编号、利益冲突声明与按期刊要求填写的 AI 辅助工具使用披露；
3. 审稿期只读代码与数据仓库链接（含软件开源许可证及录用后公开 DOI 归档计划）。
