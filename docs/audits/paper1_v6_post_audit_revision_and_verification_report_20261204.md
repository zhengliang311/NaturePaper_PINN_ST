# 首篇论文 `39219f3`（v5.0）至 `v6.0` 独立审稿后系统修订、决定性实证与前后复现对比溯源报告（2026-12-03 — 2026-12-04）

> **文档编号**：`AUDIT-TRACE-P1-v5-to-v6-20261204`  
> **基线锚点**：本地提交 `39219f303ffb0541ed9c94f9936da5a56718007b`（`2026-12-03 21:17 +08:00`，v5.0）  
> **触发审查**：GPT-6 Astra 独立系统审阅报告 [`docs/audits/paper1_v5_independent_review_and_revision_plan_20261203.md`](paper1_v5_independent_review_and_revision_plan_20261203.md)（及其存档 PDF [`output/pdf/paper1_v5_independent_review_and_revision_plan_20261203.pdf`](../../output/pdf/paper1_v5_independent_review_and_revision_plan_20261203.pdf) 与审稿留存修订稿 [`paper/manuscript_v5_audit_revision_20261203.md`](../../paper/manuscript_v5_audit_revision_20261203.md)、[`paper/supplementary_information_v5_audit_revision_20261203.md`](../../paper/supplementary_information_v5_audit_revision_20261203.md)）  
> **执行方案**：[`docs/first_paper_v6_post_audit_revision_plan_and_pipeline_2026-12-04.md`](../first_paper_v6_post_audit_revision_plan_and_pipeline_2026-12-04.md)（Stages **R0–R6**）  
> **交付成果**：主文 [`paper/manuscript_v6_nature_cities.pdf`](../../paper/manuscript_v6_nature_cities.pdf)（14 页，Title 72 字符 / Abstract 149 词 / 无 `## Introduction` / Main Text 3,481 词 / Methods 860 词 / 48 篇全量核验文献）、补充材料 [`paper/supplementary_information_v6.pdf`](../../paper/supplementary_information_v6.pdf)（9 页）、5 幅主图 [`paper/figures_v6/Fig1..5.{png,pdf}`](../../paper/figures_v6/)、全量 [`paper/source_data_v6/Source_Data_Fig1..5.csv`](../../paper/source_data_v6/)、Lean 4.36.0 形式化证明 [`formal_proofs/CascadeWaveTheorems.lean`](../../formal_proofs/CascadeWaveTheorems.lean)（退出码 0，零 `sorry`）、非循环门禁 [`scripts/paper_v6/verify_v6_scientific_integrity.py`](../../scripts/paper_v6/verify_v6_scientific_integrity.py)（**`TOTAL_ERRORS=0`**）及 `pytest` **`9/9` 通过**。

---

## 一、总览与修订时间轴：为什么在 `39219f3` 基础上必须进行 v6.0 根本性重构？

提交 `39219f3`（v5.0）虽已对齐 *Nature Cities* 篇幅、图表美学与基础自检，但 GPT-6 Astra 独立审查（对标 *Nature Cities* 标杆论文 Arora et al. 2026 [`9.00`]、Fang et al. 2026 [`8.75`]、Wang, Saiz & Li 2024 [`8.50`]，对 `39219f3` 给分 `7.00`）指出其存在**足以阻断投稿的三类根本科学缺口**，不能仅靠文案润色解决：

1. **传播边界（H1）**：两波相交最大范围 $x^*$ 已有 Taylor et al. (2017) Eq. (10) 先例；v5.0 的信号绿信比公式遗漏分母误算为 `2.30–2.80 m/s`（精确应为 `1.949–2.495 m/s`）且“降绿灯必扩大阴影”存在需求耦合反例；Songdo 缺乏跨路口同时覆盖，不能宣称“误差 `<4%`”；全篇缺少**真实物理清障/开绿时刻与连续有向上游物理队尾独立对齐**的实证链，也未直接实测固定线圈相对物理队尾的错标率；California 2024 条件比例反转未与无条件超额并列；Paris 固定 `+2h` 替代 IANA 时区、Austin 2021-03-14 夏令时错位且混入反向、UDOT 四模型占用映射不统一。
2. **信息边界（H2）**：v5.0 主提取器仅输出固定清障后 60 min 首达，导致长事故在等长窗内被错记为阴性；全月统一基线、通道推断及覆盖有效性检查均借用了预测时点之后的未来信息；2023 折外混阈再全集重拟合不是标准分裂共形，且 `89.74%` 边际覆盖低于 `90.23%` 恒阴性平凡基线；缺少此前**从未开启过的新月份**进行零泄露一次性前瞻评估。
3. **干预边界（H3）**：Tier 3A 与 Tier 3B 的未完成车辆延误账不统一；SLC 实景模型把实测南向重流 `1,396.5 vph` 错赋给北向；SLC 对称控制与事故知情压力控制动作权限不平等；未引入有限容量感知 Max-Pressure（Grégoire et al. 2015）；缺少单网络单变量蓄车因果实验（此前仅跨两座不同城市推断街区长度作用）；完整时延扫描中的非单调拍频直接反驳“普适单阈值悬崖”宣称。
4. **体例、引文与工程门禁**：标题 `126` 字符超 *Nature Cities* `90` 字符硬限；含违规 `## Introduction` 标题；60 条文献存在作者名/页码/归属瑕疵；TeX 文件含 `D:/...` 本地绝对路径；正文残留工程黑话与防御性话术；旧校验脚本存在循环自证。

因此，本轮以 **“先做决定性科学验证与公平实验，再按真实证据（含全部反例与失效边界）重写主文/SI/图表”** 为准则，严格推进 Stages **R0–R6**：

| 阶段 | 核心目标 | 关键执行与计算载体 | 硬门禁与结果 |
| :--- | :--- | :--- | :--- |
| **Stage R0** | Lean 4.36.0 机器形式化证明 + 零泄露/时钟/Union-Find 单元测试 | 本地 `lean` + `pytest` | `CascadeWaveTheorems.lean` 退出码 `0`（0 `sorry`/0 公理）；`9/9 pytest` 通过（含未来篡改逐比特不变性） |
| **Stage R1** | 决定性验证 #1：0.1 s 物理开绿—队尾链（NGSIM + UDOT 7181）与多城代理修复（Songdo/Madrid/Paris/Austin） | `gpu2`（`scheduleurm`）+ 本地 NGSIM/Austin 解析 | NGSIM 9 信号 `248` 万行 + UDOT `33` 次抢占/`4,280` 周期 + 统一算子 4 模型守恒 + Paris/Austin IANA 严格审计全部落盘 |
| **Stage R2** | 决定性验证 #2：零泄露前瞻 California H1/H2 与从未曝光 `2024-10` 一次性测试 | `gpu2`（`scheduleurm` `t43972`） | 严格前月基线 `p04/p09`、挽救 `122` 例长事故 FN、未曝光 `2024-10` HistGB `0.7612`、Mondrian 阳性覆盖 `90.75%`、在线 ACI 31 天轨线 |
| **Stage R3** | `3,120` 次严格等动作空间、等延迟、精确守恒 SUMO 仿真（Suite A/B/C） | HPC `node001..node006`（`scheduleurm` 52 个任务 `t43974–t44026`） | 49/49 测试分片 + 2/2 DEV 校准全量通过合并校验（`0` 瞬移、`0` 违例、全量精确车辆守恒、Arora/Fang 6 群体账本） |
| **Stage R4** | 重绘 5 幅 *Nature Cities* 主图 + 全量 `Source_Data_Fig1..5.csv` | 本地 `generate_nature_v6_figures.py` | 5 幅 300-DPI PNG + 矢量 PDF 逐像素目检零重叠（含同政策对 OSM 占有率及 $\Delta$ 图、色条、北箭头、比例尺） |
| **Stage R5** | 按官方体例与四条写作铁律重写主文/SI + 48 条核验文献 + 相对路径 XeLaTeX PDF | 本地 `build_nature_v6_pdfs.py` | Title 72 字符、Abstract 149 词、Main Text 3,481 词、Methods 860 词、48/48 核验引文、双册 PDF（14 页 + 9 页）逐页目检通过 |
| **Stage R6** | 非循环科学门禁验收 + 证据台账 `v6.0.0` + 溯源报告与洁净本地提交 | 本地 `verify_v6_scientific_integrity.py` + `git commit` | **`TOTAL_ERRORS=0`**，全部可复现依赖与前后对比记录固化至本地 Git 历史 |

---

## 二、GPT-6 Astra 独立审稿意见逐项响应与依据矩阵

| 审稿项 | `39219f3` 暴露的具体问题 | 为什么必须如此修改（科学依据） | v6.0 落地的具体修改与新增实证 | 核验文件 |
| :--- | :--- | :--- | :--- | :--- |
| **H1.1** | 最大排队范围 $x^*$ 已有 Taylor et al. (2017) Eq. (10) 先例；下界等号是瞬时擦边非正时长阻断；混淆首达滞后与追及滞后 | 学术先例必须显式归功，且数学上 $\Phi = 1 - s/w$ 时 $\tau_{\mathrm{obs}} \equiv 0$（零测度掠过）不能支撑横街实质阻断 | 正文/方法/SI 显式归功 Taylor et al. (2017) [18]；Lean 4 机器证明 `Theorem 1a–1c`，将严格开区间 $1-s/w < \Phi < 1$（$\tau_{\mathrm{obs}}>0$）与边界擦边（$\tau_{\mathrm{obs}}=0$）及滞后排序 $0 < L/s - \Delta \le s\Delta/(w-s)$ 严格分离 | `formal_proofs/CascadeWaveTheorems.lean`、`src/cascade_pinn/v3/wave_shadow_theory.py` |
| **H1.2** | 绿信比式误算为 `2.30–2.80 m/s`；声称 Songdo 验证“误差 `<4%`”及“降绿灯必扩大阴影”；Songdo 无跨口覆盖 | 省略分母构成硬算术错误；需求耦合下降低 $\gamma$ 会同步压缩可行来流 $q_0$ 与生长速度 $s$，存在精确反例；Songdo 两两相机重叠不足以形成跨口链 | 删除全部 `2.30–2.80` 与 `<4%` 宣称（纳入自动化黑名单门禁）；Lean 4 证明 `Theorem 2a–2c`：精确角点界 **`[1.9491, 2.4951] m/s`** 及精确反例（$\gamma: 1\to 0.65$ 时 $s/\bar{w}_{\mathrm{sec}}: 9/17 \to 67/1287$）；审计 Songdo 两两重叠仅 `60–109 s`、三口 `0 s`，降格为单进口道局部运动学 | `formal_proofs/CascadeWaveTheorems.lean`、`v6_r1b_songdo_madrid_summary.json` |
| **H1.3 / 决定性验证 #1** | 缺真实“物理开绿/清障—有向上游物理队尾”独立链；未实测线圈相对队尾错标率；CA 2024 条件反向未并列；贪心聚类非 Union-Find；长事件安慰剂排除不足 | 档案固定检测器代理与连续物理队尾是不同物理端点；长事故结果窗达 $t_c + \Delta$，若安慰剂仅排至 $+60\text{ min}$ 会引入邻近事故混杂 | ① **NGSIM 0.1 s 物理轨迹**（Peachtree `873,887` 行，Lankershim `1,607,319` 行，直行）：开绿后队尾再增 $\ge 10\text{ m}$ 占 `17/32 (+22.6 m)` 与 `8/44 (+31.4 m, w=4.00 m/s)`，Lankershim `sec 3 SB (165.2 m)` 实测开绿后队尾 `108.4->145.3 m` 并于 **`+16.5 s`** 首次越过上游路口；直接实测单点线圈错标率 **`40.4%–60.7%`**（FPR `44.1%–66.1%`，300 s 达 `83.3%`）。② **UDOT 7181**：`33` 次硬件抢占（`5` 次干净开绿后首达 `+17.9..+96.8 s`）与 `4,280` 干净周期（阴影楔形区到达率 `13.28% vs 7.74%`, `1.72×`, $P<10^{-5}$）。③ **CA 全量升级**：精确 Union-Find、全延展窗安慰剂排除、并列报告 4 个月无条件与条件阴影及确切分母、Fig. 2a 统一 `n>=15` 双组掩码无截断色阶 | `v6_r1c_ngsim_summary.json`、`v6_r1c_ngsim_spacetime_and_misclass.json`、`v6_r1a2_udot_preempt_summary.json`、`v6_r2_ca_zero_leakage_summary.json` |
| **H1.4** | Paris 固定 `+2h` 与全档案基线；Austin 丢弃时区（2021-03-14 错位）且混入反向；UDOT 4 模型占用映射算子不统一；Madrid 未清点 | 固定时差破坏夏令时对齐；未来数据入基线构成时间泄露；不同占用映射把算子差异混为模型物理差异 | Paris 改用 `Europe/Paris` IANA + 过去 45 天（止于前 24 h）因果基线（`38.65% vs 24.16% = 1.60×`，诚实披露 1-h 广义阴影 `20.86% vs 18.12%` 区间重叠）；Austin 改用 `America/Chicago` IANA + Union-Find + 严格无歧义单向配对（`22.36% vs 19.88%`, $P=0.68$ 零结果）；UDOT 解析 `All Important tables.xls`（BIFF8 21 表）并在**统一停车线区域容量算子**下重评 4 模型（Godunov CTM `-31.7% / -34.6%`，质量误差 $\le 5.19\times 10^{-10}$）；审计 Madrid 为 `2022-12` 流量配 `2025` 事故，零重叠直接止损排除 | `v6_r1d_paris_iana_summary.json`、`austin_v6_iana_directed_summary.json`、`v6_r1a_udot_audit_summary.json`、`v6_r1b_songdo_madrid_summary.json` |
| **H2.1 / 决定性验证 #2** | 固定 60 min 输出致长事故等长窗标签错置为阴性；全月基线/通道/覆盖校验借用未来信息；无真正未曝光测试月 | 任何读取 $t > t_{\mathrm{issue}}$ 的预处理或有效性过滤都会污染在线因果评估；已曝光旧月反复改指标只是复析 | 直接持久化真实等长首达 `onset_min_dm`（**挽救 `122` 例长事故假阴性**）；通道顺序一次冻结于 `2023-04`；基线严格仅用前一自然月（`p04->p05`, `p09->p10`）；单元测试强制验证篡改全部未来时刻特征差异 $\equiv 0.0$；提取此前**从未开启的 `2024-10`** (`n=14,859`, `1,395` 阳性) 一次性评估 LR (`0.7323`) / **HistGB (`0.7612`, ECE `0.0044`)** / MLP (`0.7388`) 并保存迭代收敛曲线 | `v6_r2_ca_zero_leakage_summary.json`、`tests/test_v6_zero_leakage_and_clock.py` |
| **H2.2** | 折外混阈再重拟合不是真分裂共形；90% 边际覆盖被 90.6% 常阴基线架空；子样本 AUROC 不能当总体提升；事后对比混入多种未来量 | 稀有阳性事件（`9.4%`）下边际分裂共形可退化为全报阴性而无预警价值；需分解时长与严重度贡献 | 冻结训练 (`2023-05`) / 独立校准 (`2023-10`, 零重拟合) / 验证 (`2024-05`) / 未曝光测试 (`2024-10`)：主动揭露朴素边际共形阳性覆盖仅 **`3.80%`**（`99.3%` 报 `{0}`）；**Mondrian 类别条件共形**恢复 **`90.75%` 阳性覆盖**与 `89.72%` 边际覆盖；实现 **在线 ACI（Gibbs & Candès 2021）** 31 天滚动轨线（`90.03%`）；将事后上限干净拆分为 `Info-4a (+时长: 0.7591)` 与 `Info-4b (+完整严重度: 0.8368)` | `v6_r2_ca_zero_leakage_summary.json`、Fig. 3b–d |
| **H3.1–H3.3** | Tier 3A/3B 延误账不统一；SLC 方向倒置；动作空间不平等；无容量感知 MP 对照；无单网络蓄车因果检验；“普适悬崖”被非单调拍频反驳 | 只有同信息、同控制路口、同合法相位集与同精确延误账才能区分控制结构与权限差异；单网络单变量扫 $L_{\mathrm{up}}$ 才能剥离跨城混杂 | 全部 **`3,120` 次 SUMO** 统一精确有限视界意图需求延误账与逐次车辆守恒断言（`0` 瞬移/`0` 安全违例）；全部 7 主控制器严格共享同一 3 路口、同一 $\tau$ 延迟缓冲与同一对称相位集，加入饱和流加权且经独立 5 种子 DEV 24 步校准的 **`CA_MP_Gregoire` (2015)** 与 **`SA_WH`**；新增 **Suite A 单网络因果扫描**（仅变 $L_{\mathrm{up}}=120..480\text{ m}$，证实双侧蓄车边界）；修正 **SLC 700 E 为精确南向重流 (`1,396.5 vph` SB)** 与真实 `500 East` 旁路；新增 **Arora/Fang 式 6 移动组绝对+相对延误账**、等动作空间单向相位附录与分面 9 点 `tau_blind`（彻底删除“普适悬崖”宣称） | `v6_r3_fair_sumo_master_summary.json`、`v6_r3_spatial_maps.json`、Fig. 4 & Fig. 5 |
| **体例、引文、图表与门禁** | 标题 `126` 字符超限；含 `## Introduction`；60 条文献有瑕疵；TeX 含 `D:/...`；工程黑话与防御话术；循环校验 | 对齐 *Nature Cities* 官方投稿硬规范、跨机可编译性、零循环科学校验 | 标题缩至 **72 字符**；删 `## Introduction`；Abstract **149 词**、Main Text **3,481 词**、Methods **860 词**；精炼为 **48 条 100% 核验文献**（补 Taylor 2017、Duan 2023、Grégoire 2015、Gibbs & Candès 2021、Arora 2026、Fang 2026、Wang 2024、Wu 2025，修全 Alvarez Lopez / C. Kiakaki / Barthélemy / Knoop）；TeX 100% 相对路径 `figures_v6/Fig*.pdf`；5 图逐像素目检零重叠（Fig. 4 改同政策对 + $\Delta$ 图 + 色条/北箭头/比例尺/ODbL）；新建非循环门禁 **`verify_v6_scientific_integrity.py` (`TOTAL_ERRORS=0`)** | `manuscript_v6_nature_cities.{md,tex,pdf}`、`supplementary_information_v6.{md,tex,pdf}`、`v6_verified_bibliography.json`、`verify_v6_scientific_integrity.py` |

---

## 三、分阶段详细推进、修改记录与科学依据（Stage R0 $\to$ Stage R6）

### Stage R0：Lean 4 形式化证明与零泄露防线（2026-12-04 晨）
- **新增/修改文件**：[`formal_proofs/CascadeWaveTheorems.lean`](../../formal_proofs/CascadeWaveTheorems.lean)、[`src/cascade_pinn/v3/wave_shadow_theory.py`](../../src/cascade_pinn/v3/wave_shadow_theory.py)、[`tests/test_v31_deconfound_and_ctm.py`](../../tests/test_v31_deconfound_and_ctm.py)、[`tests/test_v6_zero_leakage_and_clock.py`](../../tests/test_v6_zero_leakage_and_clock.py)。
- **核心动作**：纯 Lean 4 核心整数交叉乘法形式化证明 8 个定理（`theorem_1a` 至 `theorem_4b`），不引入任何外部公理或浮点近似；同步在 `wave_shadow_theory.py` 中区分 `reaches_upstream_link`、`sustained_upstream_contact`、`is_grazing_contact`、`first_arrival_lag_s` 与 `contact_duration_s`；在派发任何服务器科学作业前，强制先通过 `9/9` 项 `pytest` 单元测试（含未来篡改逐比特不变性、120 min 事故 195 min 首达挽救、传递闭包 Union-Find、Austin 2021-03-14 08:00 UTC DST 切换）。

### Stage R1：决定性验证 #1 — 0.1 s 物理真值与多城档案纠偏
- **R1-A / R1-A2（UDOT 10 路口与 Signal 7181，`gpu2`）**：编写 [`run_v6_r1a_udot_10sig_and_xls.py`](../../scripts/remote/v6_audit/run_v6_r1a_udot_10sig_and_xls.py) 与 [`run_v6_r1a2_udot_preemption_and_interjunction.py`](../../scripts/remote/v6_audit/run_v6_r1a2_udot_preemption_and_interjunction.py)，纯 Python OLE2/BIFF8 解析 `7.13 MB All Important tables.xls`（21 工作表、30,606 字符串）确认 10 路口通道；提取 Signal 7181 全部 33 次硬件优先抢占（`EventCode 102->104`）与 4,280 个高峰干净周期直接检验 Theorem 1 阴影楔形区（`13.28% vs 7.74%`, `1.72×`, $P<10^{-5}$）；新增**统一停车线区域容量算子**消除四模型映射差异。
- **R1-B（Songdo 与 Madrid 审计，`gpu2`）**：编写 [`run_v6_r1b_songdo_and_madrid_forensic.py`](../../scripts/remote/v6_audit/run_v6_r1b_songdo_and_madrid_forensic.py)，证实 Songdo A/B/E 两两重叠仅 `60–109 s`、三口同时 `0 s`（间距 `258.7–470.9 m` vs `~190 m` 视场），故严格限定为单进口道局部波速统计；证实服务器 Madrid 样本为 2022-12 流量与 2025 事故，零重叠予以排除。
- **R1-C（USDOT FHWA NGSIM 9 信号 0.1 s 连续轨迹）**：编写 [`run_v6_r1c_ngsim_lankershim_peachtree.py`](../../scripts/remote/v6_audit/run_v6_r1c_ngsim_lankershim_peachtree.py) 与 [`extract_v6_ngsim_spacetime_trace.py`](../../scripts/local/extract_v6_ngsim_spacetime_trace.py)，直接读取 Peachtree（5 信号 `873,887` 行）与 Lankershim（4 信号 `1,607,319` 行）严格直行轨迹，观测物理开绿后连续队尾增长及 Lankershim `sec 3 SB` `+16.5 s` 跨口首达，并量化虚拟固定线圈（15/30/50 m × 10/30/60/300 s）相对物理队尾的错标率（`40.4%–60.7%`）。
- **R1-D（Paris & Austin IANA 时区与因果基线重构）**：编写 [`run_v6_r1d_paris_iana.py`](../../scripts/remote/v6_audit/run_v6_r1d_paris_iana.py)（`Europe/Paris` + 严格过去 45 天基线，并与全档案基线并列披露）与 [`analyze_austin_v6.py`](../../scripts/local/analyze_austin_v6.py)（`America/Chicago` + Union-Find + 全延展窗安慰剂 + 严格无歧义单向配对，诚实定性 15 min 蓝牙为空对照零结果 $P=0.68$）。

### Stage R2：决定性验证 #2 — 零泄露前瞻 California 管线与未曝光 `2024-10` 一次测试
- 编写 [`run_v6_r2_extract_traffident_new_months.py`](../../scripts/remote/v6_audit/run_v6_r2_extract_traffident_new_months.py) 与 [`run_v6_r2_ca_zero_leakage.py`](../../scripts/remote/v6_audit/run_v6_r2_ca_zero_leakage.py)（`gpu2` 作业 `t43972`）：
  - 通过 HTTP 206 ZIP64 Range 精准提取严格前月基线 `2023_p04/09`、`2024_p04/09` 及此前**从未开启的 `2024_p10.npy`**；
  - 冻结通道 `[0, 1, 2]` 于 `2023-04`，直接持久化等长首达 `onset_min_dm`（挽救 `122` 例长事故假阴性）；
  - 在 `2023-05`（训练）$\to$ `2023-10`（独立共形校准，零重拟合）$\to$ `2024-05`（验证与收敛监控）$\to$ **未曝光 `2024-10`**（一次性评估）上对比 SGD-LR、HistGB、MLP 三类模型，产出迭代收敛轨迹、拆分事后上限（`Info-4a/4b/4c`）、朴素边际共形 vs Mondrian 类别条件共形 vs 在线 ACI 31 天滚动覆盖轨线。

### Stage R3：`3,120` 次严格等动作空间、等延迟、精确守恒 SUMO 仿真（HPC 超高并行）
- 编写统一微观引擎 [`run_v6_r3_fair_sumo_worker.py`](../../scripts/remote/v6_audit/run_v6_r3_fair_sumo_worker.py)、远端聚合门禁 [`run_v6_r3_merge_and_verify.py`](../../scripts/remote/v6_audit/run_v6_r3_merge_and_verify.py) 与三波分片编排器 [`submit_v6_r3_hpc_sharded_suite.py`](../../scripts/local/submit_v6_r3_hpc_sharded_suite.py)、[`freeze_suite_c_params_and_launch_wave2.py`](../../scripts/local/freeze_suite_c_params_and_launch_wave2.py)：
  - **Wave 1（`t43975–t43986`）**：Suite C 独立开发校准（`seeds 201..205`, 24 步坐标搜索 × 2 方法 × 2 城 = `480` 次，固化 `calib/frozen_dev_params.json`）+ Suite A 单网络因果蓄车扫描（`L_up = 120..480 m`, `L_crit = 300 m`, `N=20` 种子 `401..420`, 10 分片 = `700` 次）。
  - **Wave 2（`t43987–t44025`，39 分片铺满 `node001..node006`）**：Suite B 实景 OSM SLC（精确南向重流 `1,396.5 vph` SB、`402.0 m` `600 S–800 S`、真实 `500 East` 旁路）与 Paris（`Bd Saint-Germain`、`1,092.7 vph` 实测线圈、左岸旁路），包含 `N=30` 无改道主矩阵（`420` 次）、`N=20` B1/B2 改道（`400` 次）、`N=20` 全 9 点 `tau_blind` 扫描（`1,080` 次）与 `N=20` 等动作空间单向相位附录（`40` 次）= `1,940` 次。
  - **Wave 3（`t44026`）**：远端汇总校验全部 49 个测试分片（`2,640` 次测试 + `480` 次 DEV = **`3,120` 次**），断言 `0` 瞬移、`0` 安全违例与逐次车辆守恒，计算 2,000 次配对自助法 95% CI、Arora/Fang 6 群体账本、空间占有率及 $\Delta$ 图与 10 s 队列演化轨线，仅拉回 `1.1 MB` 与 `13 KB` 两份紧凑 JSON。

### Stage R4–R6：出版级图件、*Nature Cities* 定稿、双册 XeLaTeX PDF 与非循环门禁
- **R4 图件**：[`generate_nature_v6_figures.py`](../../scripts/paper_v6/generate_nature_v6_figures.py) 生成 5 幅 300-DPI PNG + 矢量 PDF（[`paper/figures_v6/Fig1..5`](../../paper/figures_v6/)）及 [`paper/source_data_v6/Source_Data_Fig1..5.csv`](../../paper/source_data_v6/)，并经逐图像素目检与多轮微调（见第四节）。
- **R5 主文/SI/文献/PDF**：按四条写作铁律重写 [`manuscript_v6_nature_cities.md`](../../paper/manuscript_v6_nature_cities.md) 与 [`supplementary_information_v6.md`](../../paper/supplementary_information_v6.md)，精炼 48 篇全量核验文献 [`v6_verified_bibliography.json`](../../paper/v6_verified_bibliography.json)，通过 [`build_nature_v6_pdfs.py`](../../scripts/paper_v6/build_nature_v6_pdfs.py) 以 100% 相对路径编译出双册 XeLaTeX PDF 并逐页渲染目检。
- **R6 门禁与固化**：[`verify_v6_scientific_integrity.py`](../../scripts/paper_v6/verify_v6_scientific_integrity.py) 一次性通过（`TOTAL_ERRORS=0`），同步升级证据台账 [`claim_evidence_ledger.yaml`](../../evidence_ledger/claim_evidence_ledger.yaml) 至 `v6.0.0` 并更新 [`AGENTS.md`](../../AGENTS.md)。

---

## 四、推进过程中的工程故障、暴露问题与透明修正记录

遵循零隐瞒原则，本轮执行过程中遇到的全部 8 次技术报错、数据发现与视觉/排版瑕疵及具体修复措施如下：

1. **NGSIM 下载在 `gpu2` 遇 HTTP 403（`t43966`）**：Socrata 端点拒绝默认 Python UA；改为 `UA = "curl/8.4.0"` 并在本机直接拉取缓存 248 万行至 `artifacts/local_data/ngsim_v6/`（`200 OK`，原始大 CSV 绝不入 Git）。
2. **HPC 作业脚本 CRLF 换行与 `setsid` 参数超长（`t43968`/`t43969`）**：Windows 换行符与在 `cmd` 内嵌 base64 `.net.xml` 导致远端启动失败；改为纯 LF 换行并经 `scp -J scheduleurm-gpu1` 一次性 staging 至 HPC 共享 NFS `/home/zhengliang01/scheduleurm_work/v6_sumo_stage/`。
3. **California 拓扑解析制表符错配（`t43970`）**：`load_ca_topology` 误用逗号分隔导致空数组报错；修正为 `delimiter="\t"` 后 `t43972`（779 s）一次完整通过。
4. **HPC `node007` 隧道掉线与 `rsync` 挂起（`t43971`/`t43973`）**：限定稳定计算节点 `node001..node006` 并启用 `"skip_launch_staging": True`，实现 39 个 Suite B 分片并行数分钟内全量完成。
5. **`CA_MP_Gregoire` 早期实现缺乏饱和流加权**：初版压力权重未按车道饱和流加权导致 Paris 出现非公平稻草人饿死（`255 veh-h`）；修复为按车道饱和流与标称配时先验加权后（Paris 降至 `161.8 veh-h` 级别），配合 24 步独立 DEV 校准，使 `CA_MP_Gregoire` 成为真正强对照（在 SLC DEV 甚至以 `-79.7%` 领先 `SA_WH`，在 SLC 单向相位测试以 `-32.9%` 领先 `SA_WH_Dir`）。
6. **5 幅主图逐像素目检与修正**：目检发现 Fig. 1b2 标题/图例重叠、Fig. 1d 文本压柱、Fig. 2 色条与双轴碰撞、Fig. 3b 标注拥挤、Fig. 4 缺占有率/$\Delta$ 色条且 Panel 4d 上下边距偏紧、Fig. 5b 顶图图例压橙色曲线、Fig. 5c 曲线穿图例——全部逐项修正并重新目检至零重叠。
7. **XeLaTeX 编译三项细节修复**：① URL `https://` 触发了 `r"[A-Za-z]:[/\\]"` 绝对路径误报，修正为 `(?<![A-Za-z])[A-Za-z]:[/\\]`；② Windows MiKTeX 无 `Liberation Serif`，切换为 `Georgia`/`Arial`/`Consolas`；③ 逐页渲染目检捕获 Fig. 1–3 图注中 `2024\*` 渲染为 `2024\{*}` 及 SI 表 3.2 `HistGradientBoosting` 贴边，修正转义与列简写并重新目检通过。
8. **非循环门禁四项最终校准**：修正注释内 `sorry` 与数学区间 `[0, 420]`/`[120, 480]` 误判后，门禁捕获真实篇幅超限（Abstract `152 w > 150`、Main Text `3,575 w > 3,500`）；经无损精炼压缩至 **Abstract `149 w`、Main Text `3,481 w`**，最终门禁 `TOTAL_ERRORS=0`。

---

## 五、`39219f3`（v5.0）vs `v6.0` 前后复现对比总表

下表并排记录 `39219f3`（v5.0）与 `v6.0` 的全部关键量化结果，明确标出 **哪些原结论经严审后被纠正/收缩**、**哪些原结论在零泄露/公平重算下稳健复现**、以及 **哪些属于全新补齐的决定性证据**：

| 维度 / 指标 | `39219f3`（v5.0 原稿） | `v6.0`（本轮最终稿） | 变化性质与科学含义 |
| :--- | :--- | :--- | :--- |
| **数学形式化与先例归属** | 人工推导，未显式归功 Taylor (2017) Eq. 10；未分离擦边等号与开区间 | **Lean 4.36.0 零 `sorry` 机器证明 8 条定理**；显式归功 Taylor (2017)；严格分离 $\tau_{\mathrm{obs}}>0$ 与擦边 $\tau_{\mathrm{obs}}=0$ | **【新增决定性证明 + 规范先例】** 消除数学严谨性漏洞 |
| **信号绿信比波速 $\bar{w}_{\mathrm{sec}}(\gamma)$** | 误算 `2.30–2.80 m/s`，宣称与 Songdo 吻合 `<4%` 且降 $\gamma$ 普遍扩大阴影 | 精确证明 **`1.949–2.495 m/s`**；机器证明需求耦合反例（$s/\bar{w}_{\mathrm{sec}}: 9/17 \to 67/1287$）；Songdo 仅作单口局部运动学（重叠 `60–109 s`，三口 `0 s`） | **【诚实纠错与收缩】** 彻底根除算术错误与过度外推 |
| **0.1 s 物理开绿—队尾实证** | 缺失（仅有停车线饱和阈值代理与单口航拍） | **NGSIM 9 信号 `248` 万行**：开绿后队尾再增 `17/32 (+22.6 m)` / `8/44 (+31.4 m, w=4.00 m/s)`，Lankershim `sec 3 SB` `+16.5 s` 跨口首达；**实测单点线圈错标率 `40.4%–60.7%`**；**UDOT 7181**：`33` 次硬件抢占（`5` 次开绿后首达）+ `4,280` 周期阴影楔形区 **`1.72×`** ($P<10^{-5}$) | **【全新决定性实证 #1】** 首次直接对齐物理开绿与连续物理队尾并量化点检测器误差 |
| **UDOT 四模型守恒 RMSE 降幅** | 各自原生映射：`Godunov -38.3%/-40.6%` vs `Pulse PQ -29.3%/-31.0%` | **统一停车线区域容量算子**：`Godunov -31.7%/-34.6%`、`Pulse PQ -31.3%/-33.5%`、`Newell-LTM -30.1%/-32.2%`（质量误差 $\le 5.19\times 10^{-10}$；SI 并列保留原生映射） | **【去算子混杂重算】** 证实脉冲解析贡献 $>30\%$ 降幅且不依赖映射差异 |
| **California H1 跨月档案复现** | 3 个月（`23-05/10`, `24-05`，`43,031` 例），同月基线、贪心聚类、短窗安慰剂、未并列 2024 条件反向 | **4 个月（含未曝光 `2024-10`，`57,837` 例）**，严格前月基线、精确 Union-Find、全窗安慰剂、挽救 `122` 例长事故 FN：上游拥堵 `2.28–2.65×`，楔形无条件超额 **`1.64–3.25×`**（`24-10` 达 `3.25×`），并列披露条件比例波动（分母 `n=15–18`） | **【零泄露扩月稳健复现 + 诚实并列反例】** |
| **Paris & Austin 档案代理** | Paris 固定 `+2h` 与全档案基线（`2.22×/2.89×`）；Austin 丢弃 DST、含反向（`23.0% vs 17.8%`, $p=0.24$） | Paris **`Europe/Paris` IANA + 严格过去 45 天基线**（`38.65% vs 24.16% = 1.60×`，1-h 广义阴影 `20.86% vs 18.12%` 区间重叠）；Austin **`America/Chicago` + 严格单向**（`22.36% vs 19.88%`, $P=0.68$ 空对照） | **【严格时钟纠偏与诚实定性】** |
| **California H2 前瞻预测与共形** | 存在长事故标签错置与全月/后窗泄露；折外混阈重拟合得 `89.74%`（低于 `90.23%` 恒阴性）；子样本拒识 `0.8314` | **零泄露逐比特不变性验证** + **从未曝光 `2024-10`** 一次测试：LR `0.7323`、**HistGB `0.7612` (ECE `0.0044`)**、MLP `0.7388`；拆分事后 `Info-4a 0.7591` vs `Info-4b 0.8368`；揭露朴素边际共形仅 **`3.80%`** 阳性覆盖，**Mondrian 恢复 `90.75%`**，在线 ACI 追踪 `90.03%` | **【全新决定性实证 #2】** 从“暂不可用”跃升为真正零泄露前瞻证据与共形方法论发现 |
| **单网络蓄车因果检验** | 缺失（靠对比 SLC 与 Paris 两座不同城市推断街区长度作用） | **Suite A 单网络单变量扫 $L_{\mathrm{up}}=120..480\text{ m}$（`700` 次）**：揭示双侧蓄车边界——`120–180 m`（`+33..+69%`）与 `480 m`（`+33%`）净害，`250–350 m` 下 `SA_WH` 达 **`-10.1% / -40.2%`**（`0.0` 未进入） | **【全新因果解耦】** 无跨城混杂验证 Theorem 4 蓄车相变 |
| **实景 OSM 无改道主对比 (`B0`)** | 仅 `N=20`、SLC 方向倒置、不对称动作权限：SLC `Sym -30.9%*` vs `MP-Inc -32.8%*`；Paris `Sym +2.7%*` vs `MP-Inc +7.2%*` | **`N=30` 未见种子 + 精确 SLC 南向重流 + 严格等动作空间 + 独立 DEV 校准**：`Local_Retiming (+48.6%*/+20.2%*)` 与 `Queue_MP (+133.5%*/+19.8%*)` 严重净害；SLC 对称无改道下 `CA_MP (+1.6%, 中位 -39.8%)`、`SA_WH (+17.8%, 中位 -0.3%)`、`FixedHold (-9.5%)` 均跨零；Paris 全 6 种单廊道控制净害（`SA_WH +7.8%*`：关键横街 `-19.1 s/v` 但上游横街 `+70.9 s/v`） | **【诚实重大修正】** 修正方向倒置与不对称权限后，揭示真实街网上无改道/无单向相位时单廊道对称控制并不普遍优于固定配时，极大提升政策真实性与可信度 |
| **实景 OSM 旁路改道与单向相位** | B1 20% 改道下 SLC 基准自缓解；单向相位与对称混在同一主表对比 | **SLC `500 E` 20% 改道（`N=20`）**：**`SA_WH -53.1% [-65.2, -29.7]`、`0.0` 未进入（20/20 种子）、锁死 `18.7%->8.3%`**；**SLC 等动作空间单向相位附录（`N=20`）**：**`CA_MP_Gregoire_Dir -32.9%`（80% 胜率）**优于 `SA_WH_Dir (-6.3%)` | **【揭示真正决定性操作条件】** 明确旁路改道与单向相位是解锁实景大幅收益的必要条件 |
| **派发时延扫描 ($\tau_{\mathrm{blind}}$)** | 宣称“跨城普适崩塌悬崖 $\tau_{\mathrm{blind}}/T_{\mathrm{cascade}}\approx 1$” | **双城分面 9 点扫描（`1,080` 次）**：两城均呈强烈非单调周期谐波交互（Paris `SA_WH` 在 `300 s` 现 `-3.4%*`；SLC `CA_MP` 在 `+1.8%..+100.5%*` 震荡），**彻底废除“普适悬崖”宣称** | **【诚实收缩与边界化】** 与全部实测点 100% 一致 |
| **官方体例、文献与门禁** | Title `126` 字符；有 `## Introduction`；60 条文献有瑕疵；TeX 含 `D:/`；循环校验 | **Title `72` 字符**；无 `## Introduction`；Abstract **`149` 词**；Main Text **`3,481` 词**；Methods **`860` 词**；**`48/48` 全核验文献**；TeX **100% 相对路径**；非循环门禁 **`TOTAL_ERRORS=0`** | **【全面达标】** 100% 对齐 *Nature Cities* 投稿规范 |

---

## 六、`scheduleurm` 远程作业与本地执行输出清单

本轮所有服务器端大计算均通过 `scheduleurm` 派发与管理（对应提交清单已全部归档于 [`artifacts/local_data/v6_jobs/`](../../artifacts/local_data/v6_jobs/)），所有原始大文件（如数 GB TraffiDent `.npy`、UDOT `.csv` 与 HPC 49 个原始分片 JSON）均留在服务器，本机仅拉取紧凑 JSON 摘要：

| 清单文件 (`artifacts/local_data/v6_jobs/`) | 核心作业与节点 | 产出紧凑回执 (`artifacts/remote_evidence/v6_audit_20261204/`) |
| :--- | :--- | :--- |
| `v6_wave1_gpu2_jobs.jsonl` (`3` 任务) | `gpu2`：UDOT 10 路口 + `xls` 审计、Songdo/Madrid 审计、TraffiDent 前月 + `2024-10` 精准取数 | `v6_r1a_udot_audit_summary.json` (17 KB)、`v6_r1b_songdo_madrid_summary.json` (64 KB) |
| `v6_wave2_r1_hpc_jobs.jsonl` (`4` 任务) | `gpu2`：UDOT 7181 硬件抢占与 4,280 周期测试、Paris `Europe/Paris` IANA 因果审计 | `v6_r1a2_udot_preempt_summary.json` (9 KB)、`v6_r1d_paris_iana_summary.json` (9 KB) |
| 本地脚本 `run_v6_r1c_ngsim_lankershim_peachtree.py`、`extract_v6_ngsim_spacetime_trace.py`、`analyze_austin_v6.py` | 本机：NGSIM Peachtree/Lankershim 9 信号（248 万行）物理队尾与线圈错标、Austin `America/Chicago` 严格单向审计 | `v6_r1c_ngsim_summary.json` (8 KB)、`v6_r1c_ngsim_spacetime_and_misclass.json` (97 KB)、`austin_v6_iana_directed_summary.json` (9 KB) |
| `v6_r2_ca_zero_leakage.jsonl` (`1` 任务, `t43972`) | `gpu2`：严格零泄露 4 月 H1/H2 + 未曝光 `2024-10` + 3 模型收敛 + 真分裂/Mondrian/ACI | `v6_r2_ca_zero_leakage_summary.json` (233 KB) |
| `hpc_preflight_tiny.jsonl` (`1` 任务, `t43974`) | HPC `node003`：3 仿真预检（验证 0 瞬移/0 违例/精确车辆守恒/等动作空间断言） | 远端预检通过，放行全量分片 |
| `v6_r3_wave1_a_and_c.jsonl` (`12` 任务, `t43975–t43986`) | HPC `node001..node006`：Suite C 独立 DEV 校准（480 次）+ Suite A 10 分片（700 次） | 远端 NFS `calib/frozen_dev_params.json` + 10 个 `suite_a_*.json` |
| `v6_r3_wave2_b_39shards.jsonl` (`39` 任务, `t43987–t44025`) | HPC `node001..node006`：Suite B 实景 OSM SLC & Paris 全矩阵 39 分片（1,940 次） | 远端 NFS 39 个 `b_*.json` |
| `v6_r3_wave3_merge.jsonl` (`1` 任务, `t44026`) | HPC `node003`：全量 49 分片合并校验、2,000 次自助法 95% CI、6 群体账本、空间与时间轨迹汇总 | `v6_r3_fair_sumo_master_summary.json` (1.08 MB)、`v6_r3_spatial_maps.json` (13 KB) |

---

## 七、保障主文与补充材料 100% 可复现的完整依赖文件清单与一键复现路径

本仓 Git 历史已完整追踪下列全部重建依赖（零遗漏，且排除了 >200 MB 原始 CSV 与临时 `.aux/.log` 噪声）：

1. **终稿成文与 PDF**：[`paper/manuscript_v6_nature_cities.{md,tex,pdf}`](../../paper/manuscript_v6_nature_cities.pdf)、[`paper/supplementary_information_v6.{md,tex,pdf}`](../../paper/supplementary_information_v6.pdf)、[`paper/v6_verified_bibliography.json`](../../paper/v6_verified_bibliography.json)。
2. **出版主图与全量 Source Data**：[`paper/figures_v6/Fig1..5.{png,pdf}`](../../paper/figures_v6/)、[`paper/source_data_v6/Source_Data_Fig1..5.csv`](../../paper/source_data_v6/)。
3. **形式化证明、核心物理源码与单元测试**：[`formal_proofs/CascadeWaveTheorems.lean`](../../formal_proofs/CascadeWaveTheorems.lean)、[`src/cascade_pinn/v3/wave_shadow_theory.py`](../../src/cascade_pinn/v3/wave_shadow_theory.py)、[`tests/test_v6_zero_leakage_and_clock.py`](../../tests/test_v6_zero_leakage_and_clock.py)、[`tests/test_v31_deconfound_and_ctm.py`](../../tests/test_v31_deconfound_and_ctm.py)。
4. **全部紧凑实证/仿真 JSON 与实景 OSM 路网几何**：[`artifacts/remote_evidence/v6_audit_20261204/`](../../artifacts/remote_evidence/v6_audit_20261204/)（10 个 JSON）、[`artifacts/remote_evidence/v31_audit_20261202/track_b_udot_songdo_summary.json`](../../artifacts/remote_evidence/v31_audit_20261202/track_b_udot_songdo_summary.json) & [`songdo_full_all_legs_v31.json`](../../artifacts/remote_evidence/v31_audit_20261202/songdo_full_all_legs_v31.json)、[`artifacts/local_data/real_osm_v4/slc_700e_central_real.net.xml`](../../artifacts/local_data/real_osm_v4/slc_700e_central_real.net.xml) & [`paris_bsg_real.net.xml`](../../artifacts/local_data/real_osm_v4/paris_bsg_real.net.xml)。
5. **全部实验、制图、编排、编译与非循环门禁脚本**：[`scripts/remote/v6_audit/`](../../scripts/remote/v6_audit/)、[`scripts/paper_v6/`](../../scripts/paper_v6/)、[`scripts/local/`](../../scripts/local/)（`analyze_austin_v6.py`、`extract_v6_ngsim_spacetime_trace.py`、`submit_v6_*.py`、`freeze_suite_c_params_and_launch_wave2.py`、`inspect_v6_r2.py`）。
6. **审稿记录、修订方案、证据台账与作业清单**：[`docs/audits/paper1_v5_independent_review_and_revision_plan_20261203.md`](paper1_v5_independent_review_and_revision_plan_20261203.md)、[`output/pdf/paper1_v5_independent_review_and_revision_plan_20261203.pdf`](../../output/pdf/paper1_v5_independent_review_and_revision_plan_20261203.pdf)、[`paper/manuscript_v5_audit_revision_20261203.md`](../../paper/manuscript_v5_audit_revision_20261203.md)、[`paper/supplementary_information_v5_audit_revision_20261203.md`](../../paper/supplementary_information_v5_audit_revision_20261203.md)、[`docs/first_paper_v6_post_audit_revision_plan_and_pipeline_2026-12-04.md`](../first_paper_v6_post_audit_revision_plan_and_pipeline_2026-12-04.md)、[`docs/audits/paper1_v6_post_audit_revision_and_verification_report_20261204.md`](paper1_v6_post_audit_revision_and_verification_report_20261204.md)、[`evidence_ledger/claim_evidence_ledger.yaml`](../../evidence_ledger/claim_evidence_ledger.yaml)（`v6.0.0`）、[`artifacts/local_data/v6_jobs/`](../../artifacts/local_data/v6_jobs/) 与 [`AGENTS.md`](../../AGENTS.md)。

**本地一键独立重建与全量核验命令**（在仓库根目录执行，零绝对路径依赖）：
1. `lean formal_proofs/CascadeWaveTheorems.lean`（验证全部 8 条定理，退出码 0）
2. `PYTHONPATH=src pytest -q tests/test_v6_zero_leakage_and_clock.py tests/test_v31_deconfound_and_ctm.py`（验证零泄露逐比特不变性、DST、Union-Find、理论同步，9/9 通过）
3. `python scripts/paper_v6/generate_nature_v6_figures.py`（从 JSON 与 `.net.xml` 重建全部 5 幅主图与 5 份 Source Data CSV）
4. `python scripts/paper_v6/build_nature_v6_pdfs.py`（纯相对路径编译主文与补充材料双册 XeLaTeX PDF）
5. `python scripts/paper_v6/verify_v6_scientific_integrity.py`（全自动非循环科学门禁，要求 `TOTAL_ERRORS=0`）

---

## 八、保留的诚实边界与投稿前待团队确认清单

1. **物理真值范围**：NGSIM（9 信号）与 UDOT Signal 7181（33 次抢占、4,280 周期）提供城市信控干道周期与优先抢占下的 0.1 s 物理开绿—队尾证据，不冒充带连续航拍轨迹的多路口高速公路交通事故链。
2. **档案代理语义分离**：California 5 min、Paris 1 h 与 Austin 15 min 严格按各自传感器语义与分辨率独立呈现，不混同为物理队尾真值；Austin 15 min 明确列为零结果对照。
3. **仿真范围**：3,120 次 SUMO 实验属受控与实景 OSM 廊道+旁路子网上的条件反事实评估（固定泊松需求与外生改道比例），不替代城市级动态配流或物理现场控制器部署试验。
4. **投稿前团队确认项**：补全实际作者署名、单位、通讯作者、资助基金号与正式 `Author Contributions`、准备投稿信（Cover Letter）与 *Nature* Reporting Summary，并在录用后固化代码仓永久 Zenodo DOI。
