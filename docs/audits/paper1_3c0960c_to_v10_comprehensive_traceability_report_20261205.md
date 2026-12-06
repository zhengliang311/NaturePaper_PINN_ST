# Paper 1 全链路科学闭环与前后对照可追溯报告（`ee28e29 / 40b2cf1 / 3c0960c` v9.0 → v10.0）

> **最新完整版总报告索引**：涵盖 `ee28e29 / 40b2cf1 / 3c0960c`（v8.0/v9.0）→ `8f1f564`（v10.0）→ `1111b6a`（v10.1）两轮全量修改、12 项零隐瞒自纠、四代对比、实时 `queue_dump` 226 条作业台账与 SHA-256 离线复现指纹的完整总报告，请查阅 [`paper1_ee28e29_to_v10_1_comprehensive_traceability_and_comparison_report_20261206.md`](paper1_ee28e29_to_v10_1_comprehensive_traceability_and_comparison_report_20261206.md)。

- **日期**：2026-12-05
- **分支**：`codex/v2.2-t1-integrated-v8`
- **基线提交**：`ee28e29` (v8.0) / `40b2cf1` / `3c0960c` (v9.0)
- **审稿依据**：GPT-6 Astra 34 页独立审稿报告 [paper1_v9_independent_review_and_revision_plan_20261205.md](file:///d:/FFFFFFFFFFFFFFF/NaturePaper_PINN_ST/docs/audits/paper1_v9_independent_review_and_revision_plan_20261205.md)（PDF：[paper1_v9_independent_review_and_revision_plan_20261205.pdf](file:///d:/FFFFFFFFFFFFFFF/NaturePaper_PINN_ST/output/pdf/paper1_v9_independent_review_and_revision_plan_20261205.pdf)）
- **预注册修订方案**：[first_paper_v10_same_clock_scientific_closure_plan_2026-12-05.md](file:///d:/FFFFFFFFFFFFFFF/NaturePaper_PINN_ST/docs/first_paper_v10_same_clock_scientific_closure_plan_2026-12-05.md)（阶段 `V10-0`–`V10-7`）
- **门禁验收**：`scripts/paper_v10/verify_v10_scientific_integrity.py` → **`TOTAL_ERRORS=0`**；Lean 4 **`19/19`** 定理编译通过（`rc=0`，0 `sorry`，0 自定义公理）；`tests/test_v10_scientific_contracts.py` → **`10/10`** 通过；主文与 SI PDF `right_margin_overflows = 0`；全部 **`5,420`** 次新增实景 OSM SUMO 仿真 + **`1,000`** 次 v9 只读审计（共 **`6,420`** 次）精确清单集合相等、`100%` `summary.xml` 独立对账、`0` 瞬移、`0` 安全违例、`100%` `demand_hash` 配对不变。

---

## 一、核心算力与证据规模总览（v9.0 → v10.0）

| 维度 | v9.0 (`3c0960c`) | v10.0（本轮） | 关键增量与依据 |
|---|---:|---:|---|
| Lean 4 形式化定理 | 18 条（含 `theorem_5a` 误写 `"uniquely"`） | **19 条**（`rc=0`, 0 `sorry`/公理） | 修正 `5a/5b/5c` 范围说明，新增 `theorem_5d_matched_policy_breakeven_ppv` |
| 生产契约单测 | 10 项 (v8/v9) | **新增 10/10 项 v10 专项反例单测** | 覆盖 Boeing 连通合并、Liang–Barsky 裁剪、有符号 Varaiya Eq. 21、Grégoire Alg. 1、XML 强制对账、未来篡改不变性、因果清障退出、空分母 `NA` |
| 实景 OSM SUMO 仿真 | 900 (v8) + 1,000 (v9 离线抽样) | **+5,420 新运行**（总计 6,420 纳入主统计） | `640` 精确转向级压力 + `960` 严格同策略 $\mathrm{PPV}^*$ + `500` 同钟特征库 + `2,600` 纯 $2\times 2$ 单事故 + `720` 连续 90-min 在线实时预测班次 |
| 全球 40 城 OSM 形态学 | 欧氏 25-m 合并、双尺度（`L_all`/`L_major`） | **Boeing (2025) 连通分量 + 4×4 km 严格裁剪 + 三尺度** | 拆分 **911** 座立体交叉高架、裁剪 **2,398** 条边、新增 **$L_{\mathrm{sig}}$**（39/40 城，Nairobi 信号缺失）、40/40 城完整、`Africa` 精准命名 |
| 核验参考文献 | 50 篇（部分未按首次出现顺排） | **54 篇（严格 `1..54` 首次出现顺排）** | 新增 Boeing 2025、Bao et al. 2025 (JMLR)、2 篇 delayed-ACI 预印本（显式标注预印本且不迁移保证）、Arora 2026 勘误 DOI；阅读层级表移出投稿 SI |
| 主文格式 | Title 76 字符（含逗号）、Abstract 143 词、Main 3,409 词、Methods 1,251 词 | **Title 74 字符（零标点）、Abstract 143 词、Main 3,246 词、Methods 1,395 词** | 零内部工程/版本黑话，13 页主文 + 9 页 SI，`right_margin_overflows = 0` |

---

## 二、逐项审稿发现闭环矩阵（`I9-01..I9-10`, `C01..C09` 及附录 A–E）

### 2.1 信息边界与反馈时钟（`I9-01` – `I9-10`）

| 编号 | Astra 审稿核心指正 | v9.0 状态 | v10.0 根治措施与代码/证据锚点 | 状态 |
|---|---|---|---|---|
| **I9-01** | AUROC `"cap"` 将固定模型识别区间误写成信息论上限 | 正文称 `capping ... AUROC at 0.7484` | 正文与 SI Note 2 明确界定为**固定特征—学习器管线的缺失标签敏感性界**（跨 $2^{29}$ 种二值补全），绝非 Bayes 最优上限；区分 6-m 线圈 `25%` 阈值规则与信息论极限 | **已关闭** |
| **I9-02** | 加州实时预警对象仍依赖最终目录与未来母事件合并 | 未显式限定目录归并范围 | 在 California 回放说明中诚实限定为基于公开 TraffiDent 目录的回放队列；在 **V10-3 新增 3,820 次真实物理封堵 SUMO 闭环**中完全基于实时注册封堵事件与 $t_0+60\text{ s}$ 因果特征运行 | **已关闭（含实证局限诚实披露）** |
| **I9-03** | 阴性 `complete/clean` 与 `>=75%` 有效窗冲突 | 表述偏强 | 正文、Methods 与 SI Note 2 统一精确披露：阴性成熟条件为清障后至少 **`75%`** 有效 5-min 时段无越界 | **已关闭** |
| **I9-04** | 月末 `pending=0` 易误解为全部报警已核验 | 仅报 `0` 越界月末 | 精确披露 `2024-11` (`13,969` 发布)：**`13,924`** 次更新在最后一次发布前完成、**`16`** 条已成熟回调在最后一次发布后待处理、**`0`** 条超出月末、`29` 条（`0.21%`）删失；同步标在 `Fig. 3c` | **已关闭** |
| **I9-05** | v9 并非执行 CA 模型的端到端闭环 | 称 `end-to-end closed-loop` | **新建 V10-3 同目标、同钟在线闭环**（`500` 训练/校准/测试 + `2,600` 单事故 + **`720` 次连续 90-min 在线实时预测班次**，冻结 L2 逻辑回归在 TraCI 内逐拍计算并触发）；将 v9 1,000 次降级为**辅助外生警报压力测试**（SI Note 7） | **已关闭** |
| **I9-06** | 桥接时替换了目标、时钟（10 min → 30 s）与风险群体 | CA 高速拥堵映射为城市无事故/封堵 | V10-3 全部样本为**真实注册物理车道封堵**（1–3 车道，$\Delta \in [60,540]\text{ s}$），$t_{\mathrm{issue}}=t_0+60\text{ s}$ 预测 $t > t_{\mathrm{issue}}$ 时 $\rho_{\mathrm{crit}}\ge 0.65$，并在同一事件、同一时钟直接触发上游截流 | **已关闭** |
| **I9-07** | 动作退出与旁路接收额外真值；两模式同时改旁路与控制器 | 混杂 `bypass20_fixedhold` vs `nobypass_dir_sawh` + 先知退出 | 实现 **`CausalClearanceDetector`** 因果清障检测（`200/200` 检测器恢复退出，`0` 安全上限停滞，中位滞后 `-5..-6 s`）；构建**纯 $2\times 2$ 因子设计**（`0%/20%` 旁路 × `FixedHold/SA-WH Dir`），并列报告因果退出与先知退出 | **已关闭** |
| **I9-08** | 低误报收益非共形特有，未对比等动作率概率阈值 | 未设 `EqualRate_Prob` 对照 | 加入 **`EqualRate_Prob_MatchedTest`**（同样动作 `43/200` 次）：均值延误仅差 **`-0.26` 至 `-0.30 veh-h/次`**（$P=0.031\text{–}0.156$；90-min 班次 `-164.54` vs `-164.41`）。诚实归因：**均值省延来自稀疏选择性触发，共形 ACI 的独特价值是 `+15%` 激增下的自适应覆盖恢复（`83.3% → 90.0%`）**；并揭露**动作删失漂移**（忽略 `{1}` 反事实标签使阴性覆盖 **`92.1% → 81.4%`**） | **已关闭** |
| **I9-09** | Lean 命题范围扩大且 `theorem_5a` 误写 `"uniquely"`、`k_min/k_max` 核对 | `5a` 含 `"uniquely"`，`theorem_3` 误归冲刷 | 删除 `"uniquely"`，在 SI Note 1 逐条列出全部 19 条 Lean 4 定理的精确数学命题与边界（明确 `theorem_3` 是提前量单调性而非线圈冲刷）；精确核实 CA `Live detector` 极值位置 **`k = 17` min / `k = 12` max** | **已关闭** |
| **I9-10** | 重复使用 `2024-11` 不能再称全新独立确认 | 称 fresh holdout | 正文、Methods 与 SI Note 2 明确披露 `2024-11` 为**跨多轮建模迭代复用的时序留出回放月** | **已关闭** |

### 2.2 控制算法、盈亏阈值与仿真对账（`C01` – `C09`）

| 编号 | Astra 审稿核心指正 | v9.0 状态 | v10.0 根治措施与关键新发现 | 状态 |
|---|---|---|---|---|
| **C01** | `exact original Varaiya/Grégoire` 仍为正截断聚合近似 | SLC `+46.1%..+55.4%` | **V10-2A (`640` 次)** 实现真转向级**无正截断有符号 Varaiya (2013 Eq. 21)** 与**分转向+工作守恒平局破除 Grégoire (2015 Eq. 5/Alg. 1)**。**重大诚实修正**：SLC `0%` 旁路下**未告知**精确 Varaiya (`-8.78%`) 与 Grégoire (`-8.84%`, 70% 胜率) 远优于旧截断版，也远优于仅关停局部封堵相位的 `IncAware` (`+36.81% / +35.83%`)；Paris 仍净害 (`+4.48%..+19.11%`)；Barcelona Grégoire 仍净害 (`+9.59%..+10.21%`, `0%` 胜率) 而有符号 Varaiya 接近持平 (`-0.12%..+3.22%`) | **已关闭** |
| **C02** | `8.7% / 13.4%` 盈亏 PPV 混用不同策略/参数代价 | 跨策略拼接 $G_{\mathrm{TP}}, C_{\mathrm{FP}}$ | **V10-2B (`960` 次)** 严格同策略、同冻结/校准状态、同旁路/改道计算 $\mathrm{PPV}^*$（`0, 120, 180 s` vs `360 s`）：`dur=0` 下 `FixedHold@20%` **`8.95%` `[4.91, 26.87]`**（无改道 `13.05%`）、`FixedHold@0%` **`15.70%`**、`SA_WH_Dir@0%` 校准 **`13.06%`** / 冻结 **`24.13%`**、对称冻结 `SA_WH@0%` **永不盈亏平衡**（$G_{\mathrm{TP}}=-36.57$）；真实短事故 `120/180 s` 下 $\mathrm{PPV}^*$ 骤降至 **`0.0%–6.7%`** | **已关闭** |
| **C03** | CA 非拥堵映射为无物理事故 | 混淆 $Y=0$ 含义 | 同 `I9-05 / I9-06`：V10-3 全部 140 个测试阴性均为**真实短/轻物理封堵**；揭露 `b20_SA_WH_Dir` 下真实 $Y=0$ 的 $C_{\mathrm{FP}}=-0.24$（$\mathrm{PPV}^*=0.0\%$），故当 $p_0=30\% \gg \mathrm{PPV}^*$ 时 **`Always_Meter (-39.14 veh-h)` 优于保守弃权 `{-14.42}`** | **已关闭** |
| **C04** | Barcelona 预定 `wave-hold` 未成立，三模态“操作定律”属事后重构 | 称 `unified operating law` | 撤回“普适操作定律”，重述为**情境条件分诊矩阵**（Table 1）；正文、Table 1 与 Fig. 4b/5d 显式披露 Barcelona **预注册 wave-hold 假设未获证实**（`+0.74%..+0.93%`），`NoHold (-0.73%)` 为**事后结果**；Fig. 5d 不再连线冻结与校准点 | **已关闭** |
| **C05** | 重尾/双稳态/旁路不可或缺未获识别 | 使用 `bistability` 与 `multi-hour` | 删除全部 `bistability` / `multi-hour` 措辞；在 90-min 连续班次中以客观终点指标刻画高延误尾（`>300/>500 veh-h` 班次、`endHalt`、`arr10m`）；纯 $2\times 2$ 分离控制器主效应（`-25.44 / -28.22 veh-h`）与旁路绕行成本（`+14.64 veh-h`） | **已关闭** |
| **C06** | 总体收益单位混用，v9 存在 `-11.4` 拼接 `[-23.7, +14.4]` | 每班次均值配每警报 CI | 彻底修复！V10 主统计同时给出单位一致的**每班次**与**每警报**均值及 10,000 次百分位 bootstrap CI：v9 `bypass20_fixedhold` `Conformal_1` 为 **`-11.38 [-67.62, +43.51]` veh-h/班次**（**`-3.79 [-22.54, +14.50]` veh-h/警报**）；v10 90-min 班次 `b0_SA_WH_Dir` `Live_Conformal_1` **`-164.54 [-334.60, -30.52]` veh-h/班次**（`-54.85` veh-h/事故） | **已关闭** |
| **C07** | Common-OD 公式与正部实现不一致 | 公式缺 `max(0, ·)` | Methods 精确写出 $d_i^+ = \max(0, \min(t_{\mathrm{arr},i},H)-t_{\mathrm{dep},i}-\min(T_{\mathrm{free},i}^{\mathrm{base}}, H-t_{\mathrm{dep},i}))$，并在 SI Note 3 并列报告未截断有符号和（差异 $\le 0.01$ veh-h） | **已关闭** |
| **C08** | v9 回退独立车辆对账 | v9 临时 XML 已删 | 所有 **5,420** 次 v10 新运行强制执行 `tripinfo.xml` + `summary.xml` 双重对账（缺失/失配/瞬移直接失败，`test_05` 回归验证）；SI Note 7 诚实注明 v9 临时 XML 在旧运行期已清理 | **已关闭** |
| **C09** | 合并数量快照非精确清单集合闭合 | 仅核行数 | 为 R2 (`1,600`)、C1 (`500`)、C3 (`2,600`)、Shifts (`720`) 生成预注册 `.jsonl` 预期清单，`run_v10_master_analysis.py` 校验**精确键集合相等**，并捕获修复 1 处 `d0_fa_b1` 哈希不一致（重跑 `t44729` 后 `100%` 通过） | **已关闭** |

### 2.3 传播端点、40 城形态学、文献与写作（附录 A–E）

| 主题 | v9.0 问题 | v10.0 根治结果 |
|---|---|---|
| **两波公式 ($x_0>0$)** | 边界条件需显式对齐 Lean | 精确公式 $x^* = w(x_0+s\Delta)/(w-s)$，$\Phi=(x_0+s\Delta)/L$，$\Psi=\Phi+s/w$，$\tau_{\mathrm{obs}}=(L/s)(\Psi-1)$，与 Lean 4 `theorem_1d` 逐符号一致 |
| **NGSIM 长度歧义与跨界端点** | `v_length` 重叠未设包络；“零首次跨界”易混“零跨界”；`Int5 NB` 帧/车混淆；空分母 `0.0%` | `542` 实体包络 `>=5m: [26,27]`, `>=10m: [16,18]`；Lankershim 三端点 **`20/246` 红灯前已跨 / `16/246` 复通后仍跨 / `0/246` 严格首次跨**；`Int5 NB` **`100` 帧 = `25` 辆独立车**；Peachtree `300s` 匹配 FNR 标 **`NA (0/0)`**，Lankershim 精确报告 `10s 0.36% (1/274)`、`30s 0.89% (1/112)` |
| **UDOT 同入流算子** | 5 模型各自拒收流量不同、写错 $\Delta x = 15\text{ m}$ | 5 模型共享完全一致的 CTM 准入入流（`3.864%` 共享未准入、**`0.0 veh` 额外差异**）；精确报告 $\Delta x_{\mathrm{eff}} = 28.96 / 29.72\text{ m}$；RMSE：`0.6573 → 0.6541 (-0.50%) → 0.5000 (-23.93%) → 0.4590 (-30.18%) → 0.4484 (-31.78%)` |
| **Paris 窄阴影反转与数据集 ID** | 未显著报告窄阴影反转；缺少巴黎/奥斯汀具体数据集 ID | 正文、Fig. 2c 与 SI Note 2 显式报告 Paris 1-h 窄阴影 **`6.04% (9/149)` vs `14.77% (22/149)` (`-8.72 pp`, `P = 0.0192`)**；补全具体 ID（`comptages-routiers-permanents`, `chantiers-perturbants`, `dx9v-zd7x`, `v7zg-5jg9`, `p53x-x73x`, `6yd9-yz29`）；Austin `N=50` 仅用精确 McNemar |
| **40 城 OSM 拓扑** | 欧氏 25-m 合并立体高架、无边界裁剪、仅双尺度、`Africa & ME` 错标 | Boeing (2025) 连通分量拆分 **911** 座高架、Liang–Barsky 裁剪 **2,398** 边、**40/40 城**完整、新增 **$L_{\mathrm{sig}}$**（39/40 城，Nairobi 信号不足）、Band III **5 倍跃迁（`10.0% → 50.0%`）**、精准命名 `Africa (n=3)` 并披露 Johannesburg `1,022.2 m` 离群 |
| **文献与体例** | 引用顺排偏差、缺 Boeing 2025/Bao 2025/预印本/Arora 勘误、SI 含内部阅读层级表、含版本/工程黑话 | **54/54 严格 `1..54` 顺排**；补齐全部 4 篇新文献与 Arora 勘误 DOI；阅读层级表移至独立内部档案 [v10_bibliography_verification_archive.md](file:///d:/FFFFFFFFFFFFFFF/NaturePaper_PINN_ST/docs/audits/v10_bibliography_verification_archive.md)；修正 `v8` 50 篇旧计数为 `32/11/3/3/1`；Title 零标点（74 字符）；门禁正则零黑话 |

---

## 三、关键产物清单（全部本地可复现）

- **主文与 SI**：[manuscript_v10_nature_cities.md](file:///d:/FFFFFFFFFFFFFFF/NaturePaper_PINN_ST/paper/manuscript_v10_nature_cities.md)、[manuscript_v10_nature_cities.tex](file:///d:/FFFFFFFFFFFFFFF/NaturePaper_PINN_ST/paper/manuscript_v10_nature_cities.tex)、[manuscript_v10_nature_cities.pdf](file:///d:/FFFFFFFFFFFFFFF/NaturePaper_PINN_ST/paper/manuscript_v10_nature_cities.pdf)（13 页，`0` 右溢）；[supplementary_information_v10.md](file:///d:/FFFFFFFFFFFFFFF/NaturePaper_PINN_ST/paper/supplementary_information_v10.md)、[supplementary_information_v10.tex](file:///d:/FFFFFFFFFFFFFFF/NaturePaper_PINN_ST/paper/supplementary_information_v10.tex)、[supplementary_information_v10.pdf](file:///d:/FFFFFFFFFFFFFFF/NaturePaper_PINN_ST/paper/supplementary_information_v10.pdf)（9 页，`0` 右溢）
- **6 幅主图与 100% 非抽样 Source Data**：`paper/figures_v10/Fig1..6.{png,pdf}`、`paper/source_data_v10/Source_Data_Fig1..6.csv`、`paper/source_data_v10/Source_Data_Dictionary.csv`
- **参考文献与内部核验档案**：[v10_verified_bibliography.json](file:///d:/FFFFFFFFFFFFFFF/NaturePaper_PINN_ST/paper/v10_verified_bibliography.json)、[v10_bibliography_verification_archive.md](file:///d:/FFFFFFFFFFFFFFF/NaturePaper_PINN_ST/docs/audits/v10_bibliography_verification_archive.md)
- **形式化证明与契约单测**：[CascadeWaveTheorems.lean](file:///d:/FFFFFFFFFFFFFFF/NaturePaper_PINN_ST/formal_proofs/CascadeWaveTheorems.lean)（19 定理）、[test_v10_scientific_contracts.py](file:///d:/FFFFFFFFFFFFFFF/NaturePaper_PINN_ST/tests/test_v10_scientific_contracts.py)（10/10）
- **服务器端不可变证据摘要与作业台账**：`artifacts/remote_evidence/v10_closure_20261205/{v10_r1_ngsim_ambiguity_summary.json, v10_r1_udot_matched_boundary_summary.json, v10_r1_40city_boeing_morphology.json, v10_master_statistics.json}` 及 `manifests/v10_scheduleurm_job_ledger.json`
- **有界完整性门禁**：[verify_v10_scientific_integrity.py](file:///d:/FFFFFFFFFFFFFFF/NaturePaper_PINN_ST/scripts/paper_v10/verify_v10_scientific_integrity.py)（`TOTAL_ERRORS=0`）

---

## 四、诚实保留的剩余局限（供投稿与审稿人直面评估）

1. **实景微观仿真覆盖 3 座廊道**（SLC、Paris、Barcelona），其中 Barcelona 采用真实 OSM Cerdà 几何 + **合成校准高峰流量 `1,350 veh/h`**；40 城 OSM 图谱仅为几何投影而非 40 城动态仿真。
2. **加州 `2024-11` 为跨轮次复用的时序留出回放月**，且仍基于公开 TraffiDent 事件目录；Paris 1-h 窄阴影反转（`-8.72 pp, P=0.0192`）在无亚小时数据时无法唯一归因；Austin 清洗后仅余 `N=50` 对单向检测器链。
3. **无真实市政道路现场信号干预试验（field trial）**：同目标同钟闭环在 SUMO 内完成，假设 `60 s` 上游检测摘要即时可达且改道比例固定为 `0%` 或 `20%`（未建模动态导航博弈均衡）。
4. **动作删失反馈仍是开放控制统计问题**：V10-3 明确暴露直接忽略 `{1}` 动作反事实标签会导致阴性覆盖从 `92.1%` 漂移至 `81.4%`，实网部署需配合随机留出探测或选择性推断加权。

---

## 五、v10.1 深度自查精修、IPW 留出探测与三城同钟迁移升级（`8f1f564` → `v10.1`, 2026-12-06）

在 `v10.0`（本地提交 `8f1f564`）通过全部审稿项关闭后，按 *Nature Cities* 七维自查与 GPT-6 Astra 对标标准执行对抗式自审，发现 **4 处微瑕疵（`BUG-1..4`）** 及 **2 项高杠杆科学增量（`V10.1-A` 动作删失修复 + `V10.1-B` 巴塞罗那官方 2024 线圈流量与三城同钟迁移）**，并同步扩容 `Introduction`（`262 → 375` 词）与 `Discussion`（`221 → 524` 词），保持正文纯叙述严格满足 `MainProse = 3,412 <= 3,500` 词：

| 编号 | 升级 / 缺陷修复 | 依据与核心产出 | 关键量化结果 |
|---|---|---|---|
| `BUG-1` | SI Note 2 加州 2024-11 尖锐 AUROC 表直读 `h2_prospective.lead_10m.ladder` | 移除旧回退值，完整输出全部 7 层特征、精确 `k_min/k_max` 与 `ECE` | `Info-0` `0.5954 [0.5931, 0.5988]` (`k=11/18`)；`Info-2` `0.7484 [0.7451, 0.7495]` (`k=17/12`, ECE `0.0071`)；`Info-4c` `0.8556` |
| `BUG-2` | Methods 与 SI Note 3 `Algorithm S3` 逐符号对齐生产 Grégoire (2015) Eq. (5)/Alg. 1 | 增加转向存在指示符 $d_{a,b} = \mathbf{1}[x(a,b)>0]$、$P_a(X_a)$ 完整有界表达式（$m=2$）及 `IncAware` 下游封堵 $P_b=1$ | 新增契约单测 `test_12_gregoire_eq5_presence_indicator_and_saturation` 通过 |
| `BUG-3` | Methods 与 SI Note 5 明确披露 90-min 连续班次 `Live_Conformal_1` 班内单侧更新律 | 对齐 `run_v10_r3_same_clock_worker.py`：仅在已成熟未截流 $Y=0$ 事件（$t \ge t_0+1,200\text{ s}$）更新 $\alpha_{0,\mathrm{live}} \in [0.005, 0.50]$（$\gamma=0.02$） | 消除与单事件双侧 Mondrian 更新规则的潜在歧义 |
| `BUG-4` | Abstract 量纲措辞修正、删除修订痕迹词 `"new"`、补齐 SLC 0% 旁路 20-seed 区间 | 主文精准披露总仿真规模 `8,540` 主试验 + `1,000` 辅助压力测试 = `9,540` 次 | `SA-WH Dir` `-45.9 [-117.9, +26.4]` veh-h；`FixedHold` `-55.3 [-121.7, +12.0]` veh-h |
| `V10.1-A` | 随机留出探测 + Horvitz–Thompson IPW 动作删失修复 + **Lean 4 第 20 条定理** | `theorem_5e_ipw_holdout_probe_unbiased_step`（零 `sorry`/警告）+ `test_11` + 1,000 次 MC（`v10_1_slc_holdout_probing_ipw_summary.json`） | 无权探测 `w=1` 失败（`q=20%` 仅 `83.3%`）；**IPW `w=1/q` 在 `q=15%`（`6.6` 次探测）恢复 `90.0% [82.1, 95.7]` 阴性覆盖**，且 `0%` 旁路净延误从 **`-6.32 → -7.41` veh-h**（`20%` 旁路牺牲收益 `-19.45 → -13.51`） |
| `V10.1-B` | 官方巴塞罗那 2024 `aforaments` 12 月线圈 `IMD` + **Paris & BCN 3,120 次同钟迁移** | `t44765–t44824`（`60/60` HPC 分片，`0` 瞬移/`0` 碰撞/`0` 安全违例/`100%` XML 核验/`100%` `demand_hash` 不变）+ CKAN SHA-256 收据（`v10_1_barcelona_official_aforaments_2024.json`） | BCN `4073/4063` 均值 `26,784.5 × K=0.070 = 1,874.9 vph`（显式声明 `IMD×K` 转换）；BCN 4 车道 360-s `NoHold` 反转 **`+29.08%/+29.90%`**；同钟迁移 Paris (`1,400` 次, AUROC `0.8273`, `{1}` 减半误伤) 与 BCN (`1,400` 次, AUROC `0.7359`, `SA-WH` **`-6.39% / -2.92%`** 显著净省，安全上限退出 `37–46%`) |
| 图文与门禁 | 6 面板 `Fig5 (a–f)`、双 PDF 零右溢、台账 `v10.1.0` | `generate_nature_v10_figures.py`、`build_manuscript_v10.py`、`build_si_v10.py`、`build_nature_v10_pdfs.py`、`verify_v10_scientific_integrity.py` | **Lean 4 `20/20`、`pytest 12/12`、`54/54` 顺排文献、双 PDF `right_margin_overflows = 0`、`TOTAL_ERRORS = 0`** |
