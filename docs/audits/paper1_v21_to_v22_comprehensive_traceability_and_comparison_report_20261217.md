# Paper 1 `da97361`（`v21.0`）→ `v22.0` 完整推进、修改、零仿真精准核查与前后复现对比可追溯报告（2026-12-17 归档）

- **报告生成时间**：`2026-12-17 09:15:00 +0800`
- **审阅基线版本（`v21.0` 本地锚点）**：
  - **`da97361`**（`da973618ed5039dd7d34914674acaf313aadfec6`，`2026-12-16 14:37:29 +0800`，`feat(paper1-v21.0): zero-new-sim pre-submission closure (N01-N12, exploratory 20-history paired interaction I=+3.66 [+0.77,+6.56] & slot-4 vs slots 1-3 90.7% split, Table 1 Paris/BCN 0% same-bypass fix & 7 display items, Paris 40/40+200/200 exact 0.0 baseline parity & 69-task manifest, Fig6 >=6.01pt, 50/50 uniform-DOI refs incl. Keyvan-Ekbatani 2021 & Jia 2023 preprint, blind audit PASS 8/8, Lean 29/29, pytest 121/121, offline 15/15+7/7+2/2 receipt, TOTAL_ERRORS=0)`）
  - 分支：`codex/v2.2-t1-integrated-v8`（**严格本地 commit，从未执行 `git push`**）
- **触发独立审阅来源**：GPT-6.3 Astra 对 `da97361` 的 20 节独立系统审阅与定向修订方案（Markdown：[`paper1_v21_independent_review_and_revision_plan_20261216.md`](paper1_v21_independent_review_and_revision_plan_20261216.md)，`sha256:5b9ad1a77acc6794`，`42,801 B`；20 页 PDF：[`paper1_v21_independent_review_and_revision_plan_20261216.pdf`](../../output/pdf/paper1_v21_independent_review_and_revision_plan_20261216.pdf)，`sha256:a90ad9f221e15e1c`，`785,784 B`；四维评分 **`8.5 / 8.5 / 8.5 / 8.0 = 8.38/10`**，其中“可读性”由 `8.0` 提升至 `8.5` 并与已发表 *Nature Cities* 论文 Fang et al. 2026 并列；总体裁定：“研究方向值得保留，核心发现值得投稿，现阶段应把已有科学价值讲准确、讲透彻，而不是继续通过扩大实验规模追求评分。”）
- **本轮执行方案**：[`first_paper_v22_targeted_pre_submission_revision_plan_2026-12-16.md`](../first_paper_v22_targeted_pre_submission_revision_plan_2026-12-16.md)（`sha256:2ff8d470870d942a`，`7,302 B`，完整闭环 **`P01–P12`**；**全程零新增 SUMO 仿真**，全部新增数值均来自对既有 `gpu1` / HPC 归档配对延误文件、冻结 `v8..v16` 证据 JSON 与 69 条 `scheduleurm` 派发队列的只读精确提取）
- **历史保全声明**：经 `git diff --name-only da97361` 与复跑 [`verify_v21_scientific_integrity.py`](../../scripts/paper_v21/verify_v21_scientific_integrity.py) 核实，全部既有 `v10–v21` 主文、SI、图件、Source Data、脚本与历史方案**零改动原样保留**，`v21.0` 仍保持 **`TOTAL_ERRORS=0`**。
- **有界核验门禁与独立盲审范围声明**：[`verify_v22_scientific_integrity.py`](../../scripts/paper_v22/verify_v22_scientific_integrity.py) 返回 **`TOTAL_ERRORS=0`** 仅代表脚本内置的有界内部技术一致性断言全部通过（Lean 4 `29/29` 有限代数恒等式零警告/零 `sorry`/零自定义公理、pytest `131/131` [`v10..v22` 全套]、格式与字数上限、`50/50` 顺排参考文献 [`38` DOI + `12` 官方非 DOI URL，零 Axis A/B 矛盾]、禁用行话与回归正则、`5,808` 项 Source Data 逐点校验、Fig. 3c 零文本重叠、Fig. 6 嵌入 PDF 全非下标字号 `>= 6.10 pt`、SI PDF 第 33 页实嵌 Fig. S1 矢量对象 `drawings=484` 与零占位符、零 `P < 10^{-16}` 虚假精度、双 PDF 零右溢且零稀疏内页），并叠加独立只读盲审子代理（`da2320ec-1930-434d-a2f8-f718882b5a90`）两轮冷读核验并最终裁定 **`PASS (8/8)`**；**不等同于外部独立同行评审、50 篇文献逐句全文核验，或真实城市走廊现场控制闭环验证**。

---

## 一、总览与推进动因：`da97361`（`v21.0`）→ `v22.0`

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
| **`da97361`** | **`2026-12-16 14:37:29`** | **v21.0 零新仿真精准定稿（本轮基线）** | `N01–N12`、20 历史配对时间×方向交互 $I = +3.66\ [+0.77, +6.56]$ 与末槽 4 vs 1–3 槽拆分、主表 1 巴黎/BCN 0% 同旁路纠偏与 7 展示项精简、巴黎 `40/40 + 200/200` 严格 `0.0` 全等与 69 条派发、Fig. 6 `>= 6.01 pt`、`Keyvan-Ekbatani 2021 / Jia 2023`、`121/121` 单测、`5,760` 项 Source Data |
| **本轮 `v22.0` 本地提交** | **`2026-12-17`** | **v22.0 零新仿真投稿前精准定稿** | 闭环 Astra `v21` 全部 20 节审稿意见（**`P01–P12`**）+ 独立只读盲审两轮冷复验（**`PASS 8/8`**）：彻底清除 5 处 `P < 10^{-16}` 虚假精度与 `Table S9` 第 `S391` 行 Holm 矛盾；严格分开 **1 s 主端点 vs 5 s 持续敏感性**并如实披露 `(t_0+60, t_0+70]` 动作前命中（配 2 项生产函数反例单测）；补齐加州 2024-11 同信息 **2×2 共形对照**（静态分层 `89.82%` [PPV `28.60%`] vs 延迟适应分层 `89.58%` [PPV `26.69%`]，归因于分层而非自适应）与 NGSIM 10-s 报警精确率（`16.34% / 23.95%`）；收缩末槽 4 为描述性正点估计（配对差 `+0.64 [-0.12, +1.40]`、`P_W = 0.1602`）并补 `I` 事后 Holm 敏感性；严禁 `Mondrian_Cap_IPW20` 缺失误填为零；动态化巴黎 69 条派发清单（`800 = 240 基准 + 560 压力`、运行期取消）；规范主文 Table 1 列义；重排 Fig. 6（`6a` 置顶、`>= 6.10 pt`、6 位小数 `6b_hist20_paired`）并升级零碰撞 Fig. 3c；`50/50` 文献明确区分 **`38` DOI + `12` 官方 URL**（引入 `Wen 2025 / Yang 2026`，零 Axis A/B 矛盾）；Lean `29/29`、`pytest 131/131`、`5,808` 项 Source Data、离线重算 `15/15 + 7/7 + 2/2`、`TOTAL_ERRORS=0` |

### 1.2 推进动因与逐项源码/归档核实（为什么 `v21` 之后仍需做一次零仿真收口？）

GPT-6.3 Astra 对 `da97361`（`v21.0`）的 20 节独立评审将“可读性”由 `8.0` 提升至 `8.5`（四维总均分 `8.38/10`，首次与已发表 *Nature Cities* 论文 Fang et al. 2026 并列），确认巴塞罗那核心延误 `+13.96` 与探索性交互 `I = +3.66` 经独立复算全部成立、未发现故意造假或蓄意作弊证据；同时指出此前内部门禁未能拦截的 **7 项实质统计、端点、对照与归档瑕疵**，经只读核查原始代码与归档数据后 **100% 证实**：

1. **5 处 `P < 10^{-16}` 虚假精度与 `Table S9` 第 `S391` 行 Holm 数学矛盾（Astra §05）**：旧汇总 JSON 将极小 $P$ 值四舍五入至 8 位小数记为 `0.0`，上游脚本将其硬映射为 `P < 10^{-16}`，导致巴黎 `p10b` Varaiya 与盐湖城 `Table S9` 3 个单元格出现虚假精度；其中 `b20 Dir. Ref.{1} upstream_cross` 更是出现 raw `P < 10^{-16}` 而同行 Holm `P = 2.6132e-08` 的数学矛盾（实际 6 对比 Holm 必满足 $P_{\mathrm{Holm}} \le 6 \times P_{\mathrm{raw}}$）。
2. **1 s 主端点与 5 s 敏感性口径混同及动作前命中未披露（Astra §08, §19）**：生产代码实际以 `(t_0+60, min(T_end-1, t_0+1200)]` 内**首次 1 秒命中**作为主端点（`hit_1s`），而连续 5 秒（`hit_5s`）是敏感性分析；且控制在 `t_0+70 s` 才起效，`(t_0+60, t_0+70]` 内已有相当比例事件命中（Stage 1 巴黎 `50/200`、Stage 2 巴塞罗那 `173–186/320` 含 `37/44` 探测），必须严格区隔“发布后风险”与“当次控制可预防”。
3. **加州共形分析遗漏关键同信息静态分层对照（Astra §09）**：在加州 2024-11 同信息实时特征上，静态不分层阳性覆盖仅 `1.20%`，但**静态类别分层（Static Mondrian）阳性覆盖已达 `89.82%`（可判 `{1}` PPV `28.60%`）**，略高于延迟自适应分层（`89.58%`，PPV `26.69%`）。遗漏这一同信息臂会错误引导读者把阳性覆盖恢复归因于“在线延迟自适应”而非“类别分层”。
4. **末槽 4 持续性结论过强 & `90.7%` 归因表述易误读（Astra §07）**：独立配对 20 条历史计算末槽 4 班均窗后减窗内差为 **`+0.64 [-0.12, +1.40]`** 车·时/班（$t_{19}$ $P = 0.0944$、精确 `P_W = 0.1602`、`6/4/10` 跨零），不足以断言“证实独立持续”，而 `90.7%` 来自 1–3 槽的同时也伴随更长的剩余暴露窗（`1,770–3,630 s` vs `870–930 s`）。
5. **`Mondrian_Cap_IPW20` 缺失字段误填为零 & 巴黎 69 条派发叙述不严密（Astra §10, §11）**：`v21` 审计 JSON 将 `Mondrian_Cap_IPW20` 未记录的逐探测字段误填为 `0`；巴黎 69 条派发清单的脚本存在硬编码常量且将取消时间错述为“全部完成后取消”（实际取消于活跃执行期间 `20:14:05–21:44:22 CST`），且需明确 `800 = 240 固定基准 + 560 压力`。
6. **主文 Table 1 列义混用 & 四城实证边界规则未完全写入方法（Astra §10, §12, §13）**：`Direct paired contrast` 列混入了巴塞罗那跨需求交互（`-53.32`）与巴黎均值排序/标签分歧；UDOT 180-s 截断与 4 位舍入、加州 5-min 向下对齐与同格择代表行、巴黎 `at or after recorded end` 与 `floor(0.75Δ)`、奥斯汀 187 缓冲窗等底层边界规则在 Methods/SI 中尚不完整。
7. **文献标识口径不准确、最邻近文献缺口与 Fig. 3c / Fig. 6 叙事密度（Astra §15–§17）**：`v21` 将含 PMLR/arXiv/OpenReview 链接的 50 条文献笼统称为“全 DOI”；导言/讨论缺少切换实验残留自相关（`Wen et al. 2025`）与半带状部分反馈在线共形（`Yang, Kim & Park 2026`）两篇最新顶会文献；Fig. 6 需要将核心四方向×两时窗分解置顶为 `6a` 并提升 `6b_hist20_paired` 精度至 6 位小数。
8. **独立只读盲审子代理（`da2320ec-1930-434d-a2f8-f718882b5a90`）首轮冷读精准拦截**：首版 `v22` 通过自动门禁后，盲审检出 4 项阻断问题（`Fig. 3c` `"89.8%"` 与图例重叠、`Source_Data_Fig3/5.csv` 缺词典承诺的 NGSIM PPV 与动作前命中明细、加州 3 位/2 位小数表述未区分 CSV 与图件、3 条文献 Axis A 与 Axis B 矛盾）及 2 项排版打磨（`Fig. 1d` TeX 公式、MS Results §3 行内三元组标签）。全部 6 项立即修复并固化进单测回归锁，冷复验通过 **`PASS (8/8)`**。

---

## 二、`P01–P12` 逐项推进记录、具体修改、科学依据与核验证据

### 2.01 `P01, P05`：零仿真精确未舍入 $P$ 值、末槽配对检验、探索性 Holm 敏感性与缺失不误零

- **基线（`v21.0`）问题**：补充材料 `Table S4b` 与 `Table S9` 共有 5 处 `P < 10^{-16}` 虚假精度，其中 `S391` 行与同行 Holm `2.6132e-08` 数学矛盾；末槽 4 仅报单次探测均值与 `+0.92` 窗后均值，缺少 20 历史配对差检验且表述为 `confirms persistence`；`Mondrian_Cap_IPW20` 未存字段误填为 `0`。
- **修改依据与科学理由**：统计检验不得由 8 位截断零值反推出 `< 10^{-16}`，且 Holm 校正必严格满足 $P_{\mathrm{Holm}} \le m \times P_{\mathrm{raw}}$；只有用 20 条独立历史配对差检验证明跨零，才能如实将末槽 4 定位为描述性正点估计；缺失观测置 `null` 而非 `0` 是数据完整性底线。
- **本轮具体修改**：
  1. 编写只读审计脚本 [`scripts/paper_v22/extract_v22_zero_sim_audits.py`](../../scripts/paper_v22/extract_v22_zero_sim_audits.py)，直接读取归档 `gpu1` `p10b` 与 HPC `r3_c1/r3_c3` 逐事件配对延误、60 份 `v14` 历史档案与 `v12` 事件输出，生成 [`v22_exact_pvals_preact_and_slot_audit.json`](../../artifacts/remote_evidence/v22_closure_20261216/v22_exact_pvals_preact_and_slot_audit.json)（`233,191 B`）。
  2. 全表替换精确未舍入 Wilcoxon / Holm $P$ 值：巴黎 `p10b` Varaiya 为 **`9.7403e-11`**（0%）与 **`2.6124e-11`**（20%）；盐湖城 `b20 Dir. Ref.{1} upstream_cross` 修正为 raw **`4.3553e-09`** / Holm **`2.6132e-08`**（严格 $= 6 \times P_{\mathrm{raw}}$）；`b20 Always upstream_cross` 为 **`2.8603e-11`** / **`1.7162e-10`**；全稿零 `P < 10^{-16}`。
  3. 收缩末槽 4 结论：20 历史班均配对窗后减窗内为 **`+0.6378 [-0.1204, +1.3961]`** 车·时/班（$t_{19}$ $P = 0.0944$、精确 `P_W = 0.1602`、`6/4/10` 跨零），定位为描述性正点估计；非末槽 1–3 配对差为 **`+7.7108 [+2.1000, +13.3215]`**（`P_W = 0.0056`、`14/3/3`），并明示 `90.7%` 含不等剩余暴露窗（`1,770–3,630 s` vs `870–930 s`）；补齐巴塞罗那探索性交互 $I = +3.66$ 在 3 层与 5 对比下的事后 Holm 敏感性（$t_{19}$ `P_Holm = 0.0471`、`P_W Holm = 0.0690`）。
  4. `Mondrian_Cap_IPW20` 未记录的逐探测细节强制标 `null`（`per_probe_details_recorded = False`），已执行探测总数（`44 / 33 / 29`）直接由 `P_slots` 读取。
- **核验证据**：[`test_v22_scientific_contracts.py`](../../tests/test_v22_scientific_contracts.py) `test_01, test_04` 及盲审 Check 1, 4 `PASS`。

### 2.02 `P02`：严格区分 1 s 主端点 vs 5 s 敏感性、披露 `(t_0+60, t_0+70]` 动作前命中与生产代码双反例实测

- **基线（`v21.0`）问题**：主文容易被误解为以连续 5 秒命中作为主端点，且未披露发布（`t_0+60 s`）至控制起效（`t_0+70 s`）间 10 秒窗口内的既成命中数。
- **修改依据与科学理由**：端点定义必须与生产实现 `compute_connected_queue_tail_from_positions` 逐秒一致；将动作前已命中比例透明摊开，能防止审稿人或管理者高估当次信号控制的可预防空间。
- **本轮具体修改**：
  1. 在主文 Results §5、Methods、`Fig. 5a`、`Source_Data_Fig5.csv` 与 SI `Algorithm S1`（Markdown + LaTeX）严格分列：**主端点为 `(t_0+60, min(T_end-1, t_0+1200)]` 内首次 1 秒命中**，**连续 5 秒命中为独立敏感性分析**。
  2. 如实导出并披露 `(t_0+60, t_0+70]` 动作前 1 秒命中：Stage 1（`n=200`/城）为盐湖城 **`0/200`**（最小命中 `+180 s`）、巴塞罗那 **`15/200`**（5 s: `11`）、巴黎 **`50/200`**（5 s: `29`）；Stage 2（`n=320`/层）为巴塞罗那 **`173–186/320`**（`Aug_IPW20 182/320`，含 **`37/44`** 探测与 `139/164` 动作）、盐湖城 0% **`33–47/320`**（`7/33` 探测）、20% **`37–47/320`**（`8/26` 探测）。
  3. 在 `tests/test_v22_scientific_contracts.py::test_02` 中**直接导入运行生产函数 `compute_connected_queue_tail_from_positions`**，构造并实测通过 Astra §19 指定的双反例（1 s 链触发主阳但 5 s 敏阴；`t_hit <= 70 s` 动作前命中不得归因于 `t_act = 70 s` 的控制动作）。
- **核验证据**：`test_v22::test_02`、`Source_Data_Fig5.csv`（`5a_preact_61_70s`）及盲审 Catch 2 复验 `PASS`。

### 2.03 `P03`：加州同信息 2×2 共形对照与 NGSIM 10-s 操作员报警精确率

- **基线（`v21.0`）问题**：加州 2024-11 同信息对比缺失静态分层臂（Static Mondrian），容易误将阳性覆盖恢复归功于在线延迟自适应；NGSIM 10-s 虚拟线圈仅报 AUROC/率，缺少面向城市运营者的报警精确率（PPV）。
- **修改依据与科学理由**：同信息 2×2 析因（是否分层 × 是否延迟自适应）是区分“分层效应”与“自适应效应”的唯一严格对照；报警精确率直观刻画误报负担。
- **本轮具体修改**：
  1. 在主文 Results §3、升级后的 **`Fig. 3c`**（经 PyMuPDF 验证 `0` 文字重叠）、`Source_Data_Fig3.csv`（`3c_conformal_2x2`）与新增 **`Table S2c`** 完整并列加州 2024-11 同信息（`Info-2_realtime_detector_only`，`13,969` 发布 / `13,940` 有结局 / `1,248` 阳性 = `8.95%`）四臂指标：
     - 静态不分层：`91.15% / 1.20% / 100.00%`
     - 延迟适应不分层：`90.06% / 12.82% / 97.66%`（`3.23%` 空集）
     - **静态分层（Static Mondrian）：`90.10% / 89.82% / 90.13%`**（可判 `{1}` PPV **`28.60%`**，弃权 `56.60%`）
     - 延迟适应分层（Delayed Mondrian）：`89.99% / 89.58% / 90.03%`（发布 `{1}` 报警率 `12.38%`，可判 `{1}` PPV **`26.69%`**，弃权 `56.95%`）
  2. 明确结论：阳性覆盖率恢复来自**类别分层**，在线延迟自适应并未提供额外阳性覆盖或 PPV 优势；明确区分全部发布（`13,969`）、可判结局子集（`13,940`）与 $2^M$ 缺失敏感性界（非随机置信区间）。
  3. 动态核算并导出 NGSIM 10-s 虚拟线圈操作员报警精确率：Peachtree **`16.34%`**（`76/465`）、Lankershim **`23.95%`**（`273/1,140`），写入正文与 `Source_Data_Fig3.csv`（`3a_ngsim_10s_ppv` 及 `3a_ngsim` `aux`）。
- **核验证据**：`test_v22::test_03`、`Fig3.pdf` PyMuPDF 零碰撞检查及盲审 Catch 1 & Catch 2 复验 `PASS`。

### 2.04 `P04, P05`：动态化巴黎 69 条派发清单、Table 1 列义规范化与四城实证边界规则补全

- **本轮具体修改**：
  1. 编写 [`scripts/paper_v22/export_v22_paris_69_task_manifest.py`](../../scripts/paper_v22/export_v22_paris_69_task_manifest.py) 动态解析全部 69 条 `scheduleurm` 队列记录（`t46197..t46265`），消除旧脚本硬编码，输出 [`v20_paris_fix_complete_69_task_manifest.json`](../../artifacts/remote_evidence/v22_closure_20261216/manifests/v20_paris_fix_complete_69_task_manifest.json)（`16 done@gpu1 = 4 p10 + 12 p10b` [完工 `20:29:22–21:47:44 CST`] 覆盖 `800 = 240 固定基准 [40+200 逐项 0.0 车·时全等] + 560 压力`；`41 cancelled@unassigned` 系活跃运行期间 `20:14:05–21:44:22 CST` 取消、未启动；`12 failed@gpu2` 不再断言未归档节点内部原因）。调度细节移出 `Table S4b` 主表体至 SI Note 7 复现说明。
  2. **规范主文 Table 1 列义**：`Direct paired contrast` 列严格限定为显式 `$A - B$` 同单位配对延误差或 `—`，迁出跨需求交互（`-53.32`）及巴黎均值排序/标签分歧，补全 `cap` 限流臂（`46/100 vs 3/100`）和盐湖城 20% 始终限流同时区间上界（`0/6 < 0`）。
  3. **补全四城实证边界细节 & SI 清理**：Methods/SI 补齐 UDOT（`180-s` 截断、`pre-15-s 5-s` 尾均值、严格 `lag > 0`、`4` 位舍入 $R \ge 1$）、加州（`5-min` 向下对齐、首 3 格干净、同格最大时长择代表行、裁切格跨边界说明，且修正 `3 位小数` 描述为 `recorded to three decimals in Source Data Fig. 2 and two decimals in Fig. 2c`）、巴黎（`at or after recorded end`、`max(1, floor(0.75Δ))`、条件风险集 `9/101 vs 22/135`）与奥斯汀（未检出均差、`187` 缓冲窗、前 30 min 干净）；`Table S5` 统一改 `simulated short blockages`，`Reload != pi_0` 说明移入复现附录。
- **核验证据**：`test_v22::test_05–test_07` 及盲审 Catch 3 复验 `PASS`。

### 2.05 `P06`：`50/50` 聚焦文献精准区分 `38 DOI + 12 官方 URL`、引入 `Wen 2025 / Yang 2026` 与零 Axis A/B 矛盾

- **本轮具体修改**：
  1. 在 [`scripts/paper_v22/build_v22_bibliography_and_archive.py`](../../scripts/paper_v22/build_v22_bibliography_and_archive.py) 中以经官方元数据与摘要核验的两篇最新顶会最邻近论文替换 `knoop2008` 与 `papageorgiou2003`，保持精确 **`50/50`** 顺排：
     - **Ref. 45** (`yang2026_semibandit_conformal`)：`Yang, J., Kim, K. & Park, S. Online conformal prediction with adversarial semi-bandit feedback via regret minimization. In *Proc. 14th Int. Conf. Learning Representations (ICLR)* (2026). https://proceedings.iclr.cc/paper_files/paper/2026/hash/4eb5daabc45b45a9a312aa2c8fca8a74-Abstract-Conference.html`（在导言/讨论中精准辨析：半带状反馈仅由预测集决定可见性，而我们的物理撤限流动作会改变交通状态本身及后续队列标签，故其理论界不能直接迁移）；
     - **Ref. 49** (`wen2025_switchback_carryover`)：`Wen, Q., Shi, C., Yang, Y., Tang, N. & Zhu, H. Unraveling the interplay between carryover effects and reward autocorrelations in switchback experiments. In *Proc. 42nd Int. Conf. Machine Learning*, PMLR **267** (2025). https://proceedings.mlr.press/v267/wen25d.html`（与我们在共种子反事实下按时间窗与竞争方向直接拆分探测延误的方法形成精确对话）。
  2. 彻底杜绝“全 DOI”不准确表述：全库明确统计并标注 **`38` 条 `doi.org` DOI + `12` 条官方非 DOI 规范 URL**（含 `3` 篇标注 `Preprint` 的 arXiv 预印本）。
  3. 经盲审 Catch 4 拦截后修复 `ngsim2017`、`gibbs2021`、`sumo2018` 三条记录的 `verification_tier`，使 Axis A（阅读深度）与 Axis B（支撑状态）**零矛盾**，并写入 `test_09` 永久断言。
- **核验证据**：`test_v22::test_09`、[`v22_bibliography_verification_archive.md`](v22_bibliography_verification_archive.md) 及盲审 Catch 4 复验 `PASS`。

### 2.06 `P07–P12`：引言三段浓缩、Fig. 3c/Fig. 6 重排、131 项单测、盲审 `PASS (8/8)` 与离线复现

- **叙事与图件升级**：引言浓缩为 3 段（`231` 词：一个矛盾、一个缺口、一个发现）；拆分 `Results §6` 长段并清除讨论重复四格数字；`Fig. 1d` 升级为 TeX 数学式 `$\min(1, Q/K_{\mathrm{zone}})$`；`Fig. 3c` 升级为 2×2 共形对照且程序化确认零文字碰撞；**`Fig. 6` 重排**（`6a` 置顶突出四方向×两时窗班均延误与累计 $\Delta J(h)$，`6b` 呈现巴塞罗那与盐湖城 `Probe - Censored`，`6c` 全策略班均延误，`6d` 巴塞罗那四方向对照），嵌入 PDF 全非下标字号 **`>= 6.10 pt`**，`6b_hist20_paired` 升至 6 位精度（`mean = 13.958303`）。
- **独立盲审闭环**：独立只读盲审子代理（`da2320ec-1930-434d-a2f8-f718882b5a90`）首轮检出 4 项阻断问题 + 2 项排版打磨，全部精准修复并写入回归单测后，冷复验裁定 **`PASS (8/8)`**。
- **全量技术门禁与离线复现**：[`verify_v22_scientific_integrity.py`](../../scripts/paper_v22/verify_v22_scientific_integrity.py) 通过 **`TOTAL_ERRORS=0`**（Lean 4 `29/29`、pytest `131/131`、`5,808` Source Data 项零差），[`verify_v21_scientific_integrity.py`](../../scripts/paper_v21/verify_v21_scientific_integrity.py) 同步 **`TOTAL_ERRORS=0`**（零回退）；[`run_v22_offline_reproduction_check.py`](../../scripts/paper_v22/run_v22_offline_reproduction_check.py) 实测 **`text/csv(byte)=15/15`、`png(byte)=7/7`、`pdf(text+pages+drawings)=2/2`**。

---

## 三、`v21.0`（`da97361`）vs `v22.0` 全维度前后对比表

| 对比维度 | `v21.0` 基线（`da97361`） | **`v22.0` 终稿（本轮）** | 实质变化与科学依据 |
| :--- | :--- | :--- | :--- |
| 新增 SUMO 仿真 | 0 次（纯只读深度核查） | **0 次（纯只读精确重算与口径对齐）** | 严格遵循 Astra 建议暂不扩算例，先将已有发现讲准、讲透 |
| 极小 $P$ 值与 `S391` Holm 一致性 | 5 处 `P < 10^{-16}` 虚假精度；`S391` 行 raw `<1e-16` 与 Holm `2.6132e-08` 数学矛盾 | **全表改由原始配对延误精确未舍入计算：巴黎 Varaiya `9.7403e-11` / `2.6124e-11`；`S391` 修正为 raw `4.3553e-09` / Holm `2.6132e-08`（$= 6 \times P_{\mathrm{raw}}$）；全稿 `0` 处 `P < 10^{-16}`** | 根除截断零值伪造的极小 $P$ 值与数学自相矛盾 |
| 主端点定义与动作前命中 | 主文易被误读为 5 s 连续为主端点；未披露 `(t_0+60, t_0+70]` 动作前命中 | **严格区分 1 s 主端点 vs 5 s 持续敏感性；披露 Stage 1（`0/15/50`）与 Stage 2（BCN `173–186/320` 含 `37/44` 探测，SLC `33–47/320`）动作前命中；新增生产函数双反例单测** | 端点口径与生产实现逐秒一致，区隔发布后风险与控制可预防率 |
| 加州同信息共形对照 & NGSIM 报警精确率 | 缺静态分层臂；NGSIM 10-s 未给出操作员 PPV | **主文、`Fig. 3c`（零碰撞）、`Source_Data_Fig3.csv` 与 `Table S2c` 并列同信息 2×2 四臂（静态分层 `89.82%` [PPV `28.60%`] vs 延迟分层 `89.58%` [PPV `26.69%`]）；补 NGSIM 10-s PPV（`16.34% / 23.95%`）** | 明确阳性覆盖恢复来自类别分层而非自适应，误报负担更直观 |
| 末槽 4 持续性与缺失字段处理 | 末槽 4 写 `confirms persistence`；`Mondrian_Cap_IPW20` 缺失误填为 `0` | **末槽 4 收缩为描述性正点估计（配对差 `+0.64 [-0.12, +1.40]`、`P_W = 0.1602`）；明确 `90.7%` 含不等剩余暴露窗；补 `I` 事后 Holm 敏感性；缺失字段严格置 `null`** | 避免过度推断与缺失值污染 |
| 巴黎 69 条派发与主表 Table 1 列义 | 69 条脚本有硬编码且取消时间表述不严；Table 1 混入跨需求交互与巴黎分歧 | **动态解析 69 条队列（`16 done@gpu1 = 4 p10 + 12 p10b`，`800 = 240 基准 + 560 压力`，运行期取消）；Table 1 `Direct paired contrast` 严格仅含显式 `A - B` 延误差或 `—`** | 派发溯源零硬编码，主表同列同单位无歧义 |
| Fig. 6 重排与精度升级 | `6a` 置顶为总差，`6b` 为时间×方向；`6b_hist20_paired` 为 4 位小数 | **重排 `6a` 置顶突出四方向×两时窗班均延误与累计 $\Delta J(h)$；嵌入 PDF 非下标全字号 `≥ 6.10 pt`；`6b_hist20_paired` 升至 6 位小数（`13.958303`）** | 一图直达核心机制发现，复算精度与历史档案一致 |
| 文献标识、最邻近文献与双轴一致性 | 笼统称“全 DOI”；缺 `Wen 2025 / Yang 2026`；3 条文献 Axis A/B 存小冲突 | **`50/50` 明确区分 `38` DOI + `12` 官方 URL（`3` 预印本）；引入 `Wen et al. (ICML 2025)` & `Yang, Kim & Park (ICLR 2026)`；Axis A 与 Axis B `0` 矛盾** | 文献定位更前沿，标识口径与审计档案 100% 诚实 |
| 合约单测与 Source Data | `pytest 121/121`；`122` 系列 / `2,610` 行 / `5,760` 项 | **`pytest 131/131`；`128` 系列 / `2,632` 行 / `4,725` 数值格 + `1,083` 文本标签 = `5,808` 项零差** | 全面固化 `P01–P12` 及盲审 4 项阻断检出项回归防线 |
| 主文与 SI 篇幅与排版卫生 | MS `14 pp`（Abs `148 w`, Intro `260 w`, Prose `3,329 w`, Meth `1,744 w`）；SI `32 pp` | **MS `15 pp`（Abs `148 w`, Intro `231 w`, Disc `456 w`, Prose `3,328 w`, Meth `1,897 w`）；SI `35 pp`（Fig. S1 实嵌 p. 33）；`0` 右溢 `0` 稀疏内页；盲审冷复验 `PASS 8/8`** | 导言更凝练，新增 2×2 共形与完整方法边界同时零排版溢出 |

---

## 四、`50/50` 聚焦参考文献三轴核验台账

完整 50 篇逐条记录归档于 [`v22_bibliography_verification_archive.md`](v22_bibliography_verification_archive.md) 与 [`v22_verified_bibliography.json`](../../paper/v22_verified_bibliography.json)。

- **本轮精确替换（`+2 / -2`，维持 `50/50` 顺排）**：
  - **新增**：
    1. `yang2026_semibandit_conformal`（Ref. 45）— `Yang, J., Kim, K. & Park, S. Online conformal prediction with adversarial semi-bandit feedback via regret minimization. In *Proc. 14th Int. Conf. Learning Representations (ICLR)* (2026). https://proceedings.iclr.cc/paper_files/paper/2026/hash/4eb5daabc45b45a9a312aa2c8fca8a74-Abstract-Conference.html`
    2. `wen2025_switchback_carryover`（Ref. 49）— `Wen, Q., Shi, C., Yang, Y., Tang, N. & Zhu, H. Unraveling the interplay between carryover effects and reward autocorrelations in switchback experiments. In *Proc. 42nd Int. Conf. Machine Learning*, PMLR **267** (2025). https://proceedings.mlr.press/v267/wen25d.html`
  - **移除**：`knoop2008`、`papageorgiou2003`（保留上游核心经典及近作 `daganzo1994/1995/2007`、`geroliminis2013`、`kouvelas2017`、`keyvanekbatani2021_perimeter`、`varaiya2013`、`gregoire2015`、`han2024_spillback`）。
- **三轴独立计数（实时读取 `paper/v22_verified_bibliography.json`，总计 `50`，Axis A 与 Axis B 零矛盾）**：
  - **标识符轴**：**`38` 条 `doi.org` DOI + `12` 条官方非 DOI 规范 URL**（其中 `3` 篇显式标明 `Preprint` 的 arXiv 预印本）；
  - **Axis A (`verification_tier`，文献阅读深度)**：`official_metadata_and_abstract = 43`、`fulltext_relevant_sections = 3`、`repository_record_and_metadata = 2`、`author_manuscript_and_metadata = 1`、`official_metadata_only = 1`；
  - **Axis B (`claim_support_status`，论点支撑审计状态)**：`carried_forward_not_fulltext_audited = 21`、`abstract_verified = 4`、`primary_source_verified = 4`、`verified_for_specific_claim_in_v13 = 3`、`verified_for_specific_claim_in_v14 = 3`、`verified_for_specific_claim_in_v19 = 3`、`abstract_and_intro_verified = 2`、`verified_for_specific_claim_in_v16 = 2`、`verified_for_specific_claim_in_v21 = 2`、`verified_for_specific_claim_in_v22 = 2`、`verified_for_specific_claim_in_v15 = 1`、`verified_for_specific_claim_in_v17 = 1`、`verified_for_specific_claim_in_v18 = 1`、`verified_for_specific_claim_in_v20 = 1`。

---

## 五、与三篇已发表 *Nature Cities* 论文的客观四维对标（严格沿用 Astra 原标尺）

严格沿用 Astra 原始四列标尺与三篇已发表论文精确分项锚点（独立编辑/同行判断标尺，非录用概率；**本轮不自我打分、不宣称四维全面领先**）：

| 论文 / 版本 | 重要性与深度 | 创新与贡献 | 可读性 | 期刊匹配度 | 均分 | 客观定位与剩余差距 |
| :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| Arora et al. (*Nat. Cities*, 2026) 十城导航干预 | 9.0 | 8.5 | 8.5 | 9.5 | **8.88** | 强在十城真实在线导航交替试验与实测邻近外溢 |
| Wang, Saiz & Li (*Nat. Cities*, 2024) 全球城市自然分割 | 8.5 | 8.5 | 8.5 | 9.0 | **8.63** | 强在全球大规模跨城统一实证指标 |
| Fang et al. (*Nat. Cities*, 2026) 306 城洪水级联损失 | 8.5 | 8.0 | 8.0 | 9.0 | **8.38** | 同属模型反事实，强在广域跨城覆盖与本地/外溢损失清晰分离 |
| 本稿 `v21.0`（`da97361`，Astra 2026-12-16 独立实评） | 8.5 | 8.5 | **8.5** | 8.0 | **8.38** | 可读性升至 `8.5` 并与 Fang et al. 并列；遗留 5 处 `P < 10^{-16}` / `S391`、1-s vs 5-s 与动作前命中、加州静态分层对照、末槽过强与缺失误零 |
| **本稿 `v22.0`（本轮修订完成，待独立复评）** | **已闭环全部统计/端点/对照纠偏** | **时间×方向机制 + 2×2 共形分层归因 + 动作前界定** | **3 段式引言 / 零碰撞 Fig. 3c / 重排 Fig. 6 (`>= 6.10 pt`) / 盲审 `8/8`** | **严谨的城市机制与四步评估协议** | **待独立复评** | **已彻底闭环 Astra `v21` 全部实质问题；客观剩余差距仍是“完整闭环控制后果源自三城微观映射仿真而非多城现场随机切换控制干预”，不宣称四维全面领先，以高严谨度机制与评价协议论文冲击 *Nature Cities*** |

---

## 六、三级复现边界、诚实离线重算回执与 `v22.0` 本地提交 SHA-256 存证清单

### 6.1 三级复现边界

- **Tier A（完整 Git 仓库离线重算 `v22.0` 全部交付物）**：基于完整本地检出（含 `v8..v16` 与 `v20` 冻结证据 JSON、`v22_exact_pvals_preact_and_slot_audit.json`、`v20_paris_fix_complete_69_task_manifest.json`、`ne_110m_land.geojson`、真实三城 `.net.xml`、`tests/test_v10..v22`、`CascadeWaveTheorems.lean` 与 `scripts/paper_v22/`），一键离线重跑以下命令即可 100% 重算并校验全部 `v22.0` 交付物：
  ```powershell
  python scripts/paper_v22/run_v22_offline_reproduction_check.py
  ```
- **Tier B（上游远程只读审计与微观仿真再生）**：复现 `v22` 精确未舍入 $P$ 值、动作前命中与 20 历史末槽提取需只读访问归档 HPC/`gpu1` 分片并运行 [`extract_v22_zero_sim_audits.py`](../../scripts/paper_v22/extract_v22_zero_sim_audits.py)；复现 69 条派发动态清单需读取本地 `scheduleurm` 状态目录并运行 [`export_v22_paris_69_task_manifest.py`](../../scripts/paper_v22/export_v22_paris_69_task_manifest.py)；重跑底层微观仿真需安装 Eclipse SUMO 1.25.0 并运行 `scripts/remote/v8..v15` 及 `scripts/remote/v20_closure/`。
- **Tier C（上游公开现场档案）**：NGSIM（FHWA 2016）、UDOT Signal 7181、California TraffiDent（NeurIPS 2025 + XTraffic GitHub + 作者 Kaggle 入口，5 个实评月份）、Paris Open Data、Austin Open Data、Barcelona 2024 流量计与 40 城 OpenStreetMap 原始输入均来自公开官方档案。

### 6.2 实测前后复现对比回执（[`v22_reproduction_verification_receipt.json`](../../artifacts/remote_evidence/v22_closure_20261216/manifests/v22_reproduction_verification_receipt.json)）

- 文本 / CSV / JSON 产物：**`15/15` SHA-256 字节全等**；
- 图件 PNG 产物：**`7/7` SHA-256 字节全等**；
- 主文与 SI PDF 抽取全文 SHA-256、页数与 PyMuPDF 矢量绘图对象总数：**`2/2` 一致**（`manuscript_v22_nature_cities.pdf`: `15 pp`, `drawings=2,660`, `extracted_text_sha256:369a6efca1e5e264`; `supplementary_information_v22.pdf`: `35 pp`, `drawings=661`, `extracted_text_sha256:1c0fd6f9f2e2f4a2`；**显式声明不宣称 PDF 原始字节或逐像素全等**）；
- 全流程子步骤 `6/6` 返回码 `0`，末端 `verify_v22_scientific_integrity.py` 通过 **`TOTAL_ERRORS=0`**（Lean 4 `29/29`、pytest `131/131`、`5,808` Source Data 项零差），且 `verify_v21_scientific_integrity.py` 同步 **`TOTAL_ERRORS=0`**（零回退）。

### 6.3 本轮 `v22.0` 新增及更新文件 SHA-256 存证清单（共 51 个文件，全部纳入本次本地提交）

| 类别 | 文件路径 | SHA-256 前 16 位 | 字节数 |
| :--- | :--- | :--- | ---: |
| 触发独立审阅（Markdown，20 节） | `docs/audits/paper1_v21_independent_review_and_revision_plan_20261216.md` | `5b9ad1a77acc6794` | 42,801 |
| 触发独立审阅（20 页 PDF） | `output/pdf/paper1_v21_independent_review_and_revision_plan_20261216.pdf` | `a90ad9f221e15e1c` | 785,784 |
| 锁定执行方案（`P01–P12`） | `docs/first_paper_v22_targeted_pre_submission_revision_plan_2026-12-16.md` | `2ff8d470870d942a` | 7,302 |
| 精确 $P$ 值/动作前命中/末槽/缺失只读审计 JSON | `artifacts/remote_evidence/v22_closure_20261216/v22_exact_pvals_preact_and_slot_audit.json` | `21c1fe35ee319892` | 233,191 |
| 巴黎 69 条动态完整派发谱系清单 | `artifacts/remote_evidence/v22_closure_20261216/manifests/v20_paris_fix_complete_69_task_manifest.json` | `7c8fef9d1609f35f` | 101,156 |
| 离线确定性重算回执 | `artifacts/remote_evidence/v22_closure_20261216/manifests/v22_reproduction_verification_receipt.json` | `4c63abaca4008360` | 4,403 |
| 书目库（`50/50`，`38 DOI + 12 URL`，含 `Wen 2025 / Yang 2026`） | `paper/v22_verified_bibliography.json` | `f59310c7061d3de6` | 32,840 |
| 书目三轴核验档案（零 Axis A/B 矛盾） | `docs/audits/v22_bibliography_verification_archive.md` | `351daa3f1350831f` | 17,974 |
| 主文终稿 Markdown | `paper/manuscript_v22_nature_cities.md` | `58827fbf70c08386` | 64,424 |
| 主文终稿 LaTeX | `paper/manuscript_v22_nature_cities.tex` | `79115348eeddcc69` | 71,604 |
| 主文终稿 PDF（15 pp） | `paper/manuscript_v22_nature_cities.pdf` | `fc2d15f6b7c5f01e` | 788,773 |
| SI 终稿 Markdown | `paper/supplementary_information_v22.md` | `5442e411ab4bdd35` | 157,148 |
| SI 终稿 LaTeX | `paper/supplementary_information_v22.tex` | `2dd80a4704a82469` | 178,711 |
| SI 终稿 PDF（35 pp） | `paper/supplementary_information_v22.pdf` | `f9af9943f308e089` | 525,932 |
| 合同回归单测（10 项，`v10..v22` 共 131 项） | `tests/test_v22_scientific_contracts.py` | `76d7ca6a2c938e35` | 20,056 |
| 证据台账（`22.0.0`） | `evidence_ledger/claim_evidence_ledger.yaml` | `a79016d08aa0fbcb` | 13,145 |
| 项目工作记录 | `AGENTS.md` | `964eed4ea7ffa35f` | 182,577 |
| 本溯源与前后对比总报 | `docs/audits/paper1_v21_to_v22_comprehensive_traceability_and_comparison_report_20261217.md` | 本文件（随本次提交入库） | New |
| 构建、提取与校验脚本（10 个） | `scripts/paper_v22/{extract_v22_zero_sim_audits,export_v22_paris_69_task_manifest,build_v22_bibliography_and_archive,generate_nature_v22_figures,v22_fig56_panels,build_si_v22,build_manuscript_v22,build_nature_v22_pdfs,verify_v22_scientific_integrity,run_v22_offline_reproduction_check}.py` | `0fa24b0f` / `e68aa2a2` / `410e024e` / `62beace0` / `6ccb6c5f` / `01a48972` / `b5f1398f` / `b02f6801` / `3e9a1254` / `a37cec9d` | 10 files |
| 图件终稿（14 个） | `paper/figures_v22/Fig{1..6,S1_osm40}.{png,pdf}` | PNG `7/7` 离线重算 SHA-256 字节全等 | 14 files |
| Source Data（9 个） | `paper/source_data_v22/{Source_Data_Fig1..6,Source_Data_FigS1_osm40,Source_Data_Dictionary}.csv` + `plotted_series_manifest.json` | `128` 系列 / `2,632` 行 / `5,808` 项零差 | 9 files |
| 既有跨版本核心依赖 | `artifacts/remote_evidence/v8..v21`、`artifacts/local_data/real_osm_v4/*.net.xml`、`artifacts/local_data/global_osm_v9/ne_110m_land.geojson`、`scripts/remote/v8..v20`、`formal_proofs/CascadeWaveTheorems.lean`、`tests/test_v10..v21` | 已全部位于基线提交 `da97361` 及前序提交中且零改动 | Verified tracked |

---

## 七、投稿系统上线前作者端待确认项

以下项目须由通讯作者及全体作者于 *Nature Cities* 投稿系统填写签署，本轮未代填：

1. 作者姓名、署名顺序、所属单位、通讯作者邮箱与 CRediT 贡献声明；
2. 基金资助编号、利益冲突声明与按期刊政策如实填写的 AI 辅助工具使用披露；
3. 审稿期可实测打开的只读代码与数据仓库链接（含软件开源许可证及录用后公开 DOI 归档计划），并核实不含受限第三方原始数据的未授权再分发。
