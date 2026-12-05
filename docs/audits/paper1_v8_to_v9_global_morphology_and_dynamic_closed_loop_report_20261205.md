# 首篇论文 v8.0 → v9.0 冲刺 *Nature Cities* 录用标准跃迁与全链验收报告（2026-12-05）

## 1. 跃迁动因与三大高杠杆升级总览

在完成 GPT-6 Astra 针对 v7.0 (`9eb025e/11698ca`) 全部 24 项审稿发现（`F01–F24`）的科学闭环并形成 v8.0（提交 `ee28e29`，7 维度与 4 维度自查总评 `7.8 / 10`，处于 Major Revision → Minor Revision 门槛）之后，我们严格按照 *Nature Cities* 录用标尺，一次性完成了以下三大高杠杆升级（**v9.0**），全部结果经 `scripts/paper_v9/verify_v9_scientific_integrity.py`（`TOTAL_ERRORS = 0`）与 `10/10` 项契约单测一次性验收通过：

1. **支柱 1 — 文献定位、数据透明与杂志体例精修**：
   - 在正文开篇与 Methods 中直接点名对话最近邻动脉波传播与边界控制研究：**Wu & Liu [25]**、**Liu et al. [26]**、**Han & Gayah [27, 28]**、**Taylor et al. [18]**、**Varaiya [44]**、**Grégoire et al. [45]** 以及 **Kouvelas et al. [46]**；
   - 明确披露 **Barcelona Eixample** 的真实需求口径：采用 100% 真实 OpenStreetMap Cerdà 街网几何 + **合成校准高峰主干流量 `1,350 veh/h`**（与 Salt Lake City UDOT 实测 `1,396.5 veh/h` 及 Paris 市政检测实测 `869.8 veh/h` 透明区分）；
   - 正文新增 **Table 1（三模态街区形态学与不确定性操作定律表）**，清晰收敛 `Upstream_NoHold`（Barcelona）、`Upstream_FixedHold`（SLC 20% 旁路）、`SA-WH Dir`（SLC 0% 旁路）与共形弃权（`{0,1}` $\to$ 固定配时）的适用边界；
   - **Methods** 由 `591` 词完整扩展至 **`1,251` 词**（含 UDOT 5 模型观测算子、加州 1:1 匹配、40 城 OSM 拓扑提取与 1,000 次动态多事件 SUMO 闭环协议），**Discussion** 升级为面向全球不同形态城市基础设施投资与信号分层治理的政策框架。
2. **支柱 2 — 全球六大洲 40 城真实 OpenStreetMap 双尺度动脉形态学图谱（Stage E1，`Fig. 6` + Supplementary Note 6）**：
   - 依托 `scripts/remote/v9_elevation/run_v9_global_40city_osm_morphology.py` 与 `compute_v9_40city_dual_scale.py`，获取并拓扑化简覆盖全球 **6 大洲 40 座城市核心区（`4.0 km × 4.0 km = 16 km²`）** 的真实 OpenStreetMap 干道网，跨 OSM way-ID 切分连续追踪 `deg == 2` 链路，执行 `25 m` 分隔式路口合并，严格剔除 `deg == 1` 裁剪框边界断头，提取 **`12,803` 个全干道交叉街区（$L_{\mathrm{all}}$）** 与 **`6,669` 个主次干道交叉街区（$L_{\mathrm{major}}$）**（输出 `artifacts/remote_evidence/v9_elevation_20261205/v9_global_40city_osm_morphology.json`）；
   - **严格界定为几何投影（geometric projection）而非 40 城微观仿真**；3 座 SUMO 锚点城市精准标定全球光谱：**Paris**（`107.0 / 172.8 m`）、**Barcelona**（`107.8 / 195.8 m`）、**Salt Lake City**（`220.0 / 473.2 m`）；
   - 揭示两大核心全球结构规律：
     - **区域形态学分化**：欧洲（`10` 城，中位 `123.9 / 170.1 m`，`60.9%` 全交叉属短街区 Regime I）与大洋洲（`121.6 / 177.5 m`）以密网格短街区为主；亚洲（`10` 城，`195.1 / 360.7 m`，**`59.6%` 主干道属宽街区 Regime III**：Seoul `592.1 m`、Shenzhen `479.0 m`、Beijing `410.8 m`、Taipei `364.6 m`、Bangkok `356.8 m`）与非洲/中东（`230.7 / 308.7 m`）以宽街区超网格为主；北美（`10` 城）呈现鲜明东西分化（New York `79.9 / 166.7 m`、Chicago `124.3 / 138.1 m` vs Salt Lake City `220.0 / 473.2 m`、Los Angeles `183.4 / 414.0 m`）；
     - **信号分层驱动的 4 倍制度跃迁**：全交叉信号化（$L_{\mathrm{all}}$）下仅 `4/40 (10.0%)` 城属宽街区 Regime III（`22/40 = 55.0%` 属 Regime I）；主次干道信号化（$L_{\mathrm{major}}$）下 Regime III 跃增四倍至 **`16/40 (40.0%)`**（Regime I 降至 `5/40 = 12.5%`，Regime II 为 `19/40 = 47.5%`）。
3. **支柱 3 — 端到端动态多事件闭环 H2→H3 真实 OSM SUMO 验证（Stage E2，`1,000` 次连续 `5,400 s` 运行，`Fig. 5b` + Supplementary Note 7）**：
   - 在 HPC 节点（`node002/node005/node006/node007`）通过 `scheduleurm` 执行 `20/20` 分片（`t44494–t44513`，记录于 `manifests/v9_scheduleurm_job_ledger.json`），运行 **`1,000` 次连续 `5,400 s`（90 分钟）Salt Lake City `700 East` 真实 OSM 班次**（`100` 配对班次种子 $\times$ `5` 触发架构 $\times$ `2` 控制模式 = `3,000` 警报时段），直接从加州 `2024-11 Info-2` 停时延迟反馈 Mondrian ACI（$\alpha=0.10$）实证联合混淆矩阵抽样 `(Y, ConformalSet)`，真实事故施加异质阻塞时长 `{300, 360, 420, 480} s`；
   - **关键代码纠偏记录**：首轮试跑中自查发现 `v9` worker 误将 `Upstream_FixedHold` 主绿压至 `12 s`（而非 `v8` 精确 `20 s / 32 s` 跳阶权重与 `local_tid` 协同）且缺少 `30 s` 观测延迟缓冲，导致 `Oracle` 也触发非物理锁死；立即修正为 100% 逐行对齐 `v8` 控制器代码并全量重跑 `1,000` 次验证（`0` 重复、`0` 瞬移、`0` 安全违例、`0` 最大绿超限 `maxG = 78/86 s`、`0` 碰撞、100% 需求哈希不变）；
   - **揭示静态期望无法捕获的深刻动态物理发现**：
     - **全部 82 个无事故正常班次（`0` 次倾覆）**：共形 `{1}` 弃权将日常误报延误削减 **`91.3%`**（`20%` 旁路：`+44.51 -> +3.88 veh-h/班次`）与 **`90.7%`**（`0%` 旁路：`+29.07 -> +2.71 veh-h/班次`），相对始终截流达成 **`100%` 胜率**；
     - **全部 100 个班次配对比较**：共形 `{1}` 在 **`94.0%`** 的 `20%` 旁路班次胜过始终截流（中位节省 **`-43.37 veh-h/班次`** `[-43.97, -42.63]`，双侧 Wilcoxon **$P = 1.9 \times 10^{-12}$**；胜不弃权 `83.0%`，$P = 6.6 \times 10^{-10}$），在 **`90.0%`** 的 `0%` 旁路班次胜过始终截流（中位节省 **`-27.45 veh-h/班次`** `[-28.29, -26.74]`，Wilcoxon **$P = 2.2 \times 10^{-9}$**；胜不弃权 `80.0%`，$P = 3.1 \times 10^{-9}$）；
     - **重尾双稳态死锁倾覆（`>500 veh-h`）分离两种缓解机制**：在 `20%` 旁路下，共形 `{1}` 是唯一均值净省延误的策略（`-11.38 veh-h/班次` = `-3.79 veh-h/警报`，`200.6` vs `212.0`，并将倾覆班次从始终截流 `8` / 基准 `6` 降至 `5`，因重尾倾覆参数均值 CI 宽至 `[-23.7, +14.4]`）；在 `0%` 旁路下，长时 `420–480 s` 阻塞缺乏空间分流，即便完全先知 `Oracle` 也有 `7/100` 班次倾覆（基准 `5/100`，均值 `+62.2 veh-h/班次`，共形 `+42.5`），首次直接证明**单事件静态期望高估了零旁路单向相位的长时尾风险稳健性，空间旁路分流对多小时级尾部韧性不可或缺**。

## 2. 自动化有界门禁与终稿质检结果

- **Lean 4 形式化证明**：`18` 条定理编译通过（`0 sorry`、`0` 自定义公理）。
- **契约单测**：`tests/test_v8_scientific_contracts.py` + `tests/test_v9_elevation_contracts.py`（`10/10` 通过）。
- **主文与补充材料体例**：`paper/manuscript_v9_nature_cities.{md,tex,pdf}`（Title `76` 字符 $\le 90$、Abstract `143` 词 $\le 150$、无 `## Introduction`、Main Text `3,409` 词 $\le 3,500$、Methods `1,251` 词、`50/50` 核验文献含 TraffiDent DOI `10.52202/085713-2796`、`right_margin_overflows = 0`）；`paper/supplementary_information_v9.{md,tex,pdf}`（含 Supplementary Notes 1–7、`right_margin_overflows = 0`）。
- **视觉与数据资产**：`paper/figures_v9/Fig1..6.{png,pdf}`（逐像素目检零重叠、零缺失字形）、`paper/source_data_v9/Source_Data_Fig1..6.csv`（100% 全量非抽样，包含全部 100 班次 × 2 模式与全部 40 城数据）。
- **最终门禁**：`python scripts/paper_v9/verify_v9_scientific_integrity.py` 输出 **`TOTAL_ERRORS=0`**。
