# Paper 1 `15e6a0d`（`v17.0`）→ `v18.0` 完整推进、修改、科学依据与前后复现对比可追溯报告（2026-12-13 归档）

- **报告生成时间**：`2026-12-13 11:46:00 +0800`
- **审阅基线版本（`v17.0` 本地锚点）**：
  - **`15e6a0d`**（`15e6a0d697f1fb37d4cd65e1b912b26580f3995e`，`2026-12-11 16:09:02 +0800`，`feat(paper1-v17.0): zero-new-sim final alignment closure (J01-J10, 52/52 refs incl. Huang 2016, Lean 29/29, pytest 81/81, NGSIM/CA/hold alignment, Fig S1b 4-col & Fig 6 hist20 Source Data, offline 15/15+7/7+2/2 receipt, TOTAL_ERRORS=0)`）
  - 分支：`codex/v2.2-t1-integrated-v8`（**严格本地 commit，从未执行 `git push`**）
- **触发独立审阅来源**：GPT-6.2 Astra 对 `15e6a0d` 的独立审阅与定向修订建议（Markdown：[`paper1_v17_independent_review_and_revision_plan_20261211.md`](paper1_v17_independent_review_and_revision_plan_20261211.md)，`sha256:a2c6871710b5c817`，`32,844 B`；8 页 PDF：[`paper1_v17_independent_review_and_revision_plan_20261211.pdf`](../../output/pdf/paper1_v17_independent_review_and_revision_plan_20261211.pdf)，`sha256:632a3f015469ff45`，`366,032 B`；历史四维评分 **`8.5 / 8.0 / 8.5 / 8.0 = 8.25/10`**，总体判断：“建议定向修改后投《Nature Cities》，不建议原样提交，也不建议再跑仿真。”）
- **本轮执行方案**：[`first_paper_v18_final_scientific_alignment_plan_2026-12-13.md`](../first_paper_v18_final_scientific_alignment_plan_2026-12-13.md)（`sha256:ae4b245d28ae3851`，`10,398 B`，**零新仿真**，逐项闭环 **`K01–K10`**）
- **零新仿真与历史保全声明**：本轮严格遵从 Astra §1 与 §8 建议，**提交 `0` 条新 HPC/SUMO 仿真作业**；主仿真规模维持 `13,992` 次主试验（+ `1,000` 次辅助外生压力测试）及既有分列同种子反事实重放不变。经 `git diff --name-only 15e6a0d` 核实，全部既有 `v10 / v11 / v12 / v13 / v14 / v15 / v16 / v17` 主文、SI、图件、Source Data、脚本与历史方案**零改动原样保留（`0` 历史交付物被修改）**。
- **有界核验门禁范围声明**：[`verify_v18_scientific_integrity.py`](../../scripts/paper_v18/verify_v18_scientific_integrity.py) 返回 **`TOTAL_ERRORS=0`** 仅代表脚本内置的有界内部技术一致性断言全部通过（Lean 4 `29/29` 零警告零 `sorry` 零自定义公理、pytest `91/91` [含直接导入生产模块 `CausalClearanceDetector` 与 `run_v12_c1_causal_bifurcation_worker` 的实时断言]、格式与字数上限、`53/53` 顺排参考文献、禁用行话与 `v15/v16/v17` 回归正则、`5,404` 项 Source Data 逐点校验、SI PDF Fig. S1 矢量对象 `drawings=484` 与零占位符检查、无 `figures_v17` 残留引用检查、双 PDF 零右溢且零稀疏内页），**不等同于外部独立同行评审、53 篇文献逐句全文核验，或真实城市走廊现场控制闭环验证**。

---

## 一、总览与推进动因：`15e6a0d`（`v17.0`）→ `v18.0`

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
| **`15e6a0d`** | **`2026-12-11 16:09:02`** | **v17.0 最终口径对齐（本轮基线）** | `J01–J10`、NGSIM 双时钟分离、加州变窗 $2\Delta$、撤限流与观测解耦、恢复后保持期、Fig. S1b 4 列与 Fig. 6 20 历史差、`Huang 2016` 与 `52/52` 文献、`81/81` 单测 |
| **本轮 `v18.0` 本地提交** | **`2026-12-13`** | **v18.0 零新仿真投稿前最终科学口径对齐定稿** | 闭环 Astra `v17` **`K01–K10`**（巴塞罗那 Fig. 4b 七臂分离无覆写与对称区间、加州报警率 `12.38%`/PPV `26.69%`/基率 `8.95%`/弃权 `56.95%` 分母彻底分离、主表 1 加州双时钟拆行与精确整数楔区比 `2.91`/`1.88–4.67`、生产级 20-s 尾随均值恢复检测器与跨班参数直接导入实测、Fig. 4a 饱和色标与 Fig. 6 双对照直标、`S1a` 全 40 城 4 尺度导出、53 篇聚焦文献新增 `Heydecker 2004` + FHWA 2016 + Kaggle 入口 + `v17` 报告 `Huang` 题名勘误、诚实离线复现口径）、Lean `29/29`、`91/91` 单测、`TOTAL_ERRORS=0` |

### 1.2 推进动因与源码逐行核实（为什么必须做这一轮定向收口？）

GPT-6.2 Astra 对 `15e6a0d`（`v17.0`）的独立审阅确认了 `v17` 的实质进步——读者已可直接由 `Source_Data_Fig6.csv` 中 20 条历史配对差独立复算巴塞罗那主效应（均值 `13.958350`、$t_{19}$ 区间 `[6.424108, 21.492592]`、双侧精确 Wilcoxon 符号秩 `P = 0.0007896423`），且未发现编造主结果或隐匿不利结果的证据——但同时精准定位了 **3 项会直接改变读者科学判断的错归/分母错误** 与 **7 项生产方法、测试等价性、图表源数据、文献定位与归档精度缺口**（合计 **`K01–K10`**）。经逐行核对本仓库冻结源码与 JSON，Astra 查出的全部事实 **100% 属实**：

1. **巴塞罗那 1,350 场景策略错归与覆写（`§3.1`）**：核查 [`generate_nature_v17_figures.py`](../../scripts/paper_v17/generate_nature_v17_figures.py)（L748, L765, L779）与冻结汇总 `v8_r3_faithful_sumo_master_summary.json` 证实，在巴塞罗那 1,350 veh/h、360-s 封闭、20% 旁路场景中，固定保持（`Upstream_FixedHold`）为 **`+0.74% [+0.08, +1.44]%`**，波感知软保持（`SA_WH`）在 20% 旁路为 **`+0.93% [-0.25, +2.35]%`**、在 0% 旁路为 **`+6.64% [+5.02, +8.17]%`**，事后不保持对照（`Upstream_NoHold`）为 **`-0.73% [-1.20, -0.21]%`**。`v17` 制图器用 `-0.73%` 覆写了 `Upstream_FixedHold` 键，而正文与表 2 又把 `+0.74%` 误归给软保持；同时巴黎 `+4.48%–+19.11%` 仅覆盖压力控制臂（未列出软保持 `+3.75%/+5.71%`、固定保持 `+1.39%` 及跨零区间），盐湖城 0% 旁路压力基线（`-8.78% [-38.76, +32.61]%`、`-8.84% [-45.06, +47.34]%`）也未对称披露跨零区间。
2. **加州报警率与精确率分母混写（`§3.2`）**：核查 `v8_r2_ca_stopping_sharp_summary.json`（`online_aci_delayed_mondrian`）证实，`1,730 / 13,969 = 12.38%` 是全部发布中发出单一阳性 `{1}` 警报的比例（弃权 `{0,1}` 为 `56.95%`），`26.69%` 是有结局的 `1,727` 次单一阳性警报中实际阳性的比例（阳性预测值 PPV），对应有结局队列 `13,940` 次中的阳性基率 **`8.95%`**（`1,248 / 13,940`）。`v17` 写作“精确率从 12.38% 提升至 26.69%”属于概念与分母混用。
3. **加州主表 1 合行与楔区先舍入后除（`§3.3–§3.4`）**：`v17` 表 1 将发生起 5-min 传播队列（`67,249` 匹配对）与 $t_0+10\,\mathrm{min}$ 变窗预测队列（`13,969` 发布 / `13,940` 有结局）合并为一行；SI 第 67 行将回溯筛入写成“issue-eligible”；目录事件类型（`0.7583`）缺少版本到达时间却未与实时特征严格分栏；2024 年 11 月楔区按整数 `30/597` 对 `10/580` 末步舍入的精确粗率比应为 **`2.91`**（5 月精确范围 **`1.88–4.67`**），`v17` 报出的 `2.92` / `1.87–4.67` 来自先舍入百分比再相除。
4. **生产恢复检测器省略 20-s 尾随均值 + 跨班单测未调生产路径（`§4`）**：核查 [`run_v10_r3_same_clock_worker.py`](../../scripts/remote/v10_closure/run_v10_r3_same_clock_worker.py)（L256–308，`CausalClearanceDetector`）证实，生产恢复检测器对约 10-s 滞后队列中的**速度与蓄车密度比先求最近 20 个 1-s 观测的尾随均值**（`deque(maxlen=20)`），仅对停驶辆数取单个滞后瞬时读数（$\le 2$），在主动限流满 30 s 后须连续满足 15 拍（含首拍）或达到**自事件发生时刻起算**的 `t_0 + 660 s` 安全上限，随后转入保持期；核查 [`run_v12_c1_causal_bifurcation_worker.py`](../../scripts/remote/v12_closure/run_v12_c1_causal_bifurcation_worker.py)（L74–77, L712）证实，生产参数为 `GAMMA_LOCKED=0.04`、`CLIP=[0.001, 0.999]`、`Q_PROBE_LOCKED=0.20`，而 `v17` 单测手写了 $\gamma=0.05$、`[0.005, 0.50]` 及超界时间 `4500 → 5700 s`（实际每班截断于 `5399 s`，跨班传递的是同班已成熟、尚未在次班首发布前消费的反馈）。
5. **图件/源数据、文献归档与 PDF 复现表述尾项（`§5–§6`）**：`Fig. 4a` 缺少 $\ge 0.65$ 饱和提示（巴黎 4 边、巴塞罗那 2 边超限）与灰底未监测语义；`Source_Data_FigS1_osm40.csv` 的 `S1a` 缺少其余 20 城的 `L_all` 与 `L_major`；正文个别位置仍以 `post-green` 笼统概括两地或写 Lankershim“无信号资料”（实为本分析未使用逐周期执行相位日志）；`Heydecker (2004)` 更精准承接“动作不等于观测”，NGSIM 应按 FHWA 推荐年份标 `2016`（门户建于 `2017`），加州数据声明缺作者 Kaggle 入口；`v17` 溯源报告第 153 行存在 `Huang (2016)` 题名笔误；离线复现脚本需明示 PDF 比较仅为抽取文本、页数与 PyMuPDF 矢量绘图对象数，而非原始 PDF 字节或逐像素一致。
6. **本轮构建期自检额外拦截（视觉审图实测发现）**：`v18` 首次编译 PDF 后逐页审图时，发现 [`build_nature_v18_pdfs.py`](../../scripts/paper_v18/build_nature_v18_pdfs.py) 沿用了一行旧路径 `figures_v17/Fig{i}.pdf`，致使初版 `v18` PDF 内嵌了旧版图件；发现后立即改指 `figures_v18/Fig{i}.pdf`，并在构建器与校验器双侧增加硬断言禁用 `figures_v17`，重编后重新逐页目视确认新版 7 柱 Fig. 4b、饱和色标 Fig. 4a 与双对照 Fig. 6 全部实嵌生效。

---

## 二、`K01–K10` 逐项推进记录、具体修改、科学依据与核验证据

### 2.01 `K01`：巴塞罗那 1,350 七臂分离无覆写与巴黎/盐湖城对称区间

- **基线 (`v17.0`) 问题**：`Fig. 4b` 及 `Source_Data_Fig4.csv` 用 `Upstream_NoHold`（`-0.73%`）覆写了 `Upstream_FixedHold` 键；正文与 Table 2 将固定保持 `+0.74%` 误归给软保持；巴黎与盐湖城 0% 压力基线未对称披露跨零 95% 区间。
- **修改依据与科学理由**：直接核对 `v8_r3_faithful_sumo_master_summary.json` 与 `v10_master_statistics.json` 中各城各臂的精确均值与 95% 区间，保留全部 7 支独立策略臂并在同一标准下报告点估计方向与是否跨零，避免任何按策略名复算的错位或选择性提示。
- **本轮具体修改**：
  1. 在 [`generate_nature_v18_figures.py`](../../scripts/paper_v18/generate_nature_v18_figures.py) 将 `Fig. 4b` 扩展为 **7 支独立柱与 7 个独立 CSV 序列**（`Varaiya_2013_MP_Exact`、`Varaiya_2013_MP_IncAware_Exact`、`Gregoire_2015_CA_BP_Exact`、`Gregoire_2015_CA_BP_IncAware_Exact`、`SA_WH`、`Upstream_FixedHold`、`Upstream_NoHold`），同时呈现巴塞罗那 1,350 20% 旁路三臂（`+0.93%`、`+0.74%`、`-0.73%`）与 0% 旁路软保持（`+6.64%`）。
  2. 在 [`build_manuscript_v18.py`](../../scripts/paper_v18/build_manuscript_v18.py)（Results §4、Fig. 4b 图注、Table 2）同步全部精确数值与 95% 区间，并对巴黎各臂及盐湖城 0%（Varaiya `-8.78% [-38.76, +32.61]%`、Grégoire `-8.84% [-45.06, +47.34]%`、20% 固定保持 `-38.62% [-54.67, -14.56]%`）实行完全对称的跨零披露。
- **核验证据**：[`test_v18_scientific_contracts.py`](../../tests/test_v18_scientific_contracts.py) `test_01` 验证 `Source_Data_Fig4.csv` 7 序列完整无覆写及正文四数值精确呈现；[`Fig4.png`](../../paper/figures_v18/Fig4.png) 与主文 PDF 第 7、11 页目视验收通过。

### 2.02 `K02`：加州报警率（`12.38%`）、PPV（`26.69%`）、基率（`8.95%`）与弃权率（`56.95%`）分母分离

- **基线 (`v17.0`) 问题**：正文 Results §3 写作“精确率从 12.38% 升至 26.69%”，混淆全发布报警比例与有结局阳性预测值。
- **修改依据与科学理由**：`v8_r2_ca_stopping_sharp_summary.json` 明确记录 `n_issued = 13,969`、`singleton_pos_count (all) = 1,730`（`12.38%`）、`ambiguous_two_label_rate = 56.95%`、`n_observable = 13,940`、`n_pos = 1,248`（`8.95%`）、`singleton_pos_count (obs) = 1,727`、`singleton_pos_ppv = 26.69%`。
- **本轮具体修改**：采纳 Astra 建议的精确句式重写 Results §3 与 Fig. 3d 图注，彻底删除“precision (12.38%)”及“提升至”表述，四项指标各自标清精确分母。
- **核验证据**：`test_v18::test_02` 从冻结 JSON 重算并交叉断言正文文本与封禁回归词。

### 2.03 `K03`：主表 1 拆列加州双时钟、精确整数楔区粗率比（`2.91` / `1.88–4.67`）与目录类型分栏

- **基线 (`v17.0`) 问题**：主表 1 将加州传播与预报两套队列/时钟合为一行；SI 称回溯队列为 `issue-eligible`；Fig. 2b 楔区比值先舍入再相除得到 `2.92`（5 月 `1.87–4.67`）；Fig. 3b 将无到达时间戳的目录事件类型（`0.7583`）与实时线圈混排。
- **修改依据与科学理由**：传播队列由发生时刻 $t_0$ 起算（`67,249` 匹配对，5 个月），预报回放由 $t_0+10\,\mathrm{min}$ 发布（`13,969` 发布 / `13,940` 有结局，11 月）；11 月楔区整数比 $(30/597)/(10/580)=2.91457\dots \to 2.91$，5 个月精确整数比分别为 `2.66, 2.19, 1.88, 4.67, 2.91`；且异城粗粒度差异同时改变城市、时间格与指标，只有同一 NGSIM 虚拟线圈隔离时间聚合效应。
- **本轮具体修改**：在 Table 1 拆出 `California propagation (Fig. 2)` 与 `California forecasting (Fig. 3)` 两行；正文 Results §2、Methods §2 与 Fig. 2b 全部改用精确整数末步舍入 `2.91` 与 `1.88–4.67` 并显式标出独立分母 `30/597` vs `10/580`；Fig. 3b 增加 `Issue-time inputs | Catalog | Hindsight reference` 三栏分隔；SI 全部改为 `retrospectively admitted`。
- **核验证据**：`test_v18::test_03` 验证 5 月整数比与 Table 1 双行结构；主文 PDF 第 2、4、5 页目视复验通过。

### 2.04 `K04`：生产级 20-s 尾随均值恢复检测器对齐与直接导入生产代码实测

- **基线 (`v17.0`) 问题**：Methods §4、SI Note 2、Algorithm S2 与 Table S14 省略了滞后速度与蓄车密度比的 20-s 尾随均值，未区分瞬时滞后停驶数与自事件发生时刻起算的 `t_0 + 660 s` 超时，且 Table S3 误写 `900±30 s onset spacing`。
- **修改依据与科学理由**：直接读取 [`run_v10_r3_same_clock_worker.py`](../../scripts/remote/v10_closure/run_v10_r3_same_clock_worker.py)（L256–308）证实，按瞬时阈值重实现会在短脉冲波动下产生与生产代码不同的解除限流时刻。
- **本轮具体修改**：
  1. 在正文 Methods §4、SI Note 2、`Algorithm S2`（明确标示为方法伪代码，不冒称替代生产源码）、`Table S3`（独立 $\pm 30\,\mathrm{s}$ 扰动、相邻间隔 `840–960 s`）与 `Table S14` 1-to-1 补齐 20-s 尾随均值、瞬时停驶数 $\le 2$、30-s 锁定、含首拍连续 15 拍、自 $t_0$ 起算 660-s 上限及三时间戳语义。
  2. 在 [`tests/test_v18_scientific_contracts.py`](../../tests/test_v18_scientific_contracts.py) 新增 `test_04_production_causal_clearance_detector_20s_trailing_mean`，直接导入生产类 `CausalClearanceDetector`，构造瞬时恢复与 20-s 尾随均值精确分叉的秒级人工观测序列，实测确认生产检测器在 `t = 727 s`（而非瞬时规则的 `714 s`）结束主动阶段、巴塞罗那在 `t = 755 s` / 盐湖城在 `t = 787 s` 结束保持期，并独立验证自事件发生起算的 `t = 1260 s = t_0 + 660 s` 超时上限。
- **核验证据**：`test_v18::test_04` 实测通过；SI PDF 第 6 页视觉复验通过。

### 2.05 `K05`：跨班反馈验证直接导入生产 `v12` 参数与合法班次时序

- **基线 (`v17.0`) 问题**：`test_v17::test_03` 采用手写辅助函数与非生产参数（$\gamma=0.05$、裁剪 `[0.005, 0.50]`），并构造跨越 `5399 s` 班界成熟的事件，未真实覆盖生产更新路径。
- **修改依据与科学理由**：直接核查 [`run_v12_c1_causal_bifurcation_worker.py`](../../scripts/remote/v12_closure/run_v12_c1_causal_bifurcation_worker.py)（L74–77, L712），验证实际跨班机制是“第 1 班末槽在同班 `<= 5399 s` 成熟、随后在第 2 班首发布前按绝对时钟出队消费”。
- **本轮具体修改**：在 [`tests/test_v18_scientific_contracts.py`](../../tests/test_v18_scientific_contracts.py) 新增 `test_05_production_v12_cross_shift_conformal_update_and_clipping`，直接导入生产常量 `GAMMA_LOCKED = 0.04`、`CLIP_LO = 0.001`、`CLIP_HI = 0.999`、`Q_PROBE_LOCKED = 0.20` 与生产分位函数 `conformal_quantile_standard_augmented` / `conformal_quantile_capped`，对合法第 1 班末槽事件（$t_0 = 3300\,\mathrm{s}$、于 `4500 s <= 5399 s` 同班成熟、于第 2 班首槽 `6060 s` 前出队）实测确认探测臂裁剪至 `0.001` 且增广分位返 `1.0`、删失臂保持 `0.10` 不变。
- **核验证据**：`test_v18::test_05` 实测通过（在保留 `test_v17` 零改动前提下实现真实生产路径测试）。

### 2.06 `K06`：Fig. 4a 饱和色标与灰底语义、Fig. 6 双对照直标、`S1a` 全 40 城 4 尺度导出与精准用词

- **基线 (`v17.0`) 问题**：`Fig. 4a` 未标明 $\ge 0.65$ 色标饱和（巴黎 4 边、巴塞罗那 2 边超限）与灰底未监测语义；`Fig. 6` 仅部分角落标注对照；`Source_Data_FigS1_osm40.csv` `S1a` 缺少其余 20 城的 `L_all` 与 `L_major`；个别位置仍以 `post-green` 统称两地或写 Lankershim“缺乏官方信号日志”。
- **本轮具体修改**：
  1. `Fig. 4a` 色标改用 `extend="max"` 箭头并标注 `Sim. peak occ. (>=0.65 sat.)` 与 `Grey: unmonitored streets`，图注同步披露超限边数；`Fig. 6` 所有子图显式标清对照策略（`Probe − Cens.`、`vs Fixed`、`Probe − Always: +5.73 [+0.79, +10.66] (> 0)`、`Probe − Cens.: +3.03 [-2.40, +8.46] (spans 0)`）；`Source_Data_Fig6.csv` `6a_hist20_paired` 的 `aux` 注明 `archived_hist_diffs_0p001_res` 并区分 $t_{19}$ 均值区间与 Wilcoxon 对称检验 $P$ 值。
  2. `Source_Data_FigS1_osm40.csv` 的 `S1a` 完整导出全部 **40 城 × 4 种间距尺度**（`global_40_L_all_m`、`global_40_L_sig_unbranched_m` [Nairobi 留空]、`global_40_L_sig_dir_m`、`global_40_major_median_m`），与 `S1b` 20 城展示子集明确分列。
  3. 全稿统一用 `post-release` 作为两地共享上位词（仅对 Peachtree 使用 `post-green`），并将 Lankershim 精确表述为 `our analysis did not use cycle-by-cycle executed signal logs`。
- **核验证据**：`test_v18::test_06, test_07, test_08` 锁定；主文 PDF 第 7、10 页与 SI 第 24–25 页目视复验通过。

### 2.07 `K07`：`53/53` 聚焦文献新增 `Heydecker (2004)`、引言三步重排、FHWA 2016 / Kaggle 入口与勘误透明归档

- **基线 (`v17.0`) 问题**：引言第 2 段将多种文献混写且第 4 段复述摘要数字，统计引文未分句精确归属；缺少区分检测刺激、状态估计、反馈与控制目标的交通信号经典前作 `Heydecker (2004)`；NGSIM 沿用 2017 年门户创建年；加州数据声明缺作者 Kaggle 入口；`v17` 溯源报告第 153 行存在 `Huang (2016)` 题名笔误。
- **本轮具体修改**：
  1. 在 [`build_v18_bibliography_and_archive.py`](../../scripts/paper_v18/build_v18_bibliography_and_archive.py) 新增经官方出版页元数据与摘要核验的 **`Heydecker, B. G. (2004)`**（*J. Intell. Transp. Syst.* **8**, 63–76, DOI `10.1080/15472450490437762`）；将 `ngsim2017` 更新为 FHWA 推荐年份 `2016 (portal record created 2017)`；在 `gou2025_traffident` 与 Data Availability 补录作者 Kaggle 入口（`https://www.kaggle.com/datasets/gpxlcj/xtraffic/`）及 5 个实评月份；在 `arora2026_nc` 注记中明确 2026 Author Correction 仅更正亚特兰大高速公路编号、不影响试验结论；在 [`v18_bibliography_verification_archive.md`](v18_bibliography_verification_archive.md) 透明登记 `v17` 报告第 153 行 `Huang (2016)` 题名笔误勘误。
  2. 按 Astra §6 的三步结构精炼重写引言（**`293 w`**）：(1) 限流保护 vs 放行观测量化的核心矛盾；(2) 精确分句衔接回溢检测、双重控制（`Huang 2016`）、刺激/反馈/目标分离（`Heydecker 2004`）、在线选择与延迟反馈及反事实共形推断（`Bao`、`Wang & Simeone`、`Lei & Candès`）与实地外溢试验（`Arora 2026`）；(3) 现场档案界定可观测性、同历史走廊仿真量化代价归属，将次要数字回归图表。
- **核验证据**：`test_v18::test_09, test_10` 锁定；`53/53` 顺排引用零缺口零未解析键。

### 2.08 `K08–K10`：全套构建、PDF 嵌图纠偏、有界门禁（`TOTAL_ERRORS=0`）与诚实离线复现

- **本轮具体修改**：完成 [`build_manuscript_v18.py`](../../scripts/paper_v18/build_manuscript_v18.py)、[`build_si_v18.py`](../../scripts/paper_v18/build_si_v18.py)、[`build_nature_v18_pdfs.py`](../../scripts/paper_v18/build_nature_v18_pdfs.py)、[`verify_v18_scientific_integrity.py`](../../scripts/paper_v18/verify_v18_scientific_integrity.py) 与 [`run_v18_offline_reproduction_check.py`](../../scripts/paper_v18/run_v18_offline_reproduction_check.py)；修复初版 PDF 构建器沿用 `figures_v17` 路径并加硬断言封禁；从 SI Note 2 正文中剔除内部 `.py` 文件名；删除临时预览目录 `paper/pdf_preview_v18/`；同步更新 [`evidence_ledger/claim_evidence_ledger.yaml`](../../evidence_ledger/claim_evidence_ledger.yaml)（`18.0.0`）与 [`AGENTS.md`](../../AGENTS.md)。
- **核验证据**：
  - Lean 4 **`29/29`**（零警告/零 `sorry`/零自定义公理）；
  - `pytest` **`91/91`**（`v10=12, v11=10, v12=9, v13=10, v14=10, v15=10, v16=10, v17=10, v18=10`）；
  - `verify_v18_scientific_integrity.py` **`TOTAL_ERRORS=0`**；
  - 确定性离线全量重算：**`15/15` 文本/CSV/JSON SHA-256 字节全等、`7/7` PNG SHA-256 字节全等、`2/2` PDF 提取全文 SHA-256 / 页数 / PyMuPDF 矢量对象数一致**（明确声明不宣称 PDF 原始字节或逐像素全等）。

---

## 三、`v17.0`（`15e6a0d`）vs `v18.0` 全维度前后对比表

| 对比维度 | `v17.0` 基线（`15e6a0d`） | **`v18.0` 终稿（本轮）** | 实质变化与科学依据 |
| :--- | :--- | :--- | :--- |
| 新增 HPC/SUMO 仿真数 | `0`（零新仿真） | **`0`（零新仿真）** | 严格遵循 Astra §1 & §8 定点收口建议 |
| 巴塞罗那 1,350 360-s 策略归属 | 固定保持 `+0.74%` 误归软保持；Fig. 4b 用 `-0.73%` 覆写 `Upstream_FixedHold`（6 序列） | **7 独立柱 / 7 独立 CSV 序列无覆写**：固定保持 `+0.74%`（20%）、软保持 `+0.93%`（20%）与 `+6.64%`（0%）、事后不保持 `-0.73%`（20%）；巴黎与盐湖城 0% 对称披露跨零区间 | 彻底消除干扰读者策略判断的首号错误 |
| 加州报警率、PPV 与主表 1 | 误写“精确率从 12.38% 升至 26.69%”；Table 1 合并两队列；11 月楔区 `2.92`（5 月 `1.87–4.67`） | **分母彻底分离**（`12.38%` 报警率 / `56.95%` 弃权 / `26.69%` 有结局 PPV / `8.95%` 基率）；**Table 1 拆为两行**；整数末步舍入精确粗率比 **`2.91`**（5 月 **`1.88–4.67`**）；`0.7583` 目录类型单列 | 消除报警率与精确率混淆及双时钟合行错误 |
| 恢复检测器与跨班测试真实性 | 漏写 20-s 尾随均值与自 $t_0$ 起算 660-s 超时；跨班单测使用手写函数与 $\gamma=0.05$ | Methods/SI/Algorithm S2/Table S14 完整写明 **20-s 尾随均值 + 瞬时停驶 $\le 2$ + 自 $t_0$ 超时 + 三时间戳**；`Table S3` 修正 `840–960 s`；`test_04`/`test_05` **直接导入生产代码**实测 | 文本、伪代码与生产代码达成 1-to-1 机械对齐 |
| Lean 4 形式化定理数 | `29/29`（零警告/零 `sorry`/零公理） | **`29/29`（零警告/零 `sorry`/零公理；Table S1 行 29 保持整数域严格限定）** | 数学底座保持完整无回退 |
| 合同回归单测 (`pytest`) | `81/81`（`v10..v17`） | **`91/91`**（`v10=12, v11=10, v12=9, v13=10, v14=10, v15=10, v16=10, v17=10, v18=10`） | 新增 10 项 `K01–K10` 永久合同，其中 2 项直调生产模块 |
| 参考文献数与核心对话 | `52/52`（缺 `Heydecker 2004`；NGSIM 标 2017；缺 Kaggle 入口） | **`53/53` 聚焦顺排**（新增 `Heydecker 2004`；NGSIM 更新 FHWA `2016`；加州补 Kaggle 入口与实评月份；透明勘误 `v17` `Huang` 题名笔误） | 补齐“动作不等于观测”交通信号经典前作与可直达数据入口 |
| 主文字数与 PDF 版面 | 15 pp (`774,832 B`), Title `66 ch`, Abstract `149 w`, Intro `309 w`, Disc `421 w`, MainProse `3,395 w`, MainInclCapsTables `4,547 w`, Methods `1,538 w` | **16 pp (`779,318 B`), Title `66 ch`, Abstract `143 w` (`<=150`), Intro `293 w`, Disc `422 w`, MainProse `3,462 w` (`<=3,500`), MainInclCapsTables `4,730 w`, Methods `1,632 w` (`<=3,000`), `0` 右溢 `0` 稀疏页** | 引言/摘要更精炼，同时披露纯正文与含图表总字数（不假定编辑部计数器完全相同） |
| 补充材料页数、算法与图 S1 | 26 pp (`466,727 B`), `631` 矢量图元；S1a 缺 20 城 `L_all`/`L_major` | **26 pp (`469,663 B`), `631` 矢量图元；`algorithm2e` S1/S2（pp. 5–6，明示 S2 为方法伪代码）补齐 20-s 均值与超时起点；p. 24 实嵌 Fig. S1 (`drawings=484`)；p. 25 完整 4 列 `Table S19`；`0` 右溢 `0` 稀疏页** | 保持 26 页紧凑版面，全面对齐生产检测器细节 |
| Source Data 规模与逐点一致性 | `7` CSV / `106` 系列 / `2,383` 行 / `4,401` 数值格 + `839` 文本标签 = `5,240` 项 | **`7` CSV / `109` 系列 / `2,464` 行 / `4,484` 数值格 + `920` 文本标签 = `5,404` 项** | Fig. 4b 增补独立 `Upstream_FixedHold` 与 0% `SA_WH` 序列；Fig. S1a 补全 40 城 × 4 尺度；Fig. 6 `6a_hist20_paired` 注明 `0.001` 归档精度 |
| 离线确定性前后复现回执 | `15/15` + `7/7` + `2/2`（表述易被误解为 PDF 字节全等） | **`15/15` 文本/CSV/JSON 字节全等 + `7/7` PNG 字节全等 + `2/2` PDF 抽取文本/页数/矢量对象数一致**（显式排除 PDF 字节/像素全等宣称） | 复现口径精确无夸大 |
| 既有 `v10–v17` 历史保全 | 零改动 | **零改动（`0` 历史交付物被修改）** | 保持完整演化可追溯链 |

---

## 四、聚焦 `53/53` 参考文献演化、双轴核验台账与历史笔误透明勘误

完整 53 篇逐条记录归档于 [`v18_bibliography_verification_archive.md`](v18_bibliography_verification_archive.md) 与 [`v18_verified_bibliography.json`](../../paper/v18_verified_bibliography.json)。

- **新增直接前作（+1，官方出版页面元数据与摘要核验）**：
  - `heydecker2004_feedback`：`Heydecker, B. G. Objectives, stimulus and feedback in signal control of road traffic. *J. Intell. Transp. Syst.* **8**, 63–76 (2004).` DOI `10.1080/15472450490437762`（明确区分信号控制中的检测刺激、状态估计、反馈与控制目标，直接承接本稿“撤去限流不等于自动观测队尾”的交通控制谱系）。
- **重点修订与精确核对条目（原位更新）**：
  - `huang2016_dualcontrol`：`Huang, W., Viti, F. & Tampère, C. M. J. A dual control approach for repeated anticipatory traffic control with estimation of network flow sensitivity. *J. Adv. Transp.* **50**, 1386–1412 (2016).` DOI `10.1002/atr.1407`（**透明勘误说明**：`v17` 主文第 18 条及 `v17_verified_bibliography.json` 题名本身准确，但 [`paper1_v16_to_v17_comprehensive_traceability_and_comparison_report_20261211.md`](paper1_v16_to_v17_comprehensive_traceability_and_comparison_report_20261211.md) 第 153 行曾误录为宏观基本图题名；在不改动历史提交 `15e6a0d` 的前提下，已在 [`v18_bibliography_verification_archive.md`](v18_bibliography_verification_archive.md) 及本报告中公开更正）。
  - `ngsim2017`：按 FHWA ITS DataHub 官方推荐引用更新为 `2016; portal record created 2017`（DOI `10.21949/1504477`），范围说明精确限定为“Lankershim 分析未使用逐周期执行相位日志”。
  - `gou2025_traffident`：补录作者数据集入口 `https://www.kaggle.com/datasets/gpxlcj/xtraffic/` 及实评 5 个月份（2023 年 5/10 月，2024 年 5/10/11 月），避免读者仅凭论文 DOI 无法定位相同数据文件。
  - `arora2026_nc`：保留其 2026 Author Correction（DOI `10.1038/s44284-026-00480-6`），并明示该更正仅修正亚特兰大高速公路编号、不影响原试验结果。
- **双轴独立计数（严禁混为一轴，直接由 `paper/v18_verified_bibliography.json` 实时统计）**：
  - **`verification_tier`（文献核验层级，合计 `53`）**：`official_metadata_and_abstract = 36`、`fulltext_relevant_sections = 10`、`author_manuscript_and_metadata = 3`、`repository_record_and_metadata = 3`、`official_metadata_only = 1`；
  - **`claim_support_status`（论点支撑审计状态，合计 `53`）**：`carried_forward_not_fulltext_audited = 31`、`primary_source_verified = 5`、`abstract_verified = 4`、`verified_for_specific_claim_in_v13 = 3`、`verified_for_specific_claim_in_v14 = 3`、`abstract_and_intro_verified = 2`、`verified_for_specific_claim_in_v16 = 2`、`verified_for_specific_claim_in_v15 = 1`、`verified_for_specific_claim_in_v17 = 1`、`verified_for_specific_claim_in_v18 = 1`。

---

## 五、形式化证明（Lean 4 `29/29`）、方法伪代码与合同单测（`91/91`）

1. **Lean 4 形式化证明（[`formal_proofs/CascadeWaveTheorems.lean`](../../formal_proofs/CascadeWaveTheorems.lean)，`29/29`）**：
   - `lean formal_proofs/CascadeWaveTheorems.lean` 返回码 `0`，零警告、零代码 `sorry`、零自定义 `axiom`；`Table S1` 第 29 行保持严格限定至整数域代数等价与 `(0, 200, 1, 5, 40)` 数值反例校验。
2. **标准 `algorithm2e` 方法伪代码（SI pp. 5–6）**：
   - `Algorithm S1` 保留 5-s 持续全窗内定义与合法贯通轨/内链敏感性算子；
   - `Algorithm S2` 明确标注为方法伪代码（不宣称替代完整生产代码），补齐 20-s 滞后尾随均值、瞬时滞后停驶数 $\le 2$、自 $t_0$ 起算 660-s 安全上限及恢复后保持期状态流转。
3. **累计合同单测套件精确统计（`91/91` 实测全通过）**：
   - `test_v10_scientific_contracts.py`：**`12`**
   - `test_v11_scientific_contracts.py`：**`10`**
   - `test_v12_scientific_contracts.py`：**`9`**
   - `test_v13_scientific_contracts.py`：**`10`**
   - `test_v14_scientific_contracts.py`：**`10`**
   - `test_v15_scientific_contracts.py`：**`10`**
   - `test_v16_scientific_contracts.py`：**`10`**
   - `test_v17_scientific_contracts.py`：**`10`**
   - `test_v18_scientific_contracts.py`：**`10`**（其中 `test_04` 直调生产类 `CausalClearanceDetector`，`test_05` 直调生产 `v12` 常量与分位函数）
   - 合计：`12 + 10 + 9 + 10 + 10 + 10 + 10 + 10 + 10 =` **`91/91` 全通过**。

---

## 六、四项写作纪律与版面视觉复验记录

1. **彻底清除内部词汇与工程文件泄漏**：正文、Methods、SI 与词典中清零 `scheduleurm`、`hard gate`、`fallback`、`Static_Mondrian_1`、原始 OSM 边号、修订日志及生产 `.py` 脚本名（如 `run_v10_r3_same_clock_worker.py`），并在 `verify_v18` 中永久正则拦截。
2. **少防御、不少报**：保留改变城市决策的核心负面与边界证据（官方开绿后无首次跨口、盐湖城三目标阴性覆盖 `< 90%`、巴黎停止、巴塞罗那全网 `+13.96` 与横街双对照 `+5.73` vs `+3.03`），删除方法与结果段中与论证无关的重复数字和计算过程日志。
3. **结论 → 依据 → 精确条件**：每项结果首句直给核心效应，紧跟精确时钟、分母、对照策略与交通条件；引言按“实际选择 → 直接前作边界 → 观测与反事实分工”收紧至 `293` 词。
4. **视觉验收与构建漏洞拦截记录**：运行 `build_nature_v18_pdfs.py --render-previews` 后逐页核查主文 pp. 1, 2, 4, 7, 10, 11 与 SI pp. 6, 24–25 及 `Fig2 / Fig4 / Fig6`；首次核查主文第 7 页即发现 PDF 内嵌了旧版 `figures_v17/Fig4.pdf`，立即定位修复 `build_nature_v18_pdfs.py` 并加双侧 `figures_v17` 禁用断言，重编后再次逐页目视确认新版 7 柱 Fig. 4b、饱和色标 Fig. 4a、双对照 Fig. 6、微调后无拥挤的 Fig. 2b 面板标 `b` 与 SI 第 24 页矢量地图全部正常，随后清理临时预览目录 `paper/pdf_preview_v18/`。

---

## 七、与三篇已发表 *Nature Cities* 论文的客观四维对标（严格沿用 Astra 原标尺）

严格沿用 Astra 原始四列标尺与三篇已发表论文精确分项锚点（主观评审标尺，非录用概率）：

| 论文 / 版本 | 重要性与深度 | 创新与贡献 | 可读性 | 期刊匹配度 | 均分 | 客观定位与剩余差距 |
| :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| Arora et al. (*Nat. Cities*, 2026) 十城导航干预 | 9.0 | 8.5 | 8.5 | 9.5 | **8.88** | 强在十城真实在线导航交替试验与实测邻近外溢 |
| Wang, Saiz & Li (*Nat. Cities*, 2024) 全球城市自然分割 | 8.5 | 8.5 | 8.5 | 9.0 | **8.63** | 强在全球大规模跨城统一实证指标 |
| Fang et al. (*Nat. Cities*, 2026) 306 城洪水级联损失 | 8.5 | 8.0 | 8.0 | 9.0 | **8.38** | 同属模型反事实，强在广域跨城覆盖与本地/外溢账本清晰 |
| 本稿 `v12.0`（Astra 独立评审） | 8.0 | 7.5 | 6.5 | 8.0 | 7.50 | — |
| 本稿 `v13.0`（Astra 独立评审） | 8.5 | 7.5 | 7.0 | 8.0 | 7.75 | — |
| 本稿 `v14.0`（Astra 独立评审） | 8.5 | 8.0 | 7.5 | 8.0 | 8.00 | — |
| 本稿 `v15.0`（Astra 独立评审） | 8.5 | 8.0 | 8.0 | 8.0 | 8.13 | 受限于 SI 物理错漏、Fig. S1 占位符、时钟归属与 Source Data 缺口 |
| 本稿 `v16.0`（Astra 独立评审） | 8.5 | 8.0 | 8.5 | 8.0 | 8.25 | 清晰度提升，但存在双时钟、加州变窗、观测与撤限流分离硬伤 |
| 本稿 `v17.0`（Astra 独立评审） | 8.5 | 8.0 | 8.5 | 8.0 | **8.25** | 补齐 20 历史差与观测边界，但存在 Fig. 4b 策略错归、加州警报率误写与检测器 20-s 均值遗漏 |
| **本稿 `v18.0`（本轮有界自评，非独立评审）** | **8.5** | **8.0–8.5** | **8.5–9.0** | **8.0–8.5** | **~8.38–8.50** | **清除全部策略错归与分母混写，完成生产代码直测、`Heydecker 2004` 谱系补全与图文直读减负；机制与反事实账本细度可与 Fang 等对标，但在真实道路大规模闭环干预证据上客观低于 Arora/Wang，不宣称四维全面领先** |

**改进上限的诚实判断**：在“城市交通机制与反事实评价协议”定位下，进一步增加离线模拟或定理数已无实质增益；若未来拟升级为“真实事故清障后跨口失供实测”或“现场部署无害配时处方”，必须另行开展具备真实清障时钟、逐周期执行相位与独立队尾观测的真实道路现场研究，不应据此无限期推迟首篇投稿。

---

## 八、三级复现边界、诚实离线重算回执与 `v18.0` 核心交付 SHA-256 清单

### 8.1 三级复现边界

- **Tier A（完整 Git 仓库离线重算 `v18.0` 全部交付物）**：基于完整本地检出（含已入库的 `v8..v16` 冻结证据 JSON、`artifacts/local_data/global_osm_v9/ne_110m_land.geojson` 底图、跨版本合同测试引用的既有脚本、Lean 4 源码与 `scripts/paper_v18/`），一键离线重跑以下命令可 100% 重算并校验全部 `v18.0` 交付物：
  ```powershell
  python scripts/paper_v18/run_v18_offline_reproduction_check.py
  ```
- **Tier B（原始微观仿真再生）**：重跑 3 城走廊 SUMO 轨迹需安装 Eclipse SUMO 1.25.0 并运行仓库已归档的 3 城 `.net.xml` 场景与 `scripts/remote/v8..v15` 工作器。
- **Tier C（上游公开现场档案）**：NGSIM（FHWA 2016）、UDOT Signal 7181、California TraffiDent（NeurIPS 2025 + 作者 Kaggle 入口，5 个实评月份）、Paris Open Data、Austin Open Data、Barcelona 2024 流量计与 40 城 OpenStreetMap 原始输入均来自公开官方档案。

### 8.2 实测前后复现对比回执（[`v18_reproduction_verification_receipt.json`](../../artifacts/remote_evidence/v18_closure_20261213/manifests/v18_reproduction_verification_receipt.json)）

- 文本 / CSV / JSON 产物：**`15/15` SHA-256 字节全等**；
- 图件 PNG 产物：**`7/7` SHA-256 字节全等**；
- 主文与 SI PDF 抽取全文 SHA-256、页数与 PyMuPDF 矢量绘图对象总数：**`2/2` 一致**（`manuscript_v18_nature_cities.pdf`: `16 pp`, `drawings=2,569`, `extracted_text_sha256:94c85c9801454626`; `supplementary_information_v18.pdf`: `26 pp`, `drawings=631`, `extracted_text_sha256:8565cb6df67d69b7`；**显式声明不宣称 PDF 原始字节或逐像素一致**）；
- 全流程子步骤 `6/6` 返回码 `0`，末端 `verify_v18_scientific_integrity.py` 通过 **`TOTAL_ERRORS=0`**。

### 8.3 本轮 `v18.0` 新增及更新文件 SHA-256 存证清单（全部纳入本次本地提交）

| 类别 | 文件路径 | SHA-256 前 16 位 | 字节数 |
| :--- | :--- | :--- | :---: |
| 触发独立审阅（Markdown） | `docs/audits/paper1_v17_independent_review_and_revision_plan_20261211.md` | `a2c6871710b5c817` | 32,844 |
| 触发独立审阅（8 页 PDF） | `output/pdf/paper1_v17_independent_review_and_revision_plan_20261211.pdf` | `632a3f015469ff45` | 366,032 |
| 锁定执行方案（`K01–K10`） | `docs/first_paper_v18_final_scientific_alignment_plan_2026-12-13.md` | `ae4b245d28ae3851` | 10,398 |
| 书目库（`53/53`） | `paper/v18_verified_bibliography.json` | `535dd4aae4958357` | 31,344 |
| 书目核验档案（含 `v17` 勘误） | `docs/audits/v18_bibliography_verification_archive.md` | `955212ef8af99f8d` | 15,121 |
| 主文终稿 Markdown | `paper/manuscript_v18_nature_cities.md` | `fcacb262faac4dcc` | 64,410 |
| 主文终稿 LaTeX | `paper/manuscript_v18_nature_cities.tex` | `67e0f32560dc4719` | 71,801 |
| 主文终稿 PDF（16 pp） | `paper/manuscript_v18_nature_cities.pdf` | `a4e3391cd3cd1be6` | 779,318 |
| SI 终稿 Markdown | `paper/supplementary_information_v18.md` | `8530a060a77cead9` | 112,089 |
| SI 终稿 LaTeX | `paper/supplementary_information_v18.tex` | `50d0423e51e41ddc` | 128,345 |
| SI 终稿 PDF（26 pp） | `paper/supplementary_information_v18.pdf` | `4baaedf5a41e35c3` | 469,663 |
| 合同回归单测（10 项，含生产直测） | `tests/test_v18_scientific_contracts.py` | `0484363c79eeb119` | 14,635 |
| 离线确定性重算回执 | `artifacts/remote_evidence/v18_closure_20261213/manifests/v18_reproduction_verification_receipt.json` | `61ac8f8b8f5f0eb3` | 4,278 |
| 证据台账（`18.0.0`） | `evidence_ledger/claim_evidence_ledger.yaml` | `91dd165f1313e51c` | 9,814 |
| 项目工作记录 | `AGENTS.md` | 本轮顶部增补 `v18.0` 摘要（保留全部 `v17` 及以前记录） | Updated |
| 本溯源与前后对比总报 | `docs/audits/paper1_v17_to_v18_comprehensive_traceability_and_comparison_report_20261213.md` | 本文件（随本次提交入库） | New |
| 构建与校验脚本（8 个） | `scripts/paper_v18/{build_v18_bibliography_and_archive,generate_nature_v18_figures,v18_fig56_panels,build_si_v18,build_manuscript_v18,build_nature_v18_pdfs,verify_v18_scientific_integrity,run_v18_offline_reproduction_check}.py` | `c5ee3c13` / `b8d873e4` / `571f61a4` / `ea7ed15f` / `5df2007b` / `a1eff79e` / `18c8e597` / `4f217eb1` | 8 files |
| 图件终稿（14 个） | `paper/figures_v18/Fig{1..6,S1_osm40}.{png,pdf}` | PNG `7/7` 离线重算 SHA-256 字节全等 | 14 files |
| Source Data（9 个） | `paper/source_data_v18/{Source_Data_Fig1..6,Source_Data_FigS1_osm40,Source_Data_Dictionary}.csv` + `plotted_series_manifest.json` | `109` 系列 / `2,464` 行 / `5,404` 项零差 | 9 files |
| 既有跨版本核心依赖 | `formal_proofs/CascadeWaveTheorems.lean` (`db2f2f130231207e`)、`artifacts/remote_evidence/v8..v16`、`artifacts/local_data/global_osm_v9/ne_110m_land.geojson`、`scripts/remote/v8..v15`、`tests/test_v10..v17` | 已全部位于基线提交 `15e6a0d` 及前序提交中且零改动 | Verified tracked |

---

## 九、投稿系统上线前作者端待确认项

以下项目须由通讯作者及全体作者于 *Nature Cities* 投稿系统填写签署，本轮未代填：

1. 作者姓名、署名顺序、所属单位、通讯作者邮箱与 CRediT 贡献声明；
2. 基金资助编号、利益冲突声明与按期刊政策如实填写的 AI 辅助工具使用披露；
3. 审稿期可实测打开的只读代码与数据仓库链接（含软件开源许可证及录用后公开 DOI 归档计划），并核实不含受限第三方原始数据的未授权再分发。
