# 首篇论文 `v12.0 → v13.0` 完整推进、科学纠偏、可追溯性与对标分析报告（2026-12-08）

## 1. 审计基线与真实事前预注册锚点

- **审计基线**：提交 `daa9ec9 / 4012f55 / 2b6122d`（`v12.0`）及 GPT-6 Astra 14 页独立审阅报告 [`paper1_v12_independent_review_and_revision_plan_20261208.md`](paper1_v12_independent_review_and_revision_plan_20261208.md)（共 11 组意见 `D01–D11` 及 `R01–R30` 承接）。
- **真实事前预注册提交**：本地 Git 提交 **`ff5e27b`**（**`2026-12-08 12:09:21 +0800`**，17 文件 `+4,073` 行），严格早于全部 `v13` HPC `scheduleurm` 作业提交，锁定方案 [`first_paper_v13_exact_causal_and_target_closure_plan_2026-12-08.md`](../first_paper_v13_exact_causal_and_target_closure_plan_2026-12-08.md)、Lean 4 `26/26` 定理、回归单测 `test_v13_scientific_contracts.py` 与核心仿真工作器 `run_v13_c_exact_causal_worker.py`。
- **事前提交后的微小纯技术改动透明披露**：
  1. `scripts/remote/v13_closure/run_v13_c_exact_causal_worker.py`：**自 `ff5e27b` 起零修改（0 行改动）**，所有新仿真逻辑严格按事前锁定代码执行。
  2. `scripts/remote/v13_closure/run_v13_b_existing_c1_audit.py`（第 67 行）：将文件名笔误 `v10_r3_slc_model_bundle.json` 修正为既有服务器实际文件名 `v10_r3_model_bundle.json`，用于读取 SLC `n=200` 未舍入精确 Wilcoxon $P$ 值。
  3. `scripts/remote/v13_closure/launch_v13_pipeline.py`：在重试提交命令前添加单线程环境变量 `env OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1`，避免高并发 Python 进程触发 `RLIMIT_NPROC=4096` 导致 OpenBLAS 线程段错误（不改变任何数学/随机数/仿真结果）。
- **历史方案文件勘误（不回改 `daa9ec9`）**：历史预注册文件 `docs/first_paper_v12_decisive_causal_closure_plan_2026-12-07.md` 原样保留未修改；其第 51 行标题中存在 `"10 calibration positives"` 笔误，实际执行代码与 `v13` 正文/Methods/Table S7 一致为 `train >= 5/class` 且 `cal >= 1/class`（获准进入 live 试验的 SLC `41/59` 与 Barcelona `89/11` 亦同时满足 `>= 10/class`，Paris `100/0` 两者皆不满足并自动停测）。
- **既有资产保护**：全部 `v10`、`v11`、`v12` 成稿文件（`paper/*v10*`、`paper/*v11*`、`paper/*v12*`）及既有 `v12` 分片原样保留未改。

---

## 2. 三项重大诚实科学纠偏（`v12.0` → `v13.0` 定量对照）

| 科学维度 | `v12.0` 原表述 / 数值 | `v13.0` 精确重算结果（零修改预注册代码） | 根因与科学含义 |
|---|---|---|---|
| **状态重载等价性（`D02`）** | 假定 `traci.simulation.saveState` 在 `t0+69 s` 为“精确孪生” | SUMO 1.25.0（`sigma=0.4`）9 叉实测：默认 `saveState` **`0/9`**（`1/9` 标签翻转，最大 `55.85 veh-h` 漂移）；加 `--save-state.rng true --save-state.precision 8` **仍 `0/9`**（`1/9` 翻转，最大 **`146.12 veh-h`** 漂移）；**`common_prefix_replay_t0` 通过 `9/9`（`0.0` 误差，含相对归档 `v12` 全班延误 `0.0`）** | 序列化状态重载不足以保证微观同策略轨迹等价；所有反事实评估必须先通过硬门禁并采用从 `t=0` 出发的精确同前缀重放。 |
| **三世界全事件同质覆盖率（`D01`）** | 警报用未存 RNG 的 `saveState` `pi_0`、非警报用实得 `pi_{>i}` 混合：SLC 0% `71.5%` vs `68.2%`（`+3.3 pp`）、SLC 20% `76.4%` vs `73.0%`（`+3.4 pp`）；探测干扰 `3/33 (9.1%)`、`1/26 (3.8%)` | **全量 `2,880/2,880` 臂-事件无缺测、无混合**（`1,922` `pi_0` + `1,466` `pi_{>i}` = `3,388` 次显式重放，`0` 碰撞）：SLC 0% `Aug. IPW20` 负覆盖 **`68.2%` (`0_bar`) / `67.1%` (`pi_0`) / `67.0%` (`pi_{>i}`)**；SLC 20% **`73.0%` / `71.4%` / `72.8%`**；探测无 RNG 干扰降至 **`1/33 (3.0%)` / `0/26 (0.0%)`**；同世界 `IPW20−Cens.` 在 SLC 20% `pi_0` 下显著 **`+6.49 pp`（轨迹 `+5.60 [+0.20,+11.00] pp, P=0.0469`）**；后续限流将 **阳性覆盖率** 从 `pi_0` 到 `pi_{>i}` 推高 **`+5.2..+9.5 pp`**（如 SLC 0% 删失 `88.0%→95.7%`）；BCN 有 `3–6/320` 阴性且 `100.0%` 覆盖 | `v12` 警报-非警报混合（掩盖 `13–23` 次非警报事件被后续限流抑制的翻转）叠加未存 RNG 重载噪声（`14/174`、`10/156` 警报翻转）共同制造了 **`+4.4..+5.0 pp` 虚假负覆盖抬升**。清除后，单事件标签仍有 `12.2%–19.7%`（`39–63/320`）在 `pi_{>i}` 与 `0_bar` 间翻转。 |
| **探测总代价归因（`D03`）** | BCN `Aug. IPW20 − Cens. = +13.96` 归为 `+2.65 (19.0%)` 直接 + **`+11.31 (81.0%)` “下游策略级联”**（跨不同账本做残差） | **同账本 `5,400 s` 零残差混合策略分解**（`480/480` 班次对、`276` 独立运行、最大残差 **`0.0 veh-h`**）：BCN（`P=44, E=3`）Shapley **`phi_P = +14.49 [+7.46,+21.51]` (`P=4.20e-4`)** vs 内生阈值适应 **`phi_E = -0.53 [-1.59,+0.53]` (`P=0.50`)**；四项前向分解：**窗内 `+1.51 (10.8%)` + 窗后物理恢复长尾 `+9.86 (70.6%, 6.5× 窗内)` + 多探测队列物理交互 `+3.08 (22.1%, P=0.0425)` + `adapt\|probe -0.49`**。SLC 0% (`+48.52`) 与 SLC 20% (`-54.49`, `E=23`, 探 `-27.13` / 适应 `-27.37`) 全部 `t_19` CI 跨零 | `v12` 的“81% 策略级联”标签错误。在 BCN 上，**92.7%（`+9.86` 恢复长尾 + `+3.08` 多探测交互）是探测动作自身的窗后物理恢复尾迹**，与正文核心命题（物理恢复长于封堵与标签窗）高度统一！ |

---

## 3. `D01–D11` 逐项闭环矩阵

| 编号 | Astra `v12` 审阅问题 | `v13.0` 闭环措施 | 关键证据与核验产物 | 状态 |
|---|---|---|---|---|
| **D01** | 警报/非警报反事实覆盖率混合不同目标 | 执行 `V13-C1-hom`（`60/60` 分片、`2,880/2,880` 臂-事件），在三个纯同质世界 `Y_i(0_bar)`、`Y_i(H_i,0;pi_0)`、`Y_i(H_i,0;pi_{>i})` 下无缺测重算全部 3 个自适应臂及同世界配对差 | `v13_c1_homogeneous_all_event_targets.json`；Table S15；Fig. 5b；`verify_v13` 强制 `exact_homogeneous_all_events==True & n_missing==0` | 已闭环 |
| **D02** | `saveState` 未证同策略等价与随机态保存 | 执行 `V13-C0`（9 非平凡分叉），发现默认与 `rng+prec8` 均 `0/9` 失败；硬门禁自动切换为 `common_prefix_replay_t0`（`9/9`、`0.0` 误差） | `v13_c0_restoration_fidelity_gate.json`；Table S13；`test_v13` | 已闭环 |
| **D03** | “81% 策略级联”为跨账本残差，非因果份额 | 执行 `V13-C2-tel`（`60/60` 分片、`480/480` 班次对、`276` 独立 `5,400 s` 运行），同账本精确 Shapley + 四项前向分解 + 时序槽位分解（残差 `0.0`）+ Lean `theorem_6e` | `v13_c2_exact_telescoping_hybrid_decomposition.json`；Table S16a/b；Fig. 5c | 已闭环 |
| **D04** | 连通端点命名超出实现（跨车道/不含 `e_blk`） | 精准重命名为 **downstream-anchored critical-link queue chain**（`y_chain_25m`）；同步报告 `79/200 (39.5%)` 与 `79/142 (55.6%)`；执行 `V13-C1-lane`（`600/600`）：严格同车道链 **`0/600` 跨车道拼接**，SLC 无 `blk_slow` 阳性 **`13/13` 为复通后首次触达**；修正 `Algorithm S1` 去除 `E_crit U {e_blk}` | `v13_c1_lane_endpoint_sensitivity.json`；Table S7；Algorithm S1；Fig. 5a | 已闭环 |
| **D05** | 文本/SI 时钟、窗长、样本构成、准入与 CV 描述偏差 | 全部对齐代码：快照/决策 `t_0+60 s`（消除 `t_0+69`）、生效 `t_0+70 s`、标签窗 `(t_0+60, t_0+1200]`、`1,100 = 600+100+400`、准入 `train>=5/class & cal>=1/class`（并注 SLC/BCN 亦 `>=10`）、确定性 `index % 5` 5 折 CV（无外部泄漏） | 主文 Methods；SI Algorithm S1–S2 & Table S7；`verify_v13` 回归禁用正则 | 已闭环 |
| **D06** | SI 平均 `B_A` 差公式与 NGSIM 向外舍入方向 | 新增 Lean `theorem_6d` 与 SI Note 1 精确每触发平均选择差公式；NGSIM 边界周期严格向外舍入为 **`[19.64, 20.84] m`**（2 位）/ **`[19.645, 20.835] m`**（3 位）、绿初尾端 **`[9.123, 10.283] m`** | SI Note 1 & Table S6；`CascadeWaveTheorems.lean`；`verify_v13` 禁用 `[19.65, 20.83]` | 已闭环 |
| **D07** | 等价措辞、`P=0`、均值 CI vs Wilcoxon 及动态转向公平性 | SLC 0% `ExAnte` vs `Always` 改为 `"no paired difference was detected"`（`[-34.62,+17.26], P=0.938`）；Table S8 替换为未舍入科学计数法（零 `P=0`）并加估计目标注；新增 **`n=20` 动态班次同时 max-`\|t\|` 公平性表**（披露 **BCN 选择性臂 `upstream_cross` 显著受损 `+3.86 [+0.47,+7.24]` / `+6.89 [+0.67,+13.10]`**） | `v13_b_existing_c1_and_stats_audit.json`；Table S8 & Table S17 | 已闭环 |
| **D08** | 缺少选择性标签与 performative prediction 最近邻文献 | 核验并顺排增补 **Lakkaraju et al. (2017, KDD)**、**Perdomo et al. (2020, ICML)**、**Brown, Hod & Kalemaj (2022, AISTATS)**，参考文献 `58/58` 严格顺排，引言重排为 4 段无堆砌 | `paper/v13_verified_bibliography.json`；`v13_bibliography_verification_archive.md` | 已闭环 |
| **D09** | `Fig. 5b` 混排不同实验与指标；`Fig. 5c` 缺 CI | `Fig. 5b` 拆为视觉分离双子面板（左 `n=20` 三纯世界；右虚线框发育期 Paris `n=6`）；`Fig. 5c` 拆为 BCN 紧尺度 + SLC 宽尺度双子面板且**每根柱均配 `t_19` 95% CI**；`Fig. 5a` 呈现 4 级端点谱系；`Fig. 3d` 箭头避让优化；全图零字体告警 | `paper/figures_v13/Fig1..5.{png,pdf}`；`Source_Data` `2,279` 格逐点校验 | 已闭环 |
| **D10** | 措辞、Table 1 混合归因、OSM 偏转角、内部标识与 PDF 空白页 | OSM `<=45°` 限定于多后继分叉节点；去除 `"passing vehicles yield"`；Table 1 拆分 CA/Paris/Austin 三行并精确标注 UDOT `5,471` 信号周期与 NGSIM 非 i.i.d. 采样车道周期；`NoAbstain_AllNonZero` 改为可读名；清除 `"code-faithful"` 及内部术语；移除 `Methods` 前硬分页并加表题防孤行宏（`0` 右溢、`0` 稀疏内页） | `manuscript_v13_nature_cities.pdf` (14 pp)；`supplementary_information_v13.pdf` (18 pp) | 已闭环 |
| **D11** | SLC 20% 复用 0% 旁路逻辑回归模型未充分披露与诊断 | 主文与 Table S18 显式披露并定量诊断：标签仅翻转 `7/100`，`AUROC 0.9144→0.9053`、`Brier 0.1534→0.1460` 几乎无退化，真正诱因是**孤立单事件 `C_cal` 均值 `+23.79` vs 中位 `+0.67`（35× 右尾偏斜）** | `v13_b_existing_c1_and_stats_audit.json`；Table S18 | 已闭环 |

---

## 4. Lean 4 形式化定理（26/26）内部代码标识映射表

> *注：原始 Lean 函数名仅存档于本内部溯源报告与源码 `formal_proofs/CascadeWaveTheorems.lean`（编译 `rc=0`，0 警告、0 `sorry`、0 自定义公理），投稿 SI Table S1 仅使用规范数学命题名。*

| SI Table S1 # | Lean 4 标识名 | 新增版本 | 说明 |
|---:|---|---|---|
| 1–4 | `theorem_1a_two_front_meeting` .. `theorem_1d` / `arrival_lag` | v8/v10 | 两波交会、严格复通后接触、擦边、到达时滞排序 |
| 5–8 | `theorem_2a` .. `theorem_2c` / `lead_window` | v8 | 割线速率上界、两角点求值、残余通行力两点对比、提前窗反转 |
| 9–15 | `theorem_3a` .. `theorem_4d` | v8/v10 | 三账本守恒、上游蓄水相界、初队列交会、归一化压力界/端点/单调、有限和重排 |
| 16–20 | `theorem_5a` .. `theorem_5e_ipw_holdout_probe_unbiased_step` | v10/v10.1 | 成对秩交换、满容压力饱和、残余绿时标量不等式、同质 `PPV*`、单步 IPW 无偏 |
| 21 | `theorem_2d_closed_blockage_demand_scaled_monotone_decreasing` | v11 | `q_res=0` 下 `s/w_sec(gamma)` 严格递减 |
| 22 | `theorem_6a_trigger_conditional_net_benefit` | v11 | 总量触发条件净收益选择差 |
| 23 | `theorem_6b_standard_augmented_quantile_threshold` | v12 | 标准增广分位数越界充要条件 `(n+1)a_n < a_d` |
| 24 | `theorem_6c_two_world_ht_gap_identity` | v12 | 单步双世界 Horvitz–Thompson 滞留差恒等式 |
| **25** | **`theorem_6d_average_selection_bias_identity`** | **v13** | **每触发平均选择差 `B_A - [p_A G_all - (1-p_A) C_all]`（通分整数恒等式）** |
| **26** | **`theorem_6e_exact_shapley_hybrid_policy_decomposition`** | **v13** | **双因素精确 Shapley 混合策略零残差恒等式 `2(phi_P + phi_E) = 2(D_11 - D_00)`** |

---

## 5. `scheduleurm` 作业台账异常记录透明说明

完整纯 Paper 1 `v13` 作业记录见 [`v13_scheduleurm_job_ledger.json`](../../artifacts/remote_evidence/v13_closure_20261208/manifests/v13_scheduleurm_job_ledger.json)（不含任何无关项目作业）：

- **`t45556`**（`v13_c1_hom_bcn1875_b0_t15`, `node005`, `rc=139`）：启动 `import numpy` 时因 OpenBLAS 多线程触及 `RLIMIT_NPROC=4096` 段错误退出；以 `OPENBLAS_NUM_THREADS=1` 重提交为 **`t45629`**（`node007`, `rc=0` 正常完成）。（其中 `t45628` 因未指定节点白名单在排队期被无强制取消。）
- **`t45559`**（`v13_c1_hom_bcn1875_b0_t18`, `node005`, `rc=139`）：**已在日志完整打印 `V13-C1-hom bcn1875_b0 t18 OK (pi0=43 cont=32 col=0 3293.4s)` 并完整落盘 `v13_hom_bcn1875_b0_t18.json`（已核验 3 臂 × 16 事件 = 48 条记录完整有效、`col=0`）**，仅在 Python 进程 `atexit` 清理 OpenBLAS 线程时触发段错误。`analyze_hom` 已通过 `2,880/2,880` 精确笛卡尔键唯一性与前缀 parity 断言。
- **`t45562` / `t45580`**（`v13_c2_tel_slc_b0_t01` & `t19`, `node005`）：发射确认不确定且 `remote_pids=[]`，批量无强制取消后以 `OPENBLAS_NUM_THREADS=1` 重提交为 **`t45633` / `t45634`**（均 `rc=0` 正常完成）。
- 既有 `v10_1` 静态 IPW Monte Carlo（`v10_1_slc_holdout_probing_ipw_summary.json`）继续透明注明缺少独立调度器退出日志。

---

## 6. 与三篇 *Nature Cities* 论文的诚实四维对标评估（不夸大自评）

参照 Astra `v12` 独立评审采用的 4 维 10 分制标尺（`v12` 独立评分：`8.5 / 7.0 / 7.0 / 7.5 = 7.50`）：

| 论文 | 问题重要性 | 方法严谨性 | 证据充分性 | 叙事与可读性 | 综合均分 | 核心差距与定位说明 |
|---|---:|---:|---:|---:|---:|---|
| **Arora et al. (2026)** | 9.0 | 8.5 | 9.5 | 8.5 | **8.88** | 10 城真实市政部署 + switchback 实地随机试验；**本文为微观仿真，不宣称超越其实地证据** |
| **Wang et al. (2024)** | 9.0 | 8.5 | 8.5 | 8.5 | **8.63** | 全球大样本自然地理实证识别与清晰因果机制 |
| **Fang et al. (2026)** | 8.5 | 8.0 | 8.5 | 8.5 | **8.38** | 真实基础设施冲击与跨区域经济级联实证 |
| **本文 `v12.0`（Astra 实评）** | 8.5 | 7.0 | 7.0 | 7.5 | **7.50** | 存在混合目标、`saveState` 未验等价、`81%` 残差归因与端点命名越界 |
| **本文 `v13.0`（保守自评区间）** | **8.5** | **8.0–8.3** | **7.6–7.9** | **8.0–8.3** | **~8.0–8.25** | 仅作内部自评参考，须待独立外部同行评议确认 |

- **实质跃迁点**：方法严谨性与内部因果识别（bit-exact `t=0` 同前缀重放门禁、三纯世界全事件无混合覆盖、同账本 `5,400 s` 零残差 Shapley/前向分解、4 级同车道端点谱系、动态 `n=20` 同时公平性区间、事前提交零篡改与 `58/58` 文献定位）已基本追平 *Nature Cities* 建模/仿真基准线（Fang 2026 水平），且科学叙事由“物理恢复长于封堵”一以贯之。
- **诚实残留结构性差距**：要真正全面超越 Arora et al. (2026) 的证据充分性（9.5），**仅靠增加 SUMO 种子或模型无法做到**，结构上必须引入真实市政信号机/干道 switchback 实地试验与非外生（内生路径选择）分流验证。

---

## 7. 复现核验边界声明

`scripts/paper_v13/verify_v13_scientific_integrity.py` 通过 **`TOTAL_ERRORS=0`**，核验了 Lean 4 `26/26`、pytest `41/41`、全部 `v13` JSON 安全性与零残差/同质性断言、*Nature Cities* 字数与顺排引文（`58/58`）、禁用术语与回归正则、`Source Data` `2,279` 数值格逐点一致、以及双 PDF 零右溢/零稀疏内页。**该脚本是有界技术核验，不等同于独立同行评审、全部 58 篇参考文献的逐篇全文核验或真实市政实地部署验证。**
