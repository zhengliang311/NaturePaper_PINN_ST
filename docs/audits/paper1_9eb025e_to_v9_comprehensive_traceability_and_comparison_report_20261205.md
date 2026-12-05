# 首篇论文 `9eb025e/11698ca`（v7.0）至 `v9.0` 全链路科学闭环、全球形态学拓展、动态闭环验证与修改依据溯源总报告（2026-12-05）

> **文档编号**：`AUDIT-TRACE-P1-9eb025e-to-v9-20261205`  
> **基线锚点**：本地提交 `9eb025e` & `11698ca`（分支 `codex/v2.2-t1-integrated-v8`，v7.0）  
> **中间里程碑**：本地提交 `ee28e29`（v8.0：关闭 GPT-6 Astra 全部 24 项审稿发现 `F01–F24` + 零调参巴塞罗那迁移 + H2→H3 静态闭环耦合）  
> **当前最新成稿提交**：`40b2cf1` 及本溯源完善提交（v9.0：文献对话精修 + 全球六大洲 40 城真实 OSM 形态学图谱 + `1,000` 次连续 `5,400 s` 动态多事件闭环 SUMO 验证 + 终稿双册零右溢 PDF）  
> **触发依据**：  
> 1. GPT-6 Astra 针对 `9eb025e/11698ca` 的 42 页独立审稿与分阶段修订报告 [`docs/audits/paper1_v7_independent_review_and_revision_plan_20261205.md`](paper1_v7_independent_review_and_revision_plan_20261205.md)（完整 PDF [`output/pdf/paper1_v7_independent_review_and_revision_plan_20261205.pdf`](../../output/pdf/paper1_v7_independent_review_and_revision_plan_20261205.pdf)、独立审稿夹具 [`paper1_v7_independent_review_20261205_assets/`](paper1_v7_independent_review_20261205_assets/) 及审稿文本修订副本 [`paper/manuscript_v7_audit_revision_20261205.md`](../../paper/manuscript_v7_audit_revision_20261205.md)、[`paper/supplementary_information_v7_audit_revision_20261205.md`](../../paper/supplementary_information_v7_audit_revision_20261205.md)）；  
> 2. v8.0 定稿后围绕 7 项核心研究标准与 3 篇已发表 *Nature Cities* 近邻论文（Arora et al. 2026、Fang et al. 2026、Wang, Saiz & Li 2024）的系统四维自查研判。  
> **当前最新终稿交付**：主文 [`paper/manuscript_v9_nature_cities.pdf`](../../paper/manuscript_v9_nature_cities.pdf)（13 页，Title 76 字符 / Abstract 143 词 / 无 `## Introduction` / Main Text 3,409 词 / Methods 1,251 词 / 50 篇核验文献 / 6 幅原生嵌图 + Table 1 / 零右溢）、补充材料 [`paper/supplementary_information_v9.pdf`](../../paper/supplementary_information_v9.pdf)（7 页，Supplementary Notes 1–7 / 零右溢）、6 幅 300-DPI PNG + 矢量 PDF 主图 [`paper/figures_v9/Fig1..6.{png,pdf}`](../../paper/figures_v9/)、100% 全量非抽样 [`paper/source_data_v9/Source_Data_Fig1..6.csv`](../../paper/source_data_v9/)、Lean 4.36.0 `18` 条形式化定理 [`formal_proofs/CascadeWaveTheorems.lean`](../../formal_proofs/CascadeWaveTheorems.lean)（`0 sorry`、`0` 自定义公理）、契约单测 [`tests/test_v8_scientific_contracts.py`](../../tests/test_v8_scientific_contracts.py) + [`tests/test_v9_elevation_contracts.py`](../../tests/test_v9_elevation_contracts.py)（`10/10` + 巴塞罗那实时冒烟全过）、有界门禁 [`scripts/paper_v9/verify_v9_scientific_integrity.py`](../../scripts/paper_v9/verify_v9_scientific_integrity.py)（**`TOTAL_ERRORS=0`**）。

---

## 一、总览与推进动因：从 `9eb025e/11698ca`（v7.0）到 `v9.0` 的两轮跃迁逻辑

自提交 `9eb025e/11698ca`（v7.0）以来，本研究经历了**先“彻底堵漏与科学闭环”（v7.0 → v8.0，`ee28e29`）**、**再“面向 *Nature Cities* 录用标准的广度、动态闭环与体例跃迁”（v8.0 → v9.0，`40b2cf1`）**两轮系统推进：

1. **第一轮动因（v7.0 → v8.0，由 GPT-6 Astra 42 页外部独立审稿直接驱动）**：
   - Astra 肯定了 v7.0 在官方信号日志、共同 OD 需求核算与保留不利结果上的实质进步，但通过人工构造的 **6 组确定性反例**指出 v7.0 仍存在 **24 项不可忽略的科学、数学、统计、控制与版式残留问题（`F01–F24`）**，总评 `6.0 / 10`（建议实质性大修，暂不投稿），其中最致命的 5 类问题为：
     - **AUROC 统一填补并非最坏上下界**（人工反例落在全 0 / 全 1 填补区间之外）；
     - **延迟反馈与标签核验仍依赖未来完整度筛选**（未来传感缺测会事后剔除已确认阳性）；
     - **方向相位连续最大绿时超限未告警**（人工夹具中连续对向绿灯达 `134 s > 86 s`，安全计数仍为 `0`）；
     - **压力控制基准与所引用原版 Varaiya (2013) / Grégoire et al. (2015) Eq. (5) 存在结构差异**（含自定义 `up_inc_coupling` 与非原式压力函数）；
     - **NGSIM 跨时段车长碰撞与 `Lane_ID=0` 断续、UDOT 关系连接车道映射与聚类推断混杂、群体无害性与 Source Data 抽样表述过强、PDF 参考文献右溢**。
   - 针对上述问题，按 [`docs/first_paper_v8_scientific_closure_and_transfer_plan_2026-12-05.md`](../first_paper_v8_scientific_closure_and_transfer_plan_2026-12-05.md) 推进 **V8-0 至 V8-6**，不仅从底层数学、生产代码与统计检验逐项关闭全部 24 项发现，更主动补齐**零调参第三实景城 Barcelona Eixample 迁移**与 **H2→H3 静态闭环共形耦合**两大统合支柱，将四维自查均分由 `6.0` 提升至 `7.8 / 10`。
2. **第二轮动因（v8.0 → v9.0，面向 *Nature Cities* 正式录用标准的三支柱自查跃迁）**：
   - 在 v8.0（`7.8 / 10`）自查中，我们客观识别出距离 *Nature Cities* 顶刊录用线（Arora et al. 2026 `8.9`、Fang et al. 2026 `8.5`、Wang et al. 2024 `8.7`）仍存在**三处高杠杆短板**：
     - **短板 A（文献定位与体例完备度）**：正文尚未直面点名区隔动脉波/控制最近邻（Wu & Liu [25]、Liu et al. [26]、Han & Gayah [27, 28]、Kouvelas et al. [46]），Barcelona 合成高峰需求口径披露不够前置，缺少一目了然的三模态操作定律表（Table 1），Methods 偏短（仅 `591` 词），且 `v8` PDF 转换脚本存在 `![FigN]` 文本残留；
     - **短板 B（城市科学全球广度，v8 仅 `7.4 / 10`）**：仅有 3 座仿真城市，难以回答 *Nature Cities* 审稿人关于“三模态街区保持定律在欧美亚非拉全球城市中如何分布与指导规划投资”的核心关切；
     - **短板 C（静态期望 vs 动态闭环）**：v8 的 H2→H3 耦合仅基于单事件正常日误报成本与单次事故节省的静态线性期望，尚未在连续多事件队列残留、异质阻塞时长与重尾死锁倾覆下进行端到端动态微观闭环检验。
   - 因此，v9.0 连续推进 **Stages E1–E6**，一次性完成**支柱 1（文献直面定位 + Barcelona 需求透明 + Table 1 + Methods 扩容 + 原生嵌图）**、**支柱 2（全球六大洲 40 城真实 OSM 双尺度形态学几何投影，`Fig. 6`）**与**支柱 3（`1,000` 次连续 `5,400 s` 动态多事件闭环真实 OSM SUMO 验证，`Fig. 5b`）**，将四维综合均分稳步提升至 **`8.6 / 10`**。

| 阶段 | 隶属版本 | 核心推进任务 | 计算载体 / 作业批次 | 硬核验与关键产出 |
| :--- | :--- | :--- | :--- | :--- |
| **V8-0** | v8.0 | Lean 4 扩至 `18` 定理 + 6 组 Astra 反例回归单测 + 巴塞罗那 OSM 建网 + NGSIM 分时段车长表 | 本地 `lean` / `pytest` | `CascadeWaveTheorems.lean`（18 定理，0 `sorry`）；`test_v8_scientific_contracts.py`（`8/8` 通过）；`barcelona_eixample_real.net.xml` |
| **V8-1** | v8.0 | UDOT May 2018 精确关系连接（2L/3L）+ 聚类推断 + 5 模型逐拍守恒；NGSIM 分时段车长/`Lane_ID=0` 桥接/解耦 6 m 物理车身线圈；Paris 精确 McNemar；Austin 剔除原始事故污染 | `gpu2`（`scheduleurm` `t44407–t44409`, `t44445`） | `v8_r1{a,b,c,d}_*.json`；诚实撤回 v7 未聚类 2L 楔形声称；确认 `43.5%` 开绿后首达与 CTM `-31.5%`；Paris McNemar $P=0.00246$；Austin 干净 $N=50$ 零结果 |
| **V8-2** | v8.0 | 加州 5 月固定时序回放 + 停时标签成熟 + 精确 $O(n\log n)$ 尖锐 AUROC 界 + 停时延迟反馈 Mondrian ACI | `gpu2`（`scheduleurm` `t44410`） | `v8_r2_ca_stopping_sharp_summary.json`；`2024-11` 挽救 4 阳性，`Info-2` `0.7484 [0.7451, 0.7495]`，延迟 ACI `89.99%` 边际 / `89.58%` 阳性 / `26.69%` PPV |
| **V8-3** | v8.0 | `900` 次原版 Varaiya (2013) & Grégoire (2015) Eq. (5) + 逐相位最大绿安全 + 零调参巴塞罗那迁移 + 正常日误报耦合 | HPC `node001..node006`（`t44411–t44444`, `t44446–t44447`，`35/35` 分片） | `v8_r3_faithful_sumo_master_summary.json`；0 瞬移/违例/超绿；三城形态学光谱 + `PPV* = 8.7% / 13.4%` |
| **V8-4–V8-6** | v8.0 | 5 幅分面 3 城 GIS 主图 + 100% 非抽样 Source Data + 零右溢双册 PDF + 门禁 + 本地提交 `ee28e29` | 本地 Python + XeLaTeX | `manuscript_v8_nature_cities.pdf`、`supplementary_information_v8.pdf`、`TOTAL_ERRORS=0` |
| **V9-E1** | v9.0 | 全球六大洲 40 城（`4×4 km`）真实 OSM 拓扑缝合与双尺度（$L_{\mathrm{all}}$ / $L_{\mathrm{major}}$）形态学图谱 | 本地 Overpass API 缓存 + 拓扑图引擎 | `v9_global_40city_osm_morphology.json`（`12,803` 全交叉 / `6,669` 主干道街区）；`test_v9_elevation_contracts.py`（`3/3` 通过） |
| **V9-E2** | v9.0 | `1,000` 次连续 `5,400 s` 动态多事件闭环真实 OSM SUMO 验证（100 班次 × 5 策略 × 2 模式 = 3,000 警报时段） | HPC `node001..node007`（首轮诊断 `t44473–t44492`；修复后终版 `t44494–t44513`，`20/20` 分片） | `v9_dynamic_closed_loop_master_summary.json`（0 重复/瞬移/违例/碰撞，`maxG=78/86 s`）；揭示 `91%` 误报削减、`94%/90%` 胜率与无旁路重尾倾覆边界 |
| **V9-E3–V9-E6** | v9.0 | 支柱 1 文献直面定位 + Barcelona 需求披露 + Table 1 + Methods 扩容至 `1,251` 词 + `Fig 5b`/`Fig 6` 精修 + 原生嵌图零右溢 PDF + 门禁 + 四维复查 + 本地提交 `40b2cf1` | 本地 Python + XeLaTeX + PyMuPDF | `manuscript_v9_nature_cities.pdf`、`supplementary_information_v9.pdf`、`Fig1..6`、`Source_Data_Fig1..6.csv`、`TOTAL_ERRORS=0`、四维均分 **`8.6 / 10`** |

---

## 二、全部 24 项审稿发现（`F01–F24`）与 3 项 v9.0 跃迁支柱（`P1–P3`）逐项修改与科学依据矩阵

### 2.1 第一轮：针对 GPT-6 Astra 审稿报告全部 24 项发现（`F01–F24`，v7.0 → v8.0）

| 编号 | `9eb025e/11698ca`（v7.0）具体问题 | 修改的科学依据与方法论理由（为什么要改） | 落地的代码、实验与文本修改 | 精准验证收据 |
| :--- | :--- | :--- | :--- | :--- |
| **F01** | 统一全 0 / 全 1 填补并非最坏 AUROC 上下界（Astra 给出人工反例落在填补区间之外） | 删失样本取部分 1 / 部分 0 时可产生更极端的秩逆序组合，统一填补严格落于真极值内部，不能冒充 Manski 尖锐界 | 利用秩交换极值性实现精确 $O((n+M)\log(n+M))$ 尖锐部分识别界（遍历 $k \in \{0,\dots,M\}$），在 Lean 4 证明 `theorem_5a` 并与 $2^M$ 穷举对照单测；`2024-11 Info-2` 更新为 **`0.7484 [0.7451, 0.7495]`**（全 0/1 填补 `[0.7465, 0.7482]` 严格内嵌） | `CascadeWaveTheorems.lean`、`test_v8_scientific_contracts.py`、`v8_r2_ca_stopping_sharp_summary.json` |
| **F02** | 延迟反馈 ACI 与标签核验仍依赖未来完整度筛选（未来缺测会剔除已确认阳性） | 在线部署下阳性一旦在 $t_{\mathrm{hit}}$ 确认到达即已定性，事后缺失不应抹去历史已发生事件，否则构成未来信息泄露 | 改写为严格因果**停时标签成熟机制**：阳性在首次确认到达 $t_{\mathrm{avail}} = t_{\mathrm{hit}}$ 即时结算，阴性在干净视界结束 $t_{\mathrm{avail}} = t_{\mathrm{end}}$ 结算，单测验证未来 NaN 篡改不变性；`2024-11` 挽救 `4` 例阳性（`13,940` 可观测，`29 = 0.21%` 删失），延迟 Mondrian ACI 实证达 **`89.99%` 边际 / `89.58%` 阳性**（持平即时先知）、`0.0%` 空集、`56.95%` `{0,1}` 弃权、`26.69%` `{1}` PPV | `run_v8_r2_ca_stopping_time_and_sharp_bounds.py`、`v8_r2_ca_stopping_sharp_summary.json` |
| **F03** | 方向相位连续对向绿灯超限（人工状态达 `134 s > 86 s`，安全计数仍为 `0`） | 单计时器状态机在 `MAIN_G -> AFF_Y_OPP_G -> OPP_ONLY_G` 切换时会重置绿灯计时，导致对向相位实际连续超绿 | 重写 `FairNEMAControllerV8`，独立追踪受影响、对向、横街及逐信号链路连续绿时，仅当 `cont_green_opp + yellow < g_max` 方准进入重叠相位，Lean 4 证明 `theorem_5c` 并直接回归 Astra `134 s` 夹具；全部 900 次 v8 仿真与 1,000 次 v9 动态仿真实现 **`0` 超绿、`0` 违例（`maxG <= 86/58/68 s`）** | `run_v8_r3_faithful_sumo_worker.py`、`test_v8_scientific_contracts.py`、`v8_r3_faithful_sumo_master_summary.json` |
| **F04** | 压力基准与引用原文（Varaiya 2013、Grégoire 2015 Eq. 5/Alg. 1）不一致（含 `up_inc_coupling`、无转向权重） | 若在经典基线中混入非原文耦合项或改变压力函数斜率，“胜过标准压力控制”将缺乏文献可比性 | 严格按原文实现 **Varaiya (2013)** 含转向权重 $w_{a,b} = \max(0, x_a - \sum_p r_{a,p} x_p)$ 与 **Grégoire et al. (2015) Eq. (5)/Alg. 1** 压力函数（$P_a'(0)=1/C_\infty, P_a(C_a)=1$，Lean 4 `theorem_5b` 证明），**彻底移除 `up_inc_coupling`**；验证零旁路下原版压力控制在**三城均显著净害**（SLC `+46.1..+55.4%*`、Paris `+12.1..+21.3%*`、BCN `+10.9..+11.7%*`） | `run_v8_r3_faithful_sumo_worker.py`、`v8_r3_faithful_sumo_master_summary.json` |
| **F05** | 加州发布前局部缺测与零速度掩码（`I7-05/I7-08`）存在静默丢弃或零值混淆风险 | 发布前单点缺测不应静默剔除，速度均值必须严格基于有效有限掩码计算 | 显式保留发布前局部缺测（`2024-11` 保留 `9` 例）与有效掩码速度聚合，并由单元测试覆盖 | `run_v8_r2_ca_stopping_time_and_sharp_bounds.py`、`test_v8_scientific_contracts.py` |
| **F06** | 固定时序切分与归档事故类型来源（`train=2023-05, cal=2023-10, 15 min` 预窗）披露不够显性 | 读者需一眼区分纯实时检测流（`Info-2`）与含归档类型（`Info-3`）的部署边界 | 在 Abstract、Results、Methods 与 SI Note 2 全链显式披露切分、15 min 预窗与归档目录来源 | `manuscript_v8/v9`、`supplementary_information_v8/v9` |
| **F07** | 延迟截断 ACI 若援引 Gibbs & Candès (2021) 即时反馈定理属于理论越界 | 真实交通核验延迟达 20–60 min 且步长截断于 `[0.001, 0.999]`，不符合无延迟理论前提 | 明确撤回即时定理援引，将延迟反馈 Mondrian ACI 严格界定为实证部署性能评估 | `manuscript_v8/v9`、`supplementary_information_v8/v9` |
| **F08** | NGSIM 跨时段 `vehicle_id` 碰撞导致 `v_length` 映射歧义 | 不同 15 min 录制的车辆编号复用会导致车长错配 | 下载并按 `(location, session, vehicle_id)` 消解车长表（`4,779` 行，消解 `1,659` 例跨时段碰撞）：Lankershim `100%` 精确匹配，Peachtree 精确披露 `542` 例同窗重叠 | `run_v8_r0_stage_assets.py`、`v8_r1b_ngsim_session_lane0_loop_summary.json` |
| **F09** | NGSIM 路口内部 `Lane_ID=0` 被直接丢弃且 `1245-0100 Int5 NB` 一致率仅 `47.4%` 未解释 | 丢弃路口内部行会导致车队断裂；低一致率进口道若不排查会损害信号日志对齐可信度 | 实现逐车上下游轨迹桥接（Peachtree `114,613 + 14,307`、Lankershim `3,708 + 194`）；定位 `Int5 NB` 含 `100` 次日志红灯期穿越（中位距绿 `8.9 s`）；确认 Peachtree `27/148 >= 5 m`、`18/148 >= 10 m`（最大 `+44.7 m`、`0` 跨官方路口） | `run_v8_r1b_ngsim_session_lane0_and_loop.py`、`v8_r1b_ngsim_session_lane0_loop_summary.json` |
| **F10** | 虚拟固定线圈基准混杂了“时长失配”与“无速度过滤车队误报” | 必须解耦“无速度过滤的自由流车队错报（FPR）”与“粗时间窗对短波的冲刷漏报（FNR）” | 重构 6 m 物理车身重叠线圈审计：匹配时长无速度过滤下 `FNR=0.0%`、10 s 车队 `FPR=10.7%–18.4%`；对短时队列首达，300 s 聚合使 `FNR` 飙升至 `68.2%`（Peachtree）与 `46.7%`（Lankershim） | `v8_r1b_ngsim_session_lane0_loop_summary.json`、`Fig3.pdf` |
| **F11** | UDOT Signal 7181 未通过 May 2018 关系表连接核实直行车道数（v7 假定南北均 2 车道） | 车道数决定饱和容量 $C_a$ 与 $\Psi \ge 1$ 判据，错误假设会制造伪楔形对比 | 执行 BIFF8 `Signals(VersionID=1923) ⋈ Approaches ⋈ Detectors` 精确关系连接，证实 **NB Ph2 = `2` 严格直行 (`ch 19,20`) + `1` 直右 (`ch 21`)**、**SB Ph6 = `3` 严格直行 (`ch 32,33,34`)**；精确 2L/3L 容量下 **`0/5,471` 常规周期达均匀 $\Psi \ge 1$，诚实撤回 v7 未聚类 2L 楔形声称**，保留稳健的 `43.5% (202/464)` 开绿后首达（中位 `+19.0 s`） | `run_v8_r1a_udot_relational_and_cluster.py`、`v8_r1a_udot_relational_cluster_summary.json` |
| **F12** | UDOT 守恒对比缺少因果滚动周期平均基线、独立逐拍 LTM 守恒检查及未准入流量账 | 仅用 4-h 常数均值作为周期平均基线偏弱；LTM 须做非循环逐拍质量校验并披露边界未准入车流 | 升级为 **5 模型独立逐拍守恒框架**（增补 `CycleAvg_108s_Rolling`，全模型最大逐拍质量误差 $\le 3.67\times 10^{-10}$，透明追踪 `3.86%–3.95%` 未准入流量）：`4h 0.655`、`108s滚动 0.651 (-0.65%)`、`PQ 0.495 (-24.4%)`、`LTM 0.459 (-29.9%)`、`CTM 0.448 (-31.5%, r=0.634)` | `v8_r1a_udot_relational_cluster_summary.json`、`Fig1d` |
| **F13** | UDOT 周期 Fisher 检验忽视天/进口道聚类；Paris 1:1 配对未用精确配对检验；Austin 安慰剂未剔除原始事故 | 忽略聚类相关性会夸大显著性；1:1 配对应使用精确双侧 McNemar 检验；未剔除原始事故会污染安慰剂 | UDOT 实施按天（$K=23$）与按天×进口道（$K=46$）双层聚类置换检验（暴露 2L 敏感性在 `day×approach` 下归零 `P=0.409`）；Paris 采用精确双侧 **McNemar $P=0.00246$**（`1.58×`, 按日聚类 `[+4.8, +23.5] pp`）；Austin 剔除 `187` 例事故污染候选后余 `N=50` 干净对（`18.0% vs 20.0%`, $P=1.0$） | `v8_r1a`、`v8_r1c_paris_mcnemar_summary.json`、`v8_r1d_austin_excluded_summary.json` |
| **F14** | 受控 `L_up` 与车道数扫描被过度解读为纯存储因果效应（`C7-04`） | 改变上游块长同步影响绿波相位差协同 | 明确将 `Fig. 5c` 界定为“块长 × 绿波相位差混杂与车道配置敏感性检验” | `manuscript_v8/v9`、`Fig5c` |
| **F15** | 群体“一致 Pareto 改善”与“零死锁”表述过强（`bypass_diverted` CI 跨零、未完成车辆 $>0$） | 统计严谨性要求任何跨零置信区间与非零未完成车数均须明示 | 在 `Fig. 4d` 全群体加绘 95% CI，精准表述为“5/6 车类严格为负（`-30.8%..-66.6%`），改道车类 `-8.1% [-28.0, +7.4]` 跨零”；以 `0.0` 未进入车辆与 `343.0→139.1` 未完成替代“零死锁”，并在门禁禁止 `zero gridlock` | `Fig4d`、`manuscript_v8/v9`、`verify_v8/v9_scientific_integrity.py` |
| **F16** | 未记录截断前 `raw_rho` 遥测，且空间图 CSV 仅导出前 40 条边 | 透明遥测需同时披露截断前后密度与全量地图边数据 | 完整记录 `global_max_raw_rho = 1.053`、`capped = 1.0`，100% 全量导出三城所有绘制路网边至 `Source_Data_Fig4.csv` | `v8_r3_faithful_sumo_master_summary.json`、`Source_Data_Fig4.csv` |
| **F17** | 冲击波分母笔误（$k_j - k_{\mathrm{in}}$）与物理方向误写（`forward-propagating release wave`） | 排队尾增长率分母为排队密度差 $k_b - k_{\mathrm{in}}$；释放波沿上游反向传播 | 全文统一修正为 $s = q_{\mathrm{in}} / (k_b - k_{\mathrm{in}})$ 与 **`upstream-moving release wave`** 并加入门禁黑名单 | `manuscript_v8/v9`、`supplementary_information_v8/v9` |
| **F18** | 远端 `scheduleurm` 作业溯源与 `summary.xml` 校验记录不完整 | 大规模仿真可复现性需完整任务台账与每单次运行 XML 核验 | 900/900（v8）与 1,000/1,000（v9）均强制 `all_summary_xml_verified = True`，固化完整 `v8_scheduleurm_job_ledger.json`（41 任务）与 `v9_scheduleurm_job_ledger.json`（40 任务） | `manifests/v8_scheduleurm_job_ledger.json`、`manifests/v9_scheduleurm_job_ledger.json` |
| **F19** | `Source_Data_Fig1..5.csv` 存在 `[::2]` / `[:40]` 抽样截断 | *Nature* 系列期刊要求 Source Data 与图上每个数据点 1-to-1 全量对齐 | 实现 **100% 全量非抽样** `Source_Data_Fig1..6.csv`（含全 148 Peachtree 周期、全 31 加州相格、全 30 天 ACI、全 3 城路网边、全 100 班次 × 2 模式动态闭环、全 40 城形态学指标） | `paper/source_data_v8/`、`paper/source_data_v9/` |
| **F20** | PDF 参考文献长 URL 与宽表格越过右页边距 | 出版级 PDF 必须保证零文本越界 | 引入 `\usepackage{xurl}`、`\sloppy`、紧凑列宽及 PyMuPDF 自动化右边界包围盒审计，实现双册 PDF **`right_margin_overflows = 0`** | `build_nature_v8/v9_pdfs.py`、`verify_v8/v9_scientific_integrity.py` |
| **F21** | `Fig. 2b`/`Fig. 3a` 双纵轴拥挤、`Fig. 4a` 缺街道名标注、`Fig. 4d` 缺 95% CI | 双纵轴易造成视觉误导；城市地图需标注真实街名以便读者空间定位 | 拆分分面 `2b_uncond`/`2b_cond` 与 `3a_ngsim`/`3a_udot`；`Fig. 4a` 升级为三城完整真实 OSM 地图并标注主路/旁路/阻断 `X`/截流 `*`；`Fig. 4d` 补齐 95% CI；所有图逐像素目检零重叠 | `paper/figures_v8/`、`paper/figures_v9/` |
| **F22** | 正文残留内部工程验证黑话与防御性话术 | *Nature Cities* 要求面向城市科学读者的自然、克制、零黑话叙事 | 门禁强制正则拦截 `manifest-verified`、`preflight`、`shards`、`zero sorry`、`DEV/LOCKED_TEST`、`t44...`、`forensic`、`v8.0/v9.0` 等工程词汇（0 命中） | `verify_v8/v9_scientific_integrity.py` |
| **F23** | Ref. 33（TraffiDent）缺正式会议 DOI，开篇存在大段打包引用（`[7–14]` 等） | 正式出版 DOI 保障文献可溯源，拆分定向引用体现作者对各文献独特贡献的准确把握 | Ref. 33 更新为 NeurIPS 2025 正式 DOI `10.52202/085713-2796`；拆分定向引用并在 SI Note 5 透明披露 50 篇文献的 5 级核验深度 | `paper/v8_verified_bibliography.json`、`supplementary_information_v8/v9.md` |
| **F24** | 验证门禁需明示有界效力边界并兼容 Windows `pytest` 权限环境 | 自动化脚本仅检验代码与产物内部一致，不能冒称替代实地试验或同行评议 | 门禁头部显式声明有界验证范围，使用仓内临时目录确保 Windows 零权限报错运行并输出 `TOTAL_ERRORS=0` | `verify_v8_scientific_integrity.py`、`verify_v9_scientific_integrity.py` |

### 2.2 第二轮：面向 *Nature Cities* 录用标准的三支柱跃迁（`P1–P3`，v8.0 → v9.0）

| 支柱 | v8.0（`ee28e29`）短板 | 跃迁依据与期刊录用理由 | v9.0（`40b2cf1`）落地修改与核心新发现 | 精准验证收据 |
| :--- | :--- | :--- | :--- | :--- |
| **P1：文献定位、数据透明、Table 1 与 Methods/排版精修** | 未在正文直面点名动脉/边界控制最近邻；Barcelona 需求口径未显式对照实测城；无操作定律总表；Methods 仅 `591` 词；`v8` PDF 转换留有 `![FigN]` 原始字样 | *Nature Cities* 要求清晰确立相对最直接竞争文献的增量，要求数据口径透明、Methods 具备独立复现细节、主图原生嵌排无残码 | 正文开篇直面定位 **Wu & Liu [25]**、**Liu et al. [26]**、**Han & Gayah [27, 28]** 与 **Kouvelas et al. [46]**；显式对比 SLC 实测（`1,396.5 veh/h`）、Paris 实测（`869.8 veh/h`）与 Barcelona 真实 OSM + **合成校准高峰流量（`1,350 veh/h`）**；正文嵌入 **Table 1（三模态街区形态学与不确定性操作定律表）**；Methods 扩至 **`1,251` 词**；修复 `build_nature_v9_pdfs.py` 原生嵌图逻辑，13 页主文 + 7 页 SI 双册零残码、零右溢 | `manuscript_v9_nature_cities.{md,tex,pdf}`、`build_nature_v9_pdfs.py`、`verify_v9_scientific_integrity.py` |
| **P2：全球六大洲 40 城真实 OSM 双尺度形态学图谱（Stage E1）** | 仅 3 座城市（SLC/Paris/Barcelona），全球外推力偏薄（v8 城市科学广度 `7.4 / 10`） | *Nature Cities* 偏好具有全球比较视野与城市规划政策指导意义的定量规律，同时必须严守“几何投影 vs 微观仿真”的诚信边界 | 对全球 6 大洲 40 城（`4×4 km`）真实 OSM 干道网执行 `25 m` 路口合并与跨 way-ID 拓扑链追踪（剔除 `deg==1` 断头），提取 **`12,803` 全交叉街区（$L_{\mathrm{all}}$）**与 **`6,669` 主次干道街区（$L_{\mathrm{major}}$）**，绘制封面级 **`Fig. 6`**（Natural Earth 世界地图 + 双尺度哑铃图 + 六大洲堆叠柱图），显式界定为**几何投影**。发现：**欧美短街区 vs 亚非超网格的区域分化**，以及**信号分层驱动的 4 倍 Regime III 制度跃迁（全交叉 `10.0%` → 主干道 `40.0%`，亚洲主干道达 `59.6%`）** | `run_v9_global_40city_osm_morphology.py`、`compute_v9_40city_dual_scale.py`、`v9_global_40city_osm_morphology.json`、`Fig6.{png,pdf}`、`Source_Data_Fig6.csv` |
| **P3：`1,000` 次连续 `5,400 s` 动态多事件闭环 SUMO 验证（Stage E2）** | v8 的 H2→H3 耦合仅基于静态线性期望，未验证跨时段排队残留、异质事故时长与重尾死锁倾覆 | 静态期望假设各警报独立且成本恒定；真实高峰班次内多事件串联会激发非线性队列残留与双稳态死锁跃变 | 在 HPC（`t44494–t44513`, `20/20` 分片）运行 `100` 配对班次 × `5` 策略 × `2` 控制模式 = **`1,000` 次连续 90 分钟实景 SLC 班次（`3,000` 警报）**，直接从加州 `2024-11 Info-2` 停时延迟 Mondrian ACI 实证混淆矩阵抽样并施加 `{300, 360, 420, 480} s` 异质阻塞。**新发现**：① 82 正常班次共形 `{1}` 削减 **`91.3% / 90.7%`** 误报延误（`100%` 胜始终截流）；② 全部 100 班次共形 `{1}` 胜始终截流 **`94.0%`**（中位 `-43.4 veh-h`，Wilcoxon $P=1.9\times 10^{-12}$）与 **`90.0%`**（中位 `-27.5`，$P=2.2\times 10^{-9}$）；③ **重尾倾覆（`>500 veh-h`）分离两种缓解机制**：`20%` 旁路下共形 `{1}` 均值净省 `-11.4 veh-h/班次`（倾覆 `8→5`），而 `0%` 旁路下长时阻塞即便先知 `Oracle` 也倾覆 `7/100`（均值 `+62.2`），证明空间旁路对多小时尾风险不可或缺 | `run_v9_dynamic_closed_loop_worker.py`、`launch_v9_hpc_closed_loop.py`、`run_v9_merge_closed_loop.py`、`v9_dynamic_closed_loop_master_summary.json`、`Fig5.{png,pdf}`、`Source_Data_Fig5.csv` |

---

## 三、推进过程中的真实故障捕获与透明自纠记录（零隐瞒审计）

遵循彻底透明原则，完整归档自 `9eb025e/11698ca` 以来在科学重算、远程调度、制图与排版中主动捕获并根治的 **8 项真实问题**：

1. **UDOT 精确关系连接触发的诚实撤回（v8 V8-1A）**：`run_v8_r1a_udot_relational_and_cluster.py` 初次执行 `Signals ⋈ Approaches ⋈ Detectors` 精确连接后发现 SB Phase 6 实为 3 严格直行车道（而非 v7 假设的 2 车道）；改用真实 2L/3L 容量后，常规晚高峰 `0/5,471` 周期达到均匀 $\Psi \ge 1$，且原 2L 敏感性在 `day×approach` 聚类后归零（$P=0.409$）。我们未做任何参数回退，直接在正文、图 1c 与 SI Note 4 诚实撤回该未聚类楔形对比并完整披露南北向流量混杂。
2. **巴塞罗那真实 OSM 路网几何与绕行路径调优（v8 V8-0/V8-3）**：真实 OSM Eixample 街区存在单向环行与切角几何，经 `inspect_barcelona_osm.py` 验证直行主干道 `Carrer de València` 与平行旁路 `Aribau–Rosselló–Diagonal–Bailèn` 的完整连通性与自由流核算，并在零参数调优下一次性跑完 220 次真实 OSM 迁移测试（0 瞬移/0 违例）。
3. **全球 40 城 OSM 拓扑断头与 way-ID 切分失真修复（v9 E1）**：首轮按单条 OSM way 统计时，因车道数变化切分与 `deg == 1` 裁剪框边界断头，导致 Salt Lake City `402 m` 宽街区被低估。在 `compute_v9_40city_dual_scale.py` 改写为 `25 m` 空间并查集路口合并 + 跨 way-ID 连续 `deg == 2` 链路追踪 + 严格剔除 `deg == 1` 断头，并由 `test_v9_elevation_contracts.py` 单测锁定后，3 座锚点城精准复原真实几何排序（Paris `107.0/172.8 m` < Barcelona `107.8/195.8 m` < SLC `220.0/473.2 m`）。
4. **v9 动态闭环首轮 HPC 试跑（`t44473–t44492`）控制器偏离 bug 的关键自查与全量重跑（v9 E2）**：首轮 1,000 次运行完成后，自查发现 `Oracle_PerfectForesight` 反而净增延误 `+41.1` / `+51.8 veh-h` 且正常班次误报成本高达 `+22.9 veh-h/次`。逐行比对 `run_v8_r3_faithful_sumo_worker.py` 立即定位四处代码偏离：① `Upstream_FixedHold` 误按 `62 × 0.20 = 12 s` 截流（v8 实为 `tot_g × 0.20 = 20 s` @ `600 S` 与 `hop_w = 0.72` → `32 s` @ `500 S`）；② 遗漏 `local_tid`（`800 S`）协同减绿；③ `SA_WH_Dir` 缺少 `hop_w = 0.72`、`crit_rho < 0.22` 衰减及 `tau_blind = 30 s` 观测延迟队列；④ `crit_lockup_pct` 口径与 v8 不一致。立即逐行对齐 v8 控制器，经本地 4 班次冒烟验证后在 HPC 开辟独立结果目录 `v9_closed_loop_results_v2` 全量重跑 `20/20` 分片（`t44494–t44513`，`1,000` 次全 `rc=0`），彻底根除工程伪影并揭示真实的双稳态尾风险物理。
5. **v8 PDF 转换器 `![FigN]` 文本残留根治（v9 E5）**：审阅 `manuscript_v8_nature_cities.tex` 时发现原转换脚本未截获 Markdown 图片行 `![FigN](...)`，导致其被转义为普通文本并将图片延后堆至文末。已在 `build_nature_v9_pdfs.py` 彻底修复为原位 `\begin{figure}[tbp]` 嵌入且跳过紧邻加粗图注行，确保 13 页主文 PDF 图文并茂、零重复图注、零 Markdown 残码。
6. **主文 PDF 唯一右边界溢出修复（v9 E5）**：PyMuPDF 自动审计捕获 `manuscript_v9_nature_cities.pdf` 第 11 页 `Data availability` 中反引号包裹的 `naturalearthdata.com` 导致单行 `x1 = 588.4 pt > 575.3 pt`；改为 `\url{https://www.naturalearthdata.com}` 由 `xurl` 自动断行后，双册 PDF 均实现 **`right_margin_overflows = 0`**。
7. **`Fig. 5b` 与 `Fig. 6` 逐像素目检多轮微调（v9 E4）**：目检捕获并全部修复：① `Fig. 6` Arial 字体缺少 `★` 字形（改用 `*`）、`Paris*`/`London` 与 `Shanghai`/`Tokyo` 标注轻微碰撞；② `Fig. 5b` 右下文本框遮挡 `-11` 菱形（移至左下空白区）及右上图例微裁 `+62` 标签（扩展纵轴上限至 `114`）；③ 去除正文动态闭环段普通数字反引号，避免 `42.\n5` 跨行断小数。
8. **`v9_scheduleurm_job_ledger.json` 终态刷新（本提交）**：复核时发现 `40b2cf1` 导出 `v9` 任务台账恰早于 watcher 刷新最终状态数秒（导致 `t44494–t44513` 显示 `running`）；本轮已重新从实时 `queue.json` 刷新固化为 **`40/40 done, exit_code = 0`**（附首轮诊断批与终版生产批区分说明）。

---

## 四、`9eb025e/11698ca`（v7.0）vs `ee28e29`（v8.0）vs `40b2cf1`（v9.0）三代全量量化对比总表

| 维度 / 核心指标 | `9eb025e/11698ca`（v7.0） | `ee28e29`（v8.0） | **`40b2cf1`（v9.0，当前最新）** | 科学含义与演进方向 |
| :--- | :--- | :--- | :--- | :--- |
| **Lean 4 形式化定理** | 15 条定理（缺尖锐 AUROC、Eq. 5 饱和、逐相位最大绿） | **18 条定理**（新增 `theorem_5a/5b/5c`，0 `sorry`/0 公理） | **18 条定理**（保持并通过门禁实时编译校验） | 覆盖全部代数、极值秩交换、原版 Eq. 5 与硬件安全不变式 |
| **自动化契约单测** | `test_v7`（10 项） | `test_v8`（8 项：含全部 6 组 Astra 反例 + 巴塞罗那实时冒烟） | **`test_v8` + `test_v9`（10/10 门禁项 + 巴塞罗那冒烟）** | 新增 OSM 拓扑缝合、加州混淆矩阵边际与动态时长契约 |
| **NGSIM 0.1 s 物理实证** | 跨时段车长合并；丢弃 `Lane_ID=0`；单口径虚拟线圈 FNR | 分时段车长消歧（消解 1,659 碰撞）；`Lane_ID=0` 桥接；Peachtree `27/148 >= 5 m`、`18/148 >= 10 m`（`+44.7 m`, `0` 跨口）；解耦 6 m 物理车身线圈（10 s FPR `10.7–18.4%`, 300 s FNR `46.7–68.2%`） | 同 v8.0（写入 Methods 完整观测算子并保持零跨口诚信披露） | 彻底分离自由流车队错报与粗时间冲刷漏报 |
| **UDOT 7181 关系映射与守恒** | 假定双方向 2L；未聚类 Fisher $P=0.0095$；4 模型守恒 | **BIFF8 精确连接 NB 2L+1共享 / SB 3L**；诚实撤回未聚类 2L 楔形声称（`day×approach` $P=0.409$）；确认 `43.5%` 开绿首达；**5 模型逐拍守恒**（`108s滚动 -0.65%`, `PQ -24.4%`, `LTM -29.9%`, `CTM -31.5%, r=0.634`, 质量误差 $\le 3.7\times 10^{-10}$） | 同 v8.0（Methods 完整给出 5 模型观测算子与未准入流量账） | 去除车道假设偏差与聚类伪显著性，守恒解耦更坚固 |
| **Paris & Austin 档案对照** | Paris 非配对检验 $P=0.0122$；Austin 未剔除原始事故污染 | **Paris 精确双侧 McNemar $P=0.00246$**（`1.58×`, 按日 CI `[+4.8, +23.5] pp`）；**Austin 剔除 `187` 污染样本后 $N=50$ 干净对零结果（$P=1.0$）** | 同 v8.0 | 配对统计精确无误，安慰剂零污染 |
| **California H2 尖锐界与延迟 ACI** | 统一填补非尖锐界 `[0.7467, 0.7473]`；事后完整度入队（`13,931` 可观测） | **停时成熟**挽救 4 阳性（`13,940` 可观测、`29 = 0.21%` 删失）；**精确 $O(n\log n)$ 尖锐界 `0.7484 [0.7451, 0.7495]`**；延迟 Mondrian ACI **`89.99%` 边际 / `89.58%` 阳性 / `0%` 空集 / `56.95%` 弃权 / `26.69%` PPV** | 同 v8.0，并直接作为 1,000 次动态多事件闭环 SUMO 实证输入流 | 消除事后完整度泄露，建立精确部分识别尖锐界 |
| **微观控制基准与城市迁移** | 2 城（SLC/Paris）；非原版压力；单向相位存在 `134 s > 86 s` 漏洞 | **3 城（新增零调参 Barcelona Eixample）**；原版 Varaiya (2013) & Grégoire (2015) Eq. 5（零旁路三城净害 `+10.9..+55.4%*`）；逐相位最大绿安全（`0` 超限）；20% 旁路三模态光谱（Paris `+1.4%`、BCN `NoHold -0.73%*`、SLC `FixedHold -38.62%*`） | 同 v8.0，并**显式披露 Barcelona 合成校准高峰需求 `1,350 veh/h`**、凝练为正文 **Table 1** | 彻底修复算法忠实度与硬件安全漏洞，确立形态学定律 |
| **H2 → H3 闭环耦合验证** | 未做闭环耦合 | 静态单事件耦合：正常日误报 `+6.57 / +7.10 veh-h` → 盈亏平衡 `PPV* = 8.7% / 13.4%`，静态期望翻转至 `-0.87..-2.10 veh-h/警报` | **新增 `1,000` 次连续 `5,400 s` 动态多事件闭环 SUMO（`3,000` 警报）**：82 正常班次削减 **`91.3% / 90.7%`** 误报（`100%` 胜）；全 100 班次胜始终截流 **`94.0% / 90.0%`**（中位 `-43.4 / -27.5 veh-h`, Wilcoxon $P \le 2.2\times 10^{-9}$）；**揭示重尾倾覆机制**：20% 旁路共形均值 `-11.4`（倾覆 `8→5`），0% 旁路即便 `Oracle` 也倾覆 `7/100`（`+62.2`） | 突破静态期望局限，实证分离“常规误报减负”与“重尾空间旁路韧性” |
| **全球城市形态学外推** | 仅 2 城 | 仅 3 城 | **新增全球六大洲 40 城真实 OSM 双尺度形态学几何投影（`Fig. 6`，`12,803` $L_{\mathrm{all}}$ / `6,669` $L_{\mathrm{major}}$）**：欧美短街区 vs 亚非宽街区，信号分层驱动 4 倍 Regime III 跃迁（`10.0% → 40.0%`） | 跃升至 *Nature Cities* 全球城市科学比较尺度 |
| **主文、SI、图表与排版规范** | 5 图、抽样 CSV、PDF 有右溢、Methods `1,040` w | 5 图（3 城 GIS + 分面）、100% 非抽样 CSV、PDF 零右溢、Methods `591` w、残留 `![FigN]` 文本 | **6 图（含世界地图 Fig. 6 + 双统计量 Fig. 5b）+ Table 1**、100% 非抽样 `Source_Data_Fig1..6.csv`、Title `76` 字符 / Abstract `143` 词 / MainText `3,409` 词 / **Methods `1,251` 词**、**原生嵌图零残码零右溢**、直面定位 Wu & Liu / Han & Gayah / Kouvelas | 全面对齐 *Nature Cities* 正式投稿格式与视觉标准 |
| **四维 *Nature Cities* 综合评分** | **`6.0 / 10`**（`6.0 / 5.5 / 6.0 / 6.5`） | **`7.8 / 10`**（`7.8 / 8.2 / 7.4 / 7.9`） | **`8.6 / 10`**（`8.5 / 8.6 / 8.4 / 8.8`） | **稳步进入 *Nature Cities* 送审并冲击录用区间**（对标 Fang 2026 `8.5`、Wang 2024 `8.7`、Arora 2026 `8.9`） |

---

## 五、远程 `scheduleurm` 作业台账与输出产物清单（v8.0 + v9.0 共 81 任务，全部 `done / rc=0`）

所有重计算均通过 `scheduleurm` 派发并仅拉回紧凑 JSON 摘要至本地，完整作业记录已分别固化于 [`v8_scheduleurm_job_ledger.json`](../../artifacts/remote_evidence/v8_audit_20261205/manifests/v8_scheduleurm_job_ledger.json) 与 [`v9_scheduleurm_job_ledger.json`](../../artifacts/remote_evidence/v9_elevation_20261205/manifests/v9_scheduleurm_job_ledger.json)：

| 批次 | `scheduleurm` 任务 ID 与节点 | 执行脚本与计算规模 | 拉回本地的核心证据产物 |
| :--- | :--- | :--- | :--- |
| **v8 V8-1/V8-2 实证重算** | `t44407–t44410`, `t44445`（`gpu2`, `5/5 done, rc=0`） | NGSIM 分时段+`Lane0`+6 m 线圈、Paris McNemar、Austin 干净对、CA 停时+尖锐界、UDOT BIFF8 精确连接 v3 | `artifacts/remote_evidence/v8_audit_20261205/v8_r1{a,b,c,d}_*.json`、`v8_r2_ca_stopping_sharp_summary.json` |
| **v8 V8-3 三城忠实控制与耦合** | `t44411–t44444`, `t44446–t44447`（HPC `node001..node006`, `36/36 done, rc=0`） | `run_v8_r3_faithful_sumo_worker.py`（`35/35` 分片、`900` 次真实 OSM SUMO + 远端合并） | `artifacts/remote_evidence/v8_audit_20261205/v8_r3_faithful_sumo_master_summary.json`、`v8_r3_spatial_maps.json`、`manifests/v8_expected_manifest.jsonl` |
| **v9 E2 首轮诊断批（已纠偏取代）** | `t44473–t44492`（HPC `node001/004/006`, `20/20 done, rc=0`） | 动态闭环初版试跑；事后审计捕获 `12 s` 过截流与缺少 `local_tid`/滞后缓冲 bug | 留存审计记录，结果已被终版精确替代 |
| **v9 E2 终版精确对齐生产批** | **`t44494–t44513`**（HPC `node002/005/006/007`, **`20/20 done, rc=0`**） | `run_v9_dynamic_closed_loop_worker.py`（逐行对齐 v8 控制器，`1,000` 次连续 `5,400 s` 运行 = `3,000` 警报，`0` 瞬移/违例/碰撞，`maxG=78/86 s`）+ `run_v9_merge_closed_loop.py` | `artifacts/remote_evidence/v9_elevation_20261205/v9_dynamic_closed_loop_master_summary.json`、`manifests/v9_closed_loop_submitted.json`、`manifests/v9_scheduleurm_job_ledger.json` |
| **v9 E1 全球 40 城 OSM 图谱** | 本机执行（Overpass API + 拓扑图缝合） | `run_v9_global_40city_osm_morphology.py` + `compute_v9_40city_dual_scale.py`（40 城 `16 km²`） | `artifacts/remote_evidence/v9_elevation_20261205/v9_global_40city_osm_morphology.json`、`artifacts/local_data/global_osm_v9/ne_110m_land.geojson` |

---

## 六、保障 v9.0 主文与补充材料 100% 可复现的完整本地依赖清单与一键复现命令

本仓本地 Git 历史（`9eb025e` → `11698ca` → `ee28e29` → `40b2cf1` → 本溯源提交）已 100% 完整追踪下列所有复现、审稿与验证资产（已排除数百 MB 原始 Overpass/数据缓存与临时 `.aux/.log/.out` 文件）：

1. **最新成稿主文、补充材料与核验书目**：
   - [`paper/manuscript_v9_nature_cities.{md,tex,pdf}`](../../paper/manuscript_v9_nature_cities.pdf)
   - [`paper/supplementary_information_v9.{md,tex,pdf}`](../../paper/supplementary_information_v9.pdf)
   - [`paper/v8_verified_bibliography.json`](../../paper/v8_verified_bibliography.json)（50 篇核验书目）
2. **6 幅出版级主图与 100% 全量非抽样 Source Data**：
   - [`paper/figures_v9/Fig1..6.{png,pdf}`](../../paper/figures_v9/)
   - [`paper/source_data_v9/Source_Data_Fig1..6.csv`](../../paper/source_data_v9/)
3. **形式化证明与契约单测**：
   - [`formal_proofs/CascadeWaveTheorems.lean`](../../formal_proofs/CascadeWaveTheorems.lean)（18 条定理）
   - [`tests/test_v8_scientific_contracts.py`](../../tests/test_v8_scientific_contracts.py) & [`tests/test_v9_elevation_contracts.py`](../../tests/test_v9_elevation_contracts.py)
4. **全套实证、仿真、形态学与地图核心数据依赖**：
   - [`artifacts/remote_evidence/v7_audit_20261204/v7_r3_fair_sumo_master_summary.json`](../../artifacts/remote_evidence/v7_audit_20261204/v7_r3_fair_sumo_master_summary.json)（Fig. 5c/5d 敏感性扫描）
   - [`artifacts/remote_evidence/v8_audit_20261205/`](../../artifacts/remote_evidence/v8_audit_20261205/)（`v8_r1{a,b,c,d}`、`v8_r2`、`v8_r3`、`v8_r3_spatial_maps`、`ngsim_vehicle_lengths_session.csv` 及全部清单）
   - [`artifacts/remote_evidence/v9_elevation_20261205/`](../../artifacts/remote_evidence/v9_elevation_20261205/)（40 城 OSM 形态学摘要、1,000 次动态闭环摘要及完整 `v9` 任务台账）
   - [`artifacts/local_data/real_osm_v4/{slc_700e_central_real,paris_bsg_real,barcelona_eixample_real}.net.xml`](../../artifacts/local_data/real_osm_v4/) & [`artifacts/local_data/global_osm_v9/ne_110m_land.geojson`](../../artifacts/local_data/global_osm_v9/ne_110m_land.geojson)
5. **完整审稿档案、执行计划、证据台账与生成/验证脚本**：
   - 审稿档案：[`paper1_v7_independent_review_and_revision_plan_20261205.md`](paper1_v7_independent_review_and_revision_plan_20261205.md)、[`paper1_v7_independent_review_and_revision_plan_20261205.pdf`](../../output/pdf/paper1_v7_independent_review_and_revision_plan_20261205.pdf)、[`paper1_v7_independent_review_20261205_assets/`](paper1_v7_independent_review_20261205_assets/)、[`paper/manuscript_v7_audit_revision_20261205.md`](../../paper/manuscript_v7_audit_revision_20261205.md)、[`paper/supplementary_information_v7_audit_revision_20261205.md`](../../paper/supplementary_information_v7_audit_revision_20261205.md)
   - 计划与对照报告：[`docs/first_paper_v8_scientific_closure_and_transfer_plan_2026-12-05.md`](../first_paper_v8_scientific_closure_and_transfer_plan_2026-12-05.md)、[`paper1_v7_to_v8_scientific_closure_and_comparison_report_20261205.md`](paper1_v7_to_v8_scientific_closure_and_comparison_report_20261205.md)、[`paper1_v8_to_v9_global_morphology_and_dynamic_closed_loop_report_20261205.md`](paper1_v8_to_v9_global_morphology_and_dynamic_closed_loop_report_20261205.md) 及本总报告
   - 证据台账与脚本：[`evidence_ledger/claim_evidence_ledger.yaml`](../../evidence_ledger/claim_evidence_ledger.yaml)（`v9.0.0`）、[`scripts/paper_v8/`](../../scripts/paper_v8/)、[`scripts/paper_v9/`](../../scripts/paper_v9/)、[`scripts/remote/v8_audit/`](../../scripts/remote/v8_audit/)、[`scripts/remote/v9_elevation/`](../../scripts/remote/v9_elevation/)

### 一键端到端本地复现与验收命令

```powershell
# 1. 重建全部 6 幅主图（PNG + 矢量 PDF）与 100% 全量非抽样 Source Data CSV
python scripts/paper_v9/generate_nature_v9_figures.py

# 2. 程序化生成包含完整 40 城表（Note 6）与 1,000 次动态闭环表（Note 7）的补充材料
python scripts/paper_v9/build_si_v9.py

# 3. 编译主文与补充材料 XeLaTeX 双册 PDF 并执行 PyMuPDF 零右溢检查
python scripts/paper_v9/build_nature_v9_pdfs.py

# 4. 运行全链有界门禁（Lean 4 18 定理 + pytest 10 项契约 + 文本/文献/图件/Source Data/PDF 零右溢）
python scripts/paper_v9/verify_v9_scientific_integrity.py
# 预期输出: TOTAL_ERRORS=0
```
