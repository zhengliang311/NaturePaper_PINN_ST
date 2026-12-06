# 首篇论文 `ee28e29 / 40b2cf1 / 3c0960c`（v8.0 / v9.0）至 `v10.1` 全链路科学闭环、同钟三城迁移、IPW 留出探测修复与修改依据溯源总报告（2026-12-06）

> **文档编号**：`AUDIT-TRACE-P1-ee28e29-to-v10_1-20261206`  
> **分支**：`codex/v2.2-t1-integrated-v8`  
> **基线锚点**：`ee28e29`（v8.0，2026-12-05 12:06）、`40b2cf1`（v9.0，2026-12-05 15:04）、`3c0960c`（v9.0 审计闭环，2026-12-05 17:04）  
> **本轮核心里程碑提交**：  
> - `8f1f564`（2026-12-05 23:55）：**v10.0** — 逐项关闭 GPT-6 Astra 34 页独立审稿报告全部 `I9-01..I9-10`、`C01..C09` 及附录 A–E 问题（`+5,420` 次真 OSM SUMO、Boeing 2025 连通分量 40 城三尺度 OSM、19 条 Lean 4 定理、54/54 顺排文献）；  
> - `1111b6a`（2026-12-06 10:30）：**v10.1** — 修复对抗式七维自查捕获的全部 `BUG-1..4` 与 `6,940 → 6,620` 算术口径、扩容 `Introduction`/`Discussion`（`MainProse = 3,412 <= 3,500` 词）、新增 `V10.1-A` 随机留出探测 + Horvitz–Thompson IPW 动作删失修复（+ Lean 4 第 20 条定理）及 `V10.1-B` 官方 2024 巴塞罗那 `aforaments` 线圈 `IMD` + Paris/Barcelona `3,120` 次同钟在线闭环迁移；  
> - **本溯源归档提交**：固化本完整总报告、用实时 `scheduleurm` `queue_dump` 刷新全量 `226` 条精确节点作业台账（消除 `"hpc_node001_007"` 占位符并补录 `t44732–t44735`），并补充归档官方巴塞罗那 2024 原始线圈 CSV（`1.99 MB`）与原始 OSM（`0.96 MB`），保障全链 100% 离线可复现。  
> **触发依据**：  
> 1. GPT-6 Astra 针对 `ee28e29/40b2cf1/3c0960c` 的 34 页独立科学审阅与修订报告 [`paper1_v9_independent_review_and_revision_plan_20261205.md`](paper1_v9_independent_review_and_revision_plan_20261205.md)（PDF：[`output/pdf/paper1_v9_independent_review_and_revision_plan_20261205.pdf`](../../output/pdf/paper1_v9_independent_review_and_revision_plan_20261205.pdf)；审稿人工夹具：[`paper1_v9_independent_review_20261205_assets/`](paper1_v9_independent_review_20261205_assets/)）；  
> 2. 预注册修订方案 [`docs/first_paper_v10_same_clock_scientific_closure_plan_2026-12-05.md`](../first_paper_v10_same_clock_scientific_closure_plan_2026-12-05.md)（`V10-0`–`V10-7`，锁定假说、目标、时钟、对照与证伪标准）；  
> 3. `v10.0` 定稿后按 *Nature Cities* 七维标准与 GPT-6 Astra 第 9 节精确评分标尺开展的对抗式自查。  
> **当前最新终稿交付**：主文 [`paper/manuscript_v10_nature_cities.pdf`](../../paper/manuscript_v10_nature_cities.pdf)（**14 页，814,742 B，0 右溢**；Title 74 字符零标点 / Abstract 141 词 / Intro 375 词 / Discussion 524 词 / MainProse 3,412 词 ≤ 3,500 / Methods 1,272 词 / 54/54 顺排文献）、补充材料 [`paper/supplementary_information_v10.pdf`](../../paper/supplementary_information_v10.pdf)（**11 页，199,333 B，0 右溢**；Notes 1–7）、6 幅主图 [`paper/figures_v10/Fig1..6.{png,pdf}`](../../paper/figures_v10/)（含 6 面板 `Fig5 a–f`）、7 份全量非抽样 CSV [`paper/source_data_v10/`](../../paper/source_data_v10/)（含 `Source_Data_Dictionary.csv`）、Lean 4 **20/20 定理** [`formal_proofs/CascadeWaveTheorems.lean`](../../formal_proofs/CascadeWaveTheorems.lean)（`0 sorry` / `0` 自定义公理 / `0` 警告）、契约单测 [`tests/test_v10_scientific_contracts.py`](../../tests/test_v10_scientific_contracts.py)（**12/12 通过**）、有界完整性门禁 [`scripts/paper_v10/verify_v10_scientific_integrity.py`](../../scripts/paper_v10/verify_v10_scientific_integrity.py)（**`TOTAL_ERRORS=0`**）。

---

## 一、总览与两轮推进动因：`ee28e29/40b2cf1/3c0960c` → `8f1f564`（v10.0）→ `1111b6a`（v10.1）

### 1.1 完整本地 Git 提交链（严格本地提交，从未 `git push`）

| 提交哈希 | 本地时间 | 版本里程碑 | 变更规模 | 核心定位 |
| :--- | :--- | :--- | :--- | :--- |
| `ee28e29` | 2026-12-05 12:06 | **v8.0**（基线起点） | 67 files, `+68,173 / -80` | 关闭 v7 审稿 `F01–F24`，新增零调参巴塞罗那迁移与静态 H2→H3 耦合 |
| `40b2cf1` | 2026-12-05 15:04 | **v9.0**（基线主稿） | 42 files, `+11,293 / -31` | 新增全球 40 城双尺度 OSM 与 1,000 次连续 90-min 外生警报闭环 |
| `3c0960c` | 2026-12-05 17:04 | **v9.0 审计闭环**（Astra 审阅 HEAD） | 溯源总报 + 40/40 v9 台账 | GPT-6 Astra 34 页独立审稿报告锚定提交 `3c0960c8b9122470b57fc06e895f8db859c8ce54` |
| **`8f1f564`** | 2026-12-05 23:55 | **v10.0**（同钟科学闭环） | 76 files（相对 `3c0960c`） | 完整执行 `V10-0`–`V10-7`，关闭全部 `I9-01..I9-10`、`C01..C09` 及附录 A–E，`+5,420` 次真 OSM SUMO |
| **`1111b6a`** | 2026-12-06 10:30 | **v10.1**（精修 + IPW + 三城同钟） | 37 files, `+9,508 / -417` | 关闭 `BUG-1..4` 与 `6,940→6,620` 算术口径，扩容 Intro/Discussion，`+3,120` 次 Paris/BCN 同钟 + IPW 留出探测 + Lean `theorem_5e`（`3c0960c..1111b6a` 累计涉及 **88** 个文件） |
| **本提交** | 2026-12-06 17:1x | **v10.1 完整溯源与离线依赖归档** | 总报告 + 226 条 live 台账 + 官方 BCN CSV/OSM | 补全 `ee28e29/40b2cf1/3c0960c → v10.1` 详尽溯源总报、实时 `queue_dump` 节点台账与 100% 离线复现原始依赖 |

### 1.2 两轮推进的科学动因（为什么要做这些改动？）

1. **第一轮动因（`3c0960c` v9.0 → `8f1f564` v10.0，由 GPT-6 Astra 34 页独立审稿直接驱动）**：
   - Astra 充分肯定了 `ee28e29 → 3c0960c` 的 8 项真实修复（UDOT 2018 关系表连接与撤回旧楔形、精确 $O((N+M)\log(N+M))$ 秩和极值 AUROC、停时保留已观测阳性、前期缺测有效掩码、`86/86 s` 连续最大绿监控、Grégoire Eq. 5 标量形状、v8 900 次车辆对账、v9 1,000 次连续队列动态压力测试），明确指出**未发现主观造假或作弊证据**。
   - 但 Astra 也精准指出了 **5 项足以动摇核心结论的客观错配**（评 `v9.0` 为 **`6.5 / 6.5 / 7.5 / 7.0`**，均分 `6.88 / 10`，建议实质性大修）：
     1. **目标与时钟替换（`I9-05`, `I9-06`, `C03`）**：加州 `Info-2` 在事故后 **10 分钟**预测“已登记事故是否引发上游拥堵”，而 v9 动态实验把 `Y=0` 替换成“无事故道路”，并在 **30 秒**直接抽样外生混淆字符串，既未运行真实预测器也未做在线延迟 ACI。
     2. **混策略盈亏阈值与单位错配（`C02`, `C06`）**：`8.7%` 混用 `SA_WH` 误报成本与 `FixedHold` 收益；`13.4%` 混用冻结 `SA_WH_Dir` 成本与校准 `SA_WH_Dir` 收益；正文把每班次均值（`-11.4`）误拼接每警报 bootstrap CI（`[-23.7, +14.4]`）。
     3. **事后重构“统一定律”与 40 城拓扑实现缺陷（`C04`, `§6.2`）**：巴塞罗那预定 `wave-hold` 收益未成立（`+0.74%..+0.93%`）；`compute_v9_40city_dual_scale.py` 网格候选搜索缺少 `cos(lat)` 缩放（在纬度 `48.85°` 漏合并相距 `16.809 m` 的两点）、未按 Boeing (2025) 拆分立体交叉高架、缺少严格 `4×4 km` 多边形裁剪。
     4. **聚合压力近似与混杂双模式对照（`C01`, `C05`）**：v8 压力控制含 `positive_truncate=True`（改变 Varaiya 2013 Eq. 21 有符号 `argmax`）、用整段车辆数替代分转向队列 `x(l,m)`、平局采用保持当前相位而非工作守恒；v9 两个动态模式同时改变旁路率（`20%` vs `0%`）与控制器（`FixedHold` vs `SA_WH_Dir`）。
     5. **物理端点、观测算子、形式化边界与体例瑕疵（`I9-01..I9-10`, `C07..C09`, 附录 A–E）**：Lankershim 将“零严格首次跨界”写成“零跨界”（省略 `20` 次红灯前已跨、`16` 次复通后仍跨）；Peachtree `Int5 NB` `100` 是车道-帧而非车辆数；Lankershim 10-s FNR 为 `1/274 = 0.36%`、Peachtree 300-s 为空分母 `NA (0/0)`；UDOT CTM 实为 `dx ≈ 29 m`（误写 `15 m`）且五模型各自拒收流量不等；漏显 Paris 1-h 窄阴影反转（`-8.72 pp, P=0.0192`）；固定模型 AUROC 敏感性界误写为信息论 `cap`；参考文献未严格按首次出现顺排。

2. **第二轮动因（`8f1f564` v10.0 → `1111b6a` v10.1，由对抗式 *Nature Cities* 七维自查直接驱动）**：
   - 关闭全部 Astra 审稿项后，我们对 `v10.0` 按 *Nature Cities* 顶刊录用门槛进行了逐行对抗式自审，识别出：
     - **4 处微瑕疵（`BUG-1..4`）**：SI Note 2 加州尖锐界表回退值残留、Methods/SI Grégoire Eq. 5 公式遗漏转向存在指示符 $d_{a,b}$、`Live_Conformal_1` 班内单侧更新律未显式说明、Abstract 量纲措辞与 `"new"` 修订痕迹词；
     - **叙事深度偏压缩**：`Introduction`（`262` w）与 `Discussion`（`221` w）对城市治理、传感基建 ROI、公交/应急/减碳与 MPC/RL 定位展开不足；
     - **两大高杠杆科学缺口**：① `v10.0` 虽然诚实暴露了**动作删失漂移**（`92.1% → 81.4%`），却把它留成未解开放问题；② 同钟在线闭环仅在 Salt Lake City 单城运行，且巴塞罗那需求仍停留在合成高峰 `1,350 veh/h`。
   - 于是完整执行 **`BUG-1..4` + `Intro/Discussion` 扩容 + `V10.1-A`（IPW 随机留出探测 + Lean 4 `theorem_5e`）+ `V10.1-B`（官方巴塞罗那 2024 `aforaments` 线圈 `IMD` + Paris/BCN `3,120` 次同钟迁移）**。

### 1.3 全阶段执行管线总表（`V10-0` 至 `V10.1` 归档）

| 阶段 | 隶属版本 | 核心任务 | 计算载体 / `scheduleurm` 批次 | 关键验收产出 |
| :--- | :--- | :--- | :--- | :--- |
| **V10-0** | v10.0 | 预注册方案；Lean 4 扩至 `19` 定理（修正 `5a` 删 `"uniquely"` + 新增 `theorem_5d`）；`10/10` 生产反例单测 | 本地 `lean` / `pytest` | `CascadeWaveTheorems.lean`（19 定理）、`test_v10_scientific_contracts.py`（10/10） |
| **V10-1A/B/C** | v10.0 | NGSIM `542` 车长包络 + 三端点 + `Int5` 独立车；UDOT 5 模型共享 CTM 准入入流；Boeing (2025) 40 城三尺度 OSM 重建 | `gpu2`（`t44568–t44570`, r2 `t44684–t44685`） | `v10_r1_ngsim_ambiguity_summary.json`、`v10_r1_udot_matched_boundary_summary.json`、`v10_r1_40city_boeing_morphology.json` |
| **V10-2A** | v10.0 | 三城真转向级有符号 Varaiya (2013 Eq. 21) & Grégoire (2015 Eq. 5/Alg. 1) 基准（`640` 次） | HPC `node001..007`（26 个有效 done 分片，`t44571..t44695`） | `v10_master_statistics.json` (`v10_2a`)；精确清单集合相等 |
| **V10-2B** | v10.0 | SLC 严格同策略、同参数、同旁路 $\mathrm{PPV}^*$（`dur ∈ {0, 120, 180, 360} s`，`960` 次） | HPC `node001..007`（25 个有效分片 + `t44729` 修复） | `v10_master_statistics.json` (`v10_2b`)；精确清单集合相等 |
| **V10-3** | v10.0 | SLC 同目标同钟在线闭环（`500` 特征库 + `2,600` 纯 $2\times 2$ 单事故 + `720` 连续 90-min 在线班次 = `3,820` 次） | HPC `node001..007`（10 + 52 + 40 = 102 个 done 分片） | `v10_master_statistics.json` (`v10_r3_same_clock_bridge`)；`CausalClearanceDetector` 200/200 恢复退出 |
| **V10-4** | v10.0 | 服务器端统一统计汇总 + v9 `1,000` 次只读审计与单位修复 | HPC `run_v10_master_analysis.py` | `v10_master_statistics.json`（2.94 MB，10,000 次 bootstrap） |
| **V10-5–V10-7** | v10.0 | 6 幅主图 + 非抽样 Source Data + 字典 + 54/54 顺排文献 + 双册 PDF 零右溢 + 提交 `8f1f564` | 本地 Python + XeLaTeX | `TOTAL_ERRORS=0`，`8f1f564` |
| **V10.1-BUG1..4** | v10.1 | 修复 4 项自查微瑕疵 + `6,940→6,620` 算术纠偏 + 扩容 `Intro`/`Discussion` + `test_12` | 本地 Python + `pytest` | `MainProse = 3,412 <= 3,500` 词，`12/12` 单测 |
| **V10.1-A** | v10.1 | 随机留出探测 + Horvitz–Thompson IPW 动作删失修复（1,000 MC）+ Lean 4 第 20 条定理 `theorem_5e` + `test_11` | HPC `run_v10_1_holdout_probing_ipw.py`（18.59 s）+ 本地 `lean` | `v10_1_slc_holdout_probing_ipw_summary.json`、`20/20` Lean 定理 |
| **V10.1-B** | v10.1 | 官方巴塞罗那 2024 `aforaments` 下载存证 + Paris（`1,400`）& BCN 核心 IMD（`1,400` + `320` 固定 360-s）= `3,120` 次真 OSM SUMO | 本地 CKAN 审计 + HPC `t44765–t44824`（**`60/60 done`**）+ 远端合并（3.82 s） | `v10_1_barcelona_official_aforaments_2024.json`、`v10_1_multicity_same_clock_summary.json` |
| **V10.1-PACK** | v10.1 | 升级 6 面板 `Fig5 (a–f)` + SI 新增 4 张大表 + 双册 PDF 零右溢 + 逐页视觉抽检 + 提交 `1111b6a` & 本归档提交 | 本地 Python + XeLaTeX + PyMuPDF | `TOTAL_ERRORS=0`（14 pp 主文 + 11 pp SI），`226` 条 live `queue_dump` 台账 |

### 1.4 精确仿真次数与安全核验算术总账（零重复、零虚计）

| 子实验套件 | 所属版本 | 类别 | 运行次数 | 有效分片 | 瞬移 | 安全违例 | 碰撞 | `summary.xml` 双重对账 | `demand_hash` 不变 |
| :--- | :--- | :--- | ---: | ---: | ---: | ---: | ---: | :---: | :---: |
| `V10-2A` 三城精确转向级压力基准 | v10.0 | 基准 | 640 | 26 | 0 | 0 | 2（含于 `r2` 6 次） | 100% | 100% |
| `V10-2B` SLC 严格同策略 $\mathrm{PPV}^*$ | v10.0 | 基准 | 960 | 25 | 0 | 0 | 4（含于 `r2` 6 次） | 100% | 100% |
| `V10.1-B` BCN 核心 IMD 固定 360-s 4 车道 | v10.1 | 基准 | 320 | 4 | 0 | 0 | **0** | 100% | 100% |
| **小计：固定场景压力与 $\mathrm{PPV}^*$ 基准** | — | — | **1,920** | **55** | **0** | **0** | **6** | **100%** | **100%** |
| `V10-3 C1` SLC 同钟特征库（500 真实封堵） | v10.0 | 同钟闭环 | 500 | 10 | 0 | 0 | 含于 `c1+c3` 4 次 | 100% | 100% |
| `V10-3 C3` SLC 纯 $2\times 2$ 单事故（200 测试） | v10.0 | 同钟闭环 | 2,600 | 52 | 0 | 0 | 4（`c1+c3` 合计） | 100% | 100% |
| `V10-3 Shifts` SLC 连续 90-min 在线班次（40 班次） | v10.0 | 同钟闭环 | 720 | 40 | 0 | 0 | **0** | 100% | 100% |
| `V10.1-B` Paris 同钟迁移（`869.8 vph`，300 封堵） | v10.1 | 同钟闭环 | 1,400 | 28 | 0 | 0 | **0** | 100% | 100% |
| `V10.1-B` BCN 核心 IMD 同钟迁移（`1,874.9 vph`，300 封堵） | v10.1 | 同钟闭环 | 1,400 | 28 | 0 | 0 | **0** | 100% | 100% |
| **小计：三城同目标同钟在线闭环** | — | — | **6,620** | **158** | **0** | **0** | **4** | **100%** | **100%** |
| **主试验总计（`1,920 + 6,620`）** | v10.0 + v10.1 | **主试验** | **8,540** | **213** | **0** | **0** | **10** | **100%** | **100%** |
| `v9` 外生警报 90-min 压力测试（只读审计） | v9.0 降级 | 辅助（SI Note 7） | 1,000 | 20 | 0 | 0 | 0 | 旧运行期已清临时 XML | 100% |
| **全项目纳入统计总计** | — | — | **9,540** | **233** | **0** | **0** | **10** | 主试验 100% | **100%** |

> 注：以上均**不包含**已被纠偏取代的诊断/试跑任务（如 v9 首轮 `t44473–t44492`、v10 孤儿/重跑分片、v10.1 `t44735` 冒烟），绝不把修复前后或重跑混作独立重复。

---

## 二、逐项推进与修改记录及其科学依据矩阵

### 2.1 第一轮：信息边界与反馈时钟审稿项（`I9-01` – `I9-10`，v9.0 → v10.0）

| 编号 | Astra 审稿核心指正（`3c0960c` 问题） | 修改的科学依据与理由（为什么要改） | 落地修改（代码 / 实验 / 文本） | 关键量化结果与代码/证据锚点 |
| :--- | :--- | :--- | :--- | :--- |
| **I9-01** | AUROC `"cap"` 将固定模型敏感性区间误写成信息论上限 | 固定特征与固定学习器在缺失标签下的 Manski 极值区间仅刻画该管线的标签不确定性，不等于所有可能模型的 Bayes 上限；同样 6-m 线圈 25% 占有率仅是阈值规则 | 全文删除 `"capping ... AUROC"` 等上限措辞；正文与 SI Note 2 严格界定为“固定特征—学习器管线的缺失标签敏感性界”与“固定 25% 阈值规则” | `Info-2` `0.7484 [0.7451, 0.7495]`（$2^{29}$ 补全）；`manuscript_v10_nature_cities.md`、`supplementary_information_v10.md` Note 2 |
| **I9-02** | 加州实时预警对象仍依赖事后最终目录与母事件合并 | TraffiDent 公开目录在归档时已完成跨记录归并与筛选，不能等同于未经归并的原始现场 911 报警流 | 加州部分明确限定为基于公开 TraffiDent 目录的条件回放队列；在 **V10-3 新增真实物理封堵闭环** 中完全基于实时注册封堵与 $t_0+60\text{ s}$ 因果特征执行 | CA 72,348 发布（回放）与三城 `6,620` 次真实封堵闭环严格分层披露 |
| **I9-03** | 阴性 `complete/clean` 与实际 `>=75%` 有效窗规则冲突 | 允许最高 25% 缺测的阴性窗不应笼统称为“完全完整/无缺测” | 正文、Methods、SI Note 2 统一精确写明：阴性成熟需清障后至少 **`75%`** 有效 5-min 时段无越界 | `v8_r2_ca_stopping_sharp_summary.json`、`build_manuscript_v10.py` |
| **I9-04** | 月末 `pending=0` 易误解为全部警报在末次发布前已更新 | 在线队列中“末次发布后仍有已成熟待消费回调”与“跨出月末边界”是两个不同计数 | 精确拆分披露 `2024-11`（`13,969` 发布）全部四项计数并在 `Fig. 3c` 标注 | **`13,924`** 次更新、**`16`** 条末次发布后待处理、**`0`** 条越出月末、`29` 条（`0.21%`）删失 |
| **I9-05** | v9 并非执行真实预测器的端到端闭环 | v9 直接抽样加州混淆矩阵字符串，未在仿真环内运行实时特征提取、分类器推理或在线校准 | **新建 V10-3 同目标同钟在线闭环**（`run_v10_r3_same_clock_worker.py` 在 TraCI 内逐拍提取 20 个因果特征并推理 L2 逻辑回归）；将 v9 1,000 次降级为 **SI Note 7 辅助外生警报压力测试** | SLC `3,820` 次（含 40 班次 720 次实时连续闭环）+ v10.1 Paris/BCN `2,800` 次 = `6,620` 次 |
| **I9-06** | 桥接发生目标、时钟（`10 min → 30 s`）与风险群体替换 | 高速 10-min 拥堵风险不可等价替换城市 30-s 无事故/封堵判别，否则因果链断裂 | 全部 `6,620` 次同钟运行均以**真实注册物理车道封堵**（$\Delta \in [60, 540]\text{ s}$）为样本；在 $t_{\mathrm{issue}}=t_0+60\text{ s}$ 预测同一物理目标 $\max_{t>t_{\mathrm{issue}}}\rho_{\mathrm{crit}}(t)\ge\theta$ 并即时触发上游截流 | SLC `0.9057` AUROC（$\theta=0.65$）；Paris `0.8273`（$\theta=0.45$）；BCN `0.7359`（$\theta=0.9737$） |
| **I9-07** | 动作退出接收先知清障时刻；双模式混杂旁路与控制器 | 真实信号机不知晓真实清障时刻 `inc_end_s`；同时改变旁路与控制器无法识别各自独立因果效应 | 实现 **`CausalClearanceDetector`**（基于下游检测器恢复 + `t_0+660 s` 安全上限）；构建**纯 $2\times 2$ 因子设计**（`0%/20%` 旁路 × `FixedHold/SA-WH Dir`），并列报告因果与先知退出 | SLC `200/200` 恢复退出（中位滞后 `-5..-6 s`，0 安全上限停滞）；纯因子主效应 `-25.44 / -28.22 veh-h` ($P\le 3.1\times 10^{-10}$) |
| **I9-08** | 低误报收益未必是共形特有，缺等动作率概率阈值对照 | 任何高阈值稀疏触发器都能降低误报延误；必须分离“稀疏触发效应”与“共形自适应覆盖效应” | 增设 **`EqualRate_Prob_MatchedTest`**（与 ACI `{1}` 完全相同动作次数 `43/200`）；同步检验**参考反馈** vs **动作删失反馈** | 等动作率均值仅差 **`-0.26..-0.30 veh-h`**（班次 `-164.54` vs `-164.41`），诚实归因：**均值省延来自稀疏触发，ACI 的独特价值是 `+15%` 激增下恢复 `90.0%` 阳性覆盖（静态 `83.3%`）**；暴露动作删失漂移 `92.1%→81.4%` |
| **I9-09** | Lean 命题范围扩大、`theorem_5a` 误写 `"uniquely"`、`theorem_3` 归因误用 | 存在并列分数时极值赋值不唯一；`theorem_3` 证明的是提前量单调性而非线圈时间冲刷 | 删除 `"uniquely"`；SI Note 1 逐条列出全部形式化定理的精确命题与范围边界（显式声明非 PDE 熵解或闭环稳定性）；核准 CA `Info-2` 极值位置 | `k_min = 17, k_max = 12`；`CascadeWaveTheorems.lean`（v10.0 19 条 → v10.1 20 条） |
| **I9-10** | `2024-11` 经多轮迭代复用，不可再称全新独立验证 | 虽未泄漏训练集标签，但跨 v7→v10 多轮建模决策已反复观察该月指标 | 正文、Methods 与 SI Note 2 统一改称为“跨多轮建模迭代复用的时序留出回放月” | `build_manuscript_v10.py`、`build_si_v10.py`、`claim_evidence_ledger.yaml` |

### 2.2 第一轮：控制算法、盈亏阈值与仿真对账审稿项（`C01` – `C09`，v9.0 → v10.0）

| 编号 | Astra 审稿核心指正（`3c0960c` 问题） | 修改的科学依据与理由 | 落地修改 | 关键量化结果 |
| :--- | :--- | :--- | :--- | :--- |
| **C01** | 压力控制仍含正截断与整边聚合，非精确原版 Varaiya / Grégoire | Varaiya (2013) Eq. (21) 为**有符号**权重（下游拥堵可产生负权重从而向后传递限流）；Grégoire (2015) Alg. 1 需分转向存在指示符 $d_{a,b}$ 与工作守恒平局破除 | **V10-2A（`640` 次）** 重写 `run_v10_r2_movement_and_ppv_worker.py`：真分转向路径队列 `x(l,m)`、无正截断有符号 Varaiya Eq. (21)、分转向 Grégoire Alg. 1 + 工作守恒平局破除 | **重大诚实修正**：SLC `0%` 旁路下**未告知**精确 Varaiya (`-8.78%`) 与 Grégoire (`-8.84%`, 70% 胜率) 远胜旧截断版（`+46.1..+55.4%`）及局部关停 `IncAware`（`+36.81% / +35.83%`）；Paris 仍净害（`+4.48..+19.11%`）；BCN `1,350 vph` Grégoire `+9.59..+10.21%`（0% 胜率），Varaiya 持平（`-0.12..+3.22%`） |
| **C02** | `8.7% / 13.4%` 盈亏 $\mathrm{PPV}^*$ 混用不同策略/参数代价 | $p G_{\mathrm{TP}} - (1-p)C_{\mathrm{FP}} > 0$ 仅当 $G_{\mathrm{TP}}$ 与 $C_{\mathrm{FP}}$ 来自**同一控制器、同一参数状态、同一旁路与改道设定**时成立 | 新增 Lean 4 **`theorem_5d_matched_policy_breakeven_ppv`**；**V10-2B（`960` 次）** 全配对重算 `dur ∈ {0, 120, 180} s` vs `360 s` | `dur=0`：`FixedHold@20%` **`8.95% [4.91, 26.87]`**（无改道 `13.05%`）、`FixedHold@0%` **`15.70%`**、`SA_WH_Dir@0%` 校准 **`13.06%`** / 冻结 **`24.13%`**、对称冻结 `SA_WH@0%` 永不盈亏平衡；真实短事故 `120/180 s` 骤降至 **`0.0%–6.7%`** |
| **C03** | 加州非拥堵 $Y=0$ 误映射为“无物理事故” | 已登记事故的真实非传播事件仍存在短时/局部车道损失，其截流误报代价远低于空路误报 | 同钟闭环全部 140 个 SLC 测试阴性均为真实物理封堵；实测计算经验同策略 $\mathrm{PPV}^*$ | `b20_SA_WH_Dir` 下真实 $Y=0$ 的 $C_{\mathrm{FP}}=-0.24$（$\mathrm{PPV}^*=0.0\% \ll p_0=30\%$），故 **`Always_Meter (-39.14 veh-h)` 持平先知 (`-38.97`) 并优于保守 `{1}` (`-14.42`)** |
| **C04** | Barcelona 预定 `wave-hold` 未成立，三模态“操作定律”属事后重构 | 预注册假设未通过必须明确记录为“未获证实”，不能事后重命名新规律为原假设验证 | 撤回 `"unified operating law"`，改称 **scenario-conditioned triage matrix**（Table 1）；显式标注 BCN `1,350 vph` `wave-hold` 未证实、`NoHold (-0.73%)` 为事后结果；`Fig5f` 断开冻结与校准点连线 | 后续 `v10.1` 证明 `1,874.9 vph` 核心 IMD 下该事后 `NoHold` 收益彻底反转为 `+29.90%`！ |
| **C05** | “双稳态 / 多小时 / 旁路不可或缺”缺乏滞回识别 | 未证明双稳态滞回环不能用 `bistability`；90-min 班次不能称 `multi-hour` | 全文删除 `bistability` / `multi-hour`；以客观终点指标刻画高延误尾（`>500 veh-h` 班次、`endHalt`、`arr10m`）；纯 $2\times 2$ 分离控制器与旁路主效应 | `b20_SA_WH_Dir` `Always_Meter` 将 `>500` 班次从 `18→14`、末态停车 `167.7→135.9`、末 10 min 到达 `350→413`；纯旁路绕行基准代价 `+14.64 veh-h` |
| **C06** | v9 收益单位混用（每班次均值拼接每警报 CI） | 每班次含 3 个警报槽，方差与均值的尺标相差 3 倍 | 服务器端 `run_v10_master_analysis.py` 同步输出单位一致的**每班次**与**每警报/每事故**均值及 10,000 次百分位 bootstrap CI | v9 `bypass20_fixedhold` `Conformal_1` 修正为 **`-11.38 [-67.62, +43.51]` veh-h/班次**（`-3.79 [-22.54, +14.50]` /警报）；v10 90-min 班次 `b0_SA_WH_Dir` **`-164.54 [-334.60, -30.52]` veh-h/班次**（`-54.85`/事故） |
| **C07** | Common-OD 公式遗漏正部截断 `max(0, ·)` | 数学公式必须与代码逐符号一致，并核查截断前后差异 | Methods 精确写出 $d_i^+ = \max(0, \min(t_{\mathrm{arr},i},H)-t_{\mathrm{dep},i}-\min(T_{\mathrm{free},i}^{\mathrm{base}}, H-t_{\mathrm{dep},i}))$，SI Note 3 并列报告未截断有符号和 | 截断前后差异 $\le 0.01$ veh-h |
| **C08** | v9 回退独立 `summary.xml` 车辆守恒对账 | 仅读 `tripinfo.xml` 无法防静默缺车或瞬移漏报 | 全部 **`8,540`** 次 v10/v10.1 主试验强制 `tripinfo.xml` + `summary.xml` 双重对账（缺文件/不守恒直接报错，`test_05` 覆盖）；SI Note 7 透明注明 v9 临时 XML 已于旧运行期清理 | **`8,540 / 8,540` `all_summary_xml_verified = True`** |
| **C09** | 合并仅核行数快照而非精确清单集合相等 | 重复键+缺键可凑出相同总行数 | 为 R2 (`1,600`)、C1 (`500`)、C3 (`2,600`)、Shifts (`720`) 生成预注册 `.jsonl` 预期清单并验证 `exact_set_equality = True` | 实检捕获 `d0_fa_b1` 1 处基线哈希不一致并重跑 `t44729` 修复至 `100%` 闭合 |

### 2.3 第一轮：传播端点、多城实证、Boeing 2025 40 城形态学、文献与体例（附录 A–E）

| 主题 | `3c0960c`（v9.0）问题 | 科学依据与修改措施 | 精准验证结果 |
| :--- | :--- | :--- | :--- |
| **两波公式 ($x_0 \ge 0$)** | 边界条件需与 Lean 逐符号对齐 | 统一写为 $x^* = w(x_0+s\Delta)/(w-s)$、$\Phi=(x_0+s\Delta)/L$、$\Psi=\Phi+s/w$、$\tau_{\mathrm{obs}}=(L/s)(\Psi-1)$，界定割线公式 $\bar{w}_{\mathrm{sec}}$ 为平均服务态近似 | 与 `theorem_1d` 逐符号一致 |
| **NGSIM 歧义与端点** | 未传播 542 实体车长歧义；混用“零跨界”；`Int5 NB` 帧/车混说；空分母报 `0.0%` | `run_v10_ngsim_ambiguity_audit.py` 输出 `[min, tie-break, max]` 三套包络、拆分三类跨界端点、区分独立车辆与车道-帧、空分母严格输出 `NA` | Peachtree `>=5 m: 26–27/147–148`、`>=10 m: 16–18`（max `+44.7 m`）；`Int5 NB` **`100` 帧 = `25` 辆独立车**；Lankershim **`20/246` 红灯前已跨 / `16/246` 复通后仍跨 / `0/246` 严格首次跨**；6-m 线圈 Peachtree `300s = NA (0/0)`、Lankershim `10s = 0.36% (1/274)`、`30s = 0.89% (1/112)` |
| **UDOT 同入流算子** | 5 模型各自拒收流量不等；误写 $\Delta x = 15\text{ m}$ | `run_v10_udot_same_operator.py` 强制 5 模型共享同一 CTM 准入入流，如实声明各模型原生状态→占有率映射差异 | `3.864%` 共享上限、**`0.0 veh` 额外差异**；$\Delta x_{\mathrm{eff}} = 28.96/29.72\text{ m}$；RMSE：`0.6573 → 0.6541 (-0.50%) → 0.5000 (-23.93%) → 0.4590 (-30.18%) → 0.4484 (-31.78%, r=0.634)` |
| **Paris & Austin 档案** | 漏显 Paris 窄阴影反转；缺具体数据集 ID；Austin 误提按日 bootstrap | 正文、`Fig. 2c` 与 SI Note 2 显式披露窄阴影反转；补齐全部官方 ID；Austin `N=50` 仅报精确 McNemar | Paris 窄阴影 **`6.04% (9/149)` vs `14.77% (22/149)`（`-8.72 pp`, CI `[-15.48, -1.46]`, `P=0.0192`）**；Austin `18.0% vs 20.0%`（`P=1.0`） |
| **40 城 OSM 拓扑** | 缺 `cos(lat)` 缩放（`48.85°` 漏 `16.809 m` 对）；欧氏合并高架；无裁剪；仅双尺度；`Africa & ME` 错标 | `run_v10_40city_boeing_topology.py` 采用局部 UTM + Boeing (2025) 连通分量 25-m 合并（最短路 `>40 m` 拆分）+ Liang–Barsky `4×4 km` 严格裁剪 + 新增信号间距 $L_{\mathrm{sig}}$；`test_01/02` 回归 `48.85°/16.809 m` 夹具 | 拆分 **`911`** 座高架、裁剪 **`2,398`** 条边、**40/40 城完整**；$L_{\mathrm{all}}$ (`12,826` 块) / $L_{\mathrm{sig}}$ (`8,613` 块, 39/40 城, Nairobi 信号不足) / $L_{\mathrm{major}}$ (`5,856` 块) 呈 **5 倍 Band III 跃迁（`10.0% → 50.0%`）**；精准命名 `Africa (n=3)` 并披露 Johannesburg `1,022.2 m` 离群 |
| **文献、Source Data 与体例** | 引用失序；缺 4 篇关键近邻与 Arora 勘误；SI 含内部阅读层级表；`Source_Data_Fig5` 缺 `oracle` 与字典；Title 含标点 | `build_v10_bibliography_and_archive.py` 自动按首次出现重排；阅读层级表移至独立内部档案 [`v10_bibliography_verification_archive.md`](v10_bibliography_verification_archive.md)；补齐 `Source_Data_Dictionary.csv` 与 `oracle` 列 | **54/54 严格顺排（0 错误）**；补入 Boeing 2025、Bao et al. 2025 (JMLR)、2 篇 delayed-ACI 预印本及 Arora 2026 勘误 DOI (`10.1038/s44284-026-00480-6`)；Title **74 字符零标点**；正则零工程黑话 |

### 2.4 第二轮：对抗式自查微瑕疵修复（`BUG-1..4`）与体例升级（v10.0 → v10.1）

| 编号 | 自查发现的问题（`8f1f564`） | 修改依据 | 落地修改与验证 |
| :--- | :--- | :--- | :--- |
| **`BUG-1`** | `build_si_v10.py` Note 2 加州 2024-11 尖锐 AUROC 表使用了不完整的旧回退键 | 所有表格必须 100% 直读不可变 JSON 完整层阶 | 改直读 `h2_prospective.lead_10m.ladder` 全部 **7 层**特征，输出精确点估计、`sharp_min/max`、`k_min/k_max` 与 `ECE` |
| **`BUG-2`** | Methods 与 SI `Algorithm S3` 省略了生产代码中 Grégoire Eq. (5) 的 $d_{a,b}=\mathbf{1}[x(a,b)>0]$、完整 $P_a(X_a)$（$m=2$）及 `IncAware` $P_b=1$ | 论文伪代码与生产 worker 必须 1:1 逐符号等价 | 补全完整表达式并新增单测 **`test_12_gregoire_eq5_presence_indicator_and_saturation`**（`pytest 12/12` 通过） |
| **`BUG-3`** | 90-min 连续班次 `Live_Conformal_1` 的班内更新律未在 Methods/SI 显式写出 | 避免读者误以为单班次内使用了双侧非删失 Mondrian 更新 | 逐行对照 `run_v10_r3_same_clock_worker.py` 在 Methods 与 SI Note 5 披露：单侧触发 $\hat{p}_i > q_{0,\mathrm{cur}}$，仅在已成熟未截流 $Y=0$ 事件（$t\ge t_0+1,200\text{ s}$）更新 $\alpha_{0,\mathrm{live}}\in[0.005, 0.50]$（$\gamma=0.02$） |
| **`BUG-4`** | Abstract `"false-alarm costs exceed base rates"` 量纲不严密；正文残留 `"new"` 修订痕迹词；SLC `0%` 旁路 20-seed 缺 95% CI | 成本（veh-h）与基础率（无量纲）不可直接比较；投稿终稿不得留修订痕迹 | 改精确精度表述、删 `"new"`、补齐 `SA-WH Dir -45.9 [-117.9, +26.4]` 与 `FixedHold -55.3 [-121.7, +12.0]` veh-h |
| **算术纠偏** | `v10.1` 初稿将 `320` 次 `bcn_fixed360_imd` 误计入同钟总数（`6,940`） | 固定 360-s 压力对比不属于同钟在线预测闭环 | 同步修正 `Fig5e` 标题、图注与正文 3 处为 **`6,620`** 次同钟（`3,820 + 1,400 + 1,400`），与 `1,920` 次基准精确相加得 **`8,540`** 主试验 |
| **叙事扩容** | `v10.0` `Intro` 仅 262 w、`Discussion` 仅 221 w，政策与跨学科高度偏紧 | *Nature Cities* 要求连接物理/统计与城市治理、基建 ROI、公平性及减碳背景，同时严守正文 ≤ 3,500 词 | 扩容至 **`Intro 375 w`、`Discussion 524 w`**，精炼 Results 冗余括号后 **`MainProse = 3,412 w <= 3,500`**（含图注/Table 1 为 `3,974 w`） |

### 2.5 第二轮：两大高杠杆科学升级（`V10.1-A` + `V10.1-B`）

1. **`V10.1-A` — 随机留出探测 + Horvitz–Thompson IPW 动作删失修复**（[`run_v10_1_holdout_probing_ipw.py`](../../scripts/remote/v10_closure/run_v10_1_holdout_probing_ipw.py) → [`v10_1_slc_holdout_probing_ipw_summary.json`](../../artifacts/remote_evidence/v10_closure_20261205/v10_1_slc_holdout_probing_ipw_summary.json)）：
   - **依据**：闭环部署中每当 `{1}` 触发上游截流，未干预反事实标签 $Y(0)$ 即被删失；`v10.0` 证明简单跳过会导致阴性覆盖从 `92.1%` 跌至 `81.4%`。
   - **理论**：在 Lean 4 新增第 **20 条定理 `theorem_5e_ipw_holdout_probe_unbiased_step`**（证明对每个 `{1}` 以概率 $q\in(0,1]$ 随机留出不截流并以 $w=1/q$ 更新时，单步期望更新量严格等于无删失更新量，而无权 $w=1$ 严格衰减），并由 **`test_11_ipw_holdout_probe_unbiased_expectation`** 验证。
   - **1,000 次 MC 实证（精确 200 次真实 SLC 封堵，锚点 exact match `ref=-12.38`, `cen=-6.32`）**：
     - 无权探测（$w=1$）**失败**：`q=15%` 仅 `82.8%`、`q=20%` 仅 `83.3%`、`q=50%` 仅 `86.7%`；
     - **IPW（$w=1/q$）在 `q=15%`（约 `6.6` 次探测）完全恢复 `90.0% [82.1, 95.7]` 阴性覆盖**（边际 `89.1%`、激增阳性 `88.2%`、`{1}` 稳定于 `22.2%`、PPV `74.7%`、空集 `1.36%`）；
     - **净延误反直觉改善**：`0%` 旁路 `SA-WH Dir` 即便对每次探测计入未截流基线延误，仍因抑制过度触发漂移而从 **`-6.32` 改善至 `-7.41` veh-h**；`20%` 旁路（`PPV*=0%`）则如实牺牲收益（`-19.45 → -13.51` veh-h）。

2. **`V10.1-B` — 巴塞罗那官方 2024 线圈 `aforaments` 与三城同钟迁移（`3,120` 次真 OSM SUMO）**：
   - **官方流量存证**（[`audit_barcelona_aforaments_2024.py`](../../scripts/paper_v10/audit_barcelona_aforaments_2024.py) → [`v10_1_barcelona_official_aforaments_2024.json`](../../artifacts/remote_evidence/v10_closure_20261205/v10_1_barcelona_official_aforaments_2024.json)）：下载 `opendata-ajuntament.barcelona.cat` 2024 全年 12 个月工作日 `Espira` 线圈 `IMD`（`f24b813b-f7ca-44fa-98e8-62efb35e72c5` & `5b2c39d8-2f51-4fc5-9478-a479b77f9a48`，SHA-256 双重存证）。核心站 `4073` Rambla de Catalunya（`27,012.9`）与 `4063` Pau Claris（`26,555.6`）均值 **`26,784.5 veh/day × K = 0.070 → 1,874.9 veh/h`**（**显式声明 `IMD × K` 换算，非直接 1-h 线圈序列**）；下游 `4047` Girona（`19,388.2 × 0.070 = 1,357.2 veh/h`）恰与原 `1,350` 合成峰吻合。
   - **巴塞罗那核心 IMD 4 车道 360-s 基准（`320` 次，`0` 碰撞）**：硬切 `NoHold` 从原 `1,350 vph` post-hoc `-0.73%` **急剧反转为 `+29.08%` (`0%`) / `+29.90%` (`20%`, 0% 胜率)**，`SA-WH` `+16.64% / +13.02%`，未告知精确 Grégoire 持平（`+0.64% / +0.81%`）。
   - **Paris 同钟迁移（`1,400` 次，`869.8 vph`，`th=0.45`，`0` 碰撞）**：AUROC **`0.8273`**（激增 `0.8768`），延迟 ACI `96.0%` 边际 / `91.4%` 阴性（`IPW-20%` 保持 `92.1%` 并抑动作漂移 `42.0% → 35.9%`）；全截流策略净害（`+0.53%..+3.43%`；Varaiya `+10.05%..+11.84%`；Grégoire `-0.39%..-0.42%`），但 `{1}` **将误伤减半**（`SA-WH` `+3.49 → +1.57` veh-h）；`660 s` 安全上限退出 `15–27/100`。
   - **Barcelona core-IMD 同钟迁移（`1,400` 次，`1,874.9 vph`，`95%` 跨 `0.65`，训练集 p70 `th=0.9737`，`0` 碰撞）**：AUROC **`0.7359`**，`IPW-20%` 将阴性覆盖 **`83.9% → 87.1%`**；2–4 车道异质封堵下，**柔限流 `SA-WH` 显著净省 `-11.85 veh-h (-6.39%, [-15.97, -7.31], 0%)` 与 `-5.12 (-2.92%, [-8.46, -1.22], 20%)`**（`y=0` 仅 `-0.06`，故 `Always_Meter` 持平先知 `-11.83` 并优于保守 `{1}` `-3.34`），而硬切 `NoHold`（`+9.84% / +8.59%`）与 `FixedHold`（`+5.38% / +5.49%`）严重恶化；`SA-WH` `660 s` 安全上限退出 `46/100` (`0%`) / `37/100` (`20%`)。

---

## 三、推进过程中的真实故障捕获、不利发现与零隐瞒自纠记录（共 12 项）

1. **`V10-2B` `d0_fa_b1` 基线哈希不一致（`t44729`）**：精确集合清单对账捕获 1 处基线需求哈希不一致，立即经 `fix_d0_b1_base_and_pull.py` 重跑 `t44729` 后达成 `100% demand_hash_invariant = True`。
2. **`v10.0` 3 例孤儿 `launching (pid=None)` 分片**：`t44573`、`t44594`、`t44633` 启动异常停滞，由 `t44694`、`t44695`、`t44696` 重试完成并保留原记录在台账中。
3. **`V10-1` 两次 `r1 → r2` 刷新**：`t44684`、`t44685` 更新 `gpu2` 实证摘要以补齐完整 `542` 实体包络与 `VersionID=1923` 共享入流字段。
4. **SLC 精确压力控制方向反转（重大不利/纠偏发现）**：改为真转向级有符号 Varaiya Eq. (21) 与 Grégoire Alg. 1 后，未告知版从旧 `+46.1..+55.4%` 反转为 `-8.78% / -8.84%`（`70%` 胜率），而局部 `IncAware` 反而恶化至 `+36.81% / +35.83%`。原样保留并升华为 Discussion 首条核心洞见。
5. **Paris 1-h 窄阴影显著反转**：`6.04% (9/149)` vs `14.77% (22/149)`（`-8.72 pp, P=0.0192`），原样呈现于正文、`Fig. 2c` 与 SI Note 2。
6. **巴塞罗那 `1,874.9 vph` 核心 IMD `NoHold` 剧烈反转**：4 车道 360-s 封堵下 `NoHold` 从原 `1,350 vph` `-0.73%` 飙升至 `+29.08% / +29.90%`（`0%` 胜率），未回退需求口径，直接绘入 `Fig. 5f` 并写入 Table 1。
7. **`v10.1` 2 例早期 MCP 提交取消（`t44732/t44733`）**：因缺少 `--skip-launch-staging` 与 `--allowed-node`，通过 `cancel_tasks` MCP 取消后改用 `launch_v10_1_hpc.py` 派发。
8. **`t44734` IPW 首跑 `KeyError: 'logreg_l2'`（`failed rc=1`）**：修复为 `bundle["logreg"]`、`cal_scores_y0_sorted`、`y_065` 与 `common_od_delay_vehh` 后在 HPC 干净运行 `18.59 s`（精确锚点吻合）。
9. **`run_v10_1_multicity_analyze.py` BCN `0.55` 全阳性异常**：`1,874.9 vph` 下 `test_nominal` 在 `0.55` 全为阳性导致 `compute_auroc` 返回 `None`；启用**零测试窥视**的训练集 70 分位回退（`0.9737`）并同时如实输出全部 4 个固定阈值（`0.40/0.45/0.55/0.65`）流行率。
10. **跳板机 `MaxStartups` 断连与 Lean 4 闲置变量警告**：3 次并发 `scp` 改用单连接 `tar.gz` 管道传输；`theorem_5e` 参数 `hq0 → _hq0` 消除警告（`LEAN_RC=0`）。
11. **`Fig5` 视觉微调与主文 p11 唯一 `13.3 pt` 右溢**：目检微调 `Fig5a` `88%`、`Fig5b` `q=15%` 标注与 `Fig5f` `SLC (402 m)`（左移至 `x=366` 避开误差棒）；微调 Methods `opendata.paris.fr` 断行消除 p11 右溢，双 PDF 均 `right_margin_overflows = 0`。
12. **`6,940 → 6,620` 算术纠偏 & `queue_dump` 实时节点台账刷新**：分离 `320` 固定 360-s 与 `6,620` 同钟运行；本提交从实时 `scheduleurm` `queue_dump` 刷新全部 `226` 条记录的真实节点与退出码，彻底消除 `"hpc_node001_007"` 占位符。

---

## 四、`ee28e29`（v8.0）vs `40b2cf1/3c0960c`（v9.0）vs `8f1f564`（v10.0）vs `1111b6a`（v10.1）四代量化对比总表

| 维度 / 指标 | `ee28e29`（v8.0） | `40b2cf1 / 3c0960c`（v9.0） | `8f1f564`（v10.0） | **`1111b6a`（v10.1，当前最新）** |
| :--- | :--- | :--- | :--- | :--- |
| **Lean 4 定理数** | 18（`5a` 含 `uniquely`） | 18 | 19（修 `5a` + `5d` PPV*） | **20**（+ `5e` IPW 留出无偏性，0 警告） |
| **契约单测** | 8 项 (`test_v8`) | 10 项 (`test_v8+v9`) | 10 项 (`test_v10`) | **12 项** (`test_v10` + IPW & Eq. 5 $d_{a,b}$) |
| **NGSIM 实证** | 跨时段消歧 + `Lane0` + 6 m 线圈 | 同 v8（误写“零跨界”） | **542 包络 + 三端点分离 + `Int5` 25 车 + `NA (0/0)`** | 同 v10.0 |
| **UDOT 7181 守恒** | 5 模型各自拒收入流 | 同 v8（误写 `dx=15 m`） | **共享 CTM 入流（`0.0 veh` 差）+ `dx=29.0/29.7 m` + CTM `-31.78%`** | 同 v10.0 |
| **CA 2024-11 尖锐界** | `0.7484 [0.7451, 0.7495]` | 误称 `cap` / `fresh` | 界定为固定管线敏感性 + 复用回放 + `16` 待处理 | **SI Note 2 补全全部 7 层精确 `k_min/k_max` & `ECE`** |
| **Paris / Austin** | McNemar `P=0.0025` / `N=50` | 漏显窄阴影反转 | **显式披露 Paris `-8.72 pp (P=0.0192)` + 官方 ID** | 同 v10.0 |
| **Barcelona 需求** | 合成 `1,350 vph` | 显式标注合成 `1,350` | 标明 wave-hold 未证实、`NoHold` 事后 | **新增官方 2024 `aforaments` 核心 `IMD×0.070=1,874.9 vph`（`4073/4063`）** |
| **压力控制基准** | 正截断聚合（SLC `+46..55%`） | 同 v8 | **真转向有符号 Varaiya (`-8.78%`) / Grégoire (`-8.84%`)；`IncAware +36.8%`** | **+ BCN 核心 IMD 360-s 320 次（`NoHold +29.9%` 反转）+ 补齐 Eq. 5 $d_{a,b}$** |
| **盈亏 $\mathrm{PPV}^*$** | 混策略 `8.7% / 13.4%` | 同 v8 | **严格同策略 960 次：`dur=0` `8.95–24.13%`；真实短事故 `0.0–6.7%`** | 同 v10.0 |
| **在线闭环验证** | 静态线性期望 | 1,000 次外生抽样（目标/时钟/单位错配） | **SLC 同钟 `3,820` 次（`AUROC 0.9057`；纯 $2\times 2$；40 班次 `-164.54`；`v9` 降级 SI Note 7）** | **三城同钟 `6,620` 次（+ Paris `1,400` `AUC 0.8273` + BCN `1,400` `AUC 0.7359`, `SA-WH -6.39%`）** |
| **动作删失处理** | 无 | 无 | 暴露漂移 `92.1% → 81.4%`（未修复） | **1,000 MC 随机留出探测 + IPW（`q=15%` 恢复 `90.0%`，`0%` 旁路 `-6.32→-7.41`）** |
| **40 城 OSM 拓扑** | 仅 3 城 | 欧氏合并、无裁剪、双尺度 | **Boeing 2025 连通合并（拆 `911` 高架）+ 裁剪 `2,398` 边 + 三尺度（5 倍跃迁）** | 同 v10.0 |
| **主试验总运行数** | 900 | 900 + 1,000 | **5,420**（+ 1,000 辅助） | **8,540**（+ 1,000 辅助 = **9,540**；0 瞬移/0 违例） |
| **参考文献 / 主文体例** | 50 篇，Methods 591 w | 50 篇（失序），SI 含内部表 | 54/54 顺排，Intro 262 / Disc 221 / Main 3,246 w，13+9 pp | **54/54 顺排，Intro 375 / Disc 524 / MainProse 3,412 w，14+11 pp，0 右溢** |

### 4.1 与三篇已发表 *Nature Cities* 论文的诚实四维对比（严格对齐 GPT-6 Astra 第 9.2 节原表维度与分值）

> 注：经逐行复核 [`paper1_v9_independent_review_and_revision_plan_20261205.md`](paper1_v9_independent_review_and_revision_plan_20261205.md#L349-L355)，Astra 原表四维列名为**重要性与深度 / 创新性 / 写作可读性 / Nature Cities 匹配度**，对 `v9.0` 的原始评分为 **`6.5 / 6.5 / 7.5 / 7.0`（均分 `6.88`）**（此前口头摘要曾误记为 `7.5 / 6.5 / 6.0 / 7.0`，此处严格以原表纠正为准）。

| 论文 / 版本 | 重要性与深度 | 创新性 | 写作可读性 | *Nature Cities* 匹配度 | 四维均分 | 来源性质 |
| :--- | ---: | ---: | ---: | ---: | ---: | :--- |
| Arora et al. (2026) *Nat. Cities* 3, 591–598 | 9.0 | 8.5 | 8.5 | 9.5 | **8.88** | Astra 第 9.2 节原分 |
| Wang, Saiz & Li (2024) *Nat. Cities* 1, 642–653 | 8.5 | 8.5 | 8.5 | 9.0 | **8.63** | Astra 第 9.2 节原分 |
| Fang et al. (2026) *Nat. Cities* 3, 89–101 | 8.5 | 8.0 | 8.0 | 9.0 | **8.38** | Astra 第 9.2 节原分 |
| 本文 `v9.0`（`3c0960c`） | 6.5 | 6.5 | 7.5 | 7.0 | **6.88** | Astra 第 9.2 节原分 |
| 本文 `v10.0`（`8f1f564`） | 7.8 | 7.5 | 8.1 | 7.8 | **7.80** | 对齐 Astra 标尺自评 |
| **本文 `v10.1`（`1111b6a`，当前）** | **8.2** | **8.0** | **8.3** | **8.2** | **8.18** | 对齐 Astra 标尺自评 |

- **提分依据**：建立真正的三城同目标同钟预测—校准—清障—控制闭环（`6,620` 次）；新增动作删失 IPW 留出探测理论（Lean `theorem_5e`）与 1,000 MC 实证修复；锚定巴塞罗那官方 2024 线圈 `IMD` 并以 `NoHold +29.9%` 反转 vs `SA-WH -6.39%` 形成极强机理辨识；全部 `BUG-1..4`、算术口径、顺序引用与双 PDF 零右溢收口。
- **保留扣分项（不虚高至 8.5+）**：仍未开展真实市政信号现场试点（Arora 2026 具备 10 城真实 switchback 干预）；巴塞罗那核心需求系 `IMD × K = 0.070` 转换而非直接逐小时线圈；改道比例外生固定 `0% / 20%`，未含导航软件动态博弈均衡或集中式 MPC/RL 对照。

---

## 五、远端 `scheduleurm` 权威作业台账总表（`t44568–t44824`，共 `226` 条记录）

已于 2026-12-06 直接通过 `scheduleurm` MCP `queue_dump` 刷新固化至 [`v10_scheduleurm_job_ledger.json`](../../artifacts/remote_evidence/v10_closure_20261205/manifests/v10_scheduleurm_job_ledger.json)（严格排除无关并行项目 `ChicagoCordon-V100` 的 `t44736–t44764` 与 `> t44824`）：

| 阶段批次 | 任务 ID 范围 | 记录数 | `done` (`rc=0`) | 非 `done` 说明 | 运行节点 | 对应本地证据文件 |
| :--- | :--- | ---: | ---: | :--- | :--- | :--- |
| **V10-1** 实证与 40 城 OSM | `t44568–t44570`, `t44684–t44685` | 5 | 5 | 2 条 r1 被 r2 覆盖 | `gpu2` | `v10_r1_{ngsim,udot,40city}*.json` |
| **V10-2A** 精确压力基准 | `t44571..t44695` | 28 | 26 | 2 例孤儿 `launching`（`t44573, t44594`）由 `t44694/t44695` 替代 | `node001..007` | `v10_master_statistics.json` |
| **V10-2B** 严格同策略 $\mathrm{PPV}^*$ | `t44597..t44729` | 26 | 26 | 1 例 `d0_fa_b1` 由 `t44729` 修复替代 | `node001..007` | `v10_master_statistics.json` |
| **V10-3 C1** SLC 特征库 | `t44622..t44631` | 10 | 10 | 无 | `node001..007` | `v10_master_statistics.json` |
| **V10-3 C3** SLC $2\times 2$ 单事故 | `t44632..t44696` | 53 | 52 | 1 例孤儿 `launching`（`t44633`）由 `t44696` 替代 | `node001..007` | `v10_master_statistics.json` |
| **V10-3 Shifts** SLC 90-min 班次 | `t44686..t44728` | 40 | 40 | 无 | `node001..007` | `v10_master_statistics.json` |
| **V10.1 诊断与冒烟** | `t44732–t44735` | 4 | 1 | `t44732/t44733` `cancelled`；`t44734` `failed rc=1`（`KeyError` 已修并重跑成功）；`t44735` `done` | `node002/003` | `v10_1_slc_holdout_probing_ipw_summary.json` |
| **V10.1-B Paris 同钟** (`1,400`) | `t44765–t44792` | 28 | **28** | 无 | `node001..007` | `v10_1_multicity_same_clock_summary.json` |
| **V10.1-B BCN 同钟** (`1,400`) | `t44793–t44820` | 28 | **28** | 无 | `node001..007` | `v10_1_multicity_same_clock_summary.json` |
| **V10.1-B BCN 360-s** (`320`) | `t44821–t44824` | 4 | **4** | 无 | `node001..007` | `v10_1_multicity_same_clock_summary.json` |
| **合计** | `t44568–t44824` | **226** | **220** | `3 launching + 2 cancelled + 1 failed`（全透明） | **`v10.1` 60 片精确分布**：`node001:7, node002:11, node003:6, node004:10, node005:12, node006:12, node007:2` | — |

---

## 六、诚实保留的剩余科学边界（直面同行评议）

1. **缺乏真实市政道路外场信号干预试验**：所有闭环因果估计均基于三座真实 OSM 廊道的 SUMO 微观仿真；大规模实证跨路段清障后首达证据来自加州 5-min 高速公路，城市干道现场数据呈现段内开绿后增长（NGSIM）、先行检测器滞后（UDOT）、Paris 1-h 窄阴影反转（`-8.72 pp`）及 Austin 小样本零结果（`N=50`）。
2. **巴塞罗那核心高峰需求换算边界**：`1,874.9 veh/h` 系官方 2024 12 个月工作日线圈日均流量 `IMD`（`26,784.5 veh/day`）乘以标准城市干道高峰小时系数 `K = 0.070` 所得，而非直接逐小时线圈序列（Contrast：SLC `1,396.5` 与 Paris `869.8` 为直接实测小时流量）。
3. **加州 `2024-11` 复用回放属性**：该留出月在多轮建模审计中被重复检查，且依赖归档 TraffiDent 目录。
4. **外生改道与对照范围**：旁路改道率固定为 `0%` 或 `20%`（未建模导航软件动态均衡），未对比集中式走廊 MPC 或强化学习控制器；40 城 OSM 图谱为几何筛查投影而非 40 城微观仿真；尾气/能耗效应需独立动力学排放模型评估。
5. **非零安全上限退出比例**：Paris（`15–27%`）与 Barcelona `SA-WH`（`37–46%`）中下游拥堵触发了 `660 s` 因果安全上限退出（区别于 SLC `0%`）。

---

## 七、保障 100% 本地可复现的全部依赖清单、SHA-256 指纹与一键复现命令

### 7.1 核心交付物与证据 JSON 指纹表（全部纳入本地 Git 追踪）

| 文件路径 | 大小（Bytes） | SHA-256（前 16 位） | 作用 |
| :--- | ---: | :--- | :--- |
| [`paper/manuscript_v10_nature_cities.md`](../../paper/manuscript_v10_nature_cities.md) | 52,382 | `c179b620908f30d6` | 主文 Markdown 源稿（`54/54` 顺排） |
| [`paper/manuscript_v10_nature_cities.tex`](../../paper/manuscript_v10_nature_cities.tex) | 60,997 | `69cd4c3ceb624503` | 主文 XeLaTeX 源码 |
| [`paper/manuscript_v10_nature_cities.pdf`](../../paper/manuscript_v10_nature_cities.pdf) | 814,742 | `1f6b7ea8b04dd913` | **主文投稿 PDF（14 页，0 右溢）** |
| [`paper/supplementary_information_v10.md`](../../paper/supplementary_information_v10.md) | 49,054 | `86b1447bee47eaf1` | 补充材料 Markdown（Notes 1–7） |
| [`paper/supplementary_information_v10.tex`](../../paper/supplementary_information_v10.tex) | 63,433 | `ab506a1038e089b2` | 补充材料 XeLaTeX 源码 |
| [`paper/supplementary_information_v10.pdf`](../../paper/supplementary_information_v10.pdf) | 199,333 | `a85aab126361afc3` | **补充材料 PDF（11 页，0 右溢）** |
| [`paper/v10_verified_bibliography.json`](../../paper/v10_verified_bibliography.json) | 21,757 | `b0bddbeb8e8e9e11` | 54 篇核验参考文献库 |
| [`docs/audits/v10_bibliography_verification_archive.md`](v10_bibliography_verification_archive.md) | 8,803 | `ac088a46b3afe4ff` | 独立内部阅读层级核验档案（已移出 SI） |
| [`formal_proofs/CascadeWaveTheorems.lean`](../../formal_proofs/CascadeWaveTheorems.lean) | 30,144 | `0d6e2d04e23a250a` | Lean 4 **20 条定理**（0 sorry / 0 公理 / 0 警告） |
| [`tests/test_v10_scientific_contracts.py`](../../tests/test_v10_scientific_contracts.py) | 13,975 | `c618a76b63455c3d` | **12/12** 生产契约与反例单测 |
| [`evidence_ledger/claim_evidence_ledger.yaml`](../../evidence_ledger/claim_evidence_ledger.yaml) | 13,394 | `7dd53bf964d20f60` | 证据主张台账 `v10.1.0` |
| [`v10_scheduleurm_job_ledger.json`](../../artifacts/remote_evidence/v10_closure_20261205/manifests/v10_scheduleurm_job_ledger.json) | 83,426 | `fc51d28565582a42` | 实时 `queue_dump` 226 条权威作业台账 |
| [`v10_r1_ngsim_ambiguity_summary.json`](../../artifacts/remote_evidence/v10_closure_20261205/v10_r1_ngsim_ambiguity_summary.json) | 34,584 | `847f8142bee54128` | NGSIM 542 实体包络 & 严格 NA 线圈 |
| [`v10_r1_udot_matched_boundary_summary.json`](../../artifacts/remote_evidence/v10_closure_20261205/v10_r1_udot_matched_boundary_summary.json) | 26,688 | `9df187a384f162fa` | UDOT 7181 共享 CTM 入流 5 模型 |
| [`v10_r1_40city_boeing_morphology.json`](../../artifacts/remote_evidence/v10_closure_20261205/v10_r1_40city_boeing_morphology.json) | 153,688 | `0870d16118f1319a` | Boeing 2025 40 城三尺度 OSM 投影 |
| [`v10_master_statistics.json`](../../artifacts/remote_evidence/v10_closure_20261205/v10_master_statistics.json) | 2,942,476 | `a9a0e23d559d9bb8` | v10.0 `5,420` 主试验 + v9 `1,000` 只读审计 |
| [`v10_1_barcelona_official_aforaments_2024.json`](../../artifacts/remote_evidence/v10_closure_20261205/v10_1_barcelona_official_aforaments_2024.json) | 26,102 | `bddee9af9b6a2b9d` | 官方 2024 巴塞罗那线圈汇总收据 |
| [`v10_1_slc_holdout_probing_ipw_summary.json`](../../artifacts/remote_evidence/v10_closure_20261205/v10_1_slc_holdout_probing_ipw_summary.json) | 86,856 | `2fb3f166241f00d2` | SLC 1,000 MC 留出探测 & IPW 前沿 |
| [`v10_1_multicity_same_clock_summary.json`](../../artifacts/remote_evidence/v10_closure_20261205/v10_1_multicity_same_clock_summary.json) | 49,599 | `1f3b2c4b9f7e402b` | Paris (`1,400`) + BCN (`1,400+320`) 同钟与 360-s |

### 7.2 100% 全量非抽样 Source Data CSV 清单（[`paper/source_data_v10/`](../../paper/source_data_v10/)）

- `Source_Data_Fig1.csv`：`312` 数据行（`19,901 B`, `sha256=edef965a2864`）
- `Source_Data_Fig2.csv`：`51` 数据行（`3,461 B`, `sha256=b75045820bc7`）
- `Source_Data_Fig3.csv`：`71` 数据行（`4,144 B`, `sha256=b5645752c426`）
- `Source_Data_Fig4.csv`：`225` 数据行（`14,050 B`, `sha256=45a6e97ad7bf`）
- `Source_Data_Fig5.csv`：`325` 数据行（`30,754 B`, `sha256=72ff9008c81c`）
- `Source_Data_Fig6.csv`：`78` 数据行（`7,341 B`, `sha256=2886846968f6`）
- `Source_Data_Dictionary.csv`：`10` 数据行（`2,093 B`, `sha256=85358a1257b5`）

### 7.3 离线原始依赖与未入库大文件说明

- **本提交新纳入 Git 追踪的轻量官方原始文件**：
  - `artifacts/local_data/barcelona_aforaments_2024/2024_desc.csv`（`117,424 B`, `sha256=c4e086f988fa3158`）
  - `artifacts/local_data/barcelona_aforaments_2024/2024_val.csv`（`1,879,630 B`, `sha256=44bde20ed8e49ff9`）
  - `artifacts/local_data/real_osm_v4/barcelona_eixample_real.osm`（`0.96 MB`，配对已追踪的 `barcelona_eixample_real.net.xml`）
  - 既有已追踪基线依赖：`artifacts/remote_evidence/v8_audit_20261205/`、`artifacts/remote_evidence/v9_elevation_20261205/`、`artifacts/local_data/real_osm_v4/*.net.xml`、`artifacts/local_data/global_osm_v9/ne_110m_land.geojson`、全部 `scripts/paper_v10/*.py`（7 个）与 `scripts/remote/v10_closure/*.py`（22 个）、全部预期清单 `manifests/*.jsonl` 与提交清单 `manifests/*.json`、GPT-6 Astra 34 页审稿报告（MD + PDF + 夹具目录）。
- **按仓库约定不入库的大型原始缓存**：`artifacts/local_data/global_osm_v9/*.json`（48 个原始 Overpass API 缓存，`64.5 MB`，可由 `run_v9_global_40city_osm_morphology.py` 重新抓取，本机与 `gpu2` 均留存）；远端 HPC 上已校验合并的原始逐车临时 `tripinfo.xml`/`summary.xml`；公开联邦/市政超大原始归档（NGSIM、UDOT ATSPM、California TraffiDent、Paris/Austin Open Data，DOI 与资源 ID 均载于主文 *Data availability*）。

### 7.4 一键离线本地复现与验收命令（PowerShell）

```powershell
# 1. （可选）从官方 2024 巴塞罗那原始 CSV 离线重算 aforaments JSON 收据
python scripts/paper_v10/audit_barcelona_aforaments_2024.py

# 2. 重建全部 6 幅主图（PNG + 矢量 PDF）与 100% 非抽样 Source Data + 字段字典
python scripts/paper_v10/generate_nature_v10_figures.py

# 3. 自动按首次出现顺排 [1..54] 生成主文 Markdown 与独立文献核验档案
python scripts/paper_v10/build_manuscript_v10.py

# 4. 程序化生成包含 Notes 1–7 全部表格与伪代码的补充材料 Markdown
python scripts/paper_v10/build_si_v10.py

# 5. XeLaTeX 编译双册 PDF 并执行 PyMuPDF 右边界包围盒审计
python scripts/paper_v10/build_nature_v10_pdfs.py

# 6. 运行完整有界科学完整性门禁（Lean 4 20 定理 + pytest 12 契约 + 字数/顺排/黑话/图件/Source Data/PDF 零右溢）
python scripts/paper_v10/verify_v10_scientific_integrity.py
# 预期输出: TOTAL_ERRORS=0
```
