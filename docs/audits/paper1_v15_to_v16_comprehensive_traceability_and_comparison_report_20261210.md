# Paper 1 `f113386 / 6883caf / 88b2b35 / 063dc69` → `v16.0` 完整推进、修改、科学依据与前后复现对比可追溯报告（2026-12-10 归档）

- **报告生成时间**：`2026-12-10 16:56:00 +0800`
- **审阅基线版本（`v15.0` 四连锚点）**：
  - **`f113386`**（`f11338672ecef28545e722454d2c4608bc65477e`，`2026-12-10 10:46:52 +0800`，`v15.0` 事前锁定）
  - **`6883caf`**（`6883cafa3cb4e375a7bffd5cf2d67a5956049cb3`，`2026-12-10 10:48:22 +0800`，`v15.0` 派发器 CLI 对齐）
  - **`88b2b35`**（`88b2b35d8bcf6de22d89179c5cc317ada3a716c2`，`2026-12-10 11:52:02 +0800`，`v15.0` 核心终稿交付）
  - **`063dc69`**（`063dc691f5e649019f130070b2f57df2ef575108`，`2026-12-10 12:02:07 +0800`，`v15.0` 9 章溯源总报与 104 文件 SHA-256 归档）
  - 分支：`codex/v2.2-t1-integrated-v8`（**严格本地 commit，从未执行 `git push`**）
- **触发独立审阅来源**：GPT-6.2 Astra 对 `f113386 / 6883caf / 88b2b35 / 063dc69` 的独立审阅与修订方案（Markdown：[`paper1_v15_independent_review_and_revision_plan_20261210.md`](paper1_v15_independent_review_and_revision_plan_20261210.md)，`sha256:79286a34c4875a3f`；PDF：[`paper1_v15_independent_review_and_revision_plan_20261210.pdf`](../../output/pdf/paper1_v15_independent_review_and_revision_plan_20261210.pdf)，`sha256:1d552473950e48d4`；历史四维评分 **`8.5 / 8.0 / 8.0 / 8.0 = 8.13`**，核心判断：“修正下面几项后，值得以城市交通机制论文冲击 *Nature Cities*……下一步不派新仿真”）
- **本轮执行方案**：[`first_paper_v16_submission_readiness_closure_plan_2026-12-10.md`](../first_paper_v16_submission_readiness_closure_plan_2026-12-10.md)（`sha256:7238ce4e0e6c134b`，**零新仿真**，逐项闭环 **`H01–H12`**，并完成补充材料 `Algorithm S1`/`S2` 纯数学符号与标准 `algorithm2e` 伪代码升级）
- **零新仿真与历史保全声明**：本轮严格遵从 Astra §9 建议，**提交 `0` 条新 HPC/SUMO 仿真作业**；主仿真规模维持 `13,992` 次主试验（+ `1,000` 次辅助外生压力测试）及既有分列同种子反事实重放不变。经 `git status` 与 `git diff --name-only 063dc69` 核实，全部既有 `v10 / v11 / v12 / v13 / v14 / v15` 主文、SI、图件、Source Data、脚本与历史方案**零改动原样保留（`0` 文件被修改）**。
- **有界核验门禁范围声明**：[`verify_v16_scientific_integrity.py`](../../scripts/paper_v16/verify_v16_scientific_integrity.py) 返回 **`TOTAL_ERRORS=0`** 仅代表脚本内置的有界内部技术一致性断言全部通过（Lean 4 `29/29` 零警告零 `sorry`、pytest `71/71`、Farey(16) `18/18` 精确未舍入对比、`62/62` 顺排参考文献、禁用回归/行话正则、`5,081` 项 Source Data 逐点校验、Fig. 5/6 独立重建、SI PDF Fig. S1 矢量对象 `drawings=484` 与零占位符检查、双 PDF 零右溢且零稀疏内页），**不等同于外部独立同行评审、62 篇文献逐句全文核验，或真实城市走廊现场控制闭环验证**。

---

## 一、总览与推进动因：`f113386 / 6883caf / 88b2b35 / 063dc69` → `v16.0`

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
| **`f113386` / `6883caf` / `88b2b35` / `063dc69`** | **`2026-12-10 10:46–12:02`** | **v15.0 定点收口（本轮基线）** | `V15-C2` 排除巴黎死端 + 路口内链敏感性、9 行 `Table S7b`、精确符号翻转 $P$、Lean `28/28`、`61/61` 单测 |
| **本轮 `v16.0` 本地提交** | **`2026-12-10`** | **v16.0 零新仿真投稿就绪定稿** | 闭环 Astra `v15` **`H01–H12`**（SI 物理联合充要条件 + Lean `29/29`、时钟与城市归属纠偏、奥斯汀平均速度降与同口径 5-s 内链计数、Farey(16) 精确未舍入 `Table S15`、SI Fig. S1 实图嵌入、`Source_Data_Fig5/6` 完整配对、最邻近干道文献替换、独立盲读 5/5 验收 + 12 项微调、`Algorithm S1/S2` 纯数学 `algorithm2e` 伪代码）、`71/71` 单测、`TOTAL_ERRORS=0` |

### 1.2 推进动因与根因确认（为什么要改？）

GPT-6.2 Astra 对 `v15.0`（`063dc69`）的独立评审确认了 `v15` 的真实进步（未偏离局部供给损失主线、未发现伪造分片/隐瞒不利结果或换种子的造假证据，评分由 `v12` `7.50` → `v13` `7.75` → `v14` `8.00` 升至 **`8.13`**），但精准暴露了 **4 类投稿前必须彻底消除的硬伤**以及 8 项口径、统计、文献、可读性与独立重建缺口（合计 **`H01–H12`**）：

1. **SI 物理充分条件写错**：主文写对了 $\Phi < 1 \land \Psi > 1$，但 `supplementary_information_v15.md` Note 1 将“清障时尚未到达（$\Phi < 1$）”误写成“清障后必达”，被 Astra 以具体反例 $(x_0=0, L=200\,\mathrm{m}, s=1\,\mathrm{m\,s^{-1}}, w=5\,\mathrm{m\,s^{-1}}, \Delta=40\,\mathrm{s} \Rightarrow \Phi=0.2<1, \Psi=0.4<1, x^*=50\,\mathrm{m}<200\,\mathrm{m})$ 直接击破。
2. **时钟与城市归属混淆**：4 次阻塞时长 `60–480 s`、名义间隔 `900±30 s`（相邻阻塞至少间隔 `360 s`，物理上**绝不重叠**），重叠的是 `1,200 s` 结果观察窗和跨阻塞队列延续；发布后观察窗 $(t_0+60, t_0+1200]$ 实为 **`19 min (1,140 s)`**（止于发生后第 `20 min`）；且 SI 仍残存 `900-s blockages` 误写；导言末段将不同城市证据合写为“Across three corridors, we show...”，未按城市严格归属。
3. **现场指标与同口径计数错配**：奥斯汀真实分析脚本 `run_v8_r1d_austin_excluded.py` 检验的是 **15-min 蓝牙路段平均速度下降（$\ge 5$ mph）**，而非 `v15` 误写的旅行时间下降；盐湖城固定贯通车道定义下计入路口内链的 5-s 命中是 **`60 → 59`**（混池为 `61 → 61`），而非 `v15` 混写的 `61 → 59`；巴黎同口径则为 **`199 → 194`**。
4. **实际交付物硬漏洞与 Source Data 缺口**：`build_si_v15.py` 输出了内部占位符 `<!-- SIFIG:S1|... -->` 而未被 `build_nature_v15_pdfs.py` 匹配，导致 **`supplementary_information_v15.pdf` 第 20 页有图注无地图（直接印出占位符文本、`drawings=4`）**；`Source_Data_Fig6.csv` 缺失 `+8.35 [+2.87, +13.83]`、`+5.73 [+0.79, +10.66]`、`+3.03 [-2.40, +8.46]` 三个配对对比行；`Table S15` 存在 `P > 0.75`（实为 `0.3750, 0.7695, 0.9697`）与 SLC 20% 固定 $\pi_0$ 四舍五入小尾差及 BCN 有效历史分母未明示问题；`v15` 离线依赖清单漏列 Natural Earth 陆地底图与旧书目注册表。

上述全部问题均在本轮零新仿真 `v16.0` 中经代码核实并彻底根治。

---

## 二、`H01–H12` 逐项推进记录、具体修改、科学依据与核验证据

### 2.01 `H01`：SI Note 1 联合充要条件修复 + Lean 4 第 29 条定理形式化证明

- **审阅基线 (`v15.0`) 问题**：`supplementary_information_v15.md` Note 1 第 11 行误写 `arrives strictly after reopening if and only if \Phi < 1`，漏掉 $\Psi > 1$（即 $L < x^*$），无法排除队尾根本到不了上游路口 $L$ 的情形。
- **修改依据与科学理由**：两波动力学中，$\Phi < 1$ 仅保证清障时刻 $t_c$ 队尾尚未触及 $L$；要使队尾在清障后严格以正持续时间 $\tau_{\mathrm{obs}} = (L/s)(\Psi - 1) > 0$ 到达 $L$，必须同时满足 $\Phi < 1 \land \Psi > 1$（等价于 $x_0 + s\Delta < L < x^*$）。
- **本轮具体推进与修改**：
  1. 在 [`formal_proofs/CascadeWaveTheorems.lean`](../../formal_proofs/CascadeWaveTheorems.lean) 新增第 29 条定理 `theorem_1e_strict_post_reopening_arrival_iff_and_counterexample`，在清分母有理/整数形式下严格机器证明 $\Phi < 1 \land \Psi > 1$ 的联合充要条件、零持续时间擦边条件 $\Psi = 1$ 及 Astra 反例 $(0, 200, 1, 5, 40) \Rightarrow \Phi=0.2<1, \Psi=0.4<1, x^*=50<200$。
  2. 同步修正 [`build_si_v16.py`](../../scripts/paper_v16/build_si_v16.py)（SI Note 1 与 Table S1 增补 Proposition 29）与 [`build_manuscript_v16.py`](../../scripts/paper_v16/build_manuscript_v16.py)（Results §1 与 Methods §1，同时显式界定临界密度 $k_c$ 与 $w > s > 0$）。
  3. 在 [`tests/test_v16_scientific_contracts.py`](../../tests/test_v16_scientific_contracts.py) 新增 `test_01` 永久锁定该充要条件与反例；`verify_v16` 永久封禁错误旧句 `strictly after reopening if and only if $\Phi < 1$`。
- **核验证据与结果**：Lean 4 编译 **`29/29`** 零警告、零 `sorry`、零自定义公理；主文、SI Note 1、Table S1 100% 一致。

### 2.02 `H02`：阻塞/观察窗时钟口径统一与导言第 1 页分城归属严格拆分

- **审阅基线 (`v15.0`) 问题**：(1) 混称“overlapping blockages”及 SI 误写“900-s blockages”；(2) 20 min（从发生时刻 $t_0$ 算起）与 19 min / 1,140 s（从发布时刻 $t_0+60$ 算起）口径未明确区分；(3) 导言第 4 段以“Across three corridors, we show...”将巴塞罗那窗后代价、盐湖城三目标覆盖不足与巴黎按规则停测合为一谈。
- **修改依据与科学理由**：阻塞物理时长为 `60–480 s`、名义间隔 `900±30 s`（最小相邻起止间距 `840 - 480 = 360 s > 0`，阻塞绝不重叠），重叠的仅是 `1,200 s` 观察窗与残余队列延续；各城证据来源不同，导言第 1 页必须如实分城归属，绝不跨城拼接。
- **本轮具体推进与修改**：
  1. 在 [`build_manuscript_v16.py`](../../scripts/paper_v16/build_manuscript_v16.py) 与 [`build_si_v16.py`](../../scripts/paper_v16/build_si_v16.py) 全部统一为 **4 non-overlapping blockages (60–480 s, nominal 900±30 s onset spacing, $\ge 360$ s separation)**、**overlapping 1,200-s outcome windows with queue carryover** 与 **19-min (1,140-s) post-issue window $(t_0+60, t_0+1200]$ s (ending 20 min after onset)**，清除 `900-s blockages` 与非 `non-overlapping` 的 `overlapping blockages`。
  2. 重写导言第 4 段，明确三分归属：(i) 三城统一队列延伸筛查（巴黎 99.5% 按事前规则停测）；(ii) 巴塞罗那走廊探测全班代价（`+13.96`、窗内 `+1.51` vs 窗后 `+9.86`、横街 `+5.73` vs 始终限流 / `+3.03` 跨零 vs 删失）；(iii) 盐湖城三纯世界探测加权阴性覆盖不足（`67.0%–73.0%`）。
- **核验证据与结果**：`test_05` 验证 `min_inter_onset=840 s`、`min_clear_to_next_onset=360 s`、`post_issue_len_s=1140 s (19.0 min)`；独立盲读复核 Check 1 精准复述三城归属无误。

### 2.03 `H03`：奥斯汀 15-min 平均速度降纠偏、同口径 5-s 含内链计数与三名词体系

- **审阅基线 (`v15.0`) 问题**：(1) 将奥斯汀蓝牙指标误写为 `travel-time drop`；(2) 正文将盐湖城 5-s 含内链变化混写为 `61 → 59`（混池外段 `61` 与贯通内链 `59` 跨口径比较）；(3) Fig. 5a 图注未显式解释 `Paris*` 与 5-s 变化。
- **修改依据与科学理由**：查核 [`run_v8_r1d_austin_excluded.py`](../../scripts/remote/v8_audit/run_v8_r1d_austin_excluded.py) 第 167、314 行确认指标实为 `average_speed_mph` 下降 `dv >= 5.0` mph；内链敏感性必须固定同一队列定义做严格同口径对比（混池对外池、贯通对贯通）。
- **本轮具体推进与修改**：
  1. 主文（Table 1、Results §2、Fig. 2c 图注、Methods §2）、Fig. 2c 坐标轴标签与 `Source_Data_Dictionary.csv` 全部修正为 **15-min Bluetooth segment average-speed drop ($\ge 5$ mph)**。
  2. 主文 Results §5、Fig. 5a 图注、SI Table S7a 与 `Source_Data_Fig5.csv`（新增 `5a_sust5s_audit` 系列）严格按同口径分列：**混池 `61 → 61` (SLC)、`174 → 174` (BCN)、`199 → 194` (Paris)**；**合法贯通车道 `60 → 59` (SLC)、`174 → 174` (BCN)、`199 → 194` (Paris)**；统一三名词体系（*local slow-vehicle contact* / *downstream-anchored critical-approach queue extension* / *upstream intersection blocking*）。
- **核验证据与结果**：`test_03`、`test_06`、`test_08` 与 `verify_v16` 永久封禁 `travel-time drop` 与 `61 to 59 through`；独立盲读复核 Check 3 与 Check 4 全通过。

### 2.04 `H04`：Farey(16) 零新仿真精确未舍入 `Table S15` 还原（`18/18` 对比）

- **审阅基线 (`v15.0`) 问题**：(1) 正文误将盐湖城 0% 三世界精确 $P$ 值概括为 `P > 0.75`（外部基线实为 `0.3750`）；(2) 盐湖城 20% 固定 $\pi_0$ 轨迹均值及区间因由 3 位中间值二次舍入存在 `+5.6 [+0.2, +11.0]` 与 `+5.60 [+0.19, +11.02]` 细微不统一；(3) 巴塞罗那在 `Table S15` 配对表中未明示有效配对历史分母（`2/20`、`3/20`）。
- **修改依据与科学理由**：每条自适应历史最多含 `4 shifts × 4 blockages = 16` 个事件，故任意历史的阴性覆盖率必为 Farey(16) 有理数 $k/d$（$1 \le d \le 16$），任意两个不同 Farey(16) 有理数的最小间距为 $1/(15 \times 16) = 1/240 \approx 0.0041667$，为存档 5 位小数最大舍入误差 $5 \times 10^{-6}$ 的 **`833.3×`**，因此在**零新仿真**下数学上可**唯一、无损**还原全部精确分数！
- **本轮具体推进与修改**：
  1. 编写并运行 [`compute_v16_unrounded_s15_audit.py`](../../scripts/paper_v16/compute_v16_unrounded_s15_audit.py)（无墙钟时间戳，100% 确定性），输出 [`v16_exact_unrounded_s15_audit.json`](../../artifacts/remote_evidence/v16_closure_20261210/v16_exact_unrounded_s15_audit.json)。
  2. 全部 `18/18` 对比均交叉验证：3 位舍入区间与冻结 `v13` 一致（`18/18` 零差），精确符号翻转 $P$ 值与冻结 `v15_b` 一致（`18/18` 零差）。
  3. 修正正文 SLC 0% 精确 $P = \mathbf{0.3750, 0.7695, 0.9697}$；统一 SLC 20% 固定 $\pi_0$ 精确值 `+5.6017 [+0.1863, +11.0171]` pp（正文 1 位 **`+5.6 [+0.2, +11.0]` pp**，SI `Table S15` 2 位 **`+5.60 [+0.19, +11.02]` pp**）；在 `Table S15` 增设 `Valid hist.` 列显式标注 BCN **`2/20`**（外部基线）与 **`3/20`**（固定 $\pi_0$ / 续行）。
  4. 借盲读审计额外修复 `Table S15` 单元格 `SLC 20% | Aug. ACI (cens.) | \bar{0}` 的二次舍入误差（精确整数分式 `101/152 = 66.4474%` → **`66.4%`**，消除原 `0.6645 → 66.5%` 与 Fig. 5c `-1.5` 的 0.1 pp 尾差）。
- **核验证据与结果**：`test_02` 与 `verify_v16` 强检精确值并封禁 `P > 0.75`。

### 2.05 `H05`：加州经验 “higher” 分位与事后筛入 vs SUMO 规则分离及 3 级输入可见性

- **审阅基线 (`v15.0`) 问题**：正文与 Table S3 未明确披露加州 2024-11 在线校准采用 `np.quantile(..., method="higher")`（1-indexed 秩 $1 + \lceil(n-1)(1-\alpha)\rceil$，不同于 SUMO 分裂共形秩 $\lceil(n+1)(1-\alpha)\rceil$）、事后最终时长与母事件簇合并入样规则、以及“记录结束时刻”（*after recorded incident end*）而非真实现场物理清障时刻；仿真预测输入未分层列明直接感知 vs 理想化同期接警 vs 仅仿真真值。
- **修改依据与科学理由**：查核 [`run_v8_r2_ca_stopping_time_and_sharp_bounds.py`](../../scripts/remote/v8_audit/run_v8_r2_ca_stopping_time_and_sharp_bounds.py) 第 212、665、856 行证实加州实装为 `method="higher"`（例如 $n=10, \alpha=0.12$ 时秩 `9` vs SUMO 秩 `10`），必须如实分离两者，避免把加州回放写成与 SUMO 同构的实时闭环。
- **本轮具体推进与修改**：在主文 Results §2–3、Fig. 3c 图注、Discussion、Methods §2–3 及 SI Note 2、Table S3、Table S7a 全量明确分离加州经验 “higher” 分位（无探测、事后入样、档案结束时刻）与 SUMO 增广/截断分裂共形（20% 单点探测）及 3 级预测输入可见性，全部统一规范弯引号 `“higher”`。
- **核验证据与结果**：`test_04` 用数值反例 `(n=10, alpha=0.12 -> 9 vs 10)` 锁定两者差异；盲读 Check 4 完整核实。

### 2.06 `H06`：巴塞罗那 6 阴性传感不排优劣与巴黎三端点清晰分列

- **审阅基线 (`v15.0`) 问题**：在仅有 6 个测试阴性（`74/80` 阳性）的巴塞罗那接收区占有率端点上，若文字措辞隐含“线圈优于全段”的排序结论会超出统计支撑。
- **修改依据与科学理由**：极小阴性样本（`n_neg = 6`）下 AUROC 点估计抽样方差大，应如实报告点估计而不做层级排名。
- **本轮具体推进与修改**：在主文 Results §5 与 SI Table S7b 显式声明仅报告点估计（`0.6937` vs `0.6306`；单线圈 `0.6486`、全段 `0.5653`）而**不对巴塞罗那传感层级做排序（without ranking tiers）**，并保持巴黎三端点规范 9 行分列（`240/240`、`239/240` [80/0 单类测试]、`4/240` [2/100 训练阳性未拟合]）。
- **核验证据与结果**：`verify_v16` 校验巴黎三项计数与 `Table S7b` 9 行规范结构。

### 2.07 `H07`：修复 SI Fig. S1 占位符漏洞、拆分可读 `Table S17a` 与补全 `Source_Data_Fig5/6`

- **审阅基线 (`v15.0`) 问题**：(1) `supplementary_information_v15.pdf` 第 20 页直接印出占位符 `SIFIG:S1|...` 而无世界地图（`drawings=4`）；(2) `Table S17a` 60 行被硬压至 5.9 pt 挤在一页；(3) `Source_Data_Fig6.csv` 缺失 `+8.35`、`+5.73`、`+3.03` 配对行，`Source_Data_Fig5.csv` 缺失 5-s 内链对比行，Fig. 5b 仍残余 `Legacy hybrid` / `Reload (pp)` 工程词。
- **修改依据与科学理由**：投稿 PDF 绝不可出现内部占位符或不可读缩字表格；审稿人与独立读者必须仅凭 Source Data CSV 即可无歧义重建 Fig. 5 与 Fig. 6 全部关键对比。
- **本轮具体推进与修改**：
  1. 在 [`build_si_v16.py`](../../scripts/paper_v16/build_si_v16.py) 改用标准 `![FigS1](figures_v16/FigS1_osm40.pdf)`，并在 [`build_nature_v16_pdfs.py`](../../scripts/paper_v16/build_nature_v16_pdfs.py) 增设 PyMuPDF 强断言（`drawings > 200`、零 `SIFIG:` / `SIFIGTOKEN`、页面包含 `Salt Lake City` / `Barcelona` / `Paris` 地图文字标签）。
  2. 将 `Table S17a` 拆分为三张正常字号子表 `Table S17a-1`（巴塞罗那 4 类）、`Table S17a-2`（盐湖城 0% 5 类）、`Table S17a-3`（盐湖城 20% 6 类）。
  3. 在 [`v16_fig56_panels.py`](../../scripts/paper_v16/v16_fig56_panels.py) 与 [`generate_nature_v16_figures.py`](../../scripts/paper_v16/generate_nature_v16_figures.py) 为 `Source_Data_Fig6.csv` 补全 `6b_paired_contrast`（`+8.35 [+2.87, +13.83]`）与 `6d_direct_paired`（`+5.73 [+0.79, +10.66]` vs Always、`+3.03 [-2.40, +8.46]` `spans_zero=True` vs Censored），为 `Source_Data_Fig5.csv` 补全 `5a_sust5s_audit`，将 Fig. 5b 坐标改写为 `Unseeded hybrid` / `Common-prefix hybrid` / `State-restore diff. (pp)`。
- **核验证据与结果**：[`supplementary_information_v16.pdf`](../../paper/supplementary_information_v16.pdf) 第 23 页实嵌矢量世界地图（**`drawings=484`**，零占位符）；`test_07`、`test_08`、`test_09` 全部通过；`Source_Data` 校验 `103` 系列 / `2,303` 行 / `4,322` 数值格 + `759` 文本标签 = `5,081` 项零误差。

### 2.08 `H08`：引入最邻近干道回溢/过饱和实证文献与双轴书目核验表

- **审阅基线 (`v15.0`) 问题**：导言第 1 段仍引用与干道信号控制机制关联较弱的广义城市尺度类比文献（`wang2024_nc`, `fang2026_nc`），却缺少最邻近干道信号回溢/过饱和检测与队列识别实证文献；且书目核验档案未严格区分“文献核验层级”与“论点支撑状态”。
- **修改依据与科学理由**：与最直接前人工作对话（动脉队列回溢检测与过饱和状态识别）才能让交通领域审稿人立即看清本稿在“定价不限流探测代价”上的增量贡献。
- **本轮具体推进与修改**：
  1. 通过官方出版页面核验并正式引入 **`Geroliminis & Skabardonis (2011)`**（*IEEE Trans. Intell. Transp. Syst.* 12:1107–1115，DOI `10.1109/TITS.2011.2141991`）与 **`Wu, Liu & Gettman (2010)`**（*Transp. Res. Part C* 18:626–638，DOI `10.1016/j.trc.2010.01.003`），替换导言中的 `wang2024_nc`、`fang2026_nc`，维持 **`62/62`** 顺排。
  2. 在 [`build_v16_bibliography_and_archive.py`](../../scripts/paper_v16/build_v16_bibliography_and_archive.py) 与 [`v16_bibliography_verification_archive.md`](v16_bibliography_verification_archive.md) 中严格分列 `verification_tier` 与 `claim_support_status` 两个独立统计轴。
- **核验证据与结果**：`test_10` 与 `verify_v16` 校验 `62/62` 顺排及三篇最邻近新增文献（含 `v15` 引入的 `Lei & Candès 2021`）全部在位。

### 2.09 `H09`：贯彻四项写作与去防御标准、清零内部词与外迁工程验证日志

- **审阅基线 (`v15.0`) 问题**：正文 Results 中仍夹杂若干序列化重放计数、舍入容差日志以及纯数字/策略名的代码反引号，影响主线阅读流畅度。
- **修改依据与科学理由**：遵循四项写作纪律——(1) 清除内部/工程黑话；(2) 删除非推进论证的过度防御；(3) 结论先行、原因紧随、条件精确；(4) 只回应前人文献真实争议——使主文呈现紧凑的 *Nature Cities* 机制叙事。
- **本轮具体推进与修改**：将序列化重载与 5,400 s 重放计数、4 位小数容差细节移入 Methods 与 SI Table S13/S16；清除正文、SI 与词典中残余的 `Legacy hybrid`、`strict zero-fallback XML`、纯数字/臂名反引号（改为规范数学模式或正文文本）；同步精控主文字数至 `Abstract = 148 w (<= 150)`、`MainProse = 3,485 w (<= 3,500)`、`Methods = 1,318 w (<= 3,000)`。
- **核验证据与结果**：`verify_v16` 全部禁用词/回归词零命中；双 PDF 零右溢、零稀疏内页。

### 2.10 `H10`：新增 10 项永久合同测试（累计 `71/71`）与 `v16` 有界一致性核验器

- **本轮具体推进与修改**：新增 [`tests/test_v16_scientific_contracts.py`](../../tests/test_v16_scientific_contracts.py)（`10/10`，覆盖 `H01–H09` 全部定量合同）与 [`scripts/paper_v16/verify_v16_scientific_integrity.py`](../../scripts/paper_v16/verify_v16_scientific_integrity.py)。
- **核验证据与结果**：`pytest v10..v16` **`71/71` 全过**，`verify_v16_scientific_integrity.py` **`TOTAL_ERRORS=0`**。

### 2.11 `H11`：独立只读盲读复核验收（Astra §9 第 2 步）与 12 项微调闭环

- **修改依据与科学理由**：Astra 在 §9 第 2 步明确提出验收标准：“请一位未参与制图的人，仅凭拟投稿材料复述核心发现并重建 Fig. 6 的三个关键对比”。
- **本轮具体推进与修改**：启动隔离只读子代理（conversation `d923c951-e163-4b01-894d-09d9930eb73f`），仅授权查阅拟投稿的 5 份文件（`manuscript_v16_nature_cities.pdf`、`supplementary_information_v16.pdf`、`Source_Data_Fig5.csv`、`Source_Data_Fig6.csv`、`Source_Data_Dictionary.csv`）。结果 **Checks 1–5 全部通过**，并在 bonus Check 6 中查出 12 项细微排版与一致性瑕疵，随后已全部即时修完并复验（详见第七章）。

### 2.12 `H12`：补齐离线全依赖清单与端到端确定性前后复现验证

- **审阅基线 (`v15.0`) 问题**：Astra §6 指出 `v15_sha256_receipts.json` 遗漏离线制图与书目构建实际读取的 Natural Earth 110-m 陆地底图与历史书目 JSON。
- **本轮具体推进与修改**：在 [`export_v16_manifests_and_receipts.py`](../../scripts/paper_v16/export_v16_manifests_and_receipts.py) 中显式纳管 `artifacts/local_data/global_osm_v9/ne_110m_land.geojson`、`paper/v14_verified_bibliography.json`、`paper/v15_verified_bibliography.json`、Astra `v15` 审阅 MD/PDF 与本溯源总报（合计 **`109` 文件，`missing=0`**）；去除 `compute_v16_unrounded_s15_audit.py` 墙钟时间戳以确保离线重跑 100% 字节确定性。
- **核验证据与结果**：端到端离线前后重跑回执（[`v16_reproduction_verification_receipt.json`](../../artifacts/remote_evidence/v16_closure_20261210/manifests/v16_reproduction_verification_receipt.json)）确认 **`16/16` 文本/CSV/JSON 字节全等、`7/7` PNG 字节全等、`2/2` PDF 提取文本与页数全等**。

---

## 三、补充材料 `Algorithm S1` / `Algorithm S2` 纯数学符号与标准 `algorithm2e` 伪代码升级

响应用户专项要求，将原 SI Note 2 中两段等宽 ASCII 代码块（`<=`, `>=`, `->`, `len()`, `y_chain_25m`, `a_y <- clip(...)`）彻底重构为**纯数学符号 + 标准学术伪代码排版**：

- **LaTeX 排版实现**（[`build_nature_v16_pdfs.py`](../../scripts/paper_v16/build_nature_v16_pdfs.py)）：
  - 在 SI 导言区加载 `\usepackage[ruled,lined,linesnumbered]{algorithm2e}`，配置顶/中/底三横线、粗体标题（**Algorithm S1:** / **Algorithm S2:**）、**Input:** / **Output:**、无行号等宽阶段注释（`// Stage 1:`、`// Stage 2:`、`// Stage 3:`）、左侧粗体小号行号及连接 `for`/`if`–`end` 的竖向缩进线。
  - **Algorithm S1**（[`supplementary_information_v16.pdf`](../../paper/supplementary_information_v16.pdf) 第 4 页，紧接 Table S2，共 25 行）：以 $\mathcal{E}_{\mathrm{crit}}, \mathcal{E}_{\mathrm{int}}, \mathcal{G}_{\mathrm{conn}}, \mathcal{P}_{\mathrm{thr}}, v_{\mathrm{thr}}, \delta_{\mathrm{end}}, \delta_{\mathrm{gap}}, d_f(v), d_r(v), d_{\mathrm{tail}}, \mathrm{ChainHit}(\cdot), \mathbf{1}[\cdot]$ 严格表达单下游首车起链、外段混池、合法贯通车道与含路口内链算子，并经视觉排查修正了第 18 行 `\;` 误拆行问题，使第 18 行单行整洁呈现。
  - **Algorithm S2**（[`supplementary_information_v16.pdf`](../../paper/supplementary_information_v16.pdf) 第 5 页，共 30 行）：以 $\alpha, \gamma, q, \mathbf{s}^{(y)}, s^{(y)}_{(k)}, \lceil(n_y+1)(1-\alpha_y)\rceil, \mathcal{Q}_{\mathrm{fb}}, \hat{C}_i, I_{\mathrm{alert},i}, A_i, w_i, Y_i(\mathcal{H}_i, 0; \pi_0), Y_i(\mathcal{H}_i, 0; \pi_{>i})$ 清晰拆分分位数算子、在线延迟反馈与单点探测、以及全事件同前缀反事实重放三阶段。
- **Markdown 同步**（[`build_si_v16.py`](../../scripts/paper_v16/build_si_v16.py) / [`supplementary_information_v16.md`](../../paper/supplementary_information_v16.md)）：以同源数学符号结构化伪代码替换旧 ASCII 代码块，并断言 `.tex` 与 `.pdf` 零 `ALGO_BLOCK` / `ALGOBLOCKTOKEN` 泄漏。

---

## 四、`v15.0`（`063dc69`）vs `v16.0` 全维度前后对比表

| 对比维度 | `v15.0` 基线（`063dc69`） | **`v16.0` 终稿（本轮）** | 实质提升与依据 |
| :--- | :--- | :--- | :--- |
| 新增 HPC/SUMO 仿真数 | 25 成功（600 基线重放） | **`0`（零新仿真）** | 严格遵循 Astra §9 定点收口策略 |
| Lean 4 形式化定理数 | `28/28`（零警告） | **`29/29`（零警告零 `sorry`）** | 新增第 29 条联合充要条件 $\Phi<1 \land \Psi>1$ 及 `50 m < 200 m` 反例 |
| 合同回归单测 (`pytest`) | `61/61` | **`71/71`** | 新增 `test_v16_scientific_contracts.py` 10 项永久合同 |
| 参考文献顺排与最邻近衔接 | `62/62`（含无关广义城市类比） | **`62/62`（替换 2 篇最邻近干道回溢/过饱和实证文献）** | 引入 `Geroliminis & Skabardonis (2011)`、`Wu, Liu & Gettman (2010)` 并双轴计数 |
| 主文规模与版面 | 15 pp (`769,856 B`), Abstract `146 w`, MainProse `3,488 w`, Methods `1,053 w` | **15 pp (`772,004 B`), Abstract `148 w`, MainProse `3,485 w`, Methods `1,318 w`, `0` 右溢 `0` 稀疏页** | 正文工程日志移入 Methods/SI；第 1 页严格分城归属 |
| 补充材料规模与 Fig. S1 | 21 pp (`280,998 B`)；**p.20 漏图印出 `SIFIG:` 占位符 (`drawings=4`)**；`Table S17a` 5.9 pt 挤压 | **25 pp (`460,184 B`)；p.23 矢量地图实嵌 (`drawings=484`, 零占位符)；`Table S17a-1..3` 分城清晰排布；`Table S5` 列宽优化；`0` 右溢 `0` 稀疏页** | 彻底修复投稿级硬伤并大幅提升 SI 可读性 |
| SI Algorithm S1 & S2 排版 | 等宽 ASCII ````text` 代码块 | **纯数学符号 + 标准 `algorithm2e`（`ruled, lined, linesnumbered`）伪代码（pp. 4–5）** | 与顶级期刊伪代码规范完全一致，零代码黑话 |
| Source Data 规模与配对重建 | `97` 系列 / `2,286` 行 / `5,037` 项（缺失 Fig. 6 配对与 Fig. 5 5-s 行） | **`103` 系列 / `2,303` 行 / `4,322` 数值格 + `759` 文本标签 = `5,081` 项（含完整配对行）** | 独立读者仅凭 CSV 即可重建 `60→59`、`+8.35`、`+5.73`、`+3.03` |
| `Table S15` 数值精确度 | 正文 `P > 0.75` 误写；SLC 20% 固定 $\pi_0$ 二次舍入分歧；BCN 未示有效历史分母；`66.5%` 尾差 | **Farey(16) `18/18` 精确还原：SLC 0% `0.3750, 0.7695, 0.9697`；SLC 20% `+5.6 [+0.2, +11.0]` / `+5.60 [+0.19, +11.02]`；BCN `2/20`, `3/20`；`101/152 = 66.4%`** | 彻底消除舍入分歧与分母歧义 |
| 现场口径与同口径敏感性 | 奥斯汀误写旅行时间降；SLC 5-s 混写 `61→59`；SI 残存 `900-s blockages` | **奥斯汀 15-min 平均速度降（$\ge 5$ mph）；SLC 混池 `61→61` / 贯通 `60→59`，Paris `199→194`；不重叠阻塞 + 重叠 1,200 s 观察窗 + 19-min 发布后窗** | 100% 与源码及实证定义一一对应 |
| 独立盲读验收与依赖存证 | 未做独立盲读；`104` 文件清单漏底图与旧书目 | **独立只读盲读 5/5 通过 + 12 项微调复验；`109` 文件全依赖 SHA-256 (`missing=0`)；`16/16 + 7/7 + 2/2` 离线全等复现** | 闭环 Astra §9 投稿前验收门槛 |
| 既有 `v10–v15` 历史保全 | 零改动 | **零改动（`0` 文件修改）** | 保持完整演化可追溯链 |

---

## 五、文献核验双轴台账与最邻近领域衔接摘要

完整 62 篇逐条记录归档于 [`v16_bibliography_verification_archive.md`](v16_bibliography_verification_archive.md) 与 [`v16_verified_bibliography.json`](../../paper/v16_verified_bibliography.json)。本轮严格将**文献核验层级 (`verification_tier`)**与**论点支撑状态 (`claim_support_status`)**分轴统计，绝不混淆：

- **新增最邻近干道实证文献（官方出版页核验）**：
  1. `Geroliminis, N. & Skabardonis, A. (2011)` *IEEE Trans. Intell. Transp. Syst.* **12**, 1107–1115（`10.1109/TITS.2011.2141991`）：城市干道队列回溢识别与排队传播实证。
  2. `Wu, X., Liu, H. X. & Gettman, D. (2010)` *Transp. Res. Part C* **18**, 626–638（`10.1016/j.trc.2010.01.003`）：高分辨率信号日志识别过饱和与回溢状态。
- **退役无关广义类比文献**：移除导言中与干道信号闭环无关的 `wang2024_nc`、`fang2026_nc`（对标评述仅保留在内部审阅与溯源报告中），全稿维持 `62/62` 顺排无缺口。

---

## 六、形式化证明（Lean 4 `29/29`）与合同单测（`pytest 71/71`）边界摘要

- **Lean 4 形式化证明（[`formal_proofs/CascadeWaveTheorems.lean`](../../formal_proofs/CascadeWaveTheorems.lean)，`29/29`）**：
  - 既有 28 条命题保持不变，新增第 29 条 `theorem_1e_strict_post_reopening_arrival_iff_and_counterexample`，在无公理扩展、无 `sorry` 下机器验证：清障后正持续时间到达的清分母充要条件 $(x_0 + s\Delta < L \land L(w-s) < w(x_0+s\Delta)) \iff (\Phi < 1 \land \Psi > 1)$，以及具体反例 $(0, 200, 1, 5, 40)$ 满足 $\Phi = 0.2 < 1$ 却给出 $x^* = 50 < 200$。
  - 明确声明：Lean 4 仅验证有限整数/有理代数恒等式与不等式，不证明连续偏微分方程熵解、随机车辆到达或真实路网控制稳定性。
- **永久合同测试套件（`71/71`）**：`test_v10` (8) + `test_v11` (14) + `test_v12` (9) + `test_v13` (10) + `test_v14` (10) + `test_v15` (10) + `test_v16` (10) = **`71/71`** 全通过。

---

## 七、独立只读盲读复核与 12 项微调闭环台账

严格按 Astra §9 第 2 步，指派隔离只读子代理（`d923c951-e163-4b01-894d-09d9930eb73f`）仅凭拟投稿 5 份文件独立复核：

- **Checks 1–5 全部通过**：
  1. 仅凭主文第 1 页完整复述分城核心发现（三城筛查/巴黎停测、巴塞罗那探测代价与双基准横街对比、盐湖城三目标负覆盖不足）。
  2. 核对 SI Note 1 联合充要条件 $\Phi < 1 \land \Psi > 1$、Proposition 29 与 `50 m < 200 m` 反例。
  3. 仅凭 `Source_Data_Fig5.csv` 与 `Source_Data_Fig6.csv` 独立重建 `60→59`（SLC 贯通）、`199→194`（巴黎）、`+8.35 [+2.87, +13.83]`、`+5.73 [+0.79, +10.66]`、`+3.03 [-2.40, +8.46]`（显式确认为 `spans_zero=True`）。
  4. 核实奥斯汀平均速度降、加州 “higher” 分位与事后筛入分离、巴塞罗那 6 阴性不排序与 `Table S15` 精确未舍入数值。
  5. 确认 SI PDF 矢量 Fig. S1 地图可见、5 项核心标签完整且 `Table S17a` 分三子表可读。
- **Bonus Check 6 捕获的 12 项微瑕（全部已于最终版即时修复并二次视觉复验）**：
  1. `Table S15` 单元格 `SLC 20% | Aug. ACI (cens.) | \bar{0}`：`101/152 = 66.4474%` 由二次舍入 `66.5%` 修正为精确 **`66.4%`**（与 Fig. 5c `-1.5` 严丝合缝）。
  2. `Fig. 5a` 示意图红色双箭头下移至 `y=1.38`、`(cuts chain)` 上移至 `y=2.02`，彻底消除线条压字。
  3. `Table S5` 调整 `tabularx` 列宽使 `PPV* (%)` 右对齐、`Quad.` 左对齐并加入空格 `Quad. (++ / +− / −+ / −−)`，彻底消除 `Quad.` 与 `Cond. 95% int.` 碰触。
  4. `Source_Data_Dictionary.csv` 与 `Fig. 1b`/`Fig. 4c` 图注对齐：显式标明 `0.5-s display of 0.1-s Peachtree trajectory` 及 `0%-bypass slice (400 runs shown) of n = 800`。
  5. 主文统一首现定义：临界密度 $k_c$、$w > s > 0$、Spearman 秩相关 $\rho$（峰值队列延伸长度与峰值关键路段占有率）、`Paris*` 星号含义、以及 `402.1 m` / `151.1 m` 路段长度精度统一。
  6. 主文 `5 tied positive pairs` 改为更精确的 `5 positive pairs with ties`。
  7. 主文与 SI 全部统一弯引号 `“higher”`，清除纯数字与策略名周围的多余反引号。
  8. `Table 2` 标题增补单位说明（班次为 veh-h/shift、静态回放为 veh-h/event，标注 `%` 者除外）。
  9. `Table S12` 补录巴塞罗那开发期直接配对对比行（`+13.11 [-4.60, +30.82]` veh-h/shift, $P = 0.1562$）。
  10. `Table S13` 修复 `.replace("SUMO sumo", "SUMO")` 重复词；`Table S14` 明确 `7 arms = 6 active tabulated + fixed-timing baseline`。
  11. `Table S17b` 标题增补 `(two-sided Wilcoxon signed-rank P)`；`Note 7` 修正 `Table S7 → Table S7a`。
  12. `Supplementary Fig. S1b` 图注明示展示的是 20 城代表子集（全 40 城列于 `Table S19`）。

---

## 八、与三篇已发表 *Nature Cities* 论文的客观四维对标及诚实边界

沿用固定四列标尺（编辑判断，非录用概率）：

| 论文 / 版本 | 重要性与深度 | 创新与贡献 | 可读性 | 期刊匹配度 | 均分 | 客观定位与剩余差距 |
| :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| Arora et al. (*Nat. Cities*, 2026) 十城导航干预 | 9.0 | 9.0 | 8.5 | 9.0 | **8.88** | 十城真实导航交替田野试验，现场控制因果强度不可仅靠离线改稿替代 |
| Wang et al. (*Nat. Cities*, 2024) 全球城市地理 | 8.5 | 8.5 | 9.0 | 8.5 | **8.63** | 全球尺度多城实证广度与单一直观叙事优势明显 |
| Fang et al. (*Nat. Cities*, 2026) 306 城洪水级联 | 8.5 | 8.5 | 8.0 | 8.5 | **8.38** | 306 城统一尺度灾害级联压力测试框架 |
| 本稿 `v12.0`（Astra 独立评审） | 8.0 | 7.5 | 6.5 | 8.0 | 7.50 | — |
| 本稿 `v13.0`（Astra 独立评审） | 8.5 | 7.5 | 7.0 | 8.0 | 7.75 | — |
| 本稿 `v14.0`（Astra 独立评审） | 8.5 | 8.0 | 7.5 | 8.0 | 8.00 | — |
| 本稿 `v15.0`（Astra 独立评审） | 8.5 | 8.0 | 8.0 | 8.0 | 8.13 | 受限于 SI 物理错漏、Fig. S1 占位符、时钟/归属及 Source Data 缺口 |
| **本稿 `v16.0`（内部客观自评）** | **8.5** | **8.0–8.25** | **8.25–8.5** | **8.0–8.25** | **8.25–8.38** | 全部硬伤、交付物漏洞、最邻近文献衔接、盲读微瑕与 `algorithm2e` 伪代码均已闭环；**如实不宣称全面领先三篇已发表基准** |

---

## 九、离线一键复现路径、全依赖存证与作者侧待办

1. **端到端离线复现命令（零新仿真）**：
   ```powershell
   python scripts/paper_v16/compute_v16_unrounded_s15_audit.py
   python scripts/paper_v16/build_v16_bibliography_and_archive.py
   python scripts/paper_v16/generate_nature_v16_figures.py
   python scripts/paper_v16/build_si_v16.py
   python scripts/paper_v16/build_manuscript_v16.py
   python scripts/paper_v16/build_nature_v16_pdfs.py
   python scripts/paper_v16/verify_v16_scientific_integrity.py
   ```
2. **实时前后复现对比回执**（[`v16_reproduction_verification_receipt.json`](../../artifacts/remote_evidence/v16_closure_20261210/manifests/v16_reproduction_verification_receipt.json)）：
   - 文本 / CSV / JSON 产物：**`16/16` 字节全等**；
   - 图件 PNG 产物：**`7/7` 字节全等**；
   - 主文与 SI PDF 提取全文与页数：**`2/2` 全等**（主文 `15 pp`，SI `25 pp`，`all_identical = true`）。
3. **全依赖 SHA-256 存证清单**（[`v16_sha256_receipts.json`](../../artifacts/remote_evidence/v16_closure_20261210/manifests/v16_sha256_receipts.json)）：纳管 **`109` 项文件（`missing=0`）**，覆盖 `v8..v16` 全部冻结证据 JSON、3 条真实 OSM `.net.xml` 路网、Natural Earth `ne_110m_land.geojson` 底图、NGSIM/40 城上游原始数据指纹、全部 `v8..v16` 工作器与构建脚本、`v14/v15/v16` 书目体系、Lean 4 `29/29` 源码、7 套单测（`71/71`）、Astra `v15` 审阅 MD/PDF、本溯源总报、主文/SI `.md/.tex/.pdf`、全部 7 组图件与 Source Data 及复现回执。
4. **投稿门户上线前仅余作者侧人工签署项**：作者姓名、机构单位、通讯作者邮箱、CRediT 贡献声明、基金资助编号、公开代码仓库/审稿只读访问链接与开源许可证、以及按 *Nature Cities* 政策填写的 AI 辅助工具使用声明。
