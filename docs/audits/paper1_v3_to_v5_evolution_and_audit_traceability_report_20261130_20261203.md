# 首篇论文（*Nature Cities* 投稿版）全周期推进、审稿自查与修改溯源报告（2026-11-30 09:26 — 2026-12-03 21:03）

> **文档编号**：`AUDIT-TRACE-P1-v3.0-to-v5.0-20261203`  
> **覆盖周期**：`2026-11-30 09:26 (+08:00)` 至 `2026-12-03 21:03 (+08:00)`  
> **版本演进链路**：`11-10 E0 僵局` $\to$ `v3.0 破局闭环` $\to$ `v3.1 法医去混杂` $\to$ `v3.2 零缩放盲测` $\to$ `v4.0 实景 GIS 旗舰` $\to$ `v4.1 物理重算纠偏` $\to$ **`v5.0 Nature Cities 终极投稿版`**  
> **最终交付资产**：[`paper/manuscript_v5_nature_cities.pdf`](../../paper/manuscript_v5_nature_cities.pdf)（14 页，Abstract 144 词 / Main Text 3,446 词 / 60 篇核验文献）、[`paper/supplementary_information_v5.pdf`](../../paper/supplementary_information_v5.pdf)（14 页）、5 幅封面级主图 [`paper/figures_v5/Fig1..5.{png,pdf}`](../../paper/figures_v5/)、全子图 Source Data [`paper/source_data_v5/Source_Data_Fig1..5.csv`](../../paper/source_data_v5/)、自动化核验门禁 **`95/95 [PASS]`**（[`verify_v5_integrity.py`](../../scripts/paper_v3/verify_v5_integrity.py)）、单元测试 **`14/14 PASSED`**（`pytest`）。

---

## 一、总览与演进时间轴：为什么必须经历从 v3.0 到 v5.0 的六次迭代？

2026 年 11 月 30 日 09:26 启动本轮深度重构前，项目处于持续近一个月的**结构性僵局**：历史合成稿（`manuscripts/nature/main_text.md`）因零真实数据与 `2.8–4.6 ms/车` 微弱收益已按 11-10 决定永久退出新首篇；而 11-10 转向真实城市路线后，虽累计筛查了 49 个城市元数据，实际入库分析的真实城市交通数据仍为 **`0 行`**，`E0` 未闭合、`E1–E5` 全部 `NOT_RUN`。

在随后 84 小时内，项目在用户全程把关与**五轮零容忍对抗式法医自查（Audit R1–R5）**驱动下，完成了从“零真实数据僵局”到“跨五大真实城市 + 两级 1,740 次未缩放 SUMO 1.26 反事实（含 100% 真实 OpenStreetMap GIS 实景街网）+ 严格对齐 *Nature Cities* 官方法定篇幅与封面级实景视觉体系”的彻底跃升：

| 阶段 | 时间窗口（+08:00） | 核心里程碑 | 触发依据 / 核心痛点 | 关键产出与核验结果 |
|---|---|---|---|---|
| **Phase 0（战略重构）** | `11-30 09:26–15:16` | 全景评审 + `v3.0` 破局方案与理论核心落地 | 打破 `0 行` 真实数据僵局、废除已证伪的 Pure-PINN 与双核心消耗战、取消 6 层独角兽准入门槛 | [`editorial_review_and_strategic_audit_20261130.md`](editorial_review_and_strategic_audit_20261130.md)、[`executable_research_plan_and_pipeline_v3_20261130.md`](executable_research_plan_and_pipeline_v3_20261130.md)、[`src/cascade_pinn/v3/`](../../src/cascade_pinn/v3/) |
| **Phase 1（`v3.0` 闭环）** | `12-01 09:20–12-02 09:15` | Stage S0–S6 全管线端到端打通与一次性盲测解锁 | 零邮件三层公开数据入库（CA/Paris/UDOT/Songdo/Melbourne）、H1/H2/H3 实证闭环与 `LOCKED_TEST` 首次验证 | `t43699`–`t43857`、`t43855`（一次性盲测解锁）、首版 `manuscript_v3` + 5 图 + 10 项 `pytest` |
| **Phase 2（`v3.1` 法医加固）** | `12-02 10:45–17:05` | **Audit R1** 根治 3 项红线硬伤 + 5 项方法瑕疵 | 发现固定 60 min 窗长混杂、H2 目标-特征时间重叠、单走廊简陋 SUMO 与删点画图问题 | `t43913`–`t43922`：$\Delta$-matched 50/50 去混杂、0% 重叠 H2、1 s Godunov CTM、全 21 腿 Songdo、双城 6 路口+旁路 SUMO、`verify_v31_integrity.py` |
| **Phase 3（`v3.2` 零缩放盲测）** | `12-02 18:20–20:20` | **Audit R2** 根治 5 项隐蔽红线瑕疵 | 发现 SI 2024 安慰剂记忆误写、Track C 隐蔽 `×0.80` 流量缩放与 smoke 种子重合、2024 共形泄露、UDOT 重复通道 `'43'` | `t43923`–`t43928`：冻结 `2023->2024` 共形、2/2 进口道 UDOT、**`1,000` 次 `1.00×` 未缩放 20 种子新盲测**（`201..220`）、`verify_v32_integrity.py` |
| **Phase 4（`v4.0` 实景 GIS 旗舰）** | `12-02 23:00–12-03 00:50` | **Audit R3** 两大突破 + 5 项精修 + 双册 XeLaTeX PDF | 补齐 15 min 真实信号干道（Austin）、将 SUMO 从抽象 6 路口升级至 100% 真实 OpenStreetMap 街网、推导信号绿信比波速 Theorem 1b | Austin `3.79M` 行蓝牙+911+1,347 信号、Real-OSM SLC `700 E` & Paris `Bd St-Germain`（`t43936/t43937`）、`t43929/t43930`、首版 XeLaTeX PDF |
| **Phase 5（`v4.1` 物理重算修复）** | `12-03 09:10–10:15` | **Audit R4** 根治 3 项 A 类硬伤 + 5 项 B 类物理/统计隐患 | 发现 UDOT 逐进口道 `Conf` 误写、SI 碰撞口径冲突、Theorem 1b 代码断链、统一 `300 s/veh` 未进入近似、`CROSS_G` 混杂与 `Strong-MP` 缺事故信息 | `t43938/t43939`（**`740` 次实景重算**）：精确未进入延误、去混杂锁死率 `crit_lockup_pct`、**等信息 `Strong_MP_IncAware`**、MUTCD `'g'` 左转、Austin Fisher $p$ 诚实校准、`115/115` 核验与 `14/14 pytest` |
| **Phase 6（`v5.0` 投稿终极重塑）** | `12-03 19:50–21:03` | **Audit R5** 严格对齐 *Nature Cities* 体例 + 封面级实景 GIS 视觉重塑 | 发现 `[^7]` 文献幻觉（`Li, D.` 实为 `Gou, X. et al.`）、篇幅严重超标（Abstract 605 词 / 正文 6,107 词）、仅 11 篇文献、缺 3 项强制声明、图表缺乏真实城市地图视觉冲击 | `manuscript_v5_nature_cities.{md,pdf}`（Abstract `144` 词 / Main Text `3,446` 词 / `60/60` 核验文献 / 全部强制声明）、`v5_real_osm_spatial_occupancy.json`、5 幅封面级 Hero 图（含 Fig. 4a–b 实景 OSM 占有率地图）、**`95/95 [PASS]`** |

---

## 二、分阶段具体推进、修改记录及其科学/审计依据与理由

### Phase 0（2026-11-30 09:26–15:16）：战略全景审阅、单核重构与物理内核编码

#### 具体推进与修改
1. **全景法医评审与战略纠偏**：审阅自 2026-08 立项以来的全部历史方案、138 条决策日志、证据账本、34 篇理论文档、~195 个模块与 49 座城市盘点，形成 [`docs/audits/editorial_review_and_strategic_audit_20261130.md`](editorial_review_and_strategic_audit_20261130.md) 与 [`docs/audits/executable_research_plan_and_pipeline_v3_20261130.md`](executable_research_plan_and_pipeline_v3_20261130.md)（并同步定稿至 [`docs/first_paper_v3_research_plan_2026-11-30.md`](../first_paper_v3_research_plan_2026-11-30.md) 与 [`docs/first_paper_v3_execution_pipeline_2026-11-30.md`](../first_paper_v3_execution_pipeline_2026-11-30.md)）。
2. **确立单核物理主线（H1/H2/H3）与三层免邮件开源数据架构**：
   - 废除对称“双核心（M-Core + P/S-Core）”与首篇 Pure-PINN 路线（将守恒可微 LTM/CTM + 神经闭合延后至首篇投稿后的第二篇）；
   - 确立单核主线：**H1（清障后回溢阴影与无量纲传播记忆临界界 $\Phi_{\mathrm{crit}} = 1 - s_{\mathrm{back}}/w$） $\to$ H2（物理观测盲区与信息—行动视界反转 $\tau_{\mathrm{blind}} \ge T_{\mathrm{cascade}}$） $\to$ H3（局部单周期抢绿上限 vs. 波前预测上游防锁死截流相变与信息迟滞崩塌悬崖）**；
   - 建立 **Tier 1（大规模多城实证）+ Tier 2（亚秒/1 s 高频微观波校验）+ Tier 3（校准真实城市 SUMO 反事实）** 三层互补、同域闭环、绝不跨城拼凑单起事件的数据架构；
   - 实现**下载 I/O 层与科学计算层解耦**：Stage S0 允许 HTTP 206 Range 精准取数、断点续传与 CRC32 校验，Stage S1–S5 继续坚守 `max_auto_retry=0` 与事前冻结一次性解锁。
3. **v3 理论物理与解析内核编码及测试**：编写 [`src/cascade_pinn/v3/`](../../src/cascade_pinn/v3/)（`wave_shadow_theory.py`、`empirical_shadow.py`、`udot_atspm_ltm.py`、`observability_horizon.py`、`gating_vs_local_theory.py`）及首批单元测试（`tests/test_v3_s0_scripts.py`、`test_v3_physics_and_atspm.py`、`test_v3_horizon_and_gating.py`），并派发 Stage S0 首波入库任务（回执 [`artifacts/deployment/v3_stage_s0_20261130/wave1_dispatch_receipt.json`](../../artifacts/deployment/v3_stage_s0_20261130/wave1_dispatch_receipt.json)）。

#### 依据与理由
- **为何彻底放弃首篇 Pure-PINN 与历史合成稿**：历史实证显示 Pure-PINN 在双曲间断交通流上已 7 连败（两信号走廊质量缺口达 `519.23` 辆、官方 WE-PINN 算力 `27.9×` 仍 `6/6` 败于 800-cell Godunov）；历史合成稿平均收益仅 **`0.00283–0.00460 s/车`**（解析上限 `0.016–0.027 s/车`），且零真实数据，在 *Nature Cities* / *Nature Communications* 初审必遭 Desk Reject。
- **为何取消“六层完美独角兽”单城准入门槛**：全球不存在同时免费公开 1 Hz SPaT + $\ge 2$ 连续路口亚 5 min 独立队尾 + 精确封道清障 + 逐版交付时钟 + 完整外生尝试需求的单一城市数据；用三层互补架构方可在 48 小时内打破 `0 行` 真实数据僵局，同时保持严格科学边界（绝不跨城拼接同一事件）。

---

### Phase 1（2026-12-01 09:20 — 12-02 09:15）：v3.0 全管线（Stage S0–S6）首次端到端闭环

#### 具体推进与修改
1. **Stage S0 零邮件多城数据入库（`gpu2`）**：
   - `t43800`：16 线程 HTTP 206 ZIP64 Range 提取 California `TraffiDent`（`16,972` 站点，`2023 May/Oct DEV` + `2024 May LOCKED_TEST`）；
   - `t43707`/`t43795`：Paris Open Data v2.1 永久线圈与扰动封路（`2,977` 有向信号弧，`98.7%` 具备 2-hop 上游链，`110` 天 `DEV` 786 万行 + `21` 天 Nov 2026 `LOCKED_TEST` 100 万行）；
   - `t43699`/`t43700`：Salt Lake City UDOT `0.1 s` ATSPM（Zenodo `8229485`，10 个连续协调信号路口）；
   - `t43703`：Songdo `1 s` 航拍轨迹（Zenodo `17924857` 仅 HTTP 206 提取 6 个目标 CSV 净荷 `101.6 MB`，6/6 CRC32 校验通过，打破自 11-12 起的 Songdo 取数停滞）；
   - `t43708`/`t43767`：Melbourne SCATS 完成 `2025-10-04/05` 夏令时时钟审计（证实 `V07`–`V11` 为 `100% -1` 空白并如实止损）。
   - 服务器网络可达性矩阵（`server_portal_reachability_matrix.json`）实证记录了 Madrid 门户在服务器侧不可达/限流情况，故及时调整由 Paris + Austin + UDOT + Songdo + California 承接多城覆盖。
2. **Stage S1–S3 DEV 实证图谱与高频校准**：完成 `t43829`（CA 2023 DEV `N=28,693`）、`t43830`（Paris 110 天 DEV `N=325`）、`t43794`/`t43799`（UDOT `Signal 7181` 0.1 s Pulse-LTM 与 10 路口混叠）、`t43826`（Songdo 1 s 波速与虚拟线圈标定）。
3. **Stage S4 双城 SUMO 1.26 反事实初版**：完成 `t43831`（SLC 350 m + Paris 180 m 5 种子）与 `t43857`（Paris 单向 EB 截流修复对向饿死）。
4. **Stage S5 事前注册一次性跨时 `LOCKED_TEST` 解锁（`t43855`, `max_auto_retry=0`）**：一次性解锁 CA May 2024（`N=14,330`）、Paris Nov 2026（`N=55`）、UDOT May 21–31（9 工作日），三层全部同向复现。
5. **Stage S6 首版成稿**：产出初版 `paper/manuscript_v3_nature_cities.md`、`paper/supplementary_information_v3.md`、`paper/figures_v3/Fig1..5` 与 `paper/source_data_v3/Source_Data_Fig1..5.csv`。

#### 依据与理由
- 严格遵守 `v3.0` 研究方案的阶段门禁（Gate V0–V5），在阅读 `LOCKED_TEST` 前冻结全部指标口径与阈值；同时在 Stage S4 发现对称截流在短街区 Paris 会饿死对向 WB 车流（`+73.1%`），由此立即在 `t43857` 提出并验证了方向区分机制。

---

### Phase 2（2026-12-02 10:45–17:05）：Audit R1 深度自查与 `v3.1` 外科式法医加固

#### 触发原因（Audit R1 挖出的 3 项红线硬伤 + 5 项方法/口径瑕疵）
在用户第 1 次严厉质询“是否存在作弊、混用、简化、挑好、时间泄露、删点”后，我们对 v3.0 逐脚本、逐 JSON 展开代码级法医排查，主动暴露了以下必须根治的硬伤：
1. **【红线 #1】固定 60 min 后窗导致的“窗长混杂（Window-Length Confounding）”**：v3.0 在评估回溢与清障后阴影时采用固定 `[t_c, t_c + 60 min]` 观测窗；对于持续仅 10 min 的短事故，清障后窗口是事故期长度的 6 倍，仅靠背景随机波动就会抬高后窗占比（表现为 v3.0 中“广义阴影占 49.2%”被窗长不对称夸大）。
2. **【红线 #2】H2 因果预测阶梯存在目标—特征时间窗重叠**：v3.0 中 `Info-2/Info-3` 读取了事故初期的特征窗，与回溢结局判定窗在 5–10 min 内存在轻微重叠，构成潜在前视泄露。
3. **【红线 #3】v3.0 SUMO 场景过于简化且存在删点/基线混拼隐患**：仅 3 路口单走廊、无并行旁路与动态改道（B1/B2）、无强基线 `Strong-MP` 同场竞技、且部分 `tau_blind` 扫描点在绘图时被截断；同时 Songdo 仅取了部分腿段，UDOT 缺少 `1 s Godunov CTM` 四模型严格守恒对比。
4. **【瑕疵 #4–#5】Paris 110 天未分层时 $\Psi_{\mathrm{wave}}$ 相对原始占有率 $\rho_0$ 的真实优势边界未披露**；**Fig. 2a 仅绘理论曲线未绘真实 2D 经验热图**。

#### 具体推进与修改（Tracks A–D，`t43913`–`t43922`）
- **Track A（`t43913`, `run_v31_ca_paris_deconfounded.py`）**：
  - 改用**精确 $\Delta$-matched 50/50 零对称后窗 `[t_c, t_c + \Delta]`**（前后窗等长，彻底消除窗长混杂）：CA Real 回溢 `12.37%`（DEV）/`12.90%`（Conf）vs Placebo `4.34%/4.60%`（**`2.85×/2.79×`**）；广义阴影 `5.28%/5.48%` vs `2.70%/2.80%`（**`1.96×`**）；`<=15 min` 滞后高度集中 **`72.48%/73.16%`** vs Placebo `49.60%`；理论阴影楔形区（$1 - s_{\mathrm{back}}/w \le \Phi < 1$）成为**唯一** Real 条件阴影率高于 Placebo 的区域（`68.29% vs 63.16%`, `+5.13 pp`）；定长分层 `10–20 min` 达 **`4.64×`**（楔形区 **`5.28×`**）；构建真实 **21 格 2D 经验相图**（沿 $\Phi \in [1.0, 1.5]$ 随 $s_{\mathrm{back}}/w$ 跃升 **`11×`**）。
  - 实施**严格 0.0% 重叠因果 H2 阶梯**（`Strict 10 m lead` & `Strict 5 m lead`）：`Info-0..3` 为 `0.605 -> 0.629 -> 0.725 (+0.096) -> 0.740/0.741`。
  - 诚实审计 Paris 110 天：公开披露混池时 $\rho_0$（`0.6178`）与 $\Psi_{\mathrm{wave}}$（`0.6164`）持平，仅在日间/夜间/定长 `3–6 h` 分层后 $\Psi_{\mathrm{wave}}$ 恢复占优。
- **Track B（`t43914` + `t43916`）**：在 UDOT `Signal 7181` 新增严格质量守恒（`< 5.16e-10`）的 **`1 s Godunov CTM`** 四模型盲测（`−37.48% / −40.62%` RMSE 全面优于 Pulse-PQ 与 Spatial-LTM）；补齐全部 10 路口 `n=548` 通道日硬件混叠曲线（`10 s: 100% -> 60 m: 4.8%`）；无删节纳入 Songdo 全部 6 会话 **21 腿**（诚实保留异常腿 `B_AM3 leg_4 = 1.123`）。
- **Track C（`t43922`, 416 次仿真）**：升级为双城 **6 路口 + 并行旁路 + 实流校准（双城 `GEH < 5 = 100%`）**，新增 `Strong-MP` 等延迟强基线、B0/B1/B2 动态改道与全部 **9/9 零删点 `tau_blind`** 悬崖扫描。
- **Track D**：建立自动化反作弊核验脚本 [`scripts/paper_v3/verify_v31_integrity.py`](../../scripts/paper_v3/verify_v31_integrity.py)，明确分离原始一次性盲测 `t43855` 与审计后确证重跑。

---

### Phase 3（2026-12-02 18:20–20:20）：Audit R2 深度自查与 `v3.2` 零缩放/零泄露盲测闭环

#### 触发原因（Audit R2 挖出的 5 项隐蔽红线瑕疵）
二次零容忍排查在 v3.1 中又挖出 5 项极具隐蔽性的瑕疵：
1. **SI 表 3.1 CA 2024 安慰剂记忆误写**：文字中误填了近似数而非 `track_a_deconfounded_summary.json` 原值。
2. **Track C 存在隐蔽 `×0.80` 流量缩放且与 smoke 种子重合**：`t43922` 的实流需求被乘了 `0.80` 系数，且 8 个种子（`101..108`）与前期调试 smoke 种子存在重叠，违背零缩放、全未见盲测标准。
3. **2024 共形校准切半泄露**：在 2024 确认集内部切半求取共形分位数，违背严格跨年冻结原则。
4. **Fig. 3a 与 Fig. 3c 跨版本分母混用**：Fig. 3a 沿用旧 fixed-60m 目标，Fig. 3c 用了新 $\Delta$-matched 目标。
5. **UDOT 单进口道与 `Detectors.csv` 重复通道计数**：此前只跑了 `Ph6 SB` 单进口道，且多版本配置表造成通道重复计数。

#### 具体推进与修改（Tracks A2–D2，`t43923`–`t43928`）
- **Track A2（`t43923`, `run_v32_track_a_clean_fix.py`）**：程序化锁死 CA 2024 精确安慰剂值（`N=13,853`, 回溢 `4.62% [4.28, 4.95]`, 广义阴影 `2.74% [2.47, 3.02] = 2.00×`, 诚实披露 2024 楔形区条件安慰剂仅 `13/15 = 86.67%` 小样本分母而无条件超额仍达 `2.24×`）；实施**零 2024 泄露的严格冻结 `2023 -> 2024` 分裂共形校准**（90% 目标实测覆盖 **`89.73%/89.80%`**，60% 拒识 AUROC 达 **`0.8195/0.8301`**）；统一 Fig. 3a 为 $\Delta$-matched 级联网格（`DEV N=3,550`: `97.2% -> 37.8% -> 1.2%–6.3%`）。
- **Track B2（`t43928`）**：覆盖 `Signal 7181` 全部 **2/2 合格双检测器进口道**（`NB Ph2 380 ft` + `SB Ph6 390 ft`, `n=28 DEV / 18 Conf`），池化 `1 s Godunov CTM` RMSE **`−39.68% / −41.24%`**，质量守恒误差 `<= 2.36e-10`。
- **Track C2（`t43926` SLC + `t43927` Paris，1,000 次盲测 SUMO 1.26）**：彻底移除流量缩放（**`1.00×` 原始未缩放实流**）、改用全新未见 **`N=20` 种子 `201..220`**（0 碰撞/0 瞬移/0 违例，2,000 次配对自助法 95% CI）：
  - **宽街区 SLC（`350 m`）**：`Regime-B Sym Wave-Hold` 实现统计显著 **`−58.26% [-73.74%, -34.06%]`**（死锁率 `45% -> 5%`），`Dir Wave-Hold` **`−43.35% [-63.84%, -9.06%]`**，击败跨零不显著的 `Regime-A`（`−10.36%`）与 `No-Hold`（`−20.40%`）；
  - **短街区过饱和 Paris（`180 m`, 未缩放 `1,408.1 vph`, 基线死锁 `80%`）**：诚实暴露**短街区上游蓄车耗尽相变边界**——定需求下所有单一廊道策略 95% CI 均跨零（`Strong-MP +3.30%`, `J3` 锁死 `424 s`; `Regime-B Dir −11.39%`, 锁死最低 `127.7 s`），一旦开启 `B1 20%` 并行旁路改道，`Strong-MP`（`−33.30%*`）与 `Regime-B`（`−10.41%*`）双双恢复统计显著收益；
  - 双城全 9/9 `tau_blind` 扫描越过 $\tau_{\mathrm{blind}}/T_{\mathrm{cascade}} \approx 1$ 均达统计显著净害（SLC `420 s`: `+2.82%*`; Paris `180–300 s`: `+15.71%*` 至 `+18.09%*`）。
- **Track D2**：升级 [`verify_v32_integrity.py`](../../scripts/paper_v3/verify_v32_integrity.py) 实现文本—JSON 逐字防误写门禁。

---

### Phase 4（2026-12-02 23:00 — 12-03 00:50）：Audit R3 与 `v4.0` *Nature Cities* 旗舰跃升

#### 触发原因（Audit R3 冲击 *Nature Cities* 级别的核心短板评估）
虽然 v3.2 已达到极高严谨度，但对照 *Nature Cities* 审稿人视角仍有两大核心说服力短板与五项深层精修空间：
1. **短板 #1（缺中观真实信号干道）**：Tier 1 中 California 为 5 min 无信号高速、Paris 为 60 min 混叠信号干道，缺少 **15 min 真实信号化城市干道**填补时间尺度拼图；
2. **短板 #2（SUMO 仍是规则抽象网格）**：6 路口正交网格虽干净受控，却缺少 **100% 真实 OpenStreetMap 几何、非均匀真实街区长度、真实转向相位与真实并行旁路** 的实景城市 GIS 压力测试；
3. **五项待精修点**：高速 $w=5.0\text{ m/s}$ 到信号干道 Songdo 实测 `2.386 m/s` 缺少第一性原理理论桥接；Fig. 3a 与 Fig. 3c 尚需完全锁定同一 $\Delta$-matched 零重叠目标；UDOT `7181 Ph6` 含历史重复通道 `'43'` 需洁净单版本重算；Source Data 需覆盖全部子图；尚缺完稿 XeLaTeX PDF。

#### 具体推进与修改（选项 2 执行）
1. **突破 #1 — Austin, Texas 真实 15 min 信号化城市干道实证（[`scripts/local/analyze_austin_v4.py`](../../scripts/local/analyze_austin_v4.py)）**：接入 `data.austintexas.gov` `379` 万行 15 min 蓝牙行程（`v7zg-5jg9`）、911 警察事故（`dx9v-zd7x`）与 `1,347` 处信号灯（`p53x-x73x`），剔除高架高速、经 $S_0$ `lag=0` 精确阶跃验证 UTC$\to$CST/CDT 时区对齐、门牌-路段严格匹配。`2019 DEV`（`115` 信号路段、`60` 条 2-hop 链、均距 `1.10 km`、`N=200` vs `157`）在精确 $\Delta$-matched 下复现回溢 `23.0% vs 17.8% (1.29×)`（碰撞层 `28.6% vs 21.0% = 1.36×`）与广义阴影 `11.0% vs 7.0% (1.57×)`；同时诚实暴露疫情后低需求 `2021-03` 留出（$S_0$ `2.41×`, 但 `1.1 km` $S_1$ 退至噪声 `7.3% vs 13.5%`）与 15 min 蓝牙 H2 阶梯坍塌至 `0.5798`（直接实证 H2 混叠上限）。
2. **突破 #2 — Tier 3B 100% 真实 OpenStreetMap GIS 双城 SUMO 1.26 实景压力测试（`t43936` SLC 360 次 + `t43937` Paris 340 次 = 700 次，`N=20` 全新未见种子 `301..320`）**：
   - 真实拉取并编译 Salt Lake City **`700 East` (UT-71, `1.91 × 5.31 km`, `368` 边/`28` TLS + 实景 `900 East` 旁路)** 与 Paris **`Boulevard Saint-Germain` (`2.64 × 1.30 km`, `196` 边/`38` TLS + 实景左岸旁路，挂接 `opendata.paris.fr` 逐街实测永久线圈流量 `Bd St-Germain 1,092.7 vph` 等)** 原始路网（保存于 [`artifacts/local_data/real_osm_v4/`](../../artifacts/local_data/real_osm_v4/)）；
   - 实现 `1.00×` 未缩放实街流量、`0` 瞬移、`0` 安全违例，透明披露 SLC 原始 OSM 内部节点轻微告警碰撞（`96/360 = 0.27/run`）与 Paris 全 `0` 碰撞，并首次在实景奥斯曼 `86–140 m` 超短街区上实证“局部 `Regime-A` 与 `Strong-MP` 均造成统计显著净害，而上游截流直接配对显著胜出，同时固定保持在超短街区会触发有限蓄车溢出”。
3. **五项深层精修（Cures #1–#5）**：
   - **Theorem 1b 信号绿信比扩展**：推导 $\bar{w}(\gamma) \approx \gamma w_{\mathrm{free}}$，以 `<4%` 误差从第一性原理统一高速 `5.0 m/s` 与 Songdo 实测 `2.386 m/s`；
   - **统一 $\Delta$-matched 零重叠 H2 阶梯（`t43930`）**：Fig. 3a 与 Fig. 3c 锁定完全一致目标（`Strict 10 m` `Info-0..3`: `0.5977 -> 0.6235 -> 0.7272 (+0.104) -> 0.7478 / 0.7458`, 冻结 90% 共形覆盖 **`89.74%`**, 60% 拒识 **`0.8314`**）；
   - **洁净单版本 UDOT（`t43929`）**：剔除 `7181 Ph6` 重复通道 `'43'`，主标定 `n_lanes=2`（附 `n_lanes=3` 敏感性），`1 s Godunov CTM` RMSE **`0.3261 (−38.34%)` DEV / `0.3069 (−40.57%)` Conf**，池化阴影 `66/87 = 75.9%`；
   - 编译输出首版发表级双册 XeLaTeX PDF（`manuscript_v4_nature_cities.pdf` & `supplementary_information_v4.pdf`）与全子图 Source Data。

---

### Phase 5（2026-12-03 09:10–10:15）：Audit R4 深度法医排查与 `v4.1` 零容忍物理重算闭环

#### 触发原因（Audit R4 挖出的 8 项隐患：3 项 A 类硬伤 + 5 项 B 类深层物理/公平/统计隐患）
对 v4.0 逐行复核代码、JSON、主文、SI 与图件后，暴露出 8 项不可容忍隐患：
- **A1（UDOT 逐进口道 `Conf` 误写与最大守恒误差遗漏）**：主文/SI 将 `Ph2 NB Conf` / `Ph6 SB Conf` 与全局最大质量守恒误差写偏，未与 `track_b3_udot_clean_summary.json` 逐字对齐；
- **A2（SI Note 2 摘要表 vs Note 5.5 碰撞与 `seed=999` 内部矛盾）**：两处对 SLC 原始 OSM 内部碰撞及 Paris `seed=999` 未进入车辆的表述自相矛盾；
- **A3（代码库与路径断链）**：Theorem 1b 仅写在文字里未入 `src/cascade_pinn/v3/` 正式库与单元测试；主文 Data & Code Availability 脚本路径指向旧名；
- **B1（统一 `300 s/veh` 未进入延误近似）**：v4.0 Real-OSM 对未进入车辆使用了统一 `300 s/veh` 近似，掩盖了真实有限视界排队等待时长；
- **B2（`CROSS_G` 时长混杂锁死秒数）**：v4.0 直接比较 `crit_lockup_s` 秒数，而 `Regime-B` 与 `Strong-MP` 给予横向绿灯的 `CROSS_G` 总时长不同，存在分母混杂；
- **B3（信息不对称对照）**：v4.0 中 `Strong-MP` 为纯队列驱动、未接入与 `Regime-B` 相同的 $\tau=30\text{ s}$ 延迟事故派发标志，导致无法干净区分“事故信息价值”与“控制结构机制”；
- **B4（Austin 统计过强表述）**：`N=200 vs 157` 样本下双侧 Fisher 精确检验 $p=0.24/0.27$ 未达 `0.05`，且未列出安慰剂 `<=30 min` 滞后对照（`72.7%` vs Real `68.2%`），且 `2021-03` 留出 H2 仅 `k=2` 例阳性，不应被当作有效 OOT 验证绘制；
- **B5（尺度表述与封堵口径需明晰）**：需明确 Tier 3B 为**廊道+并行旁路 GIS 子网**（非全城 MFD 动态配流），并清晰区分 Tier 3A 双车道封堵 vs Tier 3B 全向封堵、补齐 MUTCD 许可式 `'g'` 左转安全相位解析、透明披露 Paris `80 s` 协调周期拍频。

#### 具体推进与修改（选项 1 执行，`t43938` + `t43939` = 740 次实景重算）
1. **3 项 A 类硬伤 100% 根除**：精确修正 UDOT 逐进口道 `Conf`（`Ph2 NB: 0.3159 / −36.15% / r=0.6285`; `Ph6 SB: 0.2978 / −44.98% / r=0.7109`; 全局最大守恒误差 $\le 5.19 \times 10^{-10}$）；彻底统一 SI Note 2 与 Note 5.5 并写死互斥检查；将 Theorem 1b 正式编码为 `SignalizedWaveScale` 与 `compute_signalized_wave_extension()` 写入 [`src/cascade_pinn/v3/wave_shadow_theory.py`](../../src/cascade_pinn/v3/wave_shadow_theory.py) 并纳入 [`tests/test_v31_deconfound_and_ctm.py`](../../tests/test_v31_deconfound_and_ctm.py)（**`14/14 pytest` 通过**）。
2. **5 项 B 类深层物理升级（`t43938` SLC 380 次 + `t43939` Paris 360 次）**：
   - 采用**精确有限视界未进入延误** $\sum[\text{sim\_end} - t_{\mathrm{depart}}]$（分列 `loaded_delay` 与 `unentered_delay`）+ **MUTCD 许可式 `'g'` 左转**；
   - 引入分母归一化的**去混杂锁死率 `crit_lockup_pct`**（`% of CROSS_G blocked`）与独立于绿信比的 **`crit_spill_occ_s`**；
   - **新增真正等信息对照组 `Strong_MP_IncAware`**，在物理层干净解耦“信息价值”与“控制结构”并收获重磅机制发现：
     - **SLC 宽街区 `700 East`**：`Regime-B Sym Wave-Hold` 跃升至统计显著总延误 **`−30.91% [-50.25, -3.80]`**、去混杂锁死率骤降 **`−77.4% [-87.5, -64.6]`**（`16.71% -> 3.78%`）、实现 **`20/20` 种子 `0.0` 未进入**！纯队列 `Strong-MP` 恶化为 `+26.43%`（直接配对被 `Sym` 击败 **`−45.35%*`**）；等信息 `Strong_MP_IncAware` 在宽街区凭借事故信息追平总延误（`−32.81%*`, `0.0` 未进入），但 **`Sym Wave-Hold` 仍将其锁死率再砍半（`3.78%` vs `8.14%`）**；
     - **Paris 短街区 `Bd Saint-Germain`（`0` 碰撞/`0` 瞬移/`0` 违例）**：局部 `Regime-A`（`+7.43%*`）、纯队列 `Strong-MP`（`+10.68%*`, 锁死率暴增 `+185.7%*` 至 `23.28%`）**乃至等信息 `Strong_MP_IncAware`（`+7.24% [+4.13, +12.37]`, 锁死率暴增 `+139.7%*` 至 `19.53%`）全部造成统计显著净害！** 证明在短街区形态下，即便拥有同等事故信息，反应式局部最大压力仍会放大锁死；`Regime-B Sym` 直接配对显著击败 `Strong-MP`（`−7.23%*`）与 `Strong_MP_IncAware`（`−4.25%*`）并稳住锁死率（`8.01%` vs `8.15%`），同时透明披露 `86–140 m` 超短街区保持溢出（`+3.11%*` vs `No-Hold −0.41%`）与 `80 s` 周期拍频（`30 s: +2.68%` 与 `300 s: −1.10%`）。
   - **Austin 诚实校准**：明确标注 `2019 DEV` 属**方向一致性**（Fisher $p = 0.24/0.27$ 未达 `0.05`）、公开安慰剂 `<=30 min` 滞后 `72.7%` vs `68.2%`、从 Fig. 3c 移除 `k=2` 不可信 OOT 点。
   - 升级 [`verify_v4_integrity.py`](../../scripts/paper_v3/verify_v4_integrity.py) 实现 **`115/115 [PASS]`**。

---

### Phase 6（2026-12-03 19:50–21:03）：Audit R5 与 `v5.0` *Nature Cities* 终极投稿重塑版

#### 触发原因（Audit R5 对标 *Nature Cities* 官方投稿规范与视觉震撼力排查）
在用户第 4 次严厉追问“篇幅够不够、对照 *Nature Cities* 看看、图够不够震撼、还有没有残留幻觉或误写”后，我们逐条核查 *Nature Cities* 官方投稿指南与全文文献/代码/图件，挖出最后 5 类决定能否过初审的关键问题：
1. **【严重学术红线】参考文献 `[^7]` 作者幻觉与 `[^10]` 期刊卷页缺失**：v4.1 正文将 `TraffiDent` (NeurIPS 2025) 误写为 `Li, D. et al.`，经网络实核其真实第一作者为 **`Gou, X. et al.`**（*TraffiDent: A Large-Scale Multi-Modal Benchmark for Traffic Incident Impact Analysis*, NeurIPS 2025）；`Fonod et al. (2025)` 补核精确卷页为 *Transportation Research Part C* **`178, 105205 (2025)`**。
2. **【期刊硬限违背】篇幅严重超标且体例残缺**：*Nature Cities* Article 官方要求 Abstract $\le 150$ 词、Main Text（Intro + Results + Discussion）$\le 3,500$ 词、40–60 篇跨学科权威文献、全套强制声明（Data/Code Availability, Acknowledgements, Author Contributions, Competing Interests）。v4.1 的 Abstract 高达 `605` 词、Main Text 高达 `6,107` 词、仅 `11` 篇参考文献、缺少 3 项强制声明，且残留内部 GPU 任务号（`t43938` 等）与旧 `v4.0` 标签。
3. **【代码透明度细节】3 处 SLC 控制参数细节需在 Methods/SI 显式披露**：SLC 双向 `g_nb` vs `Sym` 动作自由度差异、SLC 保守一周期波速 $w=4.5\text{ m s}^{-1}$（`107 s`）口径、以及 `Dir_WaveHold` 路径上的 `tau_blind` 扫描设定。
4. **【封面级视觉冲击力不足】**：Fig. 4 仅有柱状图和散点，没有把真实盐湖城 `700 East` 和巴黎左岸 `Bd Saint-Germain` 的 **OpenStreetMap 实景街网与模拟占有率热力分布**直接画出来；Fig. 1 缺少 Songdo 1 s 全 21 腿实测波速对 Theorem 1b 的直观可视化检验；Fig. 5 的 Real-OSM 曲线与 Controlled 曲线挤在一起被压扁；多图存在偏厚的圆角气泡框。

#### 具体推进与修改（选项 A 执行）
1. **提取真实 OSM 逐边空间占有率实测地图数据**：编写并本地运行 [`scripts/local/extract_v5_real_osm_spatial_maps.py`](../../scripts/local/extract_v5_real_osm_spatial_maps.py)（直接导入 `run_v4_real_osm_sumo_20seed.py` 的 `CITY_SPECS` 与 `RealOSMTLSController` 确保零逻辑漂移），对双城 × 4 策略 × 5 未见种子（`301..305`）执行 40 次实景 SUMO 仿真，提取高峰阴影窗（`t = 780..1260 s`）全部边段平均占有率，落盘 [`artifacts/remote_evidence/v4_flagship_20261202/v5_real_osm_spatial_occupancy.json`](../../artifacts/remote_evidence/v4_flagship_20261202/v5_real_osm_spatial_occupancy.json)。
2. **全部 5 幅主图升级为 *Nature Cities* 杂志封面级视觉体系（[`scripts/paper_v3/generate_nature_v5_figures.py`](../../scripts/paper_v3/generate_nature_v5_figures.py)）**：
   - **Fig. 1（`2×2` 非对称 Hero）**：新增 `Fig. 1b` 将 Theorem 1b 信号绿信比理论曲线 $\bar{w}(\gamma)\approx\gamma w_{\mathrm{free}}$ 与 **Songdo 1 s 全 21 腿实测分布（`2.39 m/s`, 误差 `<4%`）**并置呈现；
   - **Fig. 4（`2-row` 实景 GIS 压轴主图）**：直接解析真实 `.net.xml` 街网坐标，将 `v5_real_osm_spatial_occupancy.json` 逐边热力直接渲染在 **盐湖城 `700 East`（宽网格 + `900 E` 旁路）与巴黎 `Bd Saint-Germain`（奥斯曼密街网 + 左岸旁路）**实景地图上（`Baseline` / `Strong_MP_IncAware` vs `RegimeB_Sym_WaveHold`），配合底部 Controlled 6-Signal、Real-OSM 去混杂锁死率与精确 95% CI 森林图；
   - **Fig. 5（`1×3` 双层缩放）**：新增独立高分辨 **`Fig. 5c` Real-OSM 双城缩放子图**（左轴 Paris 精确延误 `%` + `80 s` 拍频；右轴 SLC `600 S` 去混杂锁死率 `3.46% -> 19.28%`）；全套图去除厚重圆角气泡框并逐图像素目检零重叠。
3. **严格对齐 *Nature Cities* Article 官方投稿体例与双册 XeLaTeX 编译**：
   - [`paper/manuscript_v5_nature_cities.md`](../../paper/manuscript_v5_nature_cities.md) & [`.pdf`](../../paper/manuscript_v5_nature_cities.pdf)（14 页）：**Abstract 精确 `144` 词（$\le 150$）**、**Main Text 精确 `3,446` 词（$\le 3,500$）**、**`60/60` 篇经逐篇核验、严格顺序编号的跨学科文献**（彻底纠正 `Gou, X. et al.` NeurIPS 2025 与 `Fonod et al. 2025` 卷页）、彻底清除内部任务号与旧版本代号、补齐全部 5 项 *Nature* 强制栏目与 `Extended Data Table 1`、严格顺序内嵌 Figs. 1–5；
   - [`paper/supplementary_information_v5.md`](../../paper/supplementary_information_v5.md) & [`.pdf`](../../paper/supplementary_information_v5.pdf)（14 页）：透明补全全部 3 处 SLC 控制参数细节与 5 种子空间图方法说明；
   - 通过 [`scripts/paper_v3/verify_v5_integrity.py`](../../scripts/paper_v3/verify_v5_integrity.py) **`95/95 [PASS]`** 与 **`14/14 pytest`**，证据台账 [`evidence_ledger/claim_evidence_ledger.yaml`](../../evidence_ledger/claim_evidence_ledger.yaml) 升级至 `5.0.0`。

---

## 三、五轮对抗性零容忍法医自查与根治全台账（Audit R1–R5）

| 轮次 | 暴露缺陷类别与编号 | 精确问题描述（发现时的原始状态） | 根治措施与验证门禁 |
|---|---|---|---|
| **R1** (`v3.0→v3.1`) | 红线：窗长混杂 | 固定 60 min 后窗使短事故后窗相对事故期过长，抬高阴影占比（49.2%） | 改用精确 $\Delta$-matched `[t_c, t_c+Δ]` 50/50 零对称窗 + 定长分层 + 21 格 2D 经验相图（`t43913`） |
| **R1** (`v3.0→v3.1`) | 红线：时间窗重叠 | H2 特征窗与结局判定窗有 5–10 min 重叠 | 强制 0.0% 重叠 `Strict 10 m / 5 m lead` 因果阶梯（`t43913`） |
| **R1** (`v3.0→v3.1`) | 红线：SUMO 简化与删点 | 3 路口单走廊无旁路/无 `Strong-MP`、部分 `tau_blind` 点截断 | 升级双城 6 路口+旁路（`GEH<5=100%`）、加 `Strong-MP`/B1/B2 与全 9/9 零删点扫描（`t43922`） |
| **R1** (`v3.0→v3.1`) | 瑕疵：模型/覆盖不全 | UDOT 缺 1 s Godunov CTM；Songdo 未囊括全 21 腿；Paris 未披露 $\rho_0$ 混池持平 | 新增 `<1e-9` 守恒 1 s CTM、10 路口 `n=548` 混叠、全 21 腿（保留异常腿 `1.123`）、公开 Paris $\rho_0$ 诚实审计（`t43914/t43916`） |
| **R2** (`v3.1→v3.2`) | 红线：文字记忆误写 | SI 表 3.1 CA 2024 安慰剂数值与 JSON 存在手写偏差 | 程序化生成校验 + `verify_v32_integrity.py` 逐字核验（`t43923`） |
| **R2** (`v3.1→v3.2`) | 红线：隐蔽流量缩放与种子重叠 | `t43922` 含 `×0.80` 缩放且 8 种子与 smoke 重叠 | 移除缩放（`1.00×` 原始实流）+ 全新未见 `N=20` 种子 `201..220`（`1,000` 次盲测 `t43926/t43927`） |
| **R2** (`v3.1→v3.2`) | 红线：跨年共形泄露 | 在 2024 集内切半求共形分位数 | 严格冻结 `2023 -> 2024` 分裂共形（实测覆盖 `89.73%–89.80%`, `t43923`） |
| **R2** (`v3.1→v3.2`) | 红线：图件分母混用 | Fig. 3a 与 Fig. 3c 目标窗定义不一致 | 统一至 $\Delta$-matched 级联网格（并在 v4.0 `t43930` 进一步彻底统一零重叠 H2 阶梯） |
| **R2** (`v3.1→v3.2`) | 红线：单进口道与重复通道 | UDOT 仅跑 `Ph6 SB` 且多版本配置表含重复通道 | 扩至 2/2 进口道（`t43928`），并在 v4.0 `t43929` 彻底剔除重复通道 `'43'` |
| **R3** (`v3.2→v4.0`) | 范围短板：缺 15 min 信号干道 | Tier 1 仅含 5 min 高速与 60 min 巴黎信号网 | 引入 Austin `3.79M` 行 15 min 蓝牙+911+1,347 信号实证（`analyze_austin_v4.py`） |
| **R3** (`v3.2→v4.0`) | 范围短板：抽象规则网格 | SUMO 尚未验证 100% 真实城市街网几何 | 升级 Tier 3B 实景 OpenStreetMap SLC `700 E` & Paris `Bd St-Germain`（`t43936/t43937`, `N=20` 种子 `301..320`） |
| **R3** (`v3.2→v4.0`) | 理论桥接：信号波速跃迁 | 高速 `5.0 m/s` 到 Songdo `2.386 m/s` 缺少解析推演 | 推导 Theorem 1b $\bar{w}(\gamma)\approx\gamma w_{\mathrm{free}}$（误差 `<4%`） |
| **R4** (`v4.0→v4.1`) | A 类：UDOT 逐进口道误写 | 主文/SI 的 `Ph2 NB`/`Ph6 SB Conf` 与最大守恒误差有偏差 | 精确回填 `track_b3_udot_clean_summary.json` 原值并写死于 `verify_v4_integrity.py` |
| **R4** (`v4.0→v4.1`) | A 类：SI 内部口径矛盾 | Note 2 摘要表与 Note 5.5 对 SLC 碰撞和 Paris `seed=999` 描述矛盾 | 彻底统一两处文本并纳入自动化互斥断言 |
| **R4** (`v4.0→v4.1`) | A 类：代码库/路径断链 | Theorem 1b 未入正式源码库；脚本引用路径陈旧 | 正式实现于 `wave_shadow_theory.py` + `pytest`（`14/14`）；修正全部路径 |
| **R4** (`v4.0→v4.1`) | B 类：未进入延误代理近似 | Real-OSM 使用统一 `300 s/veh` 近似 | 重算 `740` 次（`t43938/t43939`），改用精确 $\sum[\text{sim\_end} - t_{\mathrm{depart}}]$ + MUTCD `'g'` 左转 |
| **R4** (`v4.0→v4.1`) | B 类：锁死秒数受绿时混杂 | `crit_lockup_s` 受策略间 `CROSS_G` 长度差异影响 | 引入分母归一化 `crit_lockup_pct`（`% of CROSS_G blocked`）+ 独立 `crit_spill_occ_s` |
| **R4** (`v4.0→v4.1`) | B 类：对照组信息不对称 | `Strong-MP` 缺 $\tau=30\text{ s}$ 事故派发标志 | 新增等信息 `Strong_MP_IncAware` 臂，干净解耦信息价值与控制结构并发现宽/短街区形态分化 |
| **R4** (`v4.0→v4.1`) | B 类：Austin 统计表述偏强 | 未标 Fisher $p=0.24/0.27$ ns、未列安慰剂滞后 `72.7%`、绘了 `k=2` OOT | 全面校准为方向一致性、补全安慰剂滞后对照、Fig. 3c 仅绘 `DEV n=189` 并标明 `k=2` |
| **R5** (`v4.1→v5.0`) | 红线：文献作者幻觉与缺卷页 | `[^7]` 误写 `Li, D. et al.`；`[^10]` 缺 `178, 105205` | 经实网核验修正为 `Gou, X. et al.` (NeurIPS 2025) 与 `Fonod et al. Transp. Res. Part C 178, 105205 (2025)`，扩充至 `60/60` 核验文献 |
| **R5** (`v4.1→v5.0`) | 规范：篇幅超限与体例缺失 | Abstract `605` 词、Main Text `6,107` 词、缺 3 项强制声明、含内部任务号 `t43938` | 重塑至 Abstract **`144` 词**、Main Text **`3,446` 词**、零内部任务号、补齐全部 5 项强制声明与 `Extended Data Table 1` |
| **R5** (`v4.1→v5.0`) | 透明：3 处 SLC 参数口径 | `g_nb` vs `Sym`、`w=4.5 m/s`、`Dir_WaveHold` 扫描细节未明写 | 在 Methods 与 SI v5 透明完整披露 |
| **R5** (`v4.1→v5.0`) | 视觉：缺少实景 GIS 冲击力 | Fig. 4 缺真实街网热力图、Fig. 1 缺 Songdo 定理检验、Fig. 5 实景曲线被压扁 | 提取 5 种子实景逐边占有率并重绘 5 幅封面级 Hero 图（`figures_v5/`），逐图像素目检零重叠、`verify_v5_integrity.py` **`95/95 [PASS]`** |

---

## 四、跨版本前后复现对比总表（Before-vs-After Reproducibility Matrix）

本表全部指标直接源自 [`artifacts/remote_evidence/`](../../artifacts/remote_evidence/) 磁盘落盘 JSON，完整呈现各核心实验从 `v3.0` 到 `v5.0` 的口径演进与复现轨迹（保留所有反证与边界，绝不掩饰任何变化）：

### 4.1 多城实证与高频校准（H1 & H2）

| 实验模块 | `v3.0`（初版闭环） | `v3.1 / v3.2`（去混杂与冻结校准） | `v4.0 / v4.1 / v5.0`（最终统一与诚实校准版） | 变动依据 |
|---|---|---|---|---|
| **CA 5 min 回溢 & 广义阴影** | 固定 60 m 后窗：`13.41% vs 5.54% (2.42×)`；阴影占 `49.23%` | 精确 $\Delta$-matched 50/50：DEV `12.37% vs 4.34% (2.85×)`；Conf `12.90% vs 4.62% (2.79×)`；阴影 `5.28%/5.48%` vs `2.70%/2.74% (1.96×/2.00×)` | 同 `v3.2`（`t43930` 统一目标锁死），楔形区 `+5.13 pp` 唯一超额，定长 `10–20 m` `4.64×`（楔形 `5.28×`），21 格 2D 热图跃升 `11×` | 消除窗长不对称混杂，精确分离物理阴影 |
| **CA H2 因果阶梯与共形校准** | 有轻微时间重叠：`Info-0..3` `0.6135 -> 0.7764` | `Strict 10 m` 0% 重叠：`0.605 -> 0.740/0.741`；`v3.2` 冻结 `2023->2024` 90% 覆盖 `89.73%` | `t43930` 统一 $\Delta$-matched 0% 重叠：`0.5977 -> 0.6235 -> 0.7272 (+0.104) -> 0.7478/0.7458`；冻结 90% 覆盖 **`89.74%`**；60% 拒识 **`0.8314`** | 根除目标-特征重叠、分母混用与 2024 共形泄露 |
| **Austin 15 min 信号干道** | *尚未纳入* | *尚未纳入* | `v4.0` 新增 `3.79M` 行蓝牙+911+1,347 信号；`v4.1/v5.0` 校准为方向一致性（DEV `23.0% vs 17.8% = 1.29×`, Fisher $p=0.24$ ns；阴影 `11.0% vs 7.0% = 1.57×`, $p=0.27$ ns；滞后 `68.2% vs 72.7%`；2021-03 低需求 $S_0$ `2.41×`, $S_1$ null；H2 坍塌 **`0.5798`**, `k=2` OOT 标无效） | 补齐 15 min 城市信号干道拼图，诚实汇报统计功效与低需求/混叠边界 |
| **UDOT 0.1 s ATSPM（Sig 7181）** | 单进口道 `Ph6 SB` Pulse-LTM：`−29.87%` DEV / `−32.55%` Conf | `v3.1` 增 `1 s Godunov CTM`（`−37.48%/-40.62%`）+ 10 路口 `n=548` 混叠；`v3.2` 扩至 2/2 进口道（`−39.68%/-41.24%`） | `v4.0/v4.1/v5.0`（`t43929`）剔除重复通道 `'43'`，双进口道 `n_lanes=2`：`1 s CTM` **`−38.34%` DEV / `−40.57%` Conf**（`Ph2 Conf −36.15%`, `Ph6 Conf −44.98%`），全局最大守恒误差 **`<= 5.19e-10`**，池化阴影 `66/87 = 75.9%` | 根除通道重复计数与逐进口道 Conf 误写，确立四模型严格守恒对比 |
| **Songdo 1 s 航拍轨迹** | 部分腿段：$s_{\mathrm{back}}=1.48\text{–}1.95$, $w=2.13\text{–}3.85\text{ m/s}$ | 全 6 会话 **21 腿**无删节：$s_{\mathrm{back}}$ 中位 `1.644`, $w$ 中位 `2.386`, $s_{\mathrm{back}}/w$ 中位 `0.678`（保留 `1.123` 异常腿）；虚拟线圈最优 `30 m` | `v4.0/v5.0` 经 **Theorem 1b**（$\bar{w}(\gamma)\approx\gamma w_{\mathrm{free}}$）以 `<4%` 误差理论解释并在 `Fig. 1b` 可视化 | 消除截断偏倚，打通高速与信号干道波速的统一物理标度 |

### 4.2 双城 SUMO 1.26 反事实演化（Tier 3A 受控 6 信号 vs Tier 3B 实景 OpenStreetMap GIS）

| 仿真层级与城市 | 策略 | `v3.0`（3 路口 5 种子） | `v3.1`（`×0.80` 8 种子） | `v3.2`（`1.00×` 20 种子 Tier 3A） | `v4.0` Real-OSM（`300 s` 代理, 20 种子） | **`v4.1 / v5.0` Real-OSM（精确延误 + 去混杂锁死率 + 等信息 MP-Inc, 20 种子）** |
|---|---|---|---|---|---|---|
| **SLC 宽街区** (`350 m` / 实景 `700 E`) | `RegimeA_Local` | `J2` 锁死加重（`54.4 s`） | — | `−10.36%` ns | `−1.03%` ns (`lk 194.6 s`) | **`+18.32%` ns**（`lk% 19.39%`, `unent 71.1`） |
| | `Strong_MP`（纯队列） | *未设* | `−66.04%`（B1 失稳 `+1.1%`） | `−51.73%*`（B1 ns） | `−7.00%` ns (`lk 134.3 s`) | **`+26.43%` ns**（`lk% 17.70%`, `unent 101.95`; 被 `Sym` 直接击败 **`−45.35%*`**） |
| | `Strong_MP_IncAware`（等信息） | *未设* | *未设* | *未设* | *未设* | **`−32.81%* [-52.72, -4.89]`**（`lk% 8.14%`, `0.0 unent` — **锁死率仍为 `Sym` 的 `2.15×`**） |
| | `RegimeB_Sym_WaveHold` | `−1.06%`（`J2` 锁死 `0.0 s`） | `−62.39%` (Dir) | **`−58.26%* [-73.74, -34.06]`**（死锁 `45%->5%`） | `−20.28%` ns（`lk 43.0 s`, `unent 36.0`） | **`−30.91%* [-50.25, -3.80]`**（**`lk% 3.78% [−77.4%*]`**, **`0.0 unent` 全 20/20 种子！**） |
| **Paris 短街区** (`180 m` / 实景 `Bd St-Germain`) | `RegimeA_Local` | — | `−12.6%` | 跨零 ns | **`+6.72%*`**（`lk 92.7 s`） | **`+7.43%* [+5.61, +9.25]`**（`lk% 10.36%`） |
| | `Strong_MP`（纯队列） | *未设* | `−15.5%`（锁死翻倍） | `+3.30%` ns（B1 `−33.3%*`） | **`+5.94%*`**（`lk 163.2 s`） | **`+10.68%* [+7.05, +15.36]`**（`lk% 23.28% [+185.7%*]`） |
| | `Strong_MP_IncAware`（等信息） | *未设* | *未设* | *未设* | *未设* | **`+7.24%* [+4.13, +12.37]`**（`lk% 19.53% [+139.7%*]` — **同等事故信息仍致显著净害！**） |
| | `RegimeB_NoHold` | — | — | — | **`−2.02%* [-4.31, -0.24]`** | **`−0.41% [-1.02, +0.18]`**（`lk% 7.99%`） |
| | `RegimeB_Sym_WaveHold` | `+73.1%` (Sym) / `−43.1%` (Dir) | `−54.53%` | `−11.39%` ns (Dir; B1 `−10.4%*`) | `+1.26%` ns（vs MP **`−4.42%*`**） | **`+2.68%*`**（vs MP **`−7.23%*`**, vs MP-Inc **`−4.25%*`**, `lk% 8.01%`; 诚实揭示 `86–140 m` 蓄车溢出 `+3.11%*` vs No-Hold） |
| **$\tau_{\mathrm{blind}}$ 视界反转** | 全 9/9 扫描点 | 部分截断；越界净害 | 9/9 零删点坍塌 | SLC `420 s`: `+2.82%*`; Paris `180–300 s`: `+15.7%*..+18.1%*` | SLC `lk 50.7->212.2 s`; Paris `−2.72%* -> +3.74%*` | SLC `lk% 3.46% -> 19.28%`（`+3.24%`）; Paris `−1.86%* (0 s) -> +7.16%* (180 s) / +5.13%* (420 s)`，透明披露 `80 s` 周期拍频 |

### 4.3 稿件体例、文献与视觉架构对比（`v4.1` vs `v5.0` 终稿）

| 投稿硬指标 | *Nature Cities* Article 官方规范 | `v4.1`（`manuscript_v3_nature_cities.md` + `v4` PDF） | **`v5.0`（`manuscript_v5_nature_cities.{md,pdf}`）** |
|---|---|---|---|
| **Abstract 词数** | $\le 150$ 词 | `605` 词（严重超标 4×） | **`144` 词（严格合规）** |
| **Main Text 词数**（Intro+Results+Discussion） | $\le 3,500$ 词 | `6,107` 词（严重超标） | **`3,446` 词（严格合规）** |
| **参考文献数量与准确度** | 通常 40–60 篇，全量准确 | 仅 11 篇，且 `[^7]` 作者幻觉 | **`60/60` 篇逐篇核验、严格顺序编号（`Gou, X. et al.` 修正）** |
| **内部工程标签清除** | 正文严禁内部集群任务号 | 残留 `t43938` / `v4.0` 等工程标签 | **彻底清零（`verify_v5_integrity.py` 正则强制拦截）** |
| **强制投稿栏目** | Data/Code Avail., Ack., Author Contrib., Competing Int. | 缺 3 项强制声明 | **全部 5 项齐备 + `Extended Data Table 1`** |
| **主图实景与视觉体系** | 封面级跨尺度视觉叙事，严格顺序内嵌 | 缺真实城市 GIS 街网地图，Fig. 5 实景被压扁 | **5 幅封面级 Hero 图**：含 Fig. 1b Songdo 定理验证、**Fig. 4a–b 真实 OSM 逐边占有率地图**、Fig. 5c 双城缩放；逐图像素目检零重叠 |
| **自动化验证门禁** | 文本—数据—图件—代码全链闭合 | `verify_v4_integrity.py` 115/115 | **`verify_v5_integrity.py` `95/95 [PASS]` + `14/14 pytest`** |

---

## 五、全量可复现依赖映射与一键复核指令

当前仓库已将保障 `v5.0` 主文、补充材料、全部 5 幅主图、Source Data 及实景 GIS 空间占有率 100% 本地离线可复现的核心依赖全部纳入版本控制：

### 5.1 核心依赖目录树
- **终稿文稿、补充材料、封面级图件与 Source Data**：
  - [`paper/manuscript_v5_nature_cities.md`](../../paper/manuscript_v5_nature_cities.md)、[`.tex`](../../paper/manuscript_v5_nature_cities.tex)、[`.pdf`](../../paper/manuscript_v5_nature_cities.pdf)
  - [`paper/supplementary_information_v5.md`](../../paper/supplementary_information_v5.md)、[`.tex`](../../paper/supplementary_information_v5.tex)、[`.pdf`](../../paper/supplementary_information_v5.pdf)
  - [`paper/figures_v5/`](../../paper/figures_v5/)（`Fig1..5.{png,pdf}`）与 [`paper/source_data_v5/`](../../paper/source_data_v5/)（`Source_Data_Fig1..5.csv`）
  - 历史对比存档：`paper/manuscript_v3_nature_cities.md`、`paper/supplementary_information_v3.md`、`paper/manuscript_v4_nature_cities.{tex,pdf}`、`paper/supplementary_information_v4.{tex,pdf}`、`paper/figures_v3/`、`paper/source_data_v3/`
- **理论物理与守恒计算源码 + 单元测试**：
  - [`src/cascade_pinn/v3/`](../../src/cascade_pinn/v3/)（含 Theorem 1b `wave_shadow_theory.py` 等 6 个模块）
  - [`tests/test_v3*.py`](../../tests/)（5 套共 14 项单元测试）
- **全流程制图、编译、校验、实景提取与远程分析脚本**：
  - [`scripts/paper_v3/`](../../scripts/paper_v3/)（`generate_nature_v5_figures.py`、`build_nature_v5_pdfs.py`、`verify_v5_integrity.py` 及 `v3/v4` 历史核验与制图脚本）
  - [`scripts/local/`](../../scripts/local/)（`extract_v5_real_osm_spatial_maps.py`、`analyze_austin_v4.py`、`ingest_austin_v4.py` 等 22 个脚本）
  - [`scripts/remote/v3_s0/`](../../scripts/remote/v3_s0/)、[`v3_s1_s2/`](../../scripts/remote/v3_s1_s2/)、[`v3_s3_s4/`](../../scripts/remote/v3_s3_s4/)、[`v3_s5/`](../../scripts/remote/v3_s5/)（36 个服务器端完整复现脚本，含 `run_v4_real_osm_sumo_20seed.py`）
- **全周期轻量化实证回执与实景 OSM 路网几何**：
  - [`artifacts/remote_evidence/v3_stage_s0_20261201/`](../../artifacts/remote_evidence/v3_stage_s0_20261201/) 至 [`v3_stage_s5_20261201/`](../../artifacts/remote_evidence/v3_stage_s5_20261201/)、[`v31_audit_20261202/`](../../artifacts/remote_evidence/v31_audit_20261202/)、[`v32_audit_20261202/`](../../artifacts/remote_evidence/v32_audit_20261202/)、[`v4_flagship_20261202/`](../../artifacts/remote_evidence/v4_flagship_20261202/)（共 37 份精简 JSON 回执，`1.27 MB`）
  - [`artifacts/local_data/real_osm_v4/`](../../artifacts/local_data/real_osm_v4/)（原始 OSM XML + SUMO `.net.xml` 路网与拓扑/作业清单，`6.39 MB`，保障 Fig. 4a–b 与 Real-OSM SUMO 离线复现）
  - [`artifacts/local_data/austin_v4/austin_ingestion_receipt.json`](../../artifacts/local_data/austin_v4/austin_ingestion_receipt.json)（Austin 开放数据入库回执；~70 MB 原始 `.csv.gz` 均由 `scripts/local/ingest_austin_v4.py` 直接自 `data.austintexas.gov` 无登录重拉，不膨胀 Git 仓库）
  - [`artifacts/deployment/v3_stage_s0_20261130/wave1_dispatch_receipt.json`](../../artifacts/deployment/v3_stage_s0_20261130/wave1_dispatch_receipt.json)
- **治理、方案、审稿与证据台账**：
  - [`evidence_ledger/claim_evidence_ledger.yaml`](../../evidence_ledger/claim_evidence_ledger.yaml)（`v5.0.0`）
  - [`AGENTS.md`](../../AGENTS.md)
  - [`docs/first_paper_v3_research_plan_2026-11-30.md`](../first_paper_v3_research_plan_2026-11-30.md)、[`docs/first_paper_v3_execution_pipeline_2026-11-30.md`](../first_paper_v3_execution_pipeline_2026-11-30.md)
  - [`docs/audits/editorial_review_and_strategic_audit_20261130.md`](editorial_review_and_strategic_audit_20261130.md)、[`docs/audits/executable_research_plan_and_pipeline_v3_20261130.md`](executable_research_plan_and_pipeline_v3_20261130.md) 及本溯源报告。

### 5.2 本地一键复现与核验命令
```powershell
# 1. 运行全部 14 项物理、去混杂、Theorem 1b 与控制逻辑单元测试
$env:PYTHONPATH="src"
pytest tests/test_v3_s0_scripts.py tests/test_v3_physics_and_atspm.py tests/test_v3_horizon_and_gating.py tests/test_v3_s1_paris_logic.py tests/test_v31_deconfound_and_ctm.py

# 2. （可选，需本地 SUMO 1.26）重新提取双城实景 OSM 5 种子空间占有率热力 JSON
python scripts/local/extract_v5_real_osm_spatial_maps.py

# 3. 从 JSON 回执与实景 .net.xml 重新生成全部 5 幅封面级 Hero 主图与 Source Data CSV
python scripts/paper_v3/generate_nature_v5_figures.py

# 4. （需 XeLaTeX）重新编译主文与补充材料发表级双册 PDF
python scripts/paper_v3/build_nature_v5_pdfs.py

# 5. 运行 v5.0 零容忍防作弊、体例与文本—JSON 逐字核验门禁（预期 95/95 [PASS]）
python scripts/paper_v3/verify_v5_integrity.py
```

### 5.3 Git 仓库洁净边界说明
本次本地提交采用**精确白名单暂存**，明确排除：
- XeLaTeX 编译中间日志/辅助文件（`paper/*.aux`, `*.log`, `*.out`）；
- PDF 人工目检临时逐页渲染图（`paper/pdf_preview_v4/`, `paper/pdf_preview_v5/`，合计 ~24 MB）；
- 大体积外部原始公开数据包（如 `artifacts/local_data/austin_v4/*.csv.gz` ~70 MB 及服务器端 GB 级原始 TraffiDent/Paris/UDOT/Songdo 原始数据，全部可通过提交的开源无登录直链脚本重拉）；
- 2026-11-30 之前遗留的历史合成实验未跟踪/草稿目录，避免污染本次首篇论文 `v3.0–v5.0` 的纯净提交历史。
