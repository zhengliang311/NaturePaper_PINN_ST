# Paper 1 `b9a0acd`（`v22.0`）→ `v23.0` 完整推进、修改、动作前可观测性核查与前后复现对比可追溯报告（2026-12-18 归档）

- **报告生成时间**：`2026-12-18 19:25:00 +0800`
- **审阅基线版本（`v22.0` 本地锚点）**：
  - **`b9a0acd`**（`b9a0acd33c730b180c0ef37e7451b4e42af07d80`，`2026-12-17 09:15:42 +0800`，`feat(paper1-v22.0): zero-new-sim pre-submission closure (P01-P12, exact unrounded Wilcoxon/Holm P-values & S391 fix, 1s primary vs 5s sensitivity & pre-actuation (t0+60,t0+70] hits + prod counterexamples, CA same-info 2x2 conformal static vs delayed & NGSIM 10s PPV, descriptive slot-4 paired +0.64 [-0.12,+1.40] & missing-not-zero null, dynamic 69-task Paris manifest 800=240+560, strict Table 1 A-B column, zero-collision Fig3c & reordered Fig6 >=6.10pt, 50/50 refs 38 DOI+12 URL incl. Wen 2025 & Yang 2026 zero Axis A/B conflict, blind audit PASS 8/8, Lean 29/29, pytest 131/131, offline 15/15+7/7+2/2 receipt, TOTAL_ERRORS=0)`）
  - 分支：`codex/v2.2-t1-integrated-v8`（**严格本地 commit，从未执行 `git push`**）
- **触发独立审阅来源**：GPT-6.3 Astra 对 `b9a0acd` 的 20 节独立系统评审与定向修订方案（Markdown：[`paper1_v22_independent_review_and_revision_plan_20261217.md`](paper1_v22_independent_review_and_revision_plan_20261217.md)，`sha256:dbb38f7537c304fe`，`41,511 B`；20 页 PDF：[`paper1_v22_independent_review_and_revision_plan_20261217.pdf`](../../output/pdf/paper1_v22_independent_review_and_revision_plan_20261217.pdf)，`sha256:03b5ef872a014124`，`782,825 B`；四维评分 **`8.5 / 8.5 / 8.0 / 8.0 = 8.25/10`**；总体裁定：“保留主发现，做一次实质性定向修订再投；不建议立即扩大仿真规模，当前最值得提升的不是实验数量，而是机制发现的深度和可操作性。”）
- **本轮执行方案**：[`first_paper_v23_targeted_pre_submission_revision_plan_2026-12-17.md`](../first_paper_v23_targeted_pre_submission_revision_plan_2026-12-17.md)（`sha256:31319a0dd0a1a2dd`，`9,665 B`，完整闭环 **`Q01–Q12`**；**全程零新增 SUMO 仿真**；在 `scheduleurm-gpu1` 实测执行确定性统计重算，其余核查均基于既有 `v8..v22` 冻结证据档案与本地 69 条 `scheduleurm` 队列历史；校内 HPC `202.197.46.16` 离线状态及不拼造未归档逐次交集的边界在文稿与审计 JSON 中透明披露）
- **历史保全声明**：经 `git diff --name-only b9a0acd` 与复跑 [`verify_v22_scientific_integrity.py`](../../scripts/paper_v22/verify_v22_scientific_integrity.py) 核实，全部既有 `v10–v22` 主文、SI、图件、Source Data、脚本与历史方案**零改动原样保留**，`v22.0` 仍保持 **`TOTAL_ERRORS=0`**。
- **有界核验门禁与独立冷盲审范围声明**：[`verify_v23_scientific_integrity.py`](../../scripts/paper_v23/verify_v23_scientific_integrity.py) 返回 **`TOTAL_ERRORS=0`** 仅代表脚本内置的有界内部技术一致性断言全部通过（Lean 4 `29/29` 有限代数恒等式零告警/零 `sorry`/零自定义公理、pytest `141/141` [`v10..v23` 全套，含直接导入运行真实生产函数的实测单测]、Title/Abstract/MainProse 双口径字数与格式上限、`50/50` 顺排参考文献 [`38` DOI + `12` 官方非 DOI URL，零 Axis A/B 矛盾]、禁用行话与回归正则、`5,890` 项 Source Data 逐点校验、`Fig1/3/5/6` PyMuPDF 零文字框重叠、`Fig6` 嵌入 PDF 非下标字号 `>= 6.10 pt`、SI 首页问题索引与第 33 页实嵌矢量 Fig. S1 `drawings=484`、零 `P < 10^{-16}`、零作业日志泄露、双 PDF 零右溢且零稀疏内页），并叠加独立只读冷盲审子代理（`c0fc458f-269c-442b-88c9-f77a1c3084c1`）首轮拦截 4 项阻断缺陷及 4 项细节打磨并经全部闭环后冷复验裁定 **`PASS (8/8)`**；**不等同于外部独立同行评审、50 篇文献逐句全文核验，或真实城市走廊现场控制闭环验证**。

---

## 一、总览与推进动因：`b9a0acd`（`v22.0`）→ `v23.0`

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
| **`b9a0acd`** | **`2026-12-17 09:15:42`** | **v22.0 零新仿真精准定稿（本轮基线）** | `P01–P12`、5 处精确未舍入 Wilcoxon/Holm $P$ 值与 `S391` 修复、1 s 主端点 vs 5 s 敏感性与动作前 `(t_0+60, t_0+70]` 命中披露、加州同信息 2×2 共形对照与 NGSIM 10-s PPV、末槽配对检验 `+0.64 [-0.12, +1.40]` 与缺失不误零、`Wen 2025 / Yang 2026`、`131/131` 单测、`5,808` 项 Source Data |
| **本轮 `v23.0` 本地提交** | **`2026-12-18`** | **v23.0 零新仿真机制深化与全口径定稿** | 闭环 Astra `v22` 全部 20 节审阅意见（**`Q01–Q12`**）+ 独立冷盲审两轮复验（**`PASS 8/8`**）：题名/摘要/首屏 `Fig. 1a` 时间线与 `Fig. 5b` 正面区分**动作前可观测性（`37/44` 探测、`176/208 = 84.6%` 单阳性报警 vs 盐湖城 `18.4% / 27.6%`，留存至多 7 次未决）**与**撤控探测延误（`+13.96`，窗后出发批次 `+7.00 [+1.86, +12.15]` / `+9.86`）**；清除 `ref_p` 依赖 Wilcoxon 分支；精确核定巴黎 69 条区间重叠（**`16 早于首启 / 20 批间空档 / 5 执行重叠`**）并从 SI 正文剥离作业日志；拆分加州双窗（`[t_0, t_0+2\Delta)` 命中 vs `t_c+\max(60\text{m},\Delta)` 有效性）、静态秩 `92` vs 延迟秩 `91` 分位规则及唯一反推的明确 `{1}` 报警召回率（**`40.22% [502/1,248]` vs `36.94% [461/1,248]`**）；撤回对 `Yang 2026` 的保证破坏过强推断、规范 `Table 1` 迁出事后不保持、收紧盐湖城开发班次跨零范围与 `coincided with`、修复 NGSIM 10-s 100 帧箱定义/UDOT/巴黎/奥斯汀/`Natural Earth 1:110 million`/SI 首页目录与 `[727, 755)`；`50/50` 文献（`38 DOI + 12 URL`）引入 **`van Geloven et al. (2020)`**；Lean `29/29`、生产函数实测 `pytest 141/141`、`5,890` 项 Source Data、`Fig1/3/5/6` 零重叠、`Fig6 >= 6.10 pt`、双口径正文 `<= 3,500` 词、离线重算 `15/15 + 7/7 + 2/2`、`TOTAL_ERRORS=0` |

### 1.2 推进动因与逐项源码/数据核实（为什么 `v22` 之后做这一轮深度定向定稿？）

GPT-6.3 Astra 对 `b9a0acd`（`v22.0`）的 20 节独立评审认为 `v22` 确有真实可信的科学进步（未发现足以认定故意造假或蓄意作弊的证据），并指出了决定投稿成败的 **1 个核心机制洞察 + 6 组代码/统计/叙事错配**，经逐行核对原始生产代码与归档数据后 **100% 证实**：

1. **核心机制突破与叙事错配：动作前命中高达 `37/44`（单阳性报警 `176/208 = 84.6%`）（Astra §06–07, §16）**：在巴塞罗那连续班次中，44 次实际探测里有 **37 次**在最早限流使能（$t_0+70\text{ s}$）前的 `(t_0+60, t_0+70]` 间隙内就已满足单调 1 s 队列阈值，在两条保留既往历史的世界里 $Y=1$ 已被提前锁定，最多仅剩 **7 次**未决探测。若题名和摘要仍将其写成“从不限流队列中学习的代价”，审稿人会立即反问“究竟买到了什么新信息”。把“标签何时已可观测”与“撤控协议让谁何时承担延误”分开，既修补了论证软肋，又显著深化了机制贡献。
2. **统计脚本依据历史 `ref_p` 选算法 & 巴黎 69 条取消时间笼统归类（Astra §14）**：`extract_v22_zero_sim_audits.py` 存在根据旧 8 位 $P$ 值选择 `auto` 还是 `approx` 的分支，不能充当独立事前统计推断规则；`export_v22_paris_69_task_manifest.py` 仅检查了 `cancelled_finished_min < done_finished_max`，就把 41 条未启动取消笼统写成“全部在执行中取消”，而逐区间核对全部 28 条已启动（`16 done + 12 failed`）时间窗后，真实构成是 **`16` 早于首启 + `20` 批间空档 + `5` 执行重叠**；且 SI `S814` 残留了作业时间戳与重试日志。
3. **加州双窗、秩 92 vs 秩 91 分位差异及明确报警召回率缺口（Astra §10–11）**：生产代码 `run_v8_r2_ca_stopping_time_and_sharp_bounds.py` 实际把传播命中限制在 `[t_0, t_0+2\Delta)`，而 $\ge 75\%$ 有效性检查延伸至 `t_c + max(60 min, \Delta)`；静态分层（秩 `92`）与延迟 ACI（秩 `91`）在 $n=100, \alpha=0.10$ 下有限样本分位规则不同，不可用 `matched by` 暗示等效；此外，运营者最关心的**明确 `{1}` 报警召回率**按归档 4 位比率与精确分母唯一反推仅为 **`40.22%`（`502/1,248`）** 与 **`36.94%`（`461/1,248`）**（其余 `619` 与 `657` 阳性落在 `{0,1}` 弃权集），必须在 `Fig. 3c` 与 `Table S2c` 中与集合覆盖并列呈现。
4. **若干跨处科学表述越界与底层实现错配（Astra §08–09, §11–13, §15, §17）**：包括 `M65` 过度断言“状态延续破坏 `Yang et al. (2026)` 半带状共形保证”；`Table 1` 把事后不保持（`-0.73%`）放在选择性方案列；`M63` 将盐湖城开发班次跨零扩大到全部行（实际 `4/10` 排除零）；`M78` 用 `causing` 单因归结盐湖城 20% `-180.86`；`M43` AUROC 归因主语有误；`M143` 将 **`Natural Earth 1:110 million`** 误写为 `110-m`；`M131` 出现 `evaluation evaluated` 笔误且前缀相同声明未限定于两历史保留世界；UDOT 右开端点、NGSIM 10-s 100 帧箱定义、巴黎/奥斯汀边界、SI `[727, 755)` 保持期与首页问题索引目录均需逐项精准对齐。
5. **独立只读冷盲审（`c0fc458f-269c-442b-88c9-f77a1c3084c1`）首轮精准拦截**：首版 `v23` 通过内部门禁后，冷盲审进一步揪出 4 项阻断级问题（SI 中 NGSIM 25 帧主体误写成“每车累计 25 帧”、`Source_Data_Fig1.csv` 滞留 `1b_trace..1d` 子图键、`Source_Data_Dictionary.csv` 中 Fig. 5 滞留 `5b/5c`、SI 滞留 `Fig. 1b` 与 `1b_lankershim_summary`）及 4 项细节打磨（`test_v23` 注释函数名、`Discussion` 措辞、Table S13 槽位统一 1 起始、`FigS1` `New York` 标签避让），全部闭环后冷复验通过 **`PASS (8/8)`**。

---

## 二、`Q01–Q12` 逐项推进记录、具体修改、科学依据与核验证据

### 2.01 `Q01`：零 `ref_p` 分支确定性 Wilcoxon 规则、加州明确报警召回率、Stage-2 动作前表、窗后出发批次 CI 与末槽双分子

- **基线（`v22.0`）问题**：`extract_v22_zero_sim_audits.py` 存在根据旧 8 位 $P$ 值选择检验实现的分支；加州缺少明确 `{1}` 报警召回率反推；缺少 Stage-2 单阳性报警动作前命中总表、巴塞罗那 20 历史窗后出发批次置信区间与末槽 4 双分子。
- **修改依据与科学理由**：统计检验方法必须由样本量、去零有效例数与并列状态事前唯一确定，严禁由历史结果反选算法；同时把“集合覆盖率”与“可执行明确报警召回率”、“窗后总增耗”与“窗后出发人群承担额”、“窗后 $>0$”与“窗后 $>$ 窗内”拆清，才能让审稿人与城市交通管理者一眼读懂真实证据强度。
- **本轮具体修改**：
  1. 编写 [`scripts/paper_v23/extract_v23_zero_sim_audits.py`](../../scripts/paper_v23/extract_v23_zero_sim_audits.py)，实现单一事前确定性函数 `wilcoxon_deterministic`（去零 $|d_i| > 10^{-12}$，当且仅当 $n_{\mathrm{eff}} \le 50$ 且 $|d_i|$ 无并列时用 `method="exact"`，否则 `method="approx"`），输出 [`v23_deterministic_audit.json`](../../artifacts/remote_evidence/v23_closure_20261217/v23_deterministic_audit.json)（`253,421 B`）。
  2. 在在线节点 `scheduleurm-gpu1` 实测重算巴黎 `p10b` 全部 4 组配对差异（`n_eff=100`, `has_ties=False`, `asymptotic_normal`, `W=643/1635/586/1592`, 未舍入 $P = 9.7403\times 10^{-11} / 2.2126\times 10^{-3} / 2.6124\times 10^{-11} / 1.3368\times 10^{-3}$）；透明披露校内 HPC `202.197.46.16` 离线期间承继 `Table S9` 审计元数据的 provenance（冷盲审并经二进有理检验独立复核 `44/44` 格均符合确定性规则）。
  3. 唯一反推加州 2024-11 明确 `{1}` 报警召回率（静态分层 **`40.22%` [`502/1,248`; `619` 在 `{0,1}`]**，延迟分层 **`36.94%` [`461/1,248`; `657` 在 `{0,1}`]**，静态不分层 `0.08% [1/1,248; 14]`，延迟不分层 `0.00% [0/1,248; 160]`），全部标明“由归档 4 位比率及精确分母唯一反推”。
  4. 导出 Stage-2 动作前单阳性报警表（巴塞罗那 **`176/208 = 84.6%`** [`37/44` 探测、`139/164` 动作、`<= 7` 未决]；盐湖城 0% **`32/174 = 18.4%`** [`7/33`]；20% **`43/156 = 27.6%`** [`8/26`]）、巴塞罗那 20 历史窗后出发批次 CI **`+7.0027 [+1.8600, +12.1453]`** 车·时/班（精确 `P_W = 0.0053`，占窗后 `71.0%`、单探测 `61.6%`、全策略 `50.2%`），以及末槽 4 双分子（**`8/12` 窗后 $>0$、`7/12` 窗后 $>$ 窗内**；配对差 `+0.6378 [-0.1204, +1.3961]`, `P_W = 0.1602`）。
- **核验证据**：[`test_v23_scientific_contracts.py`](../../tests/test_v23_scientific_contracts.py) `test_02, test_03, test_04, test_06`（含 `inspect.getsource` 校验零 `ref_p` 分支）及冷盲审 Check 1, 2, 3, 5 `PASS`。

### 2.02 `Q02`：巴黎 69 条派发精确区间重叠分类（`16/20/5`）与 SI 作业日志剥离

- **基线（`v22.0`）问题**：41 条未启动取消任务被笼统概括为“全部在活跃执行期间取消”；`12 failed@gpu2` 易被误读为“最早一批尝试”；SI `S814` 保留了操作时间戳与重试描述。
- **修改依据与科学理由**：早于最终完成不等于与运行重叠，必须对照全部 28 条已启动任务（`16 done + 12 failed`）的 `[started_at, finished_at]` 实测区间精确归类；投稿版 SI 正文应聚焦科学实验组成，把作业调度日志留存于机器可读清单。
- **本轮具体修改**：
  1. 编写 [`scripts/paper_v23/export_v23_paris_69_task_manifest.py`](../../scripts/paper_v23/export_v23_paris_69_task_manifest.py)，生成 [`v20_paris_fix_complete_69_task_manifest.json`](../../artifacts/remote_evidence/v23_closure_20261217/manifests/v20_paris_fix_complete_69_task_manifest.json)（`105,172 B`），精确核定 41 条未启动取消为：**`16` 条早于首启（`20:14:05 < 20:23:32`）、`20` 条批间空档（`20:48:47` [10] & `21:01:39` [10]）、`5` 条与运行重叠（`21:44:22`）**；明确 `12 failed@gpu2` 发生于 `21:10:39–21:33:24 CST`（后续 `p10b` 尝试，非最早一批）。
  2. 投稿版 `supplementary_information_v23.{md,tex,pdf}` Note 7 彻底清除具体作业时间戳、节点名、任务 ID 与重试叙述，仅保留实验组成（`800 = 240` 固定配时基准 + `560` 压力运行）。
- **核验证据**：`test_v23::test_05`（直接从原始 69 条时间戳独立复算 `(16, 20, 5)`）、`test_10` 及冷盲审 Check 2 `PASS`。

### 2.03 `Q03–Q06`：主文叙事重构、动作前单调性、加州双窗与秩 92/91、撤回过强推断及全口径对齐

- **本轮具体修改**（[`scripts/paper_v23/build_manuscript_v23.py`](../../scripts/paper_v23/build_manuscript_v23.py) → [`paper/manuscript_v23_nature_cities.md`](../../paper/manuscript_v23_nature_cities.md)）：
  1. **题名、摘要与引言**：题名定为 *Delayed traffic costs of probing for urban queue spillback*（`58` 字符）；摘要（`141` 词）直接给出场景、20% 探测率、`+13.96 [+6.42, +21.49]`、**`37/44` 在最早干预前已达队列阈值**、单探测先落关键横街、窗后出发人群占 `+7.00 / +9.86`、盐湖城不确定性及“区分标签可观测时刻与旅客延误承担时刻/地点”的核心管理启示；3 段引言（`214` 词）消除重复定义，将动作前到达引入第 2 段并回指 `Fig. 1a`，第 3 段清晰拆分巴黎静态回放与巴塞罗那/盐湖城动态连续班次。
  2. **Results §1–§6 与 Table 1**：
     - 全文同步 **`Fig. 1a–e`**（`1a` 四时钟总览时间线、`1b` 两波边界、`1c` NGSIM、`1d` UDOT、`1e` 五模型 RMSE）与 **`Fig. 5a–d`**（新增 `5b` 动作前命中分层）、**`Fig. 6a–d`**（`6a` 全策略两城对照、`6b` 单探测时间×方向分解与班次累计 $\Delta J(h)$）。
     - Results §2 改 `"Coarser municipal feeds show attenuation"` 为 `"The municipal archives exhibit distinct temporal structures"`，注明 `P = 0.74` 为未检出差异（非统计等效）及巴黎 62 日簇配对层检验；Results §3 纠正 AUROC 归因主语、删除 `matched by` 等效措辞、并列报告 `{1}` 明确报警召回率 `40.22% / 36.94%` 与 NGSIM 10-s（100 帧）双指标 $\ge 25$ 帧规则。
     - Results §5 正面阐述动作前单调性（`37/44`、至多 `7` 次未决、`176/208 = 84.6%` vs `18.4% / 27.6%`）；将盐湖城开发班次跨零限定于**两个旁路层的两种自适应臂**；撤回对 `Yang et al. (2026)` 的“状态延续破坏其保证”表述，改用准确界定与对照；引用 **`van Geloven et al. (2020)`**（仅借干预下预测目标框架）。
     - Results §6 首次提及 $I = +3.66$ 即标 `exploratory`，统一使用 `additional arterial delay`，区分单探测基线（删失向量）与实际 44 次探测（探测轨迹）、$J(h)$ 有限时域超额行程时间与瞬时队尾位置，增报窗后出发批次 CI `+7.00 [+1.86, +12.15]` 与末槽 4 双分子 `8/12 > 0`、`7/12 post > in`，盐湖城 20% `-180.86` 改 `causing` 为 `coincided with`。
     - **Table 1**：将 `BCN 1,350` 事后不保持（`-0.73%`）迁出 `Selective / ex-ante arm`（置 `—`）移入 `Other benchmarks & key trade-off`，并标注种子组 `601–620` vs `Table S4` `9001–9020`。
  3. **Discussion、Methods & Data Availability**：区分共种子确定性重放与随机切换试验；补全 UDOT 右开区间与前 15 个逐秒 5 s 尾均最大值 $< 0.45$、加州起点向下取整/时长四舍五入/双窗/默认零回退/静态秩 92 vs 延迟秩 91、巴黎与奥斯汀完整规则、动态旁路 `[t_0+30, t_c+120]`、出发生成至 `5,340 s`、动作使能与首次物理相位变化区分、全样本标准误中心化自助法；修复 `evaluation evaluated` → `evaluation assessed`、前缀相同限定于两历史保留世界，以及 **`Natural Earth 1:110 million`**。
- **核验证据**：`test_v23::test_06, test_07, test_10`、`verify_v23_scientific_integrity.py` 双口径正文词数 `3,431`（原始空白分词 `3,497 <= 3,500`）及冷盲审 Check 1, 3, 4, 5, 8 `PASS`。

### 2.04 `Q07`：`50/50` 聚焦文献精准引入 `van Geloven et al. (2020)` 与零 Axis A/B 矛盾

- **本轮具体修改**（[`scripts/paper_v23/build_v23_bibliography_and_archive.py`](../../scripts/paper_v23/build_v23_bibliography_and_archive.py)）：
  - 以 **`van Geloven, N. et al. Prediction meets causal inference: the role of treatment in clinical prediction models. *Eur. J. Epidemiol.* 35, 619–630 (2020). https://doi.org/10.1007/s10654-020-00636-1`**（Ref. 11，仅借干预下预测目标定义框架，不借临床证据）替换边缘 `taylor2017`，保持 **`50/50`** 精确顺排、**`38` 条 `doi.org` DOI + `12` 条官方非 DOI 规范 URL**（含 `3` 篇标明 `Preprint` 的预印本），并同步更新 `yang2026_semibandit_conformal` 的 `scope_note` 彻底撤回保证破坏表述。
- **核验证据**：`test_v23::test_09`、[`v23_bibliography_verification_archive.md`](v23_bibliography_verification_archive.md) 及冷盲审 Check 7 `PASS`。

### 2.05 `Q08–Q12`：出版级图件重排、SI 首页问题索引、141 项含生产函数实测单测、冷盲审闭环与离线复现

- **图件与 Source Data（`Q08`）**：[`generate_nature_v23_figures.py`](../../scripts/paper_v23/generate_nature_v23_figures.py) 与 [`v23_fig56_panels.py`](../../scripts/paper_v23/v23_fig56_panels.py) 升级 `Fig. 1`（顶部全宽 `1a` 时间线 + `1b–1e`）、`Fig. 3`（修复 `3a` 10-s PPV 左缘裁切，`3c` 并列集合覆盖与 `{1}` 召回率）、`Fig. 5`（`5a–5d` 含 `5b` 动作前命中分层）、`Fig. 6`（上排 `6a` 两城全策略对照 + `6b` 单探测交叉分解与班次累计 $\Delta J(h)$，嵌入 PDF 全非下标字号 **`>= 6.10 pt`**）及 `Fig. S1`（`New York` 与 `Paris* 182 m` 标签分离）；PyMuPDF 验证 `Fig1/3/5/6` 全部 **`0` 文字框重叠**；`Source_Data_v23/` 共 `134` 系列、`2,672` 行、`4,767` 数值格 + `1,123` 文本标签 = **`5,890` 项**，子图键与图件 `1a..1e / 5a..5d / 6a..6d` 一一对齐。
- **SI、双册 PDF 与生产代码实测（`Q09–Q11`）**：[`build_si_v23.py`](../../scripts/paper_v23/build_si_v23.py) 与 [`build_nature_v23_pdfs.py`](../../scripts/paper_v23/build_nature_v23_pdfs.py) 输出主文 **16 页**、SI **35 页**（首页按科学问题索引、`[727, 755)` 保持期、Table S13 统一 1 起始槽位、第 33 页实嵌矢量 Fig. S1 `drawings=484`），双册 `0` 右溢 `0` 稀疏内页；[`test_v23_scientific_contracts.py`](../../tests/test_v23_scientific_contracts.py) 新增 10 项实质单测（直接导入运行生产函数 `evaluate_h1_ex_post_v8`、`evaluate_static_split_conformal_v8`、`run_online_aci_v8`、`compute_connected_queue_tail_from_positions` 与 `wilcoxon_deterministic`），累计 Lean 4 **`29/29`**、`pytest` **`141/141`**。
- **冷盲审两轮闭环与离线复现（`Q11–Q12`）**：冷盲审子代理（`c0fc458f-269c-442b-88c9-f77a1c3084c1`）首轮检出 4 项阻断缺陷（SI NGSIM 25 帧表述、`Source_Data_Fig1.csv` 子图键、`Source_Data_Dictionary.csv` Fig. 5 标注、SI `Fig. 1b` 残留）与 4 项打磨项，全部闭环并重跑门禁与离线复现后，冷复验裁定 **`PASS (8/8)`**；同步更新 [`evidence_ledger/claim_evidence_ledger.yaml`](../../evidence_ledger/claim_evidence_ledger.yaml)（`23.0.0`）与 [`AGENTS.md`](../../AGENTS.md)。

---

## 三、`v22.0`（`b9a0acd`）vs `v23.0` 全维度前后对比表

| 对比维度 | `v22.0` 基线（`b9a0acd`） | **`v23.0` 终稿（本轮）** | 实质变化与科学依据 |
| :--- | :--- | :--- | :--- |
| 新增 SUMO 仿真 | 0 次 | **0 次（纯只读/确定性重算与机制重构）** | 遵循 Astra 建议暂不盲目扩算例，优先提升机制深度与可操作性 |
| 题名与核心叙事 | *Delayed traffic costs of learning from unmetered urban queues*；读者易把延误理解为“学习的必要代价” | ***Delayed traffic costs of probing for urban queue spillback*；摘要/引言/Fig. 1a/Fig. 5b 正面区分动作前可观测（`37/44` 探测、`176/208 = 84.6%` 报警，至多 `7` 次未决）与撤控延误** | 直接回应最关键审稿质疑“究竟买到了什么新信息”，将问题转化为更深的机制洞察 |
| 统计检验算法选择 | `extract_v22` 依旧 8 位 `ref_p` 选 `auto`/`approx` | **单一事前确定性规则 `wilcoxon_deterministic`（去零 $n_{\mathrm{eff}} \le 50$ 且无并列用精确，否则渐近正态）；`gpu1` 实测复算巴黎 `p10b`；HPC 离线 provenance 透明披露** | 彻底消除事后依历史值挑选检验方法的统计诚信隐患 |
| 巴黎 69 条派发与 SI 卫生 | 41 条取消笼统称“运行期间取消”；SI `S814` 留作业时间戳与重试叙述 | **精确按全部 28 条已启动区间分类：`16` 早于首启 / `20` 批间空档 / `5` 执行重叠；SI 正文剥离作业日志仅留 `800 = 240 + 560` 组成** | 时间分类零偏差，投稿版 SI 回归纯粹科学叙事 |
| 加州双窗、分位规则与报警召回 | SI 命中与有效性同写长窗；主文用 `matched by` 暗示静态/延迟等效；缺明确 `{1}` 报警召回 | **严格区分 `[t_0, t_0+2\Delta)` 命中 vs `t_c+\max(60\text{m},\Delta)` 75% 完整性、静态秩 `92` vs 延迟秩 `91`（均经生产代码实测）；`Fig. 3c`/`Table S2c` 并列唯一反推的 `{1}` 报警召回 `40.22%` (`502/1,248`) vs `36.94%` (`461/1,248`)** | 避免高估可执行报警能力，准确隔离分层与秩规则差异 |
| 过度主张撤回与口径对齐 | 称延续破坏 `Yang 2026` 保证；Table 1 事后不保持在选择性列；SLC 开发班次笼统跨零；`causing`；`Natural Earth 110-m`；`evaluation evaluated` | **全部逐项纠正与撤回；补巴塞罗那 20 历史窗后出发批次 CI `+7.00 [+1.86, +12.15]` 及末槽 4 双分子 `8/12 > 0`、`7/12 post > in`；NGSIM 10-s 100 帧箱规则、UDOT 右开、巴黎/奥斯汀规则与 SI `[727, 755)` 全面对齐** | 消除所有可核实的文本-代码错配与过度推断 |
| 图件排版与 Source Data | Fig. 1 缺首屏时间线；Fig. 3a 10-s PPV 左缘略裁切；Fig. 5 缺动作前命中图；`128` 系列 / `5,808` 项 | **新增 `Fig. 1a` 时间线与 `Fig. 5b` 动作前分层；`Fig. 3a` 零裁切、`3c` 含 `{1}` 召回；重排 `Fig. 6`（`>= 6.10 pt`）；`Fig1/3/5/6` PyMuPDF 零重叠；`134` 系列 / `2,672` 行 / `5,890` 项且子图键 `1a..1e/5a..5d/6a..6d` 一一对齐** | 第一屏即直达核心时钟与机制，全套源数据与图件 1-to-1 对应 |
| 文献、生产单测与篇幅 | `50/50` 含 `taylor2017`；`pytest 131/131`；MS `15 pp`（Prose `3,328 w`），SI `35 pp` 无首页目录 | **`50/50`（`38 DOI + 12 URL`，零 Axis A/B 矛盾）引入 `van Geloven et al. (2020)`；`pytest 141/141`（含 4 项真实生产函数实测）；MS `16 pp`（Title `58 ch`, Abs `141 w`, Prose `3,431 w` [空白分词 `3,497 <= 3,500`], Meth `2,129 w`），SI `35 pp` 含首页问题索引；冷盲审 `PASS 8/8`** | 文献框架更精准，回归验证覆盖真实生产代码，双口径严守期刊字数红线 |

---

## 四、`50/50` 聚焦参考文献三轴核验台账

完整 50 篇逐条记录归档于 [`v23_bibliography_verification_archive.md`](v23_bibliography_verification_archive.md) 与 [`v23_verified_bibliography.json`](../../paper/v23_verified_bibliography.json)。

- **本轮精确替换（`+1 / -1`，维持 `50/50` 顺排）**：
  - **新增**：`vangeloven2020_predictimand`（Ref. 11）— `van Geloven, N. et al. Prediction meets causal inference: the role of treatment in clinical prediction models. *Eur. J. Epidemiol.* 35, 619–630 (2020). https://doi.org/10.1007/s10654-020-00636-1`（仅借干预下预测目标定义框架，不借临床证据）。
  - **移除**：`taylor2017`（基础两波公式由经典交通流文献 `lighthill1955` / `richards1956` / `newell1993` 承载）。
  - **校准范围说明**：更新 `yang2026_semibandit_conformal`（Ref. 45）的 `scope_note`，明确半带状反馈与本文物理限流+监测时钟联合决定可观测性的对象与机制差异，彻底撤回“破坏其保证”的表述。
- **三轴独立计数（实时读取 `paper/v23_verified_bibliography.json`，总计 `50`，Axis A 与 Axis B 零矛盾）**：
  - **标识符轴**：**`38` 条 `doi.org` DOI + `12` 条官方非 DOI 规范 URL**（含 `3` 篇显式标明 `Preprint` 的 arXiv 预印本）；
  - **Axis A (`verification_tier`，文献阅读深度)**：`official_metadata_and_abstract = 44`、`fulltext_relevant_sections = 2`、`repository_record_and_metadata = 2`、`official_metadata_only = 1`、`author_manuscript_and_metadata = 1`；
  - **Axis B (`claim_support_status`，论点支撑审计状态)**：`carried_forward_not_fulltext_audited = 21`、`abstract_verified = 4`、`primary_source_verified = 3`、`verified_for_specific_claim_in_v13 = 3`、`verified_for_specific_claim_in_v14 = 3`、`verified_for_specific_claim_in_v19 = 3`、`abstract_and_intro_verified = 2`、`verified_for_specific_claim_in_v16 = 2`、`verified_for_specific_claim_in_v21 = 2`、`verified_for_specific_claim_in_v22 = 2`、`verified_for_specific_claim_in_v15 = 1`、`verified_for_specific_claim_in_v17 = 1`、`verified_for_specific_claim_in_v18 = 1`、`verified_for_specific_claim_in_v20 = 1`、`verified_for_specific_claim_in_v23 = 1`。

---

## 五、与三篇已发表 *Nature Cities* 论文的客观四维对标（严格沿用 Astra 原标尺）

严格沿用 Astra 在 [`paper1_v22_independent_review_and_revision_plan_20261217.md`](paper1_v22_independent_review_and_revision_plan_20261217.md) 中的固定四列标尺与外部三篇精确原分（独立编辑/同行判断标尺，非录用概率；**本轮不自我打分、不宣称四维全面领先**）：

| 论文 / 版本 | 重要性与深度 | 创新贡献 | 可读性 | 期刊匹配 | 均分（Astra 基准） | 客观定位与剩余差距 |
| :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| Arora et al. (*Nat. Cities*, 2026) 十城导航干预 | 9.0 | 8.5 | 8.5 | 9.5 | **8.88** | 强在十城真实地理单元交替导航干预与实测外溢；本稿强在秒级动作时钟与方向/出发批次分账，但控制后果仍来自走廊仿真 |
| Wang, Saiz & Li (*Nat. Cities*, 2024) 全球城市自然分割 | 8.5 | 8.5 | 8.5 | 9.0 | **8.63** | 强在全球大规模跨城一致实证分母；本稿 40 城 OSM 为静态间距背景，不等价于跨城动态外推 |
| Fang et al. (*Nat. Cities*, 2026) 306 城洪涝级联损失 | 8.5 | 8.0 | 8.0 | 9.0 | **8.38** | 同属有界模型反事实，强在清晰的外溢分解与统一情景对照；本稿 v23 在首屏图 1a、图 5b、图 6 与主文叙事上已进一步对齐该范式 |
| 本稿 `v22.0`（`b9a0acd`，Astra 2026-12-17 独立实评） | 8.5 | 8.5 | 8.0 | 8.0 | **8.25** | 肯定主发现价值；指出动作前 `37/44` 命中未入主叙事、加州明确报警召回率与分位秩差异、`ref_p` 检验分支、巴黎取消时间与若干文本-代码错配 |
| **本稿 `v23.0`（本轮修订完成，待独立复评）** | **动作前可观测性与延误承担分离，消除全部检验/双窗/表 1 错配** | **提炼“何时已知 vs 谁何时付代价”机制 + 加州明确报警召回** | **首屏 Fig. 1a 时间线 / Fig. 5b / 零重叠图件 / SI 首页索引 / 盲审 `PASS 8/8`** | **严谨有界的城市交通机制与四步评价协议** | **待独立复评** | **已全面闭环 Astra `v22` 报告各项实质检出项；客观剩余差距仍是无新增独立真实走廊闭环现场干预，不宣称四维全面领先** |

---

## 六、三级复现边界、前后离线重算回执与 `v23.0` 本地提交 SHA-256 存证清单

### 6.1 三级复现边界

- **Tier A（完整 Git 仓库离线重算 `v23.0` 全部交付物）**：基于完整本地检出（含 `v8..v16` 与 `v20` 冻结证据 JSON、`v23_deterministic_audit.json`、`v20_paris_fix_complete_69_task_manifest.json`、`ne_110m_land.geojson`、真实三城 `.net.xml`、`tests/test_v10..v23`、`CascadeWaveTheorems.lean` 与 `scripts/paper_v23/`），一键离线重跑以下命令即可 100% 重算并校验全部 `v23.0` 交付物：
  ```powershell
  python scripts/paper_v23/run_v23_offline_reproduction_check.py
  ```
- **Tier B（上游远程确定性审计与微观仿真再生）**：复现 `v23` 确定性巴黎 `p10b` Wilcoxon 重算需只读访问 `gpu1` 归档分片并运行 [`extract_v23_zero_sim_audits.py`](../../scripts/paper_v23/extract_v23_zero_sim_audits.py)（若校内 HPC `202.197.46.16` 恢复在线可进一步直接重算 `Table S9` 逐事件对）；复现 69 条精确区间重叠清单需读取本地 `scheduleurm` 状态目录并运行 [`export_v23_paris_69_task_manifest.py`](../../scripts/paper_v23/export_v23_paris_69_task_manifest.py)；重跑底层微观仿真需安装 Eclipse SUMO 1.25.0 并运行 `scripts/remote/v8..v15` 及 `scripts/remote/v20_closure/`。
- **Tier C（上游公开现场档案）**：NGSIM（FHWA）、UDOT Signal 7181、California TraffiDent（5 个实评月份）、Paris Open Data、Austin Open Data、Barcelona 2024 流量计与 40 城 OpenStreetMap 原始输入均来自公开官方档案。

### 6.2 实测前后复现对比回执（[`v23_reproduction_verification_receipt.json`](../../artifacts/remote_evidence/v23_closure_20261217/manifests/v23_reproduction_verification_receipt.json)）

- 文本 / CSV / JSON 产物：**`15/15` SHA-256 字节全等**；
- 图件 PNG 产物：**`7/7` SHA-256 字节全等**；
- 主文与 SI PDF 抽取全文 SHA-256、页数与 PyMuPDF 矢量绘图对象总数：**`2/2` 一致**（`manuscript_v23_nature_cities.pdf`: `16 pp`, `drawings=2,689`, `extracted_text_sha256:3db548090b20bfa8`; `supplementary_information_v23.pdf`: `35 pp`, `drawings=664`, `extracted_text_sha256:1e2ad88359a191d9`；**显式声明不宣称 PDF 原始字节或逐像素全等**）；
- 全流程子步骤 `6/6` 返回码 `0`，末端 `verify_v23_scientific_integrity.py` 通过 **`TOTAL_ERRORS=0`**（Lean 4 `29/29`、pytest `141/141`、`5,890` Source Data 项零差），且 `verify_v22_scientific_integrity.py` 同步 **`TOTAL_ERRORS=0`**（零回退）。

### 6.3 本轮 `v23.0` 新增及更新文件 SHA-256 存证清单（共 51 个文件，全部纳入本次本地提交）

| 类别 | 文件路径 | SHA-256 前 16 位 | 字节数 |
| :--- | :--- | :--- | ---: |
| 触发独立审阅（Markdown，20 节） | `docs/audits/paper1_v22_independent_review_and_revision_plan_20261217.md` | `dbb38f7537c304fe` | 41,511 |
| 触发独立审阅（20 页 PDF） | `output/pdf/paper1_v22_independent_review_and_revision_plan_20261217.pdf` | `03b5ef872a014124` | 782,825 |
| 锁定执行方案（`Q01–Q12`） | `docs/first_paper_v23_targeted_pre_submission_revision_plan_2026-12-17.md` | `31319a0dd0a1a2dd` | 9,665 |
| 确定性统计/召回/动作前/出发批次/末槽审计 JSON | `artifacts/remote_evidence/v23_closure_20261217/v23_deterministic_audit.json` | `08f7ee7286e5a2be` | 253,421 |
| 巴黎 69 条精确区间重叠派发清单（`16/20/5`） | `artifacts/remote_evidence/v23_closure_20261217/manifests/v20_paris_fix_complete_69_task_manifest.json` | `8580715b2eab7314` | 105,172 |
| 离线确定性重算回执 | `artifacts/remote_evidence/v23_closure_20261217/manifests/v23_reproduction_verification_receipt.json` | `b185e7f1c4ebdb7f` | 4,384 |
| 书目库（`50/50`，`38 DOI + 12 URL`，含 `van Geloven 2020`） | `paper/v23_verified_bibliography.json` | `8a8bb55e9c5b5e1e` | 33,000 |
| 书目三轴核验档案（零 Axis A/B 矛盾） | `docs/audits/v23_bibliography_verification_archive.md` | `0a3a59da18e2a3d6` | 18,278 |
| 主文终稿 Markdown | `paper/manuscript_v23_nature_cities.md` | `f088d2cbafca7ade` | 67,578 |
| 主文终稿 LaTeX | `paper/manuscript_v23_nature_cities.tex` | `1647b3726680af1e` | 74,888 |
| 主文终稿 PDF（16 pp） | `paper/manuscript_v23_nature_cities.pdf` | `b7877cda821809a0` | 795,837 |
| SI 终稿 Markdown | `paper/supplementary_information_v23.md` | `1be7fd9be8251e42` | 163,291 |
| SI 终稿 LaTeX | `paper/supplementary_information_v23.tex` | `259c69b517c2d0ec` | 185,367 |
| SI 终稿 PDF（35 pp） | `paper/supplementary_information_v23.pdf` | `7b3dab519a3b3e77` | 534,556 |
| 合同与生产函数实测单测（10 项，`v10..v23` 共 141 项） | `tests/test_v23_scientific_contracts.py` | `a8578e38c9db4583` | 23,160 |
| 证据台账（`23.0.0`） | `evidence_ledger/claim_evidence_ledger.yaml` | `34e774b5820f88e4` | 14,245 |
| 项目工作记录 | `AGENTS.md` | `cf7e7c0b6153a64d` | 189,369 |
| 本溯源与前后对比总报 | `docs/audits/paper1_v22_to_v23_comprehensive_traceability_and_comparison_report_20261218.md` | 本文件（随本次提交入库） | New |
| 构建、提取与校验脚本（10 个） | `scripts/paper_v23/{extract_v23_zero_sim_audits,export_v23_paris_69_task_manifest,build_v23_bibliography_and_archive,generate_nature_v23_figures,v23_fig56_panels,build_si_v23,build_manuscript_v23,build_nature_v23_pdfs,verify_v23_scientific_integrity,run_v23_offline_reproduction_check}.py` | `386021ff` / `0c6fc9dc` / `10812cab` / `622799cd` / `7af48ec8` / `86b3da09` / `d0d18897` / `69e607b1` / `0d32d811` / `12191673` | 10 files |
| 图件终稿（14 个） | `paper/figures_v23/Fig{1..6,S1_osm40}.{png,pdf}` | PNG `7/7` 离线重算 SHA-256 字节全等 | 14 files |
| Source Data（9 个） | `paper/source_data_v23/{Source_Data_Fig1..6,Source_Data_FigS1_osm40,Source_Data_Dictionary}.csv` + `plotted_series_manifest.json` | `134` 系列 / `2,672` 行 / `5,890` 项零差 | 9 files |
| 既有跨版本核心依赖 | `artifacts/remote_evidence/v8..v22`、`artifacts/local_data/real_osm_v4/*.net.xml`、`artifacts/local_data/global_osm_v9/ne_110m_land.geojson`、`scripts/remote/v8..v20`、`formal_proofs/CascadeWaveTheorems.lean`、`tests/test_v10..v22` | 已全部位于基线提交 `b9a0acd` 及前序提交中且零改动 | Verified tracked |

---

## 七、投稿系统上线前作者端待确认项

以下项目须由通讯作者及全体作者于 *Nature Cities* 投稿系统填写签署，本轮未代填：

1. 作者姓名、署名顺序、所属单位、通讯作者邮箱与 CRediT 贡献声明；
2. 基金资助编号、利益冲突声明与按期刊政策如实填写的 AI 辅助工具使用披露；
3. 审稿期可实测打开的只读代码与数据仓库链接（含软件开源许可证及录用后公开 DOI 归档计划），并核实不含受限第三方原始数据的未授权再分发。
