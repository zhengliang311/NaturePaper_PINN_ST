# Paper 1 `8f1f564 / 1111b6a / a6dd1eb` → `v11.0` 完整推进、修改、科学依据与前后复现对比可追溯报告（2026-12-06）

- **审阅基线版本**：`8f1f564`（v10.0）→ `1111b6a`（v10.1）→ **`a6dd1eb`**（v10.1 溯源归档提交），分支 `codex/v2.2-t1-integrated-v8`
- **当前终稿核心提交**：**`145d5a1`**（`145d5a1410b15ea52afd8a03d01d735a3de4d4df`，69 个显式文件，+25,394 / −55 行；本扩展报告及快照指纹随后续审计提交紧接归档，**严格本地 commit，从未执行 `git push`**）
- **触发独立审稿来源**：GPT-6 Astra 17 页、30 项具体意见（`R01–R30`）独立科学审阅报告（Markdown：[`paper1_v10_1_independent_review_and_revision_plan_20261206.md`](paper1_v10_1_independent_review_and_revision_plan_20261206.md)；PDF：[`paper1_v10_1_independent_review_and_revision_plan_20261206.pdf`](../../output/pdf/paper1_v10_1_independent_review_and_revision_plan_20261206.pdf)；定向审阅与反例夹具目录：[`paper1_v10_1_review_assets_20261206/`](paper1_v10_1_review_assets_20261206/)）
- **预注册修订方案**：[`first_paper_v11_unified_clock_scientific_revision_plan_2026-12-06.md`](../first_paper_v11_unified_clock_scientific_revision_plan_2026-12-06.md)（全部端点、种子区间、冻结参数与证伪停止条件均在计算前锁定）
- **历史版本保全**：全部 `v10` 交付物（`paper/manuscript_v10_*`、`supplementary_information_v10_*`、`figures_v10/`、`source_data_v10/`）经 `git diff a6dd1eb..HEAD` 验证**零改动原样保留**，与 `v11` 并列归档。
- **报告生成原则**：本报告所有数值、任务 ID、行数、字节数与 SHA-256 摘要均由脚本直接读取不可变 JSON 摘要、Git 历史与本地文件生成，**正向、零结果与不利/退化结果全部原样保留，零选择性删改、零阈值追逐、零伪造**。

---

## 一、总览与推进动因：`8f1f564 / 1111b6a / a6dd1eb` → `145d5a1`（v11.0）

### 1.1 完整本地 Git 提交链（严格本地提交，从未 `git push`）

| 提交哈希 | 本地提交时间（+08:00） | 里程碑 | 相对上一步核心内容 |
| :--- | :--- | :--- | :--- |
| `11698ca` | 2026-12-05 08:16:59 | v7.0 审计归档 | `96966bd/1938d93 → v7.0` 溯源报告与 64 页审稿 PDF |
| `ee28e29` | 2026-12-05 12:06:32 | v8.0 科学闭环 | 关闭 `F01–F24`、巴塞罗那零调参迁移与 H2→H3 共形耦合 |
| `40b2cf1` | 2026-12-05 15:04:20 | v9.0 跃迁定稿 | 全球 40 城 OSM 形态学图谱 + 1,000 次动态多事件 SUMO |
| `3c0960c` | 2026-12-05 17:04:07 | v9.0 审计归档 | `9eb025e/11698ca → v9.0` 溯源报告与 40/40 作业台账 |
| **`8f1f564`** | **2026-12-05 23:55:08** | **v10.0 基线** | 同钟在线回放、精确转向级压力基准、Boeing 2025 40 城 OSM（`5,420` 主试验） |
| **`1111b6a`** | **2026-12-06 10:30:48** | **v10.1 基线** | `BUG-1..4`、IPW 静态探测（Lean 定理 20）、官方 BCN 2024 线圈与 3,120 次迁移（`8,540` 主试验） |
| **`a6dd1eb`** | **2026-12-06 17:16:18** | **v10.1 审计基线** | `ee28e29 → v10.1` 溯源总报、226 条 `scheduleurm` 台账、离线 BCN 2024 CSV/OSM |
| **`145d5a1`** | **2026-12-06 21:11:08** | **v11.0 终稿提交** | 关闭全部 `R01–R30`；Lean `22/22`；pytest `22/22`；新增 `2,672` 次 SUMO（总主试验 `11,212` 次）；主文/SI `v11` PDF（0 右溢）；6 主图 & 81 系列 CSV |
| *本轮审计提交* | 2026-12-06 21:5x | v11.0 审计增强 | 升级本完整溯源对比报告、40 城 Overpass 原始快照逐文件 SHA-256 锚定清单与离线确定性复现回执 |

- **跨基线代码/产物净增量**：`8f1f564..145d5a1` 共涉及 `107` 个文件（`+113,042 / −605` 行）；`a6dd1eb..145d5a1`（本轮纯 `v11.0` 推进）共涉及 **`69` 个文件（`+25,394 / −55` 行）**。

### 1.2 本轮推进的科学动因与核心统一命题（为什么要做这些改动？）

GPT-6 Astra 对 `8f1f564/1111b6a/a6dd1eb` 的独立审阅明确肯定了 9 项真实进步（旧跨域拼接降级、精确转向级有符号压力基准、UDOT 共同接纳流修复、NGSIM 三端点分离、保留不利实证如 Paris `-8.72 pp` 与 Austin 零结果、完整 Common-OD 需求账本、地理处理修正、Lean 范围收缩、体例改善），认定**没有故意造假或作弊证据**，但指出 **30 项必须纠正的客观错配与过强表述（`R01–R30`，含 14 项 P1/P1-P2）**，综合评分 **`7.5 / 7.0 / 7.0 / 7.5 = 7.25`**（低于三篇 *Nature Cities* 对标论文 `8.88 / 8.63 / 8.38`），建议**实质性大修而非直接投稿**。

本轮 `v11.0` 不以堆砌模型/城市/运行数为目标，而是采纳审稿报告核心定位，将全文收束为**单一可证伪的科学命题**：

> **有限存储城市干道的短时阻塞控制受三重耦合时钟支配**：(1) **物理释放波清空时钟**（上游释放波在何处追上增长的队尾）；(2) **观测核验时钟**（粗粒度线圈冲刷与标签成熟延迟）；(3) **行动诱导的反事实标签删失时钟**（上游限流后未干预反事实标签不可见，导致在线共形重校准漂移）。上游限流**仅当触发条件净收益** $B_A = p_A G_A - (1 - p_A) C_A > 0$ **在触发器 $A$ 实际选中的事件子集上成立时**，才降低全需求系统延误。

### 1.3 预注册分阶段执行管线总表（`V11-0` → `V11-6`）

| 阶段 | 目标与关闭的审稿项 | 计算位置与作业 ID | 关键交付与验证结果 |
| :--- | :--- | :--- | :--- |
| **V11-0** | 预注册方案；新增 2 条 Lean 4 定理（`R07`, `R11`）；新增 10 项反例契约单测（覆盖 Astra 人工夹具） | 本地 `lean` + `pytest` | Lean **22/22**（0 警告/0 `sorry`/0 自定义公理）；pytest **22/22 PASSED (1.00 s)** |
| **V11-B1** | 既有 213 分片 1-to-1 键唯一性（`R18/R19`）；IPW 回执（`R30`）；40 格四象限 `PPV*` 含 `80.34%`（`R06/R07`）；精确 $B_A$（`R07`）；同时 max-\|t\| CI（`R17`）；BCN 车道分层（`R28`） | HPC `t45029`（取代初版 `t44888`） | **`8,540/8,540` 唯一键（0 重复）**；暴露 SLC `0% FixedHold` $B_A$ 符号反转与 BCN `4L` 跨零 |
| **V11-C3** | NGSIM Peachtree 可证混合赋值单调界（`R10`）；40 城有向直行信号链 $L_{\mathrm{sig,thru}}$、去重裁剪段、精确 Boeing WCC（`R14`） | `gpu2` `t45027`（NGSIM）、`t44887`（40 城） | 共同 `n=147` `[26,26]/[16,17]`、并集 `n=148` `[26,27]/[16,18]`；40/40 城 `11,758` 链、`2,393` 唯一段、`911 vs 5,941` |
| **V11-C2** | 巴塞罗那受控单因素 $2\times 2$ 需求×协议析因（`R08/R09`），同种子 `9001..9020` | HPC `t44889..t44904`（16 分片） | **`800/800` 配对运行**，0 重复/0 瞬移/0 碰撞/0 违例，精确分离纯需求与纯协议效应 |
| **V11-C1a** | 三城统一物理端点（停车尾 ≤25 m）+ 4 传感层级（6-m 线圈 vs 全街区，`R01/R27`） | HPC `t44905..t44916`（12 分片） | **`720/720` 运行**，0 重复/0 碰撞；SLC 5-s 线圈+车道 `0.8107 vs 0.8438`；Paris `100%` 退化原样保留 |
| **V11-C1b** | 真双侧完整 Mondrian ACI + 实时 15% IPW 探测连续 110-min 重叠班次（`R03/R04/R05`） | HPC **`t45030..t45053`**（24 分片 `c1_live_r2`，排除旧 `t44917..t44961`） | **`1,152` 班次 / `5,760` 重叠阻塞**，0 碰撞/0 空集触发；暴露 `n_0=17` 保守、BCN `1.61 pp` 探测代价、Paris 负覆盖 `40.5%/42.9%` |
| **V11-4–5** | 55 篇文献（`R21/R22`）；6 主图 & 81 系列 1-to-1 CSV（`R20`）；零术语主文 & SI v11（`R12/R15/R23`）；双 PDF 编译与逐页目检 | 本地 Python + XeLaTeX + PyMuPDF | `TOTAL_ERRORS=0`；主文 15 页 / SI 11 页均 `0` 右溢；拦截修复 5 处图件与 6 处 PDF/表格瑕疵 |
| **V11-6** | 108 条纯 Paper 1 `v11` 作业台账、40 城 Overpass 快照 SHA-256 清单、本完整溯源对比报告、账本 `v11.0.0`、本地 Git 提交 | 本地 Git | `145d5a1` + 本审计提交，从未 `git push` |

### 1.4 精确仿真次数、分片键唯一性与安全核验算术总账（零重复、零虚计）

| 套件 | 版本 | 分片数 | 预期运行数 | 实读原始数 | 唯一键数 | 重复 | 需求哈希不匹配 | 瞬移 | 微观碰撞告警 | 安全违例 | 证据层级 |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :--- |
| 压力基准 & 同策略 `PPV*` (`r2_1600`) | v10.0 | 51 | 1,600 | 1,600 | 1,600 | 0 | 0 | 0 | **6** | 0 | Tier 4 固定事件 |
| SLC 同钟基线+200事反事实 (`r3_c1_c3_3100`) | v10.0 | 62 | 3,100 | 3,100 | 3,100 | 0 | 0 | 0 | **4** | 0 | Tier 5 静态回放 |
| SLC 旧单侧 40 班次审计 (`r3_shifts_720`) | v10.0 | 40 | 720 | 720 | 720 | 0 | 0 | 0 | 0 | 0 | SI Note 7（已被取代） |
| Paris 同钟迁移回放 (`v10_1_paris`) | v10.1 | 28 | 1,400 | 1,400 | 1,400 | 0 | 0 | 0 | 0 | 0 | Tier 5 静态回放 |
| BCN-1875 异质 2–4 车道回放 (`v10_1_bcn_1875`) | v10.1 | 28 | 1,400 | 1,400 | 1,400 | 0 | 0 | 0 | 0 | 0 | Tier 5 静态回放 |
| BCN-1875 固定 360-s 4 车道 (`v10_1_bcn_fixed360`) | v10.1 | 4 | 320 | 320 | 320 | 0 | 0 | 0 | 0 | 0 | Tier 4 固定事件 |
| **新增 BCN 单因素 2×2 需求×协议 (`C2`)** | **v11.0** | **16** | **800** | **800** | **800** | **0** | **0** | **0** | **0** | **0** | **Tier 4 固定事件** |
| **新增三城统一物理端点 & 4 传感 (`C1-phys`)** | **v11.0** | **12** | **720** | **720** | **720** | **0** | **0** | **0** | **0** | **0** | **Tier 5 传感层级** |
| **新增连续双侧完整 Mondrian 班次 (`C1-live r2`)** | **v11.0** | **24** | **1,152** | **1,152** | **1,152** | **0** | **0** | **0** | **0** | **0** | **Tier 6 实时闭环** |
| **主试验合计（Primary Verified SUMO）** | **v10–v11** | **265** | **11,212** | **11,212** | **11,212** | **0** | **0** | **0** | **10** | **0** | 全部严格拒重 |
| 降级辅助：旧外生警报压力测试（只读审计） | v9.0 | 20 | 1,000 | — | — | 0 | 0 | 0 | 0 | 0 | Tier 7 辅助边界 |

- **算术校验**：既有 `1,600 + 3,100 + 720 + 1,400 + 1,400 + 320 = 8,540`；本轮新增 `800 + 720 + 1,152 = 2,672`；主试验总计 `8,540 + 2,672 = 11,212` 次（不含独立目录中已隔离排除的旧 `t44917..t44961` 预修复批次）。另：静态 IPW `1,000` 次蒙特卡洛抽样为固定 `200` 事件上的硬币回放，**不计入** SUMO 仿真次数。

---

## 二、逐项推进与修改记录及其科学依据矩阵（`R01–R30` 全部 30 项）

### 2.1 P1 核心科学问题（`R01–R12`, `R17`, `R21`, `R22`）

| 编号 | 级别 | 审稿问题 | `v10.1` 缺陷 | `v11.0` 具体修改与证据 | 修改依据与理由 | 定位 |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **R01** | P1 | 三城占有率阈值 `0.65 / 0.45 / 0.9737` 不同，不能称同一物理回溢目标 | 不同城市临界街区密度阈值各异，但摘要与图题笼统并称“三城同目标” | 严格区分城市特定占有率阈值与**统一物理接触算子**；新增 **720 次运行（`C1-phys`）**在三城评估完全相同的停车尾 ≤25 m 端点（含 5-s 持续接触与入口 ≥50% 占有率）：SLC `72.5% / 36.3% / 16.3%`；BCN `98.8%`（与 `rho>=0.65` 一致率 `99.58%`）；**Paris `100.0% (240/240)` 退化原样保留，不事后重调阈值**。 | 相同物理定义是跨城比较端点一致性的唯一严谨途径；暴露 Paris 常规红灯即触及 25 m 恰恰说明紧凑短街区不能直接套用绝对距离阈值。 | Main Results, Fig. 5a, SI Table S7, `v11_c1_model_bundles.json` |
| **R02** | P1 | BCN p70 阈值开发期因测试全阳性触发回退，不能称“严格零测试窥视” | 以“公式仅用训练集”主张整个端点选择从未受测试表现影响 | 全文删除“零测试窥视”强宣告；在正文 Results 与 SI Note 8 透明披露：开发阶段固定阈值 `0.55` 在 `test_nominal` 全阳性（AUROC 返回 `None`），因此增设训练集 70 分位回退（`0.9737`），将其明确分类为**探索性严重饱和目标（exploratory severe-saturation target）**。 | 训练集决定数值不等于开发决策未见过测试集；如实区分前瞻预注册与开发后探索性端点是学术诚信底线。 | Main Results, SI Note 8 |
| **R03** | P1 | 独立反事实、MC 回放与连续班次混称为“在线闭环” | 将 `6,620` 混报为同一种闭环测试样本 | 正文新增 **Table 1（证据层级表）**，清晰分隔：观测档案 / 固定事件（`2,720`） / 静态反事实回放（`5,900` + `720` 传感 + `1,000` 固定事件 MC） / 实时连续双侧班次（`1,152` 班次 / `5,760` 阻塞），拒绝用总运行数掩盖推断单位。 | 不同层级具有不同的独立样本单元、滞留耦合与外推边界，必须让审稿人一眼分辨每项结论对应的真实统计单元。 | Main Table 1, SI Note 8 |
| **R04** | P1 | 旧 40 班次实为单侧负类排除触发器，非双侧 Mondrian ACI | 仅更新 `alpha_0_live`，以 `p > q_0` 动作（未显式排除空集） | 将旧 40 班次（`720` 次）重命名为**单侧负类排除审计**并移入 SI Note 7；新增 **`1,152` 次真双侧完整 Mondrian ACI 连续 110-min 班次**（`alpha_0, alpha_1 in [0.001, 0.999]`, `gamma=0.04`，`900 s` 间隔 < `1,200 s` 成熟窗形成真实重叠反馈，**严格仅当 `C_i = {1}` 触发，`0.0%` 空集触发**），如实报告 SLC `n_0=17` 过保守、BCN `1.61 pp` 真实探测代价、Paris 负覆盖降至 `40.5% / 42.9%`。 | 直接将论文声称的双侧集合规则放进真实连续重叠反馈 SUMO 中检验，暴露出离线独立事件无法看到的滞留漂移与小样本保守性。 | Main Results, Fig. 5c, SI Table S3/S12 & Note 7, `v11_c1_unified_endpoint_and_live_mondrian.json` |
| **R05** | P1 | IPW 被写为部署覆盖保证，且混淆警报率与实际执行率 | 写“完全恢复”，`[82.1, 95.7]` 易被误读为总体 CI，`22.2%` 混称动作率 | 改称**固定 200 事件静态回放的均值负覆盖恢复至 `90.0%`**；明确标注 **`[82.1%, 95.7%]` 为 1,000 次蒙特卡洛轨迹 5th–95th 分位波动带**（非总体 95% CI）；区分 **警报率 `22.2%`** 与 **实际执行率 `18.8%`**（因约 `6.6` 次探测保持未限流）；Lean `5e` 限定为裁剪前单步固定 `q>0` 的代数期望无偏。 | 避免把固定事件上的单步 Horvitz–Thompson 恒等式夸大为裁剪后多步非平稳过程的有限样本覆盖定理。 | Main Results, Fig. 5b, SI Table S1 & S10 |
| **R06** | P1 | 短事故 `PPV*` 范围概括遗漏实质反例 `80.34%` | 主文概括短事故 `0–6.7%`，漏掉 SI 中 `80.34%`（`C_FP=+23.45 veh-h`） | 主文 Results、Discussion、Table 2 与 SI Table S5 **全部显式披露 `80.34%`**（冻结对称 `SA_WH` @ 20% 旁路 180 s，`G=+5.74, C=+23.45 veh-h, Q++=0.49`），并将 `0.0%–6.72%` 精确限定于固定保持、定向柔限流与校准对称柔限流三类策略子集。 | 消除已确认的选择性概括，证明对称冻结参数在中等短阻塞下仍可产生极高误报代价。 | Main Results/Disc./Table 2, SI Table S5, `v11_b1` |
| **R07** | P1 | `PPV*` 区间实为条件有效象限；缺 $B_A$ 核算；Fig. 3d 含跨域阈值线 | 仅报 `G>0, C>0` 象限分位数；未按触发器选中子集算净收益；Fig. 3d 混画 CA 与 SLC | (a) SI Table S5 给出全部 40 格 **四象限份额 `(Q++, Q+-, Q-+, Q--)`**，仅在 `Q++>=0.50` 时给出标注为**条件 95% 区间**的比值区间，并附无条件净收益 95% CI；(b) 新增 Lean `theorem_6a` 与 SI Table S8 计算精确 **$B_A = p_A G_A - (1-p_A)C_A$**，暴露 SLC `0% FixedHold` **符号反转（朴素 `+5.31` vs 实际 `-29.54 veh-h/次`，选择差 `-34.85`）**；(c) Fig. 3d 移除跨域阈值线，改为上 panel 纯 CA（vs `8.95%` 基率）+ 下 panel 同走廊 SLC $B_A$ vs 朴素池均值。 | 当分类器优先挑出更难控或误报代价更高的事件时，用全池 `(G_all, C_all)` 配 `p_A` 会直接给出错误符号的决策建议。 | Main Fig. 3d, SI Table S5 & S8, `theorem_6a` |
| **R08** | P1 | 巴塞罗那 `-0.73% → +29.90%` 反转混杂需求与协议变化 | 新旧对比同时改变了需求、支路配时 `68/12 vs 52/28`、缓冲 `30s vs 10s`、退出规则与种子 | 新增 **`800` 次受控单因素 2×2 需求×协议析因**（同种子 `9001..9020`、`4` 车道 `360 s` 阻塞）：在冻结 `P_old` 下隔离纯需求效应（`0%`: `FixedHold +38.86`, `SA-WH +39.32 veh-h`），在冻结 `1,874.9` 下隔离纯协议效应（`P_old→P_new`: `FixedHold -50.77`, `SA-WH -69.59 [20/20 cap]`），明示二者及交互项共同主导反转。 | 单因素析因是区分负荷机理与控制器协议敏感性的唯一干净因果设计；如实报告协议效应量级甚至大于纯需求效应。 | Main Results/Disc., Fig. 5e, SI Table S4, `v11_c2` |
| **R09** | P1 | 官方 IMD 身份升级与 `real blockages` 措辞易混 | `IMD×0.070` 易被读成实测小时流；模拟阻塞称 `real registered blockages` | 统一改称 **official-IMD-derived demand scenario**，明示 2 车道站点 `4073/4063` 映射至 4 车道走廊、12 月工作日均值 `26,784.5` 与假设 `K=0.070`；全文模拟事件统一改称 `physically imposed lane blockages`。 | 防止把基于日均断面流量构造的仿真情景和人工施加的模拟阻塞误称为真实逐小时现场事故观测。 | Main Results/Methods, SI Note 3 |
| **R10** | P1 | NGSIM 三全局赋值非严格混合歧义包络 | Astra 人工夹具证明混合车长赋值可超出 `min/tie-break/max` 三全局情景 | 保留 3 全局情景（`min 147: 26/16/44.72 m`、`tie-break 148: 27/18/44.72 m`、`max 148: 27/18/43.86 m`），并利用 15-m 队尾连通性与后保险杠位置对车长的单调非减性计算**可证混合赋值界**：共同集 `n=147` **`[26, 26]` / `[16, 17]`（max ≤ `44.72 m`）**，并集 `n=148` **`[26, 27]` / `[16, 18]`**（边界周期 `1245-0100|sec3|SB|ln1|g3361`）。 | 用数学单调性给出对 $2^{542}$ / 连续盒 $[v_{\min}, v_{\max}]^{542}$ 全部混合赋值严格成立的上下界，同时不靠随机抽样冒充完备界。 | Main Results, Fig. 1b, SI Table S6, `v11_c3_ngsim_conservative_bounds.json` |
| **R11** | P1 | 封闭阻塞 `q_res=0` 非单调性论断错误 | 用 `q_res=15/8` 两点例推导 `q_res=0` 需求缩放比值非单调 | 彻底删除错误非单调结论；新增 Lean 4 **`theorem_2d_closed_blockage_demand_scaled_monotone_decreasing`**，严格证明 `q_res=0, q_in=a*gamma*q_cap` 时 $s/\bar{w}_{\mathrm{sec}}(\gamma)$ **严格递减**；限定 `theorem_2c` 仅为 `q_res=15/8 > 0` 的两点数值比较。 | 直接纠正数学错误并以机器核验定理锁死符号与适用条件。 | Main Results, SI Note 1 & Table S1, `CascadeWaveTheorems.lean` |
| **R12** | P1 | 140/260 m 未获验证的操作律与过强全球政策处方 | Table 1 切尺度将三城各归入一区；Discussion 给公交/应急/减碳投资处方 | 重写 **Table 2 按已评估走廊情景组织**（不做跨城外推）；`140/260 m` 降级为描述性分箱；Fig. 5f 去除跨城连线；Discussion 删除公交、应急、排放与基建投资既成结论处方。 | 3 座走廊同时改变需求、事故与配时，40 城 OSM 仅测静态几何，不足以识别普适因果控制阈值或支撑减碳/投资处方。 | Main Table 2/Disc., Fig. 6 |
| **R17** | P1/P2 | 分组均值、边际 CI 与无害承诺不可互换 | 仅报 5/6 类交通流边际自助 CI，部分跨零 | 新增**同时 max-\|t\| 学生化 95% CI 与 Holm–Bonferroni Wilcoxon P 值**：`0% Dir. ACI {1}` (`c=2.28`) 5/5 均值负、3/5 边际负、**2/5 同时负**（`main_opposing`, `upstream_cross`; `2/5` Holm <0.05）；`20% Dir. Always` (`c=2.36`) **5/6 同时负**（`4/6` Holm <0.05；分流 `[-0.40, +0.36]` veh-h）。 | 多重比较下同时推断才能区分“平均均值下降”与“全方向同时显著改善”，Fig. 4d 用粗/细双线并列呈现。 | Main Fig. 4d, SI Table S9, `v11_b1` |
| **R21** | P1 | Wang et al. (2024) 密度结论方向写反 | 主文误称自然地形碎片化“降低”城市密度 | 核对原文 *Nature Cities* 1, 642–653 (2024)，引言与书目统一修正为 **natural topographic fragmentation increases urban density but impedes transportation and city growth worldwide**，门禁强制断言该短语存在。 | 纠正经主源核实的直接引文方向错误，防止回归。 | Main Intro, `v11_verified_bibliography.json`, `verify_v11` |
| **R22** | P1/P2 | 缺 Horvitz–Thompson 1952 与 Wang & Simeone 2026 正面对比 | 缺经典 IPW 直接出处；未对比 Wang & Simeone 的随机跟踪 IPW 预印本 | 新增 **`horvitz1952`**（DOI `10.1080/01621459.1952.10483446`）；引言与讨论正面对比 **`wang2026_preprint`**（界定本文应用区别在于**行动诱导的反事实删失与真实物理排队探测代价**）；同步修正 6 篇最近邻（Liu 2009、Wu & Liu 2011、Han 2014、Han & Gayah 2015、Taylor 2017、Boeing 2025）描述，删除“deterministic cycles or known inflows”粗略概括。 | 准确归属经典统计工具与同期预印本，避免把既有方法重新命名为原创。 | Main Intro/Disc., `v11_verified_bibliography.json` |

### 2.2 P2 方法界定、数据核验、图件与体例问题（`R13–R16`, `R18–R20`, `R23–R30`）

| 编号 | 级别 | 审稿问题 | `v11.0` 具体修改与证据 | 定位 |
| :--- | :--- | :--- | :--- | :--- |
| **R13** | P2 | UDOT 共同入流 ≠ 共同观测算子 | 明示 5 模型各自原生状态→占有率映射（全段密度 / 截断队比 / 累积边界 / 末端 29 m 单元），RMSE `0.657→0.448` 表述为**动力学与观测算子联合差异**。 | Main Results, SI Note 4 |
| **R14** | P2 | 40 城 OSM 三尺度定义、高架与裁剪计数 | 新增**有向直行信号链 $L_{\mathrm{sig,thru}}$**（偏角 ≤45°，通过 200-m T 口夹具）：**40/40 城、`11,758` 链、城中位 `164.8 m`**；披露 `cos(lat)`、剔除 `*_link`、`40–1,500 m` 截断；区分 **`2,398` 端点裁剪操作 vs `2,393` 唯一动脉段**；区分 **`911` 改编 40-m 路径 vs `5,941` 精确 Boeing WCC 额外分量**（均不称真实高架）。 | Main Results, Fig. 6, SI Note 6 & Table S13 |
| **R15** | P2 | Lean 形式化范围与科学命题错配 | SI **Table S1** 逐条列出全部 **22 条引理**的“已形式化证明”与“**未**证明”边界（非 PDE 熵解、非随机队列、非多步裁剪 ACI 稳定性）。 | SI Table S1 |
| **R16** | P2 | 线圈假阳性归因“车队”过强 | 将 `platoon FPR` 统一改为 **occupancy false-positive rate relative to the queue-duration target**。 | Main Results, Fig. 3a |
| **R18** | P2 | 合并静默覆盖与“100% 本地离线复现”过强 | 服务端逐条拒重核验既有 213 分片 **`8,540/8,540` 唯一键（0 重复）**；新 `v11` 合并器全部 `assert key not in seen`；分层声明复现级别（摘要制图 / 原件重算 / 冻结环境重跑），并新增 40 城 Overpass 逐文件 SHA-256 快照清单。 | SI Note 8, Main Data/Code avail., `global_osm_40city_snapshot_sha256.json` |
| **R19** | P2 | 安全/碰撞数与作业替代记录 | 显式披露全 **`11,212` 主试验合计 `10` 次微观碰撞告警**（`6+4` 在旧 `v10.0`，新 `2,672` 与全部连续班次/Paris/BCN 均为 `0`）；108 条纯 Paper 1 `v11` 台账完整记录失败/取消/排除旧批与替代 ID 映射。 | Main Scope, SI Note 8, `v11_scheduleurm_job_ledger.json` |
| **R20** | P2 | 图表与 Source Data 映射缺漏 & 旧 bug 曲线 | 移除 Fig. 4c 旧截断 bug 曲线；Fig. 5f 改为 BCN 车道分层；新增 **`plotted_series_manifest.json`（81/81 绘图系列）** 并在门禁自动断言每条系列与 CSV 1-to-1 对齐。 | `paper/source_data_v11/`, `verify_v11` |
| **R23** | P2 | 内部代码术语与防御性长文 | 门禁强制 **28 条禁用术语正则**，`## Code availability` 之前正文清零内部代码名；取消段段防御，集中于 Discussion 末单段 `Scope and limitations`。 | Main Text, `verify_v11` |
| **R24** | P2 | CA 事后目录入组 vs 在线首次上报流 | 正文与 SI Note 2 明示加州实验条件于**事后组装的发布事件目录**，属回顾性固定时钟回放，且 2024-11 复用于建模迭代。 | Main Results, SI Note 2 |
| **R25** | P2 | 跨城本地重训与反馈重叠差异 | 明示 Paris/BCN 均为本地重新拟合/标准化/校准与各自成熟规则（非冻结 SLC 零适配迁移），并指出 BCN 并列值致训练/测试阳性率 `60%/69%`。 | Main Methods, SI Note 5 |
| **R26** | P2 | ACI 裁剪区间与事前/事后等率对照 | **SI Table S3** 逐版本列出裁剪区间（`[0.001,0.999]` / `[0,1]` / `[0.005,0.50]` / `[0.001,0.999]`）；严格区分 **事前校准冻结阈值（`-9.93 veh-h`）** 与 **事后等率诊断（`-12.10 veh-h`）**。 | Main Results, Fig. 5d, SI Table S3 & S8 |
| **R27** | P2 | 理想化全街区传感假设 | 新增 **4 传感层级对比（720 次运行）**：6-m 线圈（16 特征）仅测 vs 线圈+受损车道 vs 全街区（20 特征）vs 全街区+车道，诚实量化传感落差。 | Main Results/Disc., Fig. 5a, SI Table S7 |
| **R28** | P2 | 异质 BCN 含全封闭 4 车道 | 更名为**异质 2–4 车道阻塞组（`18 / 41 / 41`）**，SI Table S11 & Fig. 5f 完整分层披露 `2L/3L` 收益与 **`4L` 跨零**。 | Main Results, Fig. 5f, SI Table S11 |
| **R29** | P2/待核 | 状态退出滞后与共享车道服务率 | 改称 **state-based recovery exit** 与 **660-s maximum action limit**（明示 SLC 中位提前 `-5..-6 s`、BCN `37–46%` 触上限）；SI Algorithm S1 披露共享直转车道独立通道近似。 | Main Methods, SI Note 3 |
| **R30** | P2 | IPW 执行来源回执缺失 | **未重算 IPW**；补存原始文件 SHA-256（`2fb3f166241f00d2...`, `86,856 B`, UTC `2026-12-06T01:46:25.938869+00:00`），说明系修复 `t44734` `KeyError` 后在 HPC 登录节点直跑 `18.59 s` 生成。 | SI Note 8, `v11_b1` |

### 2.3 本轮新增关键定量结果速查快照（直接读自不可变 JSON）

#### (a) 巴塞罗那受控单因素 2×2 需求×协议纯效应分解（`800` 次，单位 `veh-h` vs 固定配时）

| 旁路 | 策略 | 纯需求效应（`P_old`: 1350→1875） | 纯需求效应（`P_new`: 1350→1875） | 纯协议效应（1350: `P_old→P_new`） | 纯协议效应（1875: `P_old→P_new`） | 交互项 `DD` |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: |
| 0% | No-hold | +4.83 | -0.21 | -2.52 | -7.57 | -5.05 |
| 0% | Fixed hold | +38.86 | -0.99 | -10.92 | -50.77 | -39.85 |
| 0% | Soft hold | +39.32 | -14.01 | -16.27 | -69.59 | -53.32 |
| 0% | Grégoire exact | +15.79 | +1.52 | -15.77 | -30.04 | -14.27 |
| 20% | No-hold | +0.23 | +1.95 | -2.58 | -0.87 | +1.72 |
| 20% | Fixed hold | +41.33 | +2.33 | -4.83 | -43.83 | -39.00 |
| 20% | Soft hold | +41.32 | -0.28 | -8.21 | -49.81 | -41.60 |
| 20% | Grégoire exact | +12.13 | +5.26 | -14.92 | -21.79 | -6.87 |

#### (b) 三城统一物理端点（停车尾 ≤25 m）与 4 传感层级测试 AUROC（`720` 次，`n=80` 测试/城）

| 城市（关键街区） | 物理端点 | 测试阳性率 | 仅 6-m 线圈 | 线圈+车道数 | 仅全街区 | 全街区+车道数 |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: |
| SLC (402.0 m) | 接触 ≤25 m (1 s) | 72.5% | 0.6442 | 0.6638 | 0.7022 | 0.7163 |
| SLC (402.0 m) | 持续接触 ≤25 m (5 s) | 36.2% | 0.7458 | 0.8107 | 0.8310 | 0.8438 |
| SLC (402.0 m) | 入口 25-m 占有率 ≥50% | 16.2% | 0.7669 | 0.8266 | 0.8381 | 0.8427 |
| BCN-1875 (151.2 m) | 接触 ≤25 m (1 s) | 98.8% | 0.5823 | 0.6329 | 0.4684 | 0.6709 |
| BCN-1875 (151.2 m) | 持续接触 ≤25 m (5 s) | 98.8% | 0.5823 | 0.6329 | 0.4684 | 0.6709 |
| BCN-1875 (151.2 m) | 入口 25-m 占有率 ≥50% | 92.5% | 0.6486 | 0.6937 | 0.5653 | 0.6306 |
| Paris (201.9 m) | 接触 ≤25 m (1 s) | 100.0% | 退化 (NA) | 退化 (NA) | 退化 (NA) | 退化 (NA) |
| Paris (201.9 m) | 持续接触 ≤25 m (5 s) | 100.0% | 退化 (NA) | 退化 (NA) | 退化 (NA) | 退化 (NA) |
| Paris (201.9 m) | 入口 25-m 占有率 ≥50% | 2.5% | 退化 (NA) | 退化 (NA) | 退化 (NA) | 退化 (NA) |

#### (c) 新增连续 110-min 双侧完整 Mondrian ACI 班次（`1,152` 班次 / `5,760` 重叠阻塞，`c1_live_r2`）

| 分层（端点，基线阳性率） | 策略 | 警报 `{1}` | 实际执行（探测数） | 边际/阳/阴覆盖 % | 空集 % | 班次 Δveh-h [95% CI] | 班次 Δ% | 轨迹胜率 |
| :--- | :--- | ---: | ---: | :--- | ---: | :--- | ---: | ---: |
| SLC 0% (≤25 m, 82.9%) | Always meter | 5.0% | 100.0% (0) | 72.9 / 67.3 / 100.0 | 0.0% | -740.13 [-1181.04, -318.97] | -43.83% | 5/6 |
| SLC 0% (≤25 m, 82.9%) | Prior-cal. prob. | 7.5% | 7.5% (0) | 72.1 / 66.8 / 97.6 | 0.0% | -70.31 [-141.99, -14.26] | -4.16% | 5/6 |
| SLC 0% (≤25 m, 82.9%) | 2-sided ACI (cens.) | 11.2% | 11.2% (0) | 74.6 / 70.3 / 95.1 | 0.0% | -44.51 [-265.29, +189.61] | -2.64% | 4/6 |
| SLC 0% (≤25 m, 82.9%) | 2-sided ACI + IPW 15% | 11.2% | 9.2% (5) | 74.2 / 69.3 / 97.6 | 0.0% | -21.50 [-238.12, +212.60] | -1.27% | 3/6 |
| SLC 0% (≤25 m, 82.9%) | Label oracle | 5.8% | 82.9% (0) | 71.2 / 66.3 / 95.1 | 0.0% | -702.66 [-1151.31, -257.81] | -41.62% | 5/6 |
| SLC 20% (≤25 m, 74.6%) | Always meter | 13.3% | 100.0% (0) | 79.6 / 74.3 / 95.1 | 0.0% | -605.16 [-1182.82, -37.72] | -31.23% | 6/6 |
| SLC 20% (≤25 m, 74.6%) | Prior-cal. prob. | 12.5% | 12.5% (0) | 75.4 / 67.6 / 98.4 | 0.0% | -226.67 [-494.46, -19.81] | -11.70% | 5/6 |
| SLC 20% (≤25 m, 74.6%) | 2-sided ACI (cens.) | 17.1% | 17.1% (0) | 77.5 / 71.0 / 96.7 | 0.0% | -158.80 [-461.58, +118.51] | -8.19% | 5/6 |
| SLC 20% (≤25 m, 74.6%) | 2-sided ACI + IPW 15% | 17.5% | 15.4% (5) | 77.1 / 70.4 / 96.7 | 0.0% | -143.72 [-445.76, +131.41] | -7.42% | 4/6 |
| SLC 20% (≤25 m, 74.6%) | Label oracle | 13.3% | 74.6% (0) | 80.8 / 74.9 / 98.4 | 0.0% | -536.55 [-1090.17, +8.91] | -27.69% | 6/6 |
| BCN-1875 0% (≤25 m, 100.0%) | Always meter | 87.5% | 100.0% (0) | 95.4 / 95.4 / NA | 0.0% | -153.50 [-173.18, -132.17] | -18.79% | 6/6 |
| BCN-1875 0% (≤25 m, 100.0%) | Prior-cal. prob. | 88.3% | 88.3% (0) | 97.1 / 97.1 / NA | 0.0% | -146.75 [-167.24, -125.01] | -17.96% | 6/6 |
| BCN-1875 0% (≤25 m, 100.0%) | 2-sided ACI (cens.) | 88.3% | 88.3% (0) | 97.1 / 97.1 / NA | 0.0% | -146.75 [-167.24, -125.01] | -17.96% | 6/6 |
| BCN-1875 0% (≤25 m, 100.0%) | 2-sided ACI + IPW 15% | 88.8% | 77.5% (27) | 97.5 / 97.5 / NA | 0.0% | -133.64 [-155.05, -111.69] | -16.35% | 6/6 |
| BCN-1875 0% (≤25 m, 100.0%) | Label oracle | 87.5% | 100.0% (0) | 95.4 / 95.4 / NA | 0.0% | -153.50 [-173.18, -132.17] | -18.79% | 6/6 |
| Paris 0% (ρ≥0.45, 82.5%) | Always meter | 79.6% | 100.0% (0) | 85.8 / 95.5 / 40.5 | 0.0% | +22.92 [-10.38, +57.55] | +2.30% | 1/6 |
| Paris 0% (ρ≥0.45, 82.5%) | Prior-cal. prob. | 76.7% | 76.7% (0) | 82.5 / 91.4 / 40.5 | 0.0% | +45.03 [+5.47, +85.47] | +4.52% | 1/6 |
| Paris 0% (ρ≥0.45, 82.5%) | 2-sided ACI (cens.) | 76.7% | 76.7% (0) | 84.2 / 93.4 / 40.5 | 0.0% | +45.03 [+5.47, +85.47] | +4.52% | 1/6 |
| Paris 0% (ρ≥0.45, 82.5%) | 2-sided ACI + IPW 15% | 68.8% | 56.2% (30) | 84.2 / 92.9 / 42.9 | 0.0% | +39.37 [+4.95, +76.34] | +3.95% | 1/6 |
| Paris 0% (ρ≥0.45, 82.5%) | Label oracle | 76.7% | 82.5% (0) | 85.0 / 93.4 / 45.2 | 0.0% | +34.50 [+4.21, +67.31] | +3.46% | 1/6 |

#### (d) NGSIM Peachtree 可证混合赋值界 & 40 城 OSM 拓扑对比

- **NGSIM Peachtree（542 重叠车长歧义）**：全局 `min` (`n=147`): `26` / `16` / `44.72 m`；全局 `tie-break` (`n=148`): `27` / `18` / `44.72 m`；全局 `max` (`n=148`): `27` / `18` / `43.86 m`；**可证混合赋值界**：共同集 `n=147` → **`[26, 26]` (≥5 m)、`[16, 17]` (≥10 m)、max ≤ `44.72 m`**；并集 `n=148` → **`[26, 27]` (≥5 m)、`[16, 18]` (≥10 m)**。
- **40 城 OSM（`4×4 km` `cos(lat)`，剔除 `*_link`，`40–1,500 m` 截断）**：端点裁剪操作 **`2,398`** 次 = 唯一动脉段 **`2,393`** 条；25-m 聚类额外分量：**`911`**（40-m 路径适配）vs **`5,941`**（精确 Boeing 2025 诱导子图 WCC）；有向直行信号链 $L_{\mathrm{sig,thru}}$：**`40/40` 城、`11,758` 链、城中位 `164.8 m`、汇总中位 `137.0 m`、分箱 `[12, 23, 5]`**。

---

## 三、代码、形式化定理、单测与文献改动明细（逐文件溯源）

### 3.1 Lean 4 形式化升级（`20 → 22` 定理，0 警告 / 0 `sorry` / 0 自定义公理）
- 修改 [`formal_proofs/CascadeWaveTheorems.lean`](../../formal_proofs/CascadeWaveTheorems.lean)（`+67` 行）：
  - 第 21 条 `theorem_2d_closed_blockage_demand_scaled_monotone_decreasing`（闭环 `R11`）：证明 $q_{\mathrm{res}}=0, q_{\mathrm{in}}=a\gamma q_{\mathrm{cap}}$ 下 $s/\bar{w}_{\mathrm{sec}}(\gamma)$ 随有效绿信比 $\gamma$ 严格递减。
  - 第 22 条 `theorem_6a_trigger_conditional_net_benefit`（闭环 `R07`）：证明 $n_A(B_A - B_{\mathrm{naive}}) = n_1(G_A - G_{\mathrm{all}}) - n_0(C_A - C_{\mathrm{all}})$ 精确选择差恒等式。

### 3.2 契约回归单测升级（`12 → 22` 项，`pytest` `22 passed in 1.00s`）
- 保留 [`tests/test_v10_scientific_contracts.py`](../../tests/test_v10_scientific_contracts.py)（`12/12` 通过），新增 [`tests/test_v11_scientific_contracts.py`](../../tests/test_v11_scientific_contracts.py)（`10/10` 通过，`230` 行）：
  1. `test_01_ngsim_provable_mixed_assignment_bound`（回归 Astra 混合车长反例）
  2. `test_02_osm_directed_signal_spacing_t_junction`（回归 Astra 200-m 信号-无信号 T 口夹具）
  3. `test_03_boeing_induced_wcc_vs_path40_distinction`
  4. `test_04_two_sided_mondrian_excludes_empty_set`（强制断言空集绝不触发动作）
  5. `test_05_trigger_conditional_net_benefit_selection_gap`（回归 $B_A$ 符号反转）
  6. `test_06_closed_blockage_secant_ratio_monotone_decreasing`
  7. `test_07_no_silent_dict_overwrite_audit`
  8. `test_08_holm_bonferroni_and_simultaneous_max_t`
  9. `test_09_ipw_delayed_feedback_respects_t_avail`（回归 4 事件延迟反馈夹具）
  10. **`test_10_conformal_quantile_alpha_direction`**（永久防回归：捕获 `conformal_quantile(scores, alpha_t)` 传错 `1 - alpha_t`）

### 3.3 既有脚本最小修改与 11 个全新 `v11` 脚本清单
- **既有脚本唯一改动**：[`scripts/remote/v10_closure/run_v10_ngsim_ambiguity_audit.py`](../../scripts/remote/v10_closure/run_v10_ngsim_ambiguity_audit.py)（`+10 / −4` 行），仅增加向后兼容可选参数 `return_cycles: bool = False`，不改变 `v10` 默认行为。

| 脚本路径 | 行数 | 字节数 | SHA-256 前缀 | 职责 |
| :--- | ---: | ---: | :--- | :--- |
| `scripts/remote/v11_closure/launch_v11_pipeline.py` | 294 | 15,425 | `9239b8ff47b086a4` | 远端 `v11` 作业清单生成与 `scheduleurm` 派发 |
| `scripts/remote/v11_closure/run_v11_b1_identity_and_stats_audit.py` | 720 | 37,010 | `ed2d4d3b5c7c54d6` | 既有 213 分片 1-to-1 拒重审计 + 四象限 `PPV*` + $B_A$ + 同时 CI + BCN 分层 |
| `scripts/remote/v11_closure/run_v11_c1_unified_and_live_worker.py` | 1,124 | 62,844 | `6d3764901b2e9cff` | 统一物理端点 4 传感层级（720 次）+ 连续双侧 Mondrian 15% IPW 班次（1,152 次） |
| `scripts/remote/v11_closure/run_v11_c2_bcn_single_factor_worker.py` | 474 | 24,510 | `b391b750f18bf781` | 巴塞罗那受控单因素 2×2 需求×协议析因（800 次） |
| `scripts/remote/v11_closure/run_v11_c3_ngsim_and_40city_closure.py` | 421 | 19,939 | `1f94ded7997dafe4` | NGSIM 单调混合界 + 40 城有向信号链 & Boeing WCC 审计 |
| `scripts/paper_v11/build_v11_bibliography_and_archive.py` | 200 | 9,742 | `94220de84aea7a01` | 55 篇文献库构建、顺排重编号与内部阅读层级档案导出 |
| `scripts/paper_v11/generate_nature_v11_figures.py` | 1,224 | 84,260 | `424fc3880f5cc562` | 6 幅 *Nature Cities* 主图 + 100% Source Data CSV + 81 系列清单生成 |
| `scripts/paper_v11/build_manuscript_v11.py` | 308 | 55,837 | `c1f503676acb4fb7` | 主文 `manuscript_v11_nature_cities.md` 数据驱动生成与字数核验 |
| `scripts/paper_v11/build_si_v11.py` | 465 | 45,593 | `adfc889c016b9d18` | 补充材料 `supplementary_information_v11.md`（Notes 1–8 / Tables S1–S14）生成 |
| `scripts/paper_v11/build_nature_v11_pdfs.py` | 76 | 3,219 | `97c82bcf1bfd08b5` | XeLaTeX 排版编译双 PDF + PyMuPDF 右边界溢出审计 |
| `scripts/paper_v11/verify_v11_scientific_integrity.py` | 315 | 13,336 | `cb8e3e1cb29cab29` | 有界完整性门禁（Lean + pytest + 28 禁用词 + 81 系列 CSV + PDF 溢出） |

---

## 四、开发期真实故障拦截、不利发现与零隐瞒自纠记录（共 11 项）

| # | 阶段 | 捕获的真实问题 / 缺陷 | 影响范围 | 透明处置与永久防回归措施 |
|---:| :--- | :--- | :--- | :--- |
| 1 | 远端 C3 | `t44886` NGSIM 失败（`AttributeError: load_session_vlen_envelope`） | 1 次任务失败 | 在 `run_v10_ngsim_ambiguity_audit.py` 新增 `return_cycles=True`；`t45001` 因 `gpu2` 空闲 3/12 排队取消；`t45027` (`cpu=1`) 10.55 s 成功 |
| 2 | 远端 B1 | `t44888` 初版扫描误报 `r2_1600` 200 重复且 `r3_c1_c3_3100` 为空 | 初版摘要 | 修复 `scenario` 键读取、`results_r3_c1`/`c3` 双目录、`logreg` 键与 `metrics["subgroups"]`；`t45029` 重跑验证 **`8,540/8,540` 唯一键（0 重复）** |
| 3 | **远端 C1b（关键拦截）** | **首批 `t44917..t44961`（`c1_live/`）中 `conformal_quantile(scores, 1-alpha_t)` 误传 `1-alpha_t`（取 10 分位而非 90 分位），且误用 `"main_bypass"`/`"class_delay_vehh"`** | 24 条旧轨迹 | 全部修复，**新增 `test_10_conformal_quantile_alpha_direction` 永久防回归**；旧目录 `c1_live/` **完全隔离排除**，独立目录 `c1_live_r2/` 重跑 **`t45030..t45053`（24/24 DONE）** |
| 4 | 远端调度 | `t45003..t45026, t45028` 遗漏 `--skip-launch-staging` | 25 条排队作业 | 排队期干净取消（`force=False`），补加共享 NFS 参数重提为 `t45029..t45053`（25/25 DONE） |
| 5 | 远端日志 | `n_fb_pending_in_heap` 在成熟时入堆导致计数为 0，而物理时窗 `t_0+1200 > t_0+960` 实际重叠 240 s | 措辞准确性 | 修正正文与 SI 措辞，按物理时窗重叠陈述而不误报堆计数 |
| 6 | 本地出图 | 逐图目检发现 5 处瑕疵：`Fig4a` Paris 标题贴近 BCN、`Fig5a` 橙虚线触碰图例、`Fig5b` 标注遮线、**`Fig5d` Grégoire 键名错致柱形归零**、`Fig6c` 区域口径不统一 | 主图 4/5/6 | 全部修复并重跑，复检 PNG 确认 `Fig5d` 真实非零砖红柱形与零遮挡 |
| 7 | 主文 PDF 目检 | Table 1 末行 `\times` 在 Python 普通 f-string 中被吃成 `<tab>imes`（渲染为 `4imes4`）；正文 `\Psi` 触发 `SyntaxWarning` | `ms_p01.png` | 改为 `\\times` 与 `\\Psi`，零 `SyntaxWarning`，复检 `ms_p01.png` 清晰显示 `4 × 4 km` |
| 8 | 主文 PDF 目检 | `ms_p08.png` 正文残留 2 处 `` `Always_Meter` `` 代码体 | `ms_p08.png` | 替换为自然领域词 `always-meter` |
| 9 | SI PDF 目检 | **Table S10 `0% Dir. Δveh-h` 与 `20% Dir. Δveh-h` 因键名错全行打印 `+0.00`** | `si_p08.png` | 改读 `row["mean_delta_vehh"]["b0/b20_SA_WH_Dir_Causal"]["mean"]`，恢复 `-6.32 / -7.41 / -19.45 / -13.51` 等精确值 |
| 10 | SI PDF 目检 | Table S2 `k_min/k_max` 显示 `—` 且 `Info-4c` 保留原始键名；Table S6/Note 6/主文 `[26,26]`、`[12,23,5]` 被 LaTeX 误转上标引用 | `si_p02/06/09`, `ms_p02` | 改读 `hgb_auroc_sharp_detail` 补齐 `(11)/(18)…(21)/(8)`；区间改用数学模式 `$[26,26]$` 与 `12 / 23 / 5` |
| 11 | SI PDF 目检 | Table S5 列头与 Table S12 `FullMondrian_IPW_Probe15` 与右列轻度碰撞 | `si_p05/09` | Table S5 缩短列头 `Quad. (++/+−/−+/−−)`；Table S12 改用清晰领域短名，零重叠 |

---

## 五、`8f1f564`（v10.0）vs `1111b6a / a6dd1eb`（v10.1）vs `145d5a1`（v11.0）前后复现量化对比

### 5.1 三代版本核心指标与科学严谨度对比表

| 维度 / 指标 | `8f1f564` (v10.0) | `1111b6a / a6dd1eb` (v10.1) | **`145d5a1` (v11.0)** |
| :--- | :--- | :--- | :--- |
| 主试验 SUMO 运行数（唯一键） | 5,420（未全量拒重） | 8,540（未全量拒重） | **11,212（265 分片全量 `0` 重复）** |
| 总微观碰撞告警披露 | 10（分散记录） | 10（v10.1 新增 0） | **10 显式总账（`6+4`，新 2,672 全为 `0`）** |
| Lean 4 机器核验定理 | 19 条 | 20 条（+`5e` IPW） | **22 条（+`2d` 单调修正 + `6a` $B_A$，Table S1 逐条列未证）** |
| 契约回归单测 | 10/10 | 12/12 | **22/22（含 `test_10_conformal_quantile_alpha_direction`）** |
| 跨城预测端点 | 仅 SLC `0.65` | 城市特定 `0.65 / 0.45 / 0.9737` | 保留城市特定（标明 p70 探索性）+ **新增 720 次统一物理 ≤25 m（含 Paris 100% 退化）** |
| 传感层级比较 | 仅全街区 + 车道 | 仅全街区 + 车道 | **4 传感层级（6-m 线圈 vs 全街区，SLC 5-s `0.8107 vs 0.8438`）** |
| 巴塞罗那需求 vs 协议 | 仅合成 `1,350` | 跨协议 `1,874.9`（混杂） | **800 次受控单因素 2×2 析因（纯需求 + 纯协议精确拆分）** |
| 巴塞罗那 2–4 车道分层 | 无 | 仅混合池 `-6.39% / -2.92%` | **`2L -10.24%`, `3L -8.75%`, `4L -2.88%` 跨零** |
| 连续班次在线控制 | 单侧 40 班次（720） | 单侧 40 班次（720） | **1,152 班次真双侧完整 Mondrian + 实时 15% IPW（0% 空集）** |
| `PPV*` 与收益框架 | 有效象限 CI，漏 `80.34%` | 有效象限 CI，主文漏 `80.34%` | **40 格四象限 + 全文披露 `80.34%` + 精确 $B_A$（暴露 `-29.54 vs +5.31` 反转）** |
| 分方向公平性推断 | 边际 95% CI | 边际 95% CI | **边际 + 同时 max-\|t\| 95% CI + Holm–Bonferroni P** |
| NGSIM Peachtree 歧义 | 3 全局情景 | 3 全局情景（误称包络） | 3 全局情景 + **可证混合赋值单调界 `[26,26]/[16,17]` & `[26,27]/[16,18]`** |
| 40 城 OSM 信号间距 | 39/40 无分岔（称“911 高架”） | 39/40 无分岔 | **40/40 有向直行 $L_{\mathrm{sig,thru}}$ + `2,393` 唯一段 + `911 vs 5,941` WCC** |
| Source Data 对齐 | 文件大小检查 | 文件大小检查（5f 漏 Grégoire） | **`plotted_series_manifest.json` 81/81 系列 1-to-1 自动断言** |
| 主文体例与文献 | 13 页 / 3,246 词 / 54 篇 | 14 页 / 3,412 词 / 54 篇 | **15 页 / 3,489 词（≤3,500）/ 55 篇（+`horvitz1952`, 修 `wang2024_nc`）/ 0 术语** |
| 补充材料 | 9 页 / Notes 1–7 | 11 页 / Notes 1–7 | **11 页 / Notes 1–8 / Tables S1–S14 / 0 右溢** |

### 5.2 离线确定性前后复现核验记录（2026-12-06 本地实测）
- **重跑 `build_manuscript_v11.py`**：重建前后 `paper/manuscript_v11_nature_cities.md` SHA-256 **逐字节一致**（`70aebc32433e01d8...` == `70aebc32433e01d8...`）；内部文献档案 `v11_bibliography_verification_archive.md` **逐字节一致**（`9183639b35a75e76...`）。
- **重跑 `build_si_v11.py`**：重建前后 `paper/supplementary_information_v11.md` SHA-256 **逐字节一致**（`5d07ea5f10cf14c7...` == `5d07ea5f10cf14c7...`）。
- **重跑 `pytest`**：`tests/test_v10_scientific_contracts.py` + `tests/test_v11_scientific_contracts.py` → **`22 passed in 1.00s`（退出码 `0`）**。
- **重跑 `verify_v11_scientific_integrity.py`**：Lean 4 + pytest + 格式 + 28 禁用词 + 证据 JSON + 81 系列 CSV + PDF 溢出 → **`TOTAL_ERRORS=0`（退出码 `0`）**。
- **完整机读回执**：[`v11_reproduction_verification_receipt.json`](../../artifacts/remote_evidence/v11_closure_20261206/manifests/v11_reproduction_verification_receipt.json)。

### 5.3 与三篇已发表 *Nature Cities* 论文的诚实四维对标（沿用 Astra §8.2 标尺，分辨率 `±0.5`）

> **声明**：下表沿用 GPT-6 Astra 报告 §8.2 同一 10 分制标尺（分辨率 `±0.5`）；`v11.0` 分为内部自估，**不是编辑部录用概率，也不替代新一轮独立外部审阅**。

| 论文 | 重要性与深度 | 创新性 | 可读性与叙事 | 期刊匹配度 | 均分（参考序） | 核心优势 / 差距说明 |
| :--- | ---: | ---: | ---: | ---: | :--- | :--- |
| **Arora et al. (2026)** | 9.0 | 8.5 | 8.5 | 9.5 | **8.88** (1) | 10 城真实导航 switchback 现场干预，端到端真实因果链 |
| **Wang, Saiz & Li (2024)** | 8.5 | 8.5 | 8.5 | 9.0 | **8.63** (2) | 全球地形碎片化—密度—交通—增长统一实证框架 |
| **Fang et al. (2026)** | 8.5 | 8.0 | 8.0 | 9.0 | **8.38** (3) | 306 城洪水风险 × 区域间投入产出级联模型 |
| 本稿 `v10.1`（Astra 独立评） | 7.5 | 7.0 | 7.0 | 7.5 | 7.25 (4) | 30 项错配、选择性概括、内部术语与过强外推 |
| **本稿 `v11.0`（诚实自估）** | **8.0–8.5** | **7.5–8.0** | **8.0–8.5** | **8.0** | **~8.0** (4) | 全部 `R01–R30` 闭环，统一“三重耦合时钟 + $B_A$”主线，新增 2,672 次决定性实验与 0 术语精修；**但仍不能宣称四维领先三篇已发表论文** |

---

## 六、远端 `scheduleurm` 权威作业台账总表（`t44886–t45053`，共 `108` 条纯 Paper 1 `v11` 记录）

完整逐条 JSON 台账见 [`v11_scheduleurm_job_ledger.json`](../../artifacts/remote_evidence/v11_closure_20261206/manifests/v11_scheduleurm_job_ledger.json)（已严格排除同集群其他无关项目作业）。按组与终态角色汇总如下（`55 + 24 + 1 + 1 + 27 = 108`，**0 运行中**）：

| 作业组 | 状态 | 数量 | 任务 ID 范围 | 角色与替代映射说明 |
| :--- | :--- | ---: | :--- | :--- |
| `C3_40city_osm` | `done` | 1 | `t44887` | **规范入库**（`gpu2`，3.39 s） |
| `C3_ngsim` | `done` | 1 | `t45027` | **规范入库**（`gpu2`，10.55 s，取代 `t44886` & `t45001`） |
| `B1_identity_stats` | `done` | 1 | `t45029` | **规范入库**（HPC，取代 `t44888`、`t45002`、`t45028`） |
| `C2_bcn_2x2_factorial` | `done` | 16 | `t44889..t44904` | **规范入库**（HPC，800/800 配对运行） |
| `C1_phys_sensing` | `done` | 12 | `t44905..t44916` | **规范入库**（HPC，720/720 物理端点 & 传感层级运行） |
| `C1_live_mondrian` (`c1_live_r2`) | `done` | 24 | `t45030..t45053` | **规范入库**（HPC 修复后独立目录，1,152 班次 / 5,760 阻塞） |
| `C1_live_mondrian`（旧 `c1_live`） | `done` | 24 | `t44917..t44961` | **已隔离排除**（修复前 `conformal_quantile` 等 3 缺陷，由 `t45030..t45053` 取代） |
| `B1_identity_stats`（初版） | `done` | 1 | `t44888` | **已取代**（由 `t45029` 取代） |
| `C3_ngsim`（初版） | `failed` | 1 | `t44886` | **失败已取代**（`AttributeError`，由 `t45027` 取代） |
| 排队期取消（`C3/B1/C1b`） | `cancelled` | 27 | `t45001..t45026`, `t45028` | **排队期干净取消**（`cpu=4` 阻塞或补加 `--skip-launch-staging`） |
| **合计** | `80 done / 27 cancelled / 1 failed` | **108** | `t44886..t45053` | **其中 `55/55` 规范作业 100% `done`** |

<details>
<summary>展开查看 55 条规范终态入库 `scheduleurm` 作业逐条记录</summary>

| ID | 签名 | 节点 | CPU | 退出码 | 状态 |
| :--- | :--- | :--- | ---: | ---: | :--- |
| `t44887` | `NaturePaper_PINN_ST/v11_c3_osm40_audit` | `gpu2` | — | 0 | `done` |
| `t44889` | `NaturePaper_PINN_ST/v11_c2_d1350_P_old_b0_s1` | `node002` | — | 0 | `done` |
| `t44890` | `NaturePaper_PINN_ST/v11_c2_d1350_P_old_b0_s2` | `node003` | — | 0 | `done` |
| `t44891` | `NaturePaper_PINN_ST/v11_c2_d1350_P_old_b20_s1` | `node002` | — | 0 | `done` |
| `t44892` | `NaturePaper_PINN_ST/v11_c2_d1350_P_old_b20_s2` | `node006` | — | 0 | `done` |
| `t44893` | `NaturePaper_PINN_ST/v11_c2_d1350_P_new_b0_s1` | `node005` | — | 0 | `done` |
| `t44894` | `NaturePaper_PINN_ST/v11_c2_d1350_P_new_b0_s2` | `node006` | — | 0 | `done` |
| `t44895` | `NaturePaper_PINN_ST/v11_c2_d1350_P_new_b20_s1` | `node005` | — | 0 | `done` |
| `t44896` | `NaturePaper_PINN_ST/v11_c2_d1350_P_new_b20_s2` | `node006` | — | 0 | `done` |
| `t44897` | `NaturePaper_PINN_ST/v11_c2_d1875_P_old_b0_s1` | `node005` | — | 0 | `done` |
| `t44898` | `NaturePaper_PINN_ST/v11_c2_d1875_P_old_b0_s2` | `node001` | — | 0 | `done` |
| `t44899` | `NaturePaper_PINN_ST/v11_c2_d1875_P_old_b20_s1` | `node004` | — | 0 | `done` |
| `t44900` | `NaturePaper_PINN_ST/v11_c2_d1875_P_old_b20_s2` | `node001` | — | 0 | `done` |
| `t44901` | `NaturePaper_PINN_ST/v11_c2_d1875_P_new_b0_s1` | `node004` | — | 0 | `done` |
| `t44902` | `NaturePaper_PINN_ST/v11_c2_d1875_P_new_b0_s2` | `node001` | — | 0 | `done` |
| `t44903` | `NaturePaper_PINN_ST/v11_c2_d1875_P_new_b20_s1` | `node007` | — | 0 | `done` |
| `t44904` | `NaturePaper_PINN_ST/v11_c2_d1875_P_new_b20_s2` | `node006` | — | 0 | `done` |
| `t44905` | `NaturePaper_PINN_ST/v11_c1p_slc_001_060` | `node003` | — | 0 | `done` |
| `t44906` | `NaturePaper_PINN_ST/v11_c1p_slc_061_120` | `node005` | — | 0 | `done` |
| `t44907` | `NaturePaper_PINN_ST/v11_c1p_slc_121_180` | `node002` | — | 0 | `done` |
| `t44908` | `NaturePaper_PINN_ST/v11_c1p_slc_181_240` | `node004` | — | 0 | `done` |
| `t44909` | `NaturePaper_PINN_ST/v11_c1p_paris_001_060` | `node001` | — | 0 | `done` |
| `t44910` | `NaturePaper_PINN_ST/v11_c1p_paris_061_120` | `node006` | — | 0 | `done` |
| `t44911` | `NaturePaper_PINN_ST/v11_c1p_paris_121_180` | `node003` | — | 0 | `done` |
| `t44912` | `NaturePaper_PINN_ST/v11_c1p_paris_181_240` | `node005` | — | 0 | `done` |
| `t44913` | `NaturePaper_PINN_ST/v11_c1p_bcn_001_060` | `node002` | — | 0 | `done` |
| `t44914` | `NaturePaper_PINN_ST/v11_c1p_bcn_061_120` | `node004` | — | 0 | `done` |
| `t44915` | `NaturePaper_PINN_ST/v11_c1p_bcn_121_180` | `node001` | — | 0 | `done` |
| `t44916` | `NaturePaper_PINN_ST/v11_c1p_bcn_181_240` | `node006` | — | 0 | `done` |
| `t45027` | `v11_c3_ngsim_r3` | `gpu2` | — | 0 | `done` |
| `t45029` | `v11_b1_stats_r4` | `node007` | — | 0 | `done` |
| `t45030` | `v11_c1l_r2_slc_b0_t1_nfs` | `node002` | — | 0 | `done` |
| `t45031` | `v11_c1l_r2_slc_b0_t2_nfs` | `node003` | — | 0 | `done` |
| `t45032` | `v11_c1l_r2_slc_b0_t3_nfs` | `node002` | — | 0 | `done` |
| `t45033` | `v11_c1l_r2_slc_b0_t4_nfs` | `node007` | — | 0 | `done` |
| `t45034` | `v11_c1l_r2_slc_b0_t5_nfs` | `node003` | — | 0 | `done` |
| `t45035` | `v11_c1l_r2_slc_b0_t6_nfs` | `node002` | — | 0 | `done` |
| `t45036` | `v11_c1l_r2_slc_b20_t1_nfs` | `node003` | — | 0 | `done` |
| `t45037` | `v11_c1l_r2_slc_b20_t2_nfs` | `node002` | — | 0 | `done` |
| `t45038` | `v11_c1l_r2_slc_b20_t3_nfs` | `node003` | — | 0 | `done` |
| `t45039` | `v11_c1l_r2_slc_b20_t4_nfs` | `node002` | — | 0 | `done` |
| `t45040` | `v11_c1l_r2_slc_b20_t5_nfs` | `node007` | — | 0 | `done` |
| `t45041` | `v11_c1l_r2_slc_b20_t6_nfs` | `node003` | — | 0 | `done` |
| `t45042` | `v11_c1l_r2_bcn1875_b0_t1_nfs` | `node002` | — | 0 | `done` |
| `t45043` | `v11_c1l_r2_bcn1875_b0_t2_nfs` | `node003` | — | 0 | `done` |
| `t45044` | `v11_c1l_r2_bcn1875_b0_t3_nfs` | `node002` | — | 0 | `done` |
| `t45045` | `v11_c1l_r2_bcn1875_b0_t4_nfs` | `node001` | — | 0 | `done` |
| `t45046` | `v11_c1l_r2_bcn1875_b0_t5_nfs` | `node001` | — | 0 | `done` |
| `t45047` | `v11_c1l_r2_bcn1875_b0_t6_nfs` | `node001` | — | 0 | `done` |
| `t45048` | `v11_c1l_r2_paris_b0_t1_nfs` | `node001` | — | 0 | `done` |
| `t45049` | `v11_c1l_r2_paris_b0_t2_nfs` | `node001` | — | 0 | `done` |
| `t45050` | `v11_c1l_r2_paris_b0_t3_nfs` | `node001` | — | 0 | `done` |
| `t45051` | `v11_c1l_r2_paris_b0_t4_nfs` | `node003` | — | 0 | `done` |
| `t45052` | `v11_c1l_r2_paris_b0_t5_nfs` | `node002` | — | 0 | `done` |
| `t45053` | `v11_c1l_r2_paris_b0_t6_nfs` | `node001` | — | 0 | `done` |

</details>

---

## 七、诚实保留的剩余科学边界（直面同行评议）

1. **无真实市政信号现场 switchback 试验**：闭环控制结论来自 3 座真实 OSM 走廊的 SUMO 微观仿真（`11,212` 主试验）与外生 `0%/20%` 旁路设定，未开展真实路口控制器现场部署，亦未接入动态交通分配均衡、行人/公交/应急优先约束或集中式 MPC/RL。
2. **跨城实证尺度差异**：大规模跨街区清障后到达证据来自加州 5-min 高速公路档案；城市干道档案覆盖亚街区增长（NGSIM）、先行检测器滞后（UDOT）、尚未在亚小时尺度解耦的 Paris 1-h 窄阴影反转（`-8.72 pp, P=0.0192`）与小样本干净 Austin 配对（`N=50, P=1.0`）。
3. **BCN 核心需求为日均转换情景**：`1,874.9 veh/h` 来自官方 2024 年 12 月 2 车道工作日站点均值 `26,784.5 × K=0.070` 映射至 4 车道模拟走廊，非同日逐小时事故实测流量。
4. **IPW 理论边界与滞留漂移**：Lean 4 `theorem_5e` 仅证明裁剪前单步无偏期望，不保证有限样本裁剪轨迹覆盖；连续重叠班次在 `n_0=17` 时显著过保守、在 Paris 滞留漂移下负覆盖跌至 `40.5% / 42.9%`、在饱和 BCN 付出 `1.61 pp` 真实物理探测代价。
5. **40 城 OSM 为静态间距审计**：不代表 40 城微观仿真，也不直接支撑减碳、公交或资本投资回报结论。
6. **文献全文终审边界**：55 条文献中部分条目当前仅核验官方元数据/摘要（逐条阅读层级见内部非投稿档案 [`v11_bibliography_verification_archive.md`](v11_bibliography_verification_archive.md)），投稿前仍建议对剩余非全文条目完成最终逐句核查。

---

## 八、保障全内容可复现的完整依赖清单、SHA-256 指纹与一键复现命令

### 8.1 分层复现边界声明（响应 `R18`）
- **Level A — 100% 本地离线重建图稿与门禁验收**：仅凭本地 Git 追踪文件即可离线重跑 Lean 4（22 定理）、`pytest`（22 单测）、6 幅主图 + 81 系列 Source Data CSV、主文 & SI Markdown/TeX/PDF 编译与 `verify_v11_scientific_integrity.py`。
- **Level B — 从归档原件重算统计摘要**：大型原始交通数据（NGSIM 原始轨迹、UDOT May 2018 日志、CA 5 月 TraffiDent 档案、265 个 SUMO 分片 `.jsonl` 与 `summary.xml`）保存在远端 HPC / `gpu2` 工作目录，按项目规则只拉取紧凑摘要 JSON。
- **Level C — 从冻结环境重跑全部 SUMO 交通试验**：可通过 `scripts/remote/v11_closure/*.py` 与 `scripts/remote/v10_closure/*.py` 经 `scheduleurm` 在相同 SUMO 版本与固定随机种子区间复跑。

### 8.2 核心交付物、审稿记录与 `v11` 证据 JSON 指纹表（全部已入本地 Git）

| 文件路径 | 字节数 | SHA-256 前缀 |
| :--- | ---: | :--- |
| `paper/manuscript_v11_nature_cities.md` | 52,372 | `70aebc32433e01d8` |
| `paper/manuscript_v11_nature_cities.tex` | 59,711 | `fa10f3ff5767483b` |
| `paper/manuscript_v11_nature_cities.pdf` | 806,970 | `c6e41479a94fbb5d` |
| `paper/supplementary_information_v11.md` | 45,551 | `5d07ea5f10cf14c7` |
| `paper/supplementary_information_v11.tex` | 56,727 | `855ffbbb84f499e7` |
| `paper/supplementary_information_v11.pdf` | 207,981 | `33b3ae78f932e925` |
| `paper/v11_verified_bibliography.json` | 28,798 | `4ecf76611484c70e` |
| `docs/audits/v11_bibliography_verification_archive.md` | 11,086 | `9183639b35a75e76` |
| `docs/first_paper_v11_unified_clock_scientific_revision_plan_2026-12-06.md` | 9,235 | `9e23bca44bb563b0` |
| `docs/audits/paper1_v10_1_independent_review_and_revision_plan_20261206.md` | 57,600 | `a4e83fa9336e0412` |
| `output/pdf/paper1_v10_1_independent_review_and_revision_plan_20261206.pdf` | 550,403 | `13b97807b6b0b8be` |
| `formal_proofs/CascadeWaveTheorems.lean` | 33,848 | `71565d702e862009` |
| `tests/test_v10_scientific_contracts.py` | 13,975 | `c618a76b63455c3d` |
| `tests/test_v11_scientific_contracts.py` | 11,897 | `45be7ada67333275` |
| `evidence_ledger/claim_evidence_ledger.yaml` | 13,287 | `cb277ca1669fe795` |
| `artifacts/remote_evidence/v11_closure_20261206/v11_b1_identity_and_stats_closure.json` | 137,670 | `0205591705e611f2` |
| `artifacts/remote_evidence/v11_closure_20261206/v11_c1_model_bundles.json` | 27,362 | `0a98e447cba2e0e9` |
| `artifacts/remote_evidence/v11_closure_20261206/v11_c1_unified_endpoint_and_live_mondrian.json` | 163,317 | `8f701fb5a0277910` |
| `artifacts/remote_evidence/v11_closure_20261206/v11_c2_bcn_single_factor_demand.json` | 22,168 | `b145183c023310d4` |
| `artifacts/remote_evidence/v11_closure_20261206/v11_c3_40city_topology_audit.json` | 22,519 | `3fa686cacd8844cc` |
| `artifacts/remote_evidence/v11_closure_20261206/v11_c3_ngsim_conservative_bounds.json` | 1,349 | `3cc3f9d6bbd793f7` |
| `artifacts/remote_evidence/v11_closure_20261206/manifests/v11_scheduleurm_job_ledger.json` | 40,998 | `5973033c81aa66a2` |
| `artifacts/remote_evidence/v11_closure_20261206/manifests/v11_wave1_submitted.json` | 3,249 | `934f09d611382322` |
| `artifacts/remote_evidence/v11_closure_20261206/manifests/v11_wave2_submitted.json` | 3,674 | `8a9ccb1550fec319` |
| `artifacts/remote_evidence/v11_closure_20261206/manifests/v11_wave2_r2_submitted.json` | 4,112 | `a069058bd0f1eaab` |
| `artifacts/remote_evidence/v11_closure_20261206/manifests/global_osm_40city_snapshot_sha256.json` | 6,662 | `467e0a79d4b657df` |
| `artifacts/remote_evidence/v11_closure_20261206/manifests/v11_reproduction_verification_receipt.json` | 2,088 | `e4244733b0f09abe` |

### 8.3 Source Data CSV（`81/81` 绘图系列）与 6 幅主图指纹表（全部已入本地 Git）

| 文件路径 | 行数（不含表头） | 字节数 | SHA-256 前缀 |
| :--- | ---: | ---: | :--- |
| `paper/source_data_v11/plotted_series_manifest.json` | 338 | 6,292 | `1fe6d49ff513496e` |
| `paper/source_data_v11/Source_Data_Dictionary.csv` | 12 | 2,619 | `b2199fc6d3caab94` |
| `paper/source_data_v11/Source_Data_Fig1.csv` | 313 | 20,917 | `e5f0ce0963022743` |
| `paper/source_data_v11/Source_Data_Fig2.csv` | 51 | 4,127 | `a8d5ef733ec65896` |
| `paper/source_data_v11/Source_Data_Fig3.csv` | 81 | 5,964 | `eed5f3dac39654ae` |
| `paper/source_data_v11/Source_Data_Fig4.csv` | 226 | 15,638 | `96d6a47e24ce5048` |
| `paper/source_data_v11/Source_Data_Fig5.csv` | 305 | 29,531 | `5d3b13db89f122ae` |
| `paper/source_data_v11/Source_Data_Fig6.csv` | 78 | 7,829 | `4907d0531475e2e9` |
| `paper/figures_v11/Fig1.pdf` | — | 79,999 | `61b78e54e6c4df95` |
| `paper/figures_v11/Fig1.png` | — | 326,599 | `d1804cfc425ebf6e` |
| `paper/figures_v11/Fig2.pdf` | — | 74,064 | `2ef8fa4bf4c08372` |
| `paper/figures_v11/Fig2.png` | — | 248,957 | `d79fc82eef794317` |
| `paper/figures_v11/Fig3.pdf` | — | 85,722 | `8a2f25c91980bb24` |
| `paper/figures_v11/Fig3.png` | — | 375,397 | `b2a7c9d37a3cbed8` |
| `paper/figures_v11/Fig4.pdf` | — | 143,363 | `b495bc4aacb49a3f` |
| `paper/figures_v11/Fig4.png` | — | 417,773 | `56a0a8329ad026dc` |
| `paper/figures_v11/Fig5.pdf` | — | 75,789 | `f91542d36d243148` |
| `paper/figures_v11/Fig5.png` | — | 348,594 | `09bc2485da5ecfc7` |
| `paper/figures_v11/Fig6.pdf` | — | 145,080 | `6ebe2217ac620e7b` |
| `paper/figures_v11/Fig6.png` | — | 390,966 | `5153f250a0526f2b` |

### 8.4 跨版本复用的已追踪依赖（全部核验 `tracked=True, dirty=False`）
- **跨版本 Python 辅助模块（11/11 已追踪且洁净）**：`scripts/paper_v9/build_nature_v9_pdfs.py`、`scripts/paper_v8/generate_nature_v8_figures.py`、`scripts/remote/v8_audit/{run_v8_r3_faithful_sumo_worker.py, run_v8_r1b_ngsim_session_lane0_and_loop.py}`、`scripts/remote/v10_closure/{run_v10_r2_movement_and_ppv_worker.py, run_v10_r3_same_clock_worker.py, run_v10_r3_fit_and_aci.py, run_v10_1_holdout_probing_ipw.py, run_v10_40city_boeing_topology.py, run_v10_ngsim_ambiguity_audit.py}`、`paper/v10_verified_bibliography.json`。
- **上游 `v8`/`v10` 证据 JSON（全部已追踪）**：`artifacts/remote_evidence/v8_audit_20261205/`、`artifacts/remote_evidence/v10_closure_20261205/`（含 `v10_1_slc_holdout_probing_ipw_summary.json`，`86,856 B`，`sha256:2fb3f166241f00d2...`）。
- **本地离线地理与官方计数数据（全部已追踪）**：`artifacts/local_data/global_osm_v9/ne_110m_land.geojson`（`138,160 B`，`9e0729ee253ca7d7`）、`artifacts/local_data/real_osm_v4/`（三城真实 `.osm` & `.net.xml` 路网）、`artifacts/local_data/barcelona_aforaments_2024/{2024_desc.csv, 2024_val.csv}`。

### 8.5 未入库大文件快照说明
- **40 城原始 Overpass `4×4 km` JSON 缓存**（`artifacts/local_data/global_osm_v9/*_4km.json`，共 **`40`** 个文件，合计 **`59.39 MB`**）：按仓库瘦身规范未提交二进制/大缓存正文，但**已生成逐文件完整 SHA-256 锚定清单** [`global_osm_40city_snapshot_sha256.json`](../../artifacts/remote_evidence/v11_closure_20261206/manifests/global_osm_40city_snapshot_sha256.json)（`6,662 B`，纳入本次 Git 提交），保障快照可精确核验。
- 其余原始大数据集（`austin_v4/`、`ngsim_v6/`、`ngsim_v7_official/` 与远端 SUMO 分片 XML/JSONL）均按同原则保留于本地/远端存储，不污染 Git 历史。

### 8.6 一键离线本地复现与验收命令（PowerShell 5）

```powershell
# 1. 重建 6 幅主图 + 100% Source Data CSV + 81 系列清单
python scripts/paper_v11/generate_nature_v11_figures.py
# 2. 重建主文与补充材料 Markdown（确定性逐字节一致）
if ($LASTEXITCODE -eq 0) { python scripts/paper_v11/build_manuscript_v11.py }
if ($LASTEXITCODE -eq 0) { python scripts/paper_v11/build_si_v11.py }
# 3. XeLaTeX 编译双 PDF + 右边界溢出检查
if ($LASTEXITCODE -eq 0) { python scripts/paper_v11/build_nature_v11_pdfs.py }
# 4. 运行 22 项契约单测 + 有界科学完整性门禁（含 Lean 4 22/22 编译）
if ($LASTEXITCODE -eq 0) { pytest -v tests/test_v10_scientific_contracts.py tests/test_v11_scientific_contracts.py }
if ($LASTEXITCODE -eq 0) { python scripts/paper_v11/verify_v11_scientific_integrity.py }
```
