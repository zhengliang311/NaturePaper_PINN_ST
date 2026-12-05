# 首篇论文 `96966bd/1938d93`（v6.0）至 `v7.0` 深度独立审稿后科学闭环、修改依据与前后复现对比溯源报告（2026-12-04 — 2026-12-05）

> **文档编号**：`AUDIT-TRACE-P1-v6-to-v7-20261205`  
> **基线锚点**：本地提交 `96966bd` & `1938d93`（`2026-12-04`，分支 `codex/v2.2-t1-integrated-v8`，v6.0）  
> **触发审查**：GPT-6 Astra 独立系统审阅与分阶段修订报告 [`docs/audits/paper1_v6_independent_review_and_revision_plan_20261204.md`](paper1_v6_independent_review_and_revision_plan_20261204.md)（完整 64 页存档 PDF [`output/pdf/paper1_v6_independent_review_and_revision_plan_20261204.pdf`](../../output/pdf/paper1_v6_independent_review_and_revision_plan_20261204.pdf) 及审稿留存文本修订副本 [`paper/manuscript_v6_audit_revision_20261204.md`](../../paper/manuscript_v6_audit_revision_20261204.md)、[`paper/supplementary_information_v6_audit_revision_20261204.md`](../../paper/supplementary_information_v6_audit_revision_20261204.md)）  
> **执行方案**：[`docs/first_paper_v7_post_audit_scientific_closure_plan_2026-12-04.md`](../first_paper_v7_post_audit_scientific_closure_plan_2026-12-04.md)（Stages **V7-0 至 V7-6**）  
> **交付成果**：主文 [`paper/manuscript_v7_nature_cities.pdf`](../../paper/manuscript_v7_nature_cities.pdf)（13 页，Title 72 字符 / Abstract 149 词 / 无 `## Introduction` / Main Text 3,493 词 / Methods 1,040 词 / 50 篇透明分级核验文献）、补充材料 [`paper/supplementary_information_v7.pdf`](../../paper/supplementary_information_v7.pdf)（8 页，5 个 Supplementary Notes）、5 幅逐像素目检主图 [`paper/figures_v7/Fig1..5.{png,pdf}`](../../paper/figures_v7/)、全 `19/19` 子图 [`paper/source_data_v7/Source_Data_Fig1..5.csv`](../../paper/source_data_v7/)、Lean 4.36.0 15 条定理 [`formal_proofs/CascadeWaveTheorems.lean`](../../formal_proofs/CascadeWaveTheorems.lean)（退出码 0，零 `sorry`，零自定义公理）、生产契约单测 [`tests/test_v7_scientific_contracts.py`](../../tests/test_v7_scientific_contracts.py)（**`10/10` 通过**）及强化一致性门禁 [`scripts/paper_v7/verify_v7_scientific_integrity.py`](../../scripts/paper_v7/verify_v7_scientific_integrity.py)（**`TOTAL_ERRORS=0`**）。

---

## 一、总览与修订背景：为什么在 `96966bd/1938d93` 基础上必须推进 v7.0 深度科学闭环？

GPT-6 Astra 对提交 `96966bd/1938d93`（v6.0）进行了源码级、数据摘要级、统计复算级与 48 篇原文献逐项核查（对标三篇已发表 *Nature Cities* 论文：Arora et al. 2026 [`9.0/8.5/8.5/9.0`]、Fang et al. 2026 [`8.5/8.0/8.5/9.0`]、Wang et al. 2024 [`8.5/8.0/8.5/9.0`]，按实际证据而非声明给 v6.0 评分 `7.5/5.5/6.5/6.0`）。审稿确认 v6.0 未发现足以认定故意造假的证据且保留了多项有价值的真实进展（两前沿严格边界修正、割线表达式与需求耦合反例、前月基线、长事件标签挽救、类别条件覆盖披露、未进入车辆记账及 Paris 不利结果保留），但明确指出**四处决定性科学证据链仍未闭合**，暂不宜作为完成稿投递 *Nature Cities*：

1. **传播端点错位（`P1-01..P1-07`）**：
   - NGSIM 轨迹以 `0.5 s` 抽样、未分 15 min 时段（存在跨时段 `Vehicle_ID` 复用）、开绿时刻取自车辆运动启发式而非官方 FHWA 信号切换日志、车头位置被当作车尾、停止线和路长取自极值而非官方 `Int_ID`/`Section_ID` 边界，突出案例 `145.3 m / 165.2 m` 距推定路口仍有约 `20 m`，不能证明真实跨路口首次到达；
   - UDOT `All Important tables.xls` 仅解析工作表名与共享字符串而非数值单元格矩阵；`EC 102/104` 是抢占输入开关而非激活进入（`EC 105`），`EC 11` 是红清空结束而非红灯开始（`EC 10`）；5 s 中心平滑含 `+2 s` 未来前瞻；严格开绿后首次到达（`33/625` vs `133/3,654`）精确 Fisher $P = 0.0563$，而一般到达的 $P = 1.79 \times 10^{-5}$ 不能转借给阴影端点；4 模型比较的分子空间支撑不一致且全模型最大质量误差为 `6.13e-10`（非仅 CTM 的 `5.19e-10`）；
   - Paris 未同时报 1:1 严格配对子集与完整未配对集；Austin 未拆分方向判定的真实出处；Lean 4 文件实际含 10 条声明（报告误写 8 条）且不能将代数恒等式扩写为完整 PDE/稳定性形式化。
2. **信息时钟未完全对齐部署条件（`I-01..I-09`）**：
   - 特征提取虽通过前缀不变性测试，但正式 `eval_one` 用未来观测完整度筛选样本入队（使评价条件化于事后可评价档案）；比较日排除集合在合格事件过滤后构建而非使用全量原始事故；
   - 在线 ACI 实际步长为 `0.01`（SI 误写 `0.005`），按事件起点排序后**立即读取最终标签**（违背真实核验延迟），且遗漏报告 `2.52%` 空集 `{}`；
   - `2024-10` 经过多轮审阅与复算已曝光，不能再命名为修复后的全新一次性盲测；`Fig. 3c` 中 LR 用 `SGDClassifier` 轨迹而最终指标用 `LogisticRegression`，MLP `warm_start` 累计实际可达 465 轮而非 30 轮。
3. **干预对照算法错配、输入越界、指标参照偏差与长度-相位差混杂（`R3-01..R3-10`）**：
   - 两个“压力”对照实际是带名义配时先验和比例剪裁的自定义启发式，并非 Varaiya (2013) 与 Grégoire et al. (2015) 原文的合法相位加权 `argmax` 算法，且 SI 公式与代码不一致；
   - Paris `0.20 m` 极短边 `668237354` 导致实际占有率均值达 `9.83`、多次突破 `1.1`，在 `1.1 - r` 分母处发生真实定义域越界与符号翻转；
   - Suite A 改变上游街区长度 `L_up` 时同步改变了行驶时间与绿波相位差偏移，且 5 个区间全部跨零，不能解释为纯存储单因果边界；不同绕行比例消耗同一需求随机流导致跨比例需求未解耦；
   - 主指标 `timeLoss` 受事故段 `0.001 m/s` 限速篡改且未自动计入绕行额外自由流距离；合并器静默跳过重复键、按交集配对、直接硬编码布尔值，未对派发清单逐项做集合相等硬核验；开发代码实际调用 490 次（非 480）。
4. **引文核查透明度、图件 Source Data、门禁稳健性与写作体例（Appendices D–F）**：
   - 参考文献 42 第二作者应为 **`Diakaki, C.`**（非 `Kiakaki, C.`），NGSIM DOI `10.21949/1504477` 著录年份应为 **`2017`**（非 `2016`）；缺 UDOT 数据集直接引文 **Samandar (2023)** 及动态网络装载近邻 **Nie, Ma & Zhang (2008)**；不能将摘要/元数据核对虚称为“全量全文核验”；
   - 五份 `Source_Data_Fig1..5.csv` 均缺失部分子图或序列；`verify_v6_scientific_integrity.py` 将 `elan` stderr 警告误判失败且存在 Windows GBK 解码异常；正文残留工程代号与防御性完成宣称。

针对上述每一项确凿问题，本轮严格按 [`docs/first_paper_v7_post_audit_scientific_closure_plan_2026-12-04.md`](../first_paper_v7_post_audit_scientific_closure_plan_2026-12-04.md) 推进 **Stages V7-0 至 V7-6**：

| 阶段 | 核心目标 | 计算与执行载体 | 硬核验与实际结果 |
| :--- | :--- | :--- | :--- |
| **V7-0** | 扩展 Lean 4 至 15 条定理 + 生产路径契约测试 + 官方 FHWA NGSIM 配套资料与全新 `2024-11` 提取 | 本地 `lean`/`pytest` + `gpu2` | `CascadeWaveTheorems.lean` 退出码 `0`（15 条定理、0 `sorry`、0 公理）；`test_v7_scientific_contracts.py` **`10/10` 通过**；`2024_p11.npy` 与官方 Peachtree 信号日志就位 |
| **V7-1** | 物理端点全面重算：UDOT 全表 BIFF8 + `EC 1/10/105` + 匹配 30 m 区 4 模型；NGSIM 分时段 0.1 s + 官方信号日志；Paris 1:1 配对；Austin 方向溯源 | `gpu2`（`scheduleurm` `t44206/t44207/t44209/t44211/t44266`） | 4 份紧凑 JSON 落盘：`0` 次 `EC 105`、`5,471` 周期严格开绿首达 `1.60×` ($P=0.0095$)、Peachtree `18/148 >= 10 m` 且诚实报告 `0/148` 跨官方 `Int_ID`、Paris 1:1 `1.58×` ($P=0.0122$)、Austin 零结果 ($P=1.0$) |
| **V7-2** | 信息时钟与全新未曝光 `2024-11` 一次性评估：严格发布时刻入队 + Manski 最坏界 + 全量原始事故安慰剂排除 + 真实延迟反馈 Mondrian ACI (`gamma=0.01`) | `gpu2`（`scheduleurm` `t44270`） | 5 月 `72,348` 例（`99.69%` 可观测）、`2024-11` `Info-2` HGB `0.7478` (`[0.7467, 0.7473]`)、`Info-3` `0.7611`（30-epoch MLP `0.7519`）；延迟反馈 Mondrian ACI `89.98%` 边际 / `89.63%` 阳性 / `0.0%` 空集 / `56.23%` 弃权 |
| **V7-3** | `3,280` 次清单零错、教科书标准 `argmax`（Varaiya 2013 & 归一化有界 Grégoire 2015）、Common-OD 主指标、解耦 RNG 与 Suite A1/A2 纯存储-相位差解耦 | HPC `node001..node006`（`scheduleurm` `t44202–t44205`, `t44212–t44309`） | `54/54` 分片 `2,820` 测试 + `440` DEV + `20` 预检 = `3,280` 次清单零错、`0` 瞬移、`0` 违例、`max_rho = 1.0`；Paris 压力控制净害 `+15.6..+23.3%`；SLC `20%` 旁路 `-38.0%`（6/6 Pareto）、单向 `-37.1%`（5/5 显著 Pareto，胜 `Grégoire_Dir` `-46.3%`） |
| **V7-4** | 重绘 5 幅零工程黑话主图 + 补齐全部 `19/19` 子图 `Source_Data_Fig1..5.csv` | 本地 `generate_nature_v7_figures.py` | 5 幅 300-DPI PNG + 矢量 PDF 逐像素目检并完成二轮无重叠精修；`1a–5d` 全子图 Source Data 完整落盘 |
| **V7-5** | 按四条写作铁律重写主文/SI + 50 篇透明核验层级书目 + 100% 相对路径 XeLaTeX 双册 PDF | 本地 `build_nature_v7_pdfs.py` | Title `72` 字符、Abstract `149` 词、无 `## Introduction`、MainText `3,493` 词、Methods `1,040` 词、`50/50` 引用闭合、13 页主文 + 8 页 SI 逐页目检零溢出 |
| **V7-6** | 强化一致性门禁（UTF-8 + 退出码判据 + 代码同步 + 明确有界范围）+ 证据台账 `v7.0.0` + 溯源报告 + 洁净本地提交 | 本地 `verify_v7_scientific_integrity.py` + `git commit` | **`TOTAL_ERRORS=0`**，全部可复现资产、审稿 PDF、作业台账与前后对照报告固化于本地 Git 历史 |

---

## 二、GPT-6 Astra 独立审稿意见逐项响应、修改内容与科学依据矩阵

| 审稿编号 | `96966bd/1938d93`（v6.0）暴露的具体问题 | 为什么要如此修改（科学依据与方法论理由） | v7.0 落地的具体代码、实验与文本修改 | 精准核验产物 |
| :--- | :--- | :--- | :--- | :--- |
| **P1-01 / 理论与 Lean** | Lean 声明数误写为 8 条（实为 10 条）；缺乏任意初始队列 $x_0 \ge 0$、归一化压力有界性与 Common-OD 守恒证明；误写 `slower release wave`；将代数核验扩写为完整物理理论证明 | 初始排队 $x_0 > 0$ 是真实城市周期常态；必须以精确代数公式 $x^*(x_0) = w(x_0+s\Delta)/(w-s)$ 衔接 Taylor (2017) Eq. (10)，并严格区分代数恒等式验证与 PDE/稳定性证明；由于 $s < w$，释放波必然更快而非更慢 | `CascadeWaveTheorems.lean` 扩充至精确 **15 条 `theorem`**（新增 `theorem_1d`、`theorem_4c` 界/端点/单调三定理、`theorem_4d`）；主文与 SI 显式界定 15 条定理仅证明代数不等式与守恒恒等式，非 PDE 熵解或闭环稳定性；将 `slower release wave` 纳入自动化黑名单门禁 | `formal_proofs/CascadeWaveTheorems.lean`、`paper/supplementary_information_v7.md` Note 1 |
| **P1-02 / P1-03（NGSIM）** | 0.5 s 抽样；未按 15 min 时段切分导致 `Vehicle_ID` 复用；开绿取自运动启发式；车头当车尾；用极值 `L-20 m` 充当路口边界；未查红灯全程历史；未截断于下次红灯 | 跨时段同号车辆会造成幽灵跳变；车头位置相对真实队尾系统性低估一个车长；运动推定开绿和 `L-20 m` 代理阈值无法证明独立信号开绿与跨官方路口首达 | `run_v7_r1b_ngsim_01s_physical.py` 在 `gpu2` 以**原生 0.1 s** 运行，按帧基准严格切分双 15 min 时段，100% 匹配官方 `v_length`，以逐车道 `Lane_ID` 连续车尾位置计算排队；Peachtree 直接接入官方 FHWA `BG_Thru/BR_Thru` 日志（独立停车线运动一致率 `81.49%`，主进口道 `91.2–95.7%`）；使用官方 `Int_ID ↔ Section_ID` 边界 `L_official` 与红灯全程历史检验，**诚实报告 `18/148`（12.2%）块内开绿后再增 $\ge 10\text{ m}$（峰值 `+43.9 m`）及 `0/148`（Peachtree）/`0/246`（Lankershim）严格跨官方 `Int_ID` 边界**；重算分时段虚拟固定线圈 FNR（`43.9%→100.0%` / `28.3%→80.4%`） | `v7_r1b_ngsim_01s_official_summary.json`、Fig. 1b/3a |
| **P1-04 / P1-05 / P1-06（UDOT）** | `All Important tables.xls` 仅读表名与字符串；将 33 次 `EC 102/104` 输入请求称为紧急抢占；用 `EC 11` 代红始、用中心 5 s 平滑含 `+2 s` 前瞻；将一般到达显著性借用于严格开绿首达（$p=0.0563$）；4 模型分子空间支撑不一且最大质量误差误报 | 仅靠共享字符串无法证实活跃通道映射与版本有效性；`EC 105` 才是抢占激活进入；中心平滑违背在线因果；只有严格开绿后首次到达才能单独检验阴影楔形预测；4 模型必须在同一空间检测区域上评估才能区分脉冲释放与有限波速贡献 | `run_v7_r1a_udot_biff8_and_atspm.py` 实现纯 Python 完整 OLE2+DIFAT+BIFF8 数值/字符串单元格矩阵解析器（全 `21` 表、`32,965` 检测器行）并通过单元测试；明确核实 **`0` 次 `EC 105`**（仅 `33` 次 `EC 102/104` 输入请求，绝不称紧急抢占）；重构官方 `EC 1 / EC 10 / next EC 10` 状态机与严格因果 5 s 尾随均值 + 按天/按天×进口道聚类 CI + 精确双侧 Fisher 检验：**`5,471` 干净周期**一般到达 `13.31% vs 7.79%`（`1.71×`, $P = 5.05 \times 10^{-6}$），**严格开绿后首次到达 `5.50% vs 3.43%`（`1.60×`, $P = 0.0095$, 中位滞后 `28.0 s` vs `18.0 s`）**；统一在完全匹配的 30 m 停车线区域重评 4 模型并报告全局最大质量误差（$\le 6.96 \times 10^{-10}$），精准分离脉冲释放（`PointQueue -28.8%/-28.0%`）与有限波速传播（`LTM -34.2%/-33.9%`, `CTM -35.1%/-35.0%`） | `v7_r1a_udot_biff8_atspm_summary.json`、`test_v7_scientific_contracts.py`、Fig. 1b/1d |
| **P1-07（Paris/Austin）** | Paris 1:1 配对（`149`）与完整未配对（`163`）口径混用；Austin 未披露方向判定真实来源 | 混用配对与非配对样本会导致率比偏差；Austin 单向传感器链与显式门牌方向可信度不同，需透明拆分 | `run_v7_r1c_paris_paired.py` 并列输出 1:1 严格配对（`N = 149`: `38.26% vs 24.16%`, `1.58×`, $P = 0.0122$, 1-h 阴影 `20.13% vs 18.12%`, $P = 0.769$）与完整未配对（`N = 163`: `38.65%`）；`run_v7_r1d_austin_direction_audit.py` 拆分方向出处：`1` 对显式门牌 + `122/113` 对单向传感器链（合并 `19.51% vs 19.30%`, $P = 1.0$） | `v7_r1c_paris_paired_summary.json`、`v7_r1d_austin_dir_prov_summary.json` |
| **I-01 / I-04 / I-05 / I-08（CA 信息时钟与新盲测月）** | `eval_one` 按未来观测完整度筛样本入队；比较日排除未用全量原始事故；`2024-10` 已曝光；未区分纯实时 `Info-2` 与含归档类型 `Info-3` | 未来完整度筛选构成事后选择偏差；若不排除全量原始事故，超短/超长真实事故会污染安慰剂；反复调整后必须启用真正未曝光的新月份验证 | `run_v7_r2_ca_issue_time_and_delayed_aci.py` 将 `extract_issue_time_record`（仅读 `< t_issue`）与 `evaluate_ex_post_outcome` 彻底解耦并由生产合约单测验证未来篡改零比特变化；保留所有不可观测样本（`0.25–0.37%`）并计算 **Manski 最坏上下界**；先用全量原始事故构建安慰剂排除表；首次在 `gpu2` 提取此前从未打开的 **`2024_p11.npy`**（`2024-10` 严格前月基线，5 月共 `72,348` 发布、挽救 `126` 长事故 FN）：`2024-11` 上纯实时 `Info-2` HGB 达 **`0.7478`（Manski `[0.7467, 0.7473]`, ECE `0.0103`）**，`Info-3` 达 **`0.7611`（`[0.7604, 0.7606]`）** | `v7_r2_ca_issue_time_delayed_aci_summary.json`、`test_v7_scientific_contracts.py`、Fig. 2 & Fig. 3b |
| **I-02 / I-03 / I-07（延迟反馈 ACI 与最终模型诊断）** | ACI 立即读取最终标签；代码步长 `0.01` vs SI 误写 `0.005`；遗漏 `2.52%` 空集；Fig. 3c 混用 `SGDClassifier` 轨迹与 465 轮 `warm_start` MLP | 交通拥堵阳性（中位 20 min）与阴性（中位 60 min）均存在真实核验延迟；空集与弃权集操作含义截然不同；曲线必须对应最终评分模型 | 以最小堆 `heapq` 实现**真实延迟反馈在线 ACI（`t_avail <= t_issue`，`gamma = 0.01` 代码-SI 门禁强同步）**，单列边际/阳性/阴性覆盖、空集率、`{0,1}` 弃权率及单阳性 PPV，并直接对照即时标签先知：`2024-11` `Info-2` 延迟反馈 Mondrian ACI 达 **`89.98%` 边际 / `89.63%` 阳性 / `0.0%` 空集 / `56.23%` 弃权**（`Info-3` `53.83%`，距即时先知仅 `+0.30 pp`），全面揭露延迟边际 ACI 崩塌（`13.02%` 阳性、`3.27%` 空集）；**Fig. 3c** 升级为 $\alpha \in \{0.05..0.20\}$ 覆盖—弃权操作前沿，SI 记录真实 30-epoch MLP（`2024-11`: `0.7519`）与分阶段 HGB 诊断 | `v7_r2_ca_issue_time_delayed_aci_summary.json`、Fig. 3c–d、SI Note 3 |
| **R3-01 / R3-02（忠实标准算法与 Paris `0.20 m` 越界修复）** | 压力对照实为比例剪裁启发式而非标准相权 `argmax`；SI 与代码公式脱节；Paris `0.20 m` 边 `668237354` 导致 $\rho \approx 9.83 > 1.1$ 触发 `1.1 - r` 奇点 | 不忠实于原论文的实现与输入域越界会使“战胜经典压力控制”缺乏科学说服力 | `run_v7_r3_fair_sumo_worker.py` 重写忠实教科书相权 `argmax` NEMA 安全控制器 **`Varaiya_MP_Std`**、**`Varaiya_MP_IncAware`** 与归一化有界 **`Gregoire_CA_BP_Std`**（$\tilde{\psi}_\beta(\rho) = (1-\beta)\rho/(1-\beta\rho) \in [0,1]$，Lean 4 `theorem_4c`）；引入长度加权物理块密度 $\rho_B \in [0, 1]$（`jam_spacing = 7.0 m`），在 Paris `668237354` 经单测与全 `3,280` 次仿真硬断言 `global_max_rho_observed = 1.0`；SI Note 4 与生产源码逐字同步 | `run_v7_r3_fair_sumo_worker.py`、`v7_r3_fair_sumo_master_summary.json`、`test_v7_scientific_contracts.py` |
| **R3-03 / R3-08 / R3-09（纯存储隔离、解耦 RNG 与 Common-OD 主指标）** | Suite A 块长与绿波相位差混杂且 5 区间全跨零；改道消耗需求 RNG；`timeLoss` 受 `0.001 m/s` 限速影响且不计绕行距离 | 只有解耦需求与改道 RNG、以共同无事故 OD 自由流为统一参照，并在固定几何或双因子设计下分离块长与相位差，才能得出可靠因果与经济损失结论 | 分离 `demand_rng` 与 `route_rng`（全量检验通过）；主指标升级为 **Common-OD 有限视界超额行程时间**（自动对绕行车辆计入额外自由流距离，不受限速篡改，Lean 4 `theorem_4d`）；新增 **Suite A1**（固定真实 SLC 几何/相位差扫 $\Delta \in \{180..540\}\text{ s}$）与 **Suite A2**（受控 6 信号双因子：`L=350 m` 纯车道 $n=2$ vs $n=3$ 经 20 次预检等价 `-1.03%` + `L=150..450 m` × `fixed/matched` 相位差分解），直接证伪朴素块长归因（`L=150 m` 从 `-11.7%` 翻为 `+68.0%*`，`L=450 m` 从 `-28.1%` 翻为 `+15.5%`） | `v7_r3_fair_sumo_master_summary.json`、`preflight_equiv_n{2,3}.json`、Fig. 4 & Fig. 5 |
| **R3-05 / R3-06 / R3-07（严苛清单合并与 DEV 计数）** | 合并器静默跳过重复键、交集配对、硬编码布尔值；DEV 490 vs 480 计数瑕疵且 5 种子过拟合 | 缺乏预期清单集合相等校验无法证明无漏算、无冲突；5 种子 DEV 易被双峰死锁带偏 | `launch_v7_r3_hpc_test_suite.py` 生成不可变 `expected_manifest.jsonl`（2,820 条精确元组），`run_v7_r3_merge_and_verify.py` 对 `54/54` 分片执行**精确集合相等硬断言**（`0` 缺失/`0` 多余/`0` 重复/`0` 瞬移/`0` 违例）；独立 10 种子固定网格 DEV 校准精确记账 `440` 次（每城 `10` 基线 + `90` Grégoire + `120` SA-WH = `220 × 2`）+ `20` 次预检 = **`3,280` 次精确总计** | `expected_manifest.jsonl`、`dev_calib_{slc,paris}_v7.json`、`run_v7_r3_merge_and_verify.py` |
| **Appendices D–F / 门禁 / Source Data / 写作** | `Kiakaki` 错拼、`NGSIM 2016` 误植、缺 `Nie 2008` 与 `Samandar 2023`、虚称 48 篇全文核验；Source Data 缺面板；门禁 GBK 与 stderr 误判；正文工程黑话与过度防御 | 引文错误直接损害期刊信任；核验深度必须按实分级披露；门禁须按退出码与 UTF-8 稳健执行并诚实声明有界效力；写作应直面城市机制 | 升级至 **50 篇核验书目** `v7_verified_bibliography.json`（修正 `Diakaki, C.`、`NGSIM 2017`、补齐 `Nie et al. 2008` & `Samandar 2023`，SI Note 5 透明披露 5 级核验层级：`7` 篇全文相关段落、`2` 篇作者稿、`3` 篇仓储记录、`37` 篇元数据与摘要、`1` 篇仅元数据）；补齐全部 **`19/19` 子图** `Source_Data_Fig1..5.csv`；强化门禁 `verify_v7_scientific_integrity.py` 改用退出码 + UTF-8 + 全子图校验 + `gamma=0.01` 代码同步 + 明确声明不替代田野验证与同行评议；主文与 SI 严格执行四条写作铁律（零工程黑话、先结论后机制再定量条件、保留全部关键不利边界） | `v7_verified_bibliography.json`、`Source_Data_Fig1..5.csv`、`verify_v7_scientific_integrity.py`、`manuscript_v7_nature_cities.pdf`、`supplementary_information_v7.pdf` |

---

## 三、分阶段详细推进与代码/实验修改记录（Stage V7-0 → Stage V7-6）

### Stage V7-0：形式化定理扩展、生产路径契约单测与远端官方数据就位
- **新增/修改文件**：[`formal_proofs/CascadeWaveTheorems.lean`](../../formal_proofs/CascadeWaveTheorems.lean)、[`tests/test_v7_scientific_contracts.py`](../../tests/test_v7_scientific_contracts.py)、[`scripts/remote/v7_audit/run_v7_r0_stage_assets.py`](../../scripts/remote/v7_audit/run_v7_r0_stage_assets.py)。
- **具体推进**：
  1. 在 `CascadeWaveTheorems.lean` 中基于纯 Lean 4 核心整数交叉乘法新增 `theorem_1d_initial_queue_two_front`（证明 $x_0 \ge 0$ 时精确会遇 $t^* = (x_0 + w\Delta)/(w - s)$ 与 $x^*(x_0) = w(x_0 + s\Delta)/(w - s)$）、`theorem_4c` 三联定理（证明归一化 Grégoire 压力 $\tilde{\psi}_\beta(\rho) = (1-\beta)\rho/(1-\beta\rho)$ 在 $\rho \in [0,1], \beta \in [0,1)$ 上分母严格为正、值域为 $[0,1]$、端点为 $0/1$ 且严格单调递增）以及 `theorem_4d_common_od_finite_horizon_conservation`（证明抵达、未完成与未进入三队列的有限视界系统占用时间守恒），全文件共 **15 条 `theorem`**，`lean` 退出码 `0`。
  2. 新建 `tests/test_v7_scientific_contracts.py` 直接导入生产脚本函数验证 10 项核心契约（不再依赖孤立玩具夹具），全部 `10/10` 通过。
  3. 经 `run_v7_r0_stage_assets.py` 拉取官方 FHWA Peachtree 信号切换日志（`Peachtree-Street-Atlanta-GA.zip`）与全车长表，并在 `gpu2` 通过 HTTP 206 Range 精准提取此前从未开启的 **`2024_p11.npy`**（3.52 GB，CRC32 核验）。

### Stage V7-1：多城物理与档案端点全面纠偏重算（`gpu2`）
- **V7-1A（UDOT Signal 7181，`t44206`）**：[`run_v7_r1a_udot_biff8_and_atspm.py`](../../scripts/remote/v7_audit/run_v7_r1a_udot_biff8_and_atspm.py) 解析 `All Important tables.xls` 全部 `21` 张表（109 DIFAT 扇区、30,606 字符串、32,965 检测器行、192 进口道）；核实 `EC 105 = 0`、`EC 102/104 = 33`；在 `5,471` 个官方 `EC 1/EC 10` 干净周期上重算因果 5 s 尾随均值、双层次聚类 CI（23 天 / 46 天×进口道）及精确双侧 Fisher 检验；在完全匹配的 30 m 停车线区域评估 4 个守恒模型，落盘 [`v7_r1a_udot_biff8_atspm_summary.json`](../../artifacts/remote_evidence/v7_audit_20261204/v7_r1a_udot_biff8_atspm_summary.json)。
- **V7-1B（NGSIM 0.1 s 物理队列与官方信号日志，`t44211` → `t44266`）**：[`run_v7_r1b_ngsim_01s_physical.py`](../../scripts/remote/v7_audit/run_v7_r1b_ngsim_01s_physical.py) 严格分离 Peachtree（`391,646` + `482,241` = `873,887` 行）与 Lankershim（`705,294` + `902,025` = `1,607,319` 行）双 15 min 时段，100% 匹配 `v_length`（`1,965` / `2,439` 辆直行车），对齐 Peachtree 官方 FHWA `BG_Thru/BR_Thru` 日志并计算逐车道车尾排队、官方 `Int_ID` 边界跨越计数与分时段虚拟固定线圈 FNR，落盘 [`v7_r1b_ngsim_01s_official_summary.json`](../../artifacts/remote_evidence/v7_audit_20261204/v7_r1b_ngsim_01s_official_summary.json)。
- **V7-1C & V7-1D（Paris 1:1 配对 `t44207` 与 Austin 方向溯源 `t44209`）**：[`run_v7_r1c_paris_paired.py`](../../scripts/remote/v7_audit/run_v7_r1c_paris_paired.py) 与 [`run_v7_r1d_austin_direction_audit.py`](../../scripts/remote/v7_audit/run_v7_r1d_austin_direction_audit.py) 落盘 [`v7_r1c_paris_paired_summary.json`](../../artifacts/remote_evidence/v7_audit_20261204/v7_r1c_paris_paired_summary.json) 与 [`v7_r1d_austin_dir_prov_summary.json`](../../artifacts/remote_evidence/v7_audit_20261204/v7_r1d_austin_dir_prov_summary.json)。

### Stage V7-2：California 五个月发布时刻队列、Manski 界与真实延迟反馈在线 ACI（`gpu2` `t44270`）
- 编写 [`run_v7_r2_ca_issue_time_and_delayed_aci.py`](../../scripts/remote/v7_audit/run_v7_r2_ca_issue_time_and_delayed_aci.py)，覆盖 `2023-05`、`2023-10`、`2024-05`、`2024-10` 及**全新前瞻留出 `2024-11`**（`72,348` 发布合格、`72,123` 可观测、`67,249` 1:1 配对、挽救 `126` 长事故假阴性）；严格输出纯实时 `Info-2` 与含归档类型 `Info-3` 的 5 min / 10 min 前瞻阶梯、Manski 最坏界、真实 30-epoch MLP 与分阶段 HGB 诊断、以及最小堆真实延迟反馈 Mondrian ACI（`gamma = 0.01`, `t_avail <= t_issue`）对即时标签先知与延迟边际 ACI 的完整对比，落盘 [`v7_r2_ca_issue_time_delayed_aci_summary.json`](../../artifacts/remote_evidence/v7_audit_20261204/v7_r2_ca_issue_time_delayed_aci_summary.json)。

### Stage V7-3：`3,280` 次清单零错、教科书标准控制与纯存储-相位差解耦 SUMO 基准（HPC `node001..node006`）
- 编写统一微观引擎 [`run_v7_r3_fair_sumo_worker.py`](../../scripts/remote/v7_audit/run_v7_r3_fair_sumo_worker.py)、批量派发与清单生成器 [`launch_v7_r3_hpc_test_suite.py`](../../scripts/remote/v7_audit/launch_v7_r3_hpc_test_suite.py) 与硬断言合并校验器 [`run_v7_r3_merge_and_verify.py`](../../scripts/remote/v7_audit/run_v7_r3_merge_and_verify.py)：
  - **独立 DEV 固定网格校准（`440` 次，`t44202`/`t44203`）**：在独立开发种子 `201..210` 上完成 SLC（`Gregoire`: $\beta=0.50$, 耦合 `0.00`; `SA_WH`: $\rho_{\mathrm{lo}}=0.25, \rho_{\mathrm{hi}}=0.68, \kappa_{\mathrm{hold}}=0.75, s_{\min}=0.20$）与 Paris（`Gregoire`: $\beta=0.75$, 耦合 `0.85`; `SA_WH`: $\rho_{\mathrm{lo}}=0.25, \rho_{\mathrm{hi}}=0.55, \kappa_{\mathrm{hold}}=0.75, s_{\min}=0.20$）冻结选参，零碰撞/零瞬移，落盘 [`dev_calib_slc_v7.json`](../../artifacts/remote_evidence/v7_audit_20261204/calib/dev_calib_slc_v7.json) 与 [`dev_calib_paris_v7.json`](../../artifacts/remote_evidence/v7_audit_20261204/calib/dev_calib_paris_v7.json)。
  - **基线等价预检（`20` 次，`t44204`/`t44205`）**：受控 6 信号廊道 `L=350 m` 无事故下 $n=2$ 与 $n=3$ 车道系统耗时仅差 `-1.03%`（`151.77` vs `150.20 veh-h`，全 `0.0` 未进入），落盘 [`preflight_equiv_n2.json`](../../artifacts/remote_evidence/v7_audit_20261204/calib/preflight_equiv_n2.json) 与 [`preflight_equiv_n3.json`](../../artifacts/remote_evidence/v7_audit_20261204/calib/preflight_equiv_n3.json)。
  - **54 分片全量未见测试（`2,820` 次，种子 `501..530`，`t44212–t44309`）**：包含 Suite A1 固定几何持续时长扫描（400 次）、Suite A2 受控双因子存储×相位差分解（860 次）、Suite B 双城实景 OSM 主矩阵 + 20%/40% 改道 + 单向相位附录 + 9 点 $\tau_{\mathrm{blind}}$ 扫描（1,560 次），经清单精确集合校验 `0` 缺失/`0` 多余/`0` 重复，落盘 [`v7_r3_fair_sumo_master_summary.json`](../../artifacts/remote_evidence/v7_audit_20261204/v7_r3_fair_sumo_master_summary.json) 与 [`v7_r3_spatial_maps.json`](../../artifacts/remote_evidence/v7_audit_20261204/v7_r3_spatial_maps.json)。

### Stage V7-4 至 V7-6：出版级图件、全子图 Source Data、零套话 *Nature Cities* 终稿与强化门禁
- **图件与全子图数据**：[`generate_nature_v7_figures.py`](../../scripts/paper_v7/generate_nature_v7_figures.py) 生成 [`Fig1..5.{png,pdf}`](../../paper/figures_v7/) 与完整覆盖全部 `19/19` 子图（`1a–5d`）的 [`Source_Data_Fig1..5.csv`](../../paper/source_data_v7/)；经两轮逐像素目检修复全部微重叠。
- **终稿主文、SI 与 50 篇核验书目**：[`manuscript_v7_nature_cities.md`](../../paper/manuscript_v7_nature_cities.md)、[`supplementary_information_v7.md`](../../paper/supplementary_information_v7.md) 与 [`v7_verified_bibliography.json`](../../paper/v7_verified_bibliography.json) 严格贯彻四条写作铁律，经 [`build_nature_v7_pdfs.py`](../../scripts/paper_v7/build_nature_v7_pdfs.py) 以 100% 相对路径编译出双册 XeLaTeX PDF（13 页 + 8 页）并逐页渲染目检。
- **强化一致性门禁与证据台账**：[`verify_v7_scientific_integrity.py`](../../scripts/paper_v7/verify_v7_scientific_integrity.py) 运行通过 **`TOTAL_ERRORS=0`**，升级 [`claim_evidence_ledger.yaml`](../../evidence_ledger/claim_evidence_ledger.yaml) 至 `v7.0.0` 并更新 [`AGENTS.md`](../../AGENTS.md)。

---

## 四、推进过程中的工程故障、代码/公式核查发现与透明修正记录

严格遵循零隐瞒原则，记录本轮从编码、远程执行、数据解析、制图到排版全流程捕获并修复的全部 9 项真实问题：

1. **California 拓扑解析列名错配**：初版 `load_ca_corridors` 误用小写字段名读取 `Direction`，在 `gpu2` 立即报错；核对表头修正为精确列名 `Direction` 后 `t44270` 完整运行成功。
2. **Conformal 摘要字典键名修正**：`evaluate_static_split_conformal` 返回键名为 `"mondrian_class_conditional"` 而非简写键，修正调用后一次性生成全部 `2024-11` 静态/延迟/先知共形指标。
3. **Paris 实景场景键名对齐与 HPC 核数调度**：合并与制图脚本兼容校验 `paris_bsg_osm` 键名；部分 HPC 节点可用核心数为 7 核时将尾批 Paris/tau 分片（`t44297–t44309`）单任务请求由 `cpu=8` 调整为 `cpu=6` 后全部 54 个分片无缝并行完成。
4. **制图脚本变量笔误与方向相位可视化升级**：`generate_nature_v7_figures.py` 首跑捕获 `build_fig3` 行 487 未定义变量 `x`（应为迭代项 `item`）及 `C_PURP` 拼写（应为 `C_PURPLE`），并修正 `Fig. 4d` 改用 `vs_baseline.mean_abs_diff` 精确计算同配对种子 `s/veh` 差值，从而将 `SLC 20% bypass`（6/6 群体负值）与 `SLC SB-only dir.`（5/5 群体显著负值）同时可视化并写入 `Source_Data_Fig4.csv`。
5. **5 幅主图逐像素目检与二轮精修**：首轮 PNG 目检捕获 `Fig. 1b` 顶部 `+43.9 m` 标注被图例遮挡、`Fig. 2b` 柱顶数值与条件折线碰撞、`Fig. 2c` 橙线穿图例、`Fig. 3b` `0.593/0.616` 压住曲线点、`Fig. 3d` 图例近阴影峰、`Fig. 5a` 文本框触及红色曲线及 `Fig. 5d` 图例压到峰值——全部精准调位并再次逐图目检确认零重叠。
6. **主文数学公式与生产代码逐行核对捕获三处微差**：对照 `CascadeWaveTheorems.lean`（`theorem_1d`）与 `run_v7_r3_fair_sumo_worker.py` 逐字核查时，发现主文初稿将 $x_0 > 0$ 最大范围误简写为 $x_0 + sw\Delta/(w-s)$（遗漏 $sx_0/(w-s)$ 项，精确应为 $w(x_0 + s\Delta)/(w-s)$）、将仿真阻塞车头间距误写 `7.5 m`（代码实为 `7.0 m`）及将实景仿真视界误写 `2,400 s`（实景为 `2,700 s`，受控廊道为 `2,400 s`）——全部在编译前彻底同步修正。
7. **Abstract 字数硬限两轮精准压缩**：门禁依次检出 Abstract `169 w` → `152 w`（超过 *Nature Cities* 150 词硬限），无损精炼 4 词至 **`149` 词**后复编译双册 PDF 并复跑全量门禁，实现 `TOTAL_ERRORS=0`。
8. **双册 PDF 逐页渲染目检**：使用 PyMuPDF 渲染 13 页主文与 8 页补充材料并抽检首页、多图页及宽表格页（`ms_p01/04/07`、`si_p02/03/06/07/08`），确认零断表、零公式溢出、零页边距越界。
9. **提交完整性复审补齐两项归档证据**：在第二轮复核可复现与审稿依赖清单时，发现 64 页独立审稿 PDF（`output/pdf/paper1_v6_independent_review_and_revision_plan_20261204.pdf`）在首次提交 `9eb025e` 中尚未入库，且远端 63 个 `scheduleurm` 作业记录尚未固化为 JSON 台账——本轮已补齐生成 [`v7_scheduleurm_job_ledger.json`](../../artifacts/remote_evidence/v7_audit_20261204/manifests/v7_scheduleurm_job_ledger.json) 并将全部审稿 PDF 与本升级版溯源报告一并纳入本地提交。

---

## 五、`96966bd/1938d93`（v6.0）vs `v7.0` 全量量化前后复现对比总表

| 维度 / 指标 | `96966bd/1938d93`（v6.0） | `v7.0`（本轮最终定稿） | 变化性质与科学含义 |
| :--- | :--- | :--- | :--- |
| **Lean 4 形式化定理** | 10 条（报告误称 8 条）；未覆盖任意 $x_0$、压力有界性与 Common-OD 守恒 | **15 条**（新增 `1d` 任意 $x_0$、`4c` 压力界/端点/单调、`4d` Common-OD 守恒），显式限定非 PDE/稳定性证明 | **【理论扩展 + 范围去夸大】** 精准对齐全部核心代数与守恒关系 |
| **NGSIM Peachtree 0.1 s 队列** | `0.5 s` 抽样、未分时段、运动推定开绿：`17/32 (53.1%)` 增长 $\ge 10\text{ m}$ | **原生 `0.1 s`、严分双 15 min 时段、官方 FHWA `BG_Thru/BR_Thru` 日志（对齐率 `81.5%`, 主进口道 `91–96%`）、逐车道车尾**：`28/148 (18.9%) >= 5 m`、**`18/148 (12.2%) >= 10 m`**（峰值 `+43.9 m` @ `+9.5 s`） | **【独立信号时钟实证】** 去除运动选择偏倚与跨段混淆后，块内开绿后增长稳健确立 |
| **NGSIM 跨官方 `Int_ID` 跨越** | Lankershim `145.3 / 165.2 m` 被突出作为跨口案例（距推定路口仍约 20 m） | 使用官方 FHWA `Int_ID ↔ Section_ID` 边界：**Peachtree `0/148`、Lankershim `0/246` 严格越过官方上游 `Int_ID`** | **【诚实纠错与降级】** 明确 15 min 非事故片段仅支撑块内增长与虚拟线圈漏检，不冒充跨口实测 |
| **NGSIM 虚拟固定线圈误差** | 未分时段 Lankershim `40.4–60.7%` 错标（10 s FPR `44.1–66.1%`） | **分时段中段虚拟固定线圈 FNR**：Peachtree **`43.9%` (`10 s`) → `100.0%` (`300 s`)**；Lankershim **`28.3%` (`10 s`) → `80.4%` (`300 s`)** | **【精准口径重算】** 直接量化 5-min 线圈漏检上限 |
| **UDOT 7181 BIFF8 与抢占** | 仅读表名与字符串；将 `33` 次 `EC 102/104` 称为硬件抢占 | **全 `21` 表 BIFF8 数值矩阵解析（32,965 检测器行）**；核实 **`0` 次 `EC 105` 激活抢占**（仅 `33` 次 `EC 102/104` 输入请求） | **【诚实纠错】** 彻底杜绝将输入信号误称为紧急车辆激活抢占 |
| **UDOT 7181 干净周期检验** | `4,280` 周期（含 `EC 11` 与中心平滑）：一般 `1.72×` ($P=1.79\times 10^{-5}$)，严格开绿首达 $P=0.0563$ | **`5,471` 干净周期（官方 `EC 1/EC 10` + 严格因果 5 s 尾随均值 + 双层聚类 CI）**：一般 **`13.31% vs 7.79%` (`1.71×`, $P = 5.05 \times 10^{-6}$)**；**严格开绿后首次到达 `5.50% vs 3.43%` (`1.60×`, $P = 0.0095$, 中位滞后 `28.0 s` vs `18.0 s`)** | **【全新决定性统计确认】** 严格开绿后首达阴影独立达到统计显著 |
| **UDOT 4 模型统一 30 m 区守恒** | 分子支撑未统一：`Godunov -31.7% / -34.6%`，误报全模型质量误差 `5.19e-10` | **统一匹配 30 m 停车线区（最大质量误差 $\le 6.96 \times 10^{-10}$）**：`CycleAvg 0.637/0.614`、`PointQueue -28.8%/-28.0%`、`Newell-LTM -34.2%/-33.9%`、**`Godunov-CTM -35.1%/-35.0%`** ($r=0.68$) | **【去算子混杂清晰解耦】** 明确分离信号脉冲释放（`-28%`）与有限波速传播（`-34..35%`） |
| **Paris & Austin 档案代理** | Paris 混用 `163/149`；Austin `22.36% vs 19.88%` ($P=0.68$) 未拆方向出处 | **Paris 严格 1:1 配对（`N=149`）`38.26% vs 24.16%` (`1.58×`, $P=0.0122$)**（1-h 阴影 `20.13% vs 18.12%`, $P=0.77$）；**Austin（`123 vs 114`）`19.51% vs 19.30%` ($P=1.0$)**，披露仅 `1` 对显式门牌与 `122/113` 对单向传感器链 | **【配对与出处透明化】** |
| **California H1 跨月规模** | 4 月 `57,837` 例（事后完整度入队、短表安慰剂排除） | **5 月 `72,348` 发布合格（`99.69%` 可观测、`67,249` 配对、全量原始事故安慰剂排除、挽救 `126` 长事故 FN）**：上游拥堵 `2.39–2.77×`、广义阴影 `1.69–1.99×`、楔形无条件 `1.87–4.67×`（`2024-11`: `2.92×`） | **【零选择偏差跨 5 月稳健复现】** |
| **California H2 前瞻与盲测月** | 已曝光 `2024-10`（未来完整度筛队列）：`Info-2 0.7434` / `Info-3 0.7612` | **全新前瞻留出 `2024-11`（发布时刻入队，仅 `0.27%` 不可观测）**：**纯实时 `Info-2` HGB `0.7478`（Manski `[0.7467, 0.7473]`, ECE `0.0103`）**；**`Info-3` `0.7611`（`[0.7604, 0.7606]`，精确 30-epoch MLP `0.7519`）**；后验 `Info-4a 0.7863` / `Info-4b 0.8520` | **【全新未曝光确认 + Manski 严界】** 彻底消除事后完整度偏倚 |
| **在线 ACI 反馈时钟与弃权前沿** | 即时标签边际 ACI：`90.03%` 边际 / `10.75%` 阳性（遗漏 `2.52%` 空集、SI 误写 `gamma=0.005`） | **真实延迟反馈 Mondrian ACI（`gamma=0.01` 代码-SI 同步，`t_avail <= t_issue`，中位延迟 `20/60 min`）**：`Info-2` **`89.98%` 边际 / `89.63%` 阳性 / `0.0%` 空集 / `56.23%` 弃权 `{0,1}`**（`Info-3` `53.83%`, 距即时先知仅 `+0.30 pp`），附 $\alpha \in \{0.05..0.20\}$ 完整前沿 | **【部署级真实延迟反馈闭环】** 诚实量化稀有风险预警的弃权代价 |
| **SUMO 总规模、算法与主指标** | `3,120/3,130` 次（启发式压力、`1.1-r` 越界、旧 `timeLoss`、共享 RNG、交集合并） | **`3,280` 次清单集合零错（忠实教科书 `argmax` Varaiya & 归一化 Grégoire、$\rho_B \le 1.0$、Common-OD 主指标计绕行距离、解耦 RNG）** | **【教科书级公平重算】** |
| **Paris `Bd St-Germain` (`0%` 旁路)** | `Queue_MP +19.8%*`, `CA_MP +11.4%*`, `SA_WH +7.8%*` | **忠实 `Varaiya +15.64%* / +23.25%*`、`Grégoire +16.28%*` 全显著净害**；**`SA_WH +2.25% [-1.46, +6.03]`** 显著击败三者（`-11.58%*..-17.04%*`），但向关键/上游横街转移 `+18.3 / +21.1 s/veh`、仍无法胜过固定配时 | **【标准对照净害更鲜明 + 保持密街区边界】** |
| **SLC `700 East` 旁路与单向相位** | `B1 20% SA_WH -53.1%`（未计绕行额外自由流距离）；单向 `CA_MP_Dir -32.9%` vs `SA_WH_Dir -6.3%` | **计入绕行距离的 `B1 20%`：`SA_WH -38.02% [-54.72, -12.78]`、`0.0` 未进入（20/20）、全部 6 类群体 Pareto 改善**（vs `Varaiya_Inc +61.76%*`、`Grégoire -2.50%`）；**等动作空间单向相位（`0%` 旁路）：`SA_WH_Dir -37.11% [-51.42, -15.39]`、`0.0` 未进入、全部 5 类群体统计显著 Pareto 改善（`-20.7%..-67.0%`），显著击败 `Grégoire_Dir (+17.00%)` 达 `-46.25%*`（85% 胜率）** | **【公平会计下双缓解机制一致性胜出】** |
| **存储与相位差因果解耦** | Suite A 单扫 `L_up` 同步改相位差，5 区间全跨零 | **Suite A1**（固定真实 SLC 几何扫 $\Delta=180..540\text{ s}$：`Grégoire` 在 `180 s` 即 `+69.33%*`，固定保持 `300 s` `-38.77%*`）+ **Suite A2**（`L=150..450 m` × `fixed/matched` 直接证明相位差反转效应：`L=150 m` `-11.7% → +68.0%*`，`L=450 m` `-28.1% → +15.5%`） | **【彻底拆解因果混杂】** |
| **文献、Source Data 与门禁** | 48 篇（含 `Kiakaki`/`NGSIM 2016`/缺 `Nie 2008` 与 `Samandar 2023`）；Source Data 缺面板；门禁 GBK/stderr 异常 | **50 篇全核验且透明标注 5 级核验层级**；**全部 `19/19` 子图 Source Data 完整**；UTF-8 + 退出码强化门禁 **`TOTAL_ERRORS=0`** 且明确有界范围 | **【全面达标】** |

---

## 六、`scheduleurm` 远程作业与本地执行输出清单

本轮所有多 GB 实证数据重算与大规模 SUMO 仿真均经 `scheduleurm` 派发至远程服务器执行（原始大文件与 54 个分片原始明细均保留在服务器，本机仅拉回紧凑 JSON 摘要），完整作业台账已固化于 [`artifacts/remote_evidence/v7_audit_20261204/manifests/v7_scheduleurm_job_ledger.json`](../../artifacts/remote_evidence/v7_audit_20261204/manifests/v7_scheduleurm_job_ledger.json)：

| 阶段 / 作业批次 | `scheduleurm` 任务 ID 与计算节点 | 执行脚本与计算规模 | 拉回本地的紧凑证据产物（`artifacts/remote_evidence/v7_audit_20261204/`） |
| :--- | :--- | :--- | :--- |
| **V7-1A UDOT** | `t44206`（`gpu2`, `rc=0`） | `run_v7_r1a_udot_biff8_and_atspm.py`（21 表 BIFF8 + `5,471` 周期 + 匹配 30 m 区 4 模型） | `v7_r1a_udot_biff8_atspm_summary.json` |
| **V7-1B NGSIM** | `t44211` / `t44266`（`gpu2`, `rc=0`） | `run_v7_r1b_ngsim_01s_physical.py`（分时段原生 0.1 s `248` 万行 + 官方 Peachtree 信号日志） | `v7_r1b_ngsim_01s_official_summary.json` |
| **V7-1C Paris** | `t44207`（`gpu2`, `rc=0`） | `run_v7_r1c_paris_paired.py`（`Europe/Paris` + 过去 45 天基线 + 1:1 严格配对） | `v7_r1c_paris_paired_summary.json` |
| **V7-1D Austin** | `t44209`（`gpu2`, `rc=0`） | `run_v7_r1d_austin_direction_audit.py`（`America/Chicago` + 方向出处分解） | `v7_r1d_austin_dir_prov_summary.json` |
| **V7-2 California** | `t44270`（`gpu2`, `rc=0`） | `run_v7_r2_ca_issue_time_and_delayed_aci.py`（5 月 `72,348` 例 + 新月 `2024-11` + 延迟反馈 ACI） | `v7_r2_ca_issue_time_delayed_aci_summary.json` |
| **V7-3 DEV 校准 & 预检** | `t44202–t44205`（`node001/002/004/006`, `rc=0`） | `run_v7_r3_fair_sumo_worker.py`（SLC/Paris 10 种子固定网格 `440` 次 + `n=2/3` 等价预检 `20` 次） | `calib/dev_calib_{slc,paris}_v7.json`、`calib/preflight_equiv_n{2,3}.json` |
| **V7-3 全量测试分片与清单合并** | `t44212–t44309`（`node001..node006`, 全 `rc=0`）+ 远端合并 | `launch_v7_r3_hpc_test_suite.py` + `run_v7_r3_merge_and_verify.py`（`54/54` 分片、`2,820` 未见测试，清单零错） | `v7_r3_fair_sumo_master_summary.json`、`v7_r3_spatial_maps.json`、`manifests/expected_manifest.jsonl`、`manifests/submitted_shards.json` |
| **V7-0 / V7-4 / V7-5 / V7-6** | 本机执行（`lean`, `pytest`, XeLaTeX） | Lean 4（15 条定理）、`pytest`（10/10）、5 图与 19 子图 Source Data、双册 PDF 与强化门禁 | `paper/manuscript_v7_nature_cities.pdf`、`paper/supplementary_information_v7.pdf`、`paper/figures_v7/*`、`paper/source_data_v7/*` |

---

## 七、保障主文与补充材料 100% 可复现的完整依赖文件清单与一键复现路径

本仓本地 Git 历史（`9eb025e` 及本后续完善提交）已完整追踪下列全部重建、检验与追溯依赖文件（零遗漏，且排除了数百 MB 原始大 CSV/ZIP 与临时 `.aux/.log/.out` 噪声）：

1. **最新成稿主文、补充材料与核验书目**：
   - [`paper/manuscript_v7_nature_cities.md`](../../paper/manuscript_v7_nature_cities.md)、[`paper/manuscript_v7_nature_cities.tex`](../../paper/manuscript_v7_nature_cities.tex)、[`paper/manuscript_v7_nature_cities.pdf`](../../paper/manuscript_v7_nature_cities.pdf)
   - [`paper/supplementary_information_v7.md`](../../paper/supplementary_information_v7.md)、[`paper/supplementary_information_v7.tex`](../../paper/supplementary_information_v7.tex)、[`paper/supplementary_information_v7.pdf`](../../paper/supplementary_information_v7.pdf)
   - [`paper/v7_verified_bibliography.json`](../../paper/v7_verified_bibliography.json)
2. **5 幅发表级主图与全 `19/19` 子图 Source Data**：
   - [`paper/figures_v7/Fig1..5.{png,pdf}`](../../paper/figures_v7/)
   - [`paper/source_data_v7/Source_Data_Fig1..5.csv`](../../paper/source_data_v7/)
3. **形式化证明与生产路径契约单测**：
   - [`formal_proofs/CascadeWaveTheorems.lean`](../../formal_proofs/CascadeWaveTheorems.lean)（15 条定理）
   - [`tests/test_v7_scientific_contracts.py`](../../tests/test_v7_scientific_contracts.py)（10/10 生产契约测试）
4. **全部紧凑实证/仿真 JSON、清单与实景 OSM 路网几何**：
   - [`artifacts/remote_evidence/v7_audit_20261204/`](../../artifacts/remote_evidence/v7_audit_20261204/)（7 份主结果 JSON + 4 份 `calib/*.json` + 3 份 `manifests/*` 含 `expected_manifest.jsonl`、`submitted_shards.json`、`v7_scheduleurm_job_ledger.json`）
   - 既有依赖：[`artifacts/remote_evidence/v31_audit_20261202/track_b_udot_songdo_summary.json`](../../artifacts/remote_evidence/v31_audit_20261202/track_b_udot_songdo_summary.json)（UDOT 10 信号降采样衰减）、[`artifacts/remote_evidence/v6_audit_20261204/v6_r1b_songdo_madrid_summary.json`](../../artifacts/remote_evidence/v6_audit_20261204/v6_r1b_songdo_madrid_summary.json)（Songdo 重叠审计）、[`artifacts/local_data/real_osm_v4/slc_700e_central_real.net.xml`](../../artifacts/local_data/real_osm_v4/slc_700e_central_real.net.xml) 与 [`paris_bsg_real.net.xml`](../../artifacts/local_data/real_osm_v4/paris_bsg_real.net.xml)
5. **全部实验计算、合并、制图、编译与强化门禁脚本**：
   - [`scripts/remote/v7_audit/`](../../scripts/remote/v7_audit/)（9 个完整执行/合并/派发 Python 脚本）
   - [`scripts/paper_v7/`](../../scripts/paper_v7/)（`generate_nature_v7_figures.py`、`build_nature_v7_pdfs.py`、`verify_v7_scientific_integrity.py`）
6. **审稿记录、修订方案、证据台账与溯源对比报告**：
   - 审稿原件与副本：[`docs/audits/paper1_v6_independent_review_and_revision_plan_20261204.md`](paper1_v6_independent_review_and_revision_plan_20261204.md)、[`output/pdf/paper1_v6_independent_review_and_revision_plan_20261204.pdf`](../../output/pdf/paper1_v6_independent_review_and_revision_plan_20261204.pdf)、[`paper/manuscript_v6_audit_revision_20261204.md`](../../paper/manuscript_v6_audit_revision_20261204.md)、[`paper/supplementary_information_v6_audit_revision_20261204.md`](../../paper/supplementary_information_v6_audit_revision_20261204.md)
   - 推进方案、台账与本溯源报告：[`docs/first_paper_v7_post_audit_scientific_closure_plan_2026-12-04.md`](../first_paper_v7_post_audit_scientific_closure_plan_2026-12-04.md)、[`evidence_ledger/claim_evidence_ledger.yaml`](../../evidence_ledger/claim_evidence_ledger.yaml)（`v7.0.0`）、[`AGENTS.md`](../../AGENTS.md)、[`docs/audits/paper1_v6_to_v7_scientific_closure_and_comparison_report_20261204.md`](paper1_v6_to_v7_scientific_closure_and_comparison_report_20261204.md)

**本地一键独立重建与全量核验命令**（在仓库根目录执行，零绝对路径依赖）：
1. `lean formal_proofs/CascadeWaveTheorems.lean`（验证 15 条代数与守恒定理，退出码 `0`）
2. `PYTHONPATH=src pytest -q tests/test_v7_scientific_contracts.py`（验证 10/10 生产路径科学契约）
3. `python scripts/paper_v7/generate_nature_v7_figures.py`（从紧凑 JSON 与 `.net.xml` 重建全部 5 幅主图与 19 子图 Source Data CSV）
4. `python scripts/paper_v7/build_nature_v7_pdfs.py`（以 100% 相对路径编译主文与补充材料双册 XeLaTeX PDF）
5. `python scripts/paper_v7/verify_v7_scientific_integrity.py`（运行全量强化一致性门禁，要求 `TOTAL_ERRORS=0`）

---

## 八、诚实保留的研究边界与投稿前团队确认清单

1. **物理证据范围**：Peachtree 官方 FHWA 信号日志轨迹证实块内开绿后连续队尾增长（`18/148 >= 10 m`, 峰值 `+43.9 m`），但在 15 min 非事故片段内无跨官方 `Int_ID` 跨越（`0/148`）；UDOT 5,471 周期证实上游 116–119 m 进近线圈的严格开绿后首次到达显著抬升（`1.60×`, $P = 0.0095$）。公开档案尚无“单一城市内突发封堵清障时刻与跨多路口 0.1 s 连续车尾轨迹直接同步”的数据集，文中严格按多尺度实证链分工呈现。
2. **中观子网仿真范围**：3,280 次 SUMO 仿真建模廊道+真实并行旁路子网，采用固定泊松到达与外生改道比例（`0% / 20% / 40%`），未耦合全城动态交通配流（DTA）或导航软件实时诱导博弈。
3. **在线弃权与现场控制接口**：延迟反馈 Mondrian ACI 保证长期类别条件覆盖，但如何将 5-min 检测下的 `53.8–56.2%` `{0, 1}` 弃权集合安全映射为人工复核或低后悔降级信号动作，仍有待现场控制试验验证。
4. **门禁与形式证明效力声明**：`verify_v7_scientific_integrity.py`（`TOTAL_ERRORS=0`）与 `CascadeWaveTheorems.lean`（15 条定理）核验软件契约、清单完整、数据同步、排版规范与代数/守恒恒等式，不替代外部田野试验与独立同行评议。
5. **投稿前团队确认项**：补全正式作者姓名、单位、通讯作者、基金资助号与实际 `Author Contributions`、准备 Cover Letter 与 *Nature* Reporting Summary，并在录用前固化代码仓永久 Zenodo DOI。
