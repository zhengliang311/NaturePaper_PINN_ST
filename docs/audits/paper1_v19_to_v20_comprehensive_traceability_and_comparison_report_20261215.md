# Paper 1 `0e05bcb`（`v19.0`）→ `v20.0` 完整推进、修改、巴黎重算证据与前后复现对比可追溯报告（2026-12-15 归档）

- **报告生成时间**：`2026-12-15 10:25:00 +0800`
- **审阅基线版本（`v19.0` 本地锚点）**：
  - **`0e05bcb`**（`0e05bcb9a2ba87f899a61bd2cd78c1ca14ea8a30`，`2026-12-14 11:36:09 +0800`，`feat(paper1-v19.0): zero-new-sim substantive pre-submission closure (L01-L12, single-comparator 0/44 flips vs +13.96=+5.74+5.19+3.03, Fig1b-4b & TableS5 four-regime fixes, 1-s green-time mapping & prod controller tests, 50/50 refs incl. Noaeen/Han/Wei, Lean 29/29, pytest 101/101, offline 15/15+7/7+2/2 receipt, TOTAL_ERRORS=0)`）
  - 分支：`codex/v2.2-t1-integrated-v8`（**严格本地 commit，从未执行 `git push`**）
- **触发独立审阅来源**：GPT-6.3 Astra 对 `0e05bcb` 的 20 章独立系统审阅与定向修订方案（Markdown：[`paper1_v19_independent_review_and_revision_plan_20261214.md`](paper1_v19_independent_review_and_revision_plan_20261214.md)，`sha256:9b51a64d06e11e63`，`43,131 B`；20 页 PDF：[`paper1_v19_independent_review_and_revision_plan_20261214.pdf`](../../output/pdf/paper1_v19_independent_review_and_revision_plan_20261214.pdf)，`sha256:2e95f6693181105e`，`692,888 B`；历史四维评分 **`8.5 / 8.0 / 8.0 / 8.0 = 8.13/10`**，总体裁定：“保留研究，实施一次有针对性的实质修订，随后再冲击《Nature Cities》……只有坚持保留巴黎压力控制的正式比较结论时，才需要针对受影响实验进行有限重算。”）
- **本轮执行方案**：[`first_paper_v20_comprehensive_revision_and_paris_fix_plan_2026-12-14.md`](../first_paper_v20_comprehensive_revision_and_paris_fix_plan_2026-12-14.md)（`sha256:f216367b4dde818e`，`10,063 B`，完整闭环 **`M01–M14`**，含唯一事前锁定的 **800 次巴黎 Rue Danton 压力控制有界修正重算**，不扩城、不调参、不跑无差别大规模新仿真）
- **历史保全声明**：经 `git diff --name-only 0e05bcb` 与复跑 [`verify_v19_scientific_integrity.py`](../../scripts/paper_v19/verify_v19_scientific_integrity.py) 核实，全部既有 `v10–v19` 主文、SI、图件、Source Data、脚本与历史方案**零改动原样保留**，`v19.0` 仍保持 **`TOTAL_ERRORS=0`**。
- **有界核验门禁范围声明**：[`verify_v20_scientific_integrity.py`](../../scripts/paper_v20/verify_v20_scientific_integrity.py) 返回 **`TOTAL_ERRORS=0`** 仅代表脚本内置的有界内部技术一致性断言全部通过（Lean 4 `29/29` 零警告/零 `sorry`/零自定义公理、pytest `111/111` [含直接运行三城真实 OSM XML 1-to-1 路径-流向守恒与生产绿时/恢复模块]、格式与字数上限、`50/50` 顺排参考文献、禁用行话与 `v15–v19` 回归正则、`5,532` 项 Source Data 逐点校验、SI PDF Fig. S1 矢量对象 `drawings=484` 与零占位符、无 `figures_v17/v18/v19` 残留路径、双 PDF 零右溢且零稀疏内页），并叠加独立只读盲读审核（subagent `31914064-dec1-49fe-90ce-19f56d938d2d`）完成二轮实证修补；**不等同于外部独立同行评审、50 篇文献逐句全文核验，或真实城市走廊现场控制闭环验证**。

---

## 一、总览与推进动因：`0e05bcb`（`v19.0`）→ `v20.0`

### 1.1 完整本地 Git 演化链（严格本地提交，从未执行 `git push`）

| 提交哈希 | 本地提交时间（+08:00） | 里程碑 | 核心演化摘要 |
| :--- | :--- | :--- | :--- |
| `ee28e29` | `2026-12-05 12:06:32` | v8.0 科学闭环 | 关闭 `F01–F24`、巴塞罗那零调参迁移与 H2→H3 共形耦合 |
| `40b2cf1` / `3c0960c` | `2026-12-05 15:04–17:04` | v9.0 定稿与归档 | 全球 40 城 OSM 形态学图谱 + 1,000 次动态多事件 SUMO |
| `8f1f564` / `1111b6a` / `a6dd1eb` | `2026-12-05–06` | v10.0 / v10.1 | 同钟在线回放、转向级压力基准、IPW 探测与官方 BCN 2024 线圈（`8,540` 次） |
| `145d5a1` / `5ef0e93` | `2026-12-06 21:11–22:05` | v11.0 交付与归档 | `R01–R30` 修订、Lean `22/22`、BCN 2×2 单因素析因（`11,212` 次） |
| `daa9ec9` / `4012f55` / `2b6122d` | `2026-12-07–08` | v12.0 事前锁定与交付 | `V12-C1a/C1b` 连通队列端点与连续 90-min 班次（`13,992` 次主试验） |
| `ff5e27b` / `830e15f` / `a2bcf07` | `2026-12-08 12:09–16:44` | v13.0 精确因果收口 | `t=0` 同前缀重放门禁、三纯世界无混合覆盖与 `5,400 s` Shapley 分解 |
| `e7096e2` / `e2cb2f3` / `22f859d` / `fa8f649` | `2026-12-08–09` | v14.0 同账本精修 | 撤回 92.7% 标签；`V14-C1` 严格同口径 $J(h)$ 分时与空间队列分解；6 主图 + 2 表 |
| `f113386` / `6883caf` / `88b2b35` / `063dc69` | `2026-12-10 10:46–12:02` | v15.0 定点收口 | `V15-C2` 排除巴黎死端 + 路口内链敏感性、9 行 `Table S7b`、精确符号翻转 $P$、Lean `28/28`、`61/61` 单测 |
| `fa2274c` | `2026-12-10 16:58:27` | v16.0 投稿就绪收口 | `H01–H12`、Lean `29/29`、`71/71` 单测、Farey(16) `Table S15`、SI Fig. S1 实嵌、`algorithm2e` S1/S2、独立盲读验收 |
| `15e6a0d` | `2026-12-11 16:09:02` | v17.0 最终口径对齐 | `J01–J10`、NGSIM 双时钟分离、加州变窗 $2\Delta$、撤限流与观测解耦、恢复后保持期、`Huang 2016` 与 `52/52` 文献、`81/81` 单测 |
| `0cf75ee` | `2026-12-13 11:49:09` | v18.0 科学口径对齐 | `K01–K10`、BCN Fig. 4b 七臂分离、加州报警率/PPV/表 1 拆行与精确 `2.91` 楔区比、生产级 20-s 尾随均值检测器、`Heydecker 2004`、`91/91` 单测 |
| **`0e05bcb`** | **`2026-12-14 11:36:09`** | **v19.0 零新仿真修订（本轮基线）** | `L01–L12`、单对照核心发现重构、Fig. 1b/1c/2a/4a 与 Table S5 四象限纠偏、1-s 绿时执行映射与生产直测、`Noaeen/Han/Wei` 与 `50/50` 文献、`101/101` 单测 |
| **本轮 `v20.0` 本地提交** | **`2026-12-15`** | **v20.0 巴黎修正重算与时间×方向机制重构定稿** | 闭环 Astra `v19` 全部 20 章审稿意见（**`M01–M14`**）+ 独立只读盲读 6 项交叉细节修补：修复巴黎 Rue Danton 2 跳交叉口转向漏计并验证三城 1-to-1 路径-流向守恒，经 `scheduleurm` 完成 800 次巴黎有界重算（360 s 压力 8/8 严格为正 `+7.50%–+15.81%`，`Table S4b` 单页并列披露 OLD vs FIXED）；将巴塞罗那单次探测时间×方向交叉分解（主向 `+0.006 -> +5.111` vs 关键横街 `+1.304 -> +2.744`）提升为核心机制并重构 Fig. 6（字号全 $\ge 5.1$ pt）；严格拆分 `0/44` 与 `+13.96`、补齐第 4 类下游横街 `+0.0004` 与全稿统一“前者减后者”符号；修正加州广义拖尾 `1.68–1.98×` / 分列 $\Phi \ge 3$ 事故与对照占比 / 未二次舍入 `2.910`、巴黎四态首击反转 `Table S2b`、完整 SLC 2×2 `Fig. 4e / Table S9`、M61 与 TraCI 碰撞步精确表述；引入 `Haidar-Wehbe et al. (2025)`（`50/50` 顺排）；清零行话与正文路网 ID；`111/111` 单测、`5,532` 项 Source Data、`TOTAL_ERRORS=0` |

### 1.2 推进动因与源码逐行核实（为什么 `v19` 之后必须做这轮有界重算与机制升级？）

GPT-6.3 Astra 对 `0e05bcb`（`v19.0`）的 20 章独立审阅确认：巴塞罗那 `+13.96 [+6.42, +21.49]` 核心结果经独立复算完全成立，且未发现足以认定主观造假的证据；同时指出了 6 类此前自动化门禁未能拦截的**实质科学问题与机制升级机会**，经本仓库源码逐行复现核实后 **100% 属实**：

1. **巴黎压力控制器真实车流分类漏计（最高优先级硬缺陷）**：复现确认在巴黎合并信号（Rue Danton / Boulevard Saint-Germain）处，1 车道横街支路（186.87 m，159.2 veh h$^{-1}$）先经一条 0.45 m 交叉口内部短段再左转并入下游受损主干道（全程同属横街绿相）。原静态配置 `turn_to_aff = 0.0` 且仅检查 1 跳直连，导致 `r_C_Danton` 在相位压力计算中被静默漏计；盐湖城与巴塞罗那无此漏计。若保留巴黎压力基准的正式比较结论，必须彻底修复并重算全部受影响的 800 次巴黎压力运行。
2. **摘要对 `0/44` 与 `+13.96` 存在因果解释跳跃，而时间 × 方向交叉分解未被置顶**：原摘要将固定不干预回放的 `0/44` 翻转直接用作 `+13.96` 策略代价的因果背景，且把最具穿透力的单次探测时间 × 方向机制（观察窗内受损主向近零 `+0.006` 而关键横街即刻受损 `+1.304`，窗后主向才爆发 `+5.111` 叠加横街 `+2.744`）藏在原始 JSON（`v14_c1`）中未出图、未上摘要。
3. **四类精确相加缺第 4 类、`+50.76` 符号混用与 `Table S17b` 双 $P$ 值缺口**：巴塞罗那 `+5.7384 + +5.1894 + +3.0301 = 13.9579`，补齐第 4 类下游横街 `+0.0004` 才精确等于 `13.9583`；正文曾把 `Probe − Always` 误写成 `trailing by -50.76`，与“前者减后者”相悖。
4. **加州、NGSIM、巴黎四态、盐湖城与 M61 的多处精确口径偏差**：
   - 加州广义拖尾由精确月度整数计数（`634/349, 712/373, 736/371, 689/409, 628/321`）计算为 **`1.68–1.98×`**（11 月 **`1.96×`**），原稿由四舍五入百分比再相除得到偏高的 `1.69–1.99×` / `1.97×`；`Fig. 2a` 26 格正对照也存在二次舍入（`2.917` vs 上游精确 **`2.910`**），且 $\Phi \ge 3$ 事故占比（`35.65%` / `23,976`）与对照占比（`34.37%` / `23,112`）未分列。
   - NGSIM Peachtree 全 148 周期虽画全 29 柱，但未明确写明主分布主体为缩退（**`111` 缩退、`2` 持平、`35` 增长，中位数 `-0.84 m`**），Lankershim 统计未导出至 `Source_Data_Fig1.csv`。
   - 巴黎 149 对窄阴影 `-8.72 pp` 缺完整四互斥时态表（`27/21/9/92` vs `9/5/22/113`，不一致对 `7 vs 20`），未点明其为“不同观察窗下的首击反转”。
   - `Fig. 4e` 仅画盐湖城 20% 旁路两臂（`3/6, 5/6`）而未展示完整 2×2（漏 `0%` 两臂 `2/5, 1/5`），盐湖城 0% 定向压力（`+49.53%, -5.30%`）与巴塞罗那 2×2 交互项（`-53.32 / -39.85`）未明确写进正文，M61 曾把“高估节余 33.43”误写作“亏损 33.43”，TraCI 碰撞计数曾泛称为 `collision warnings` 而非 `summed per-second colliding-vehicle steps`（`6 + 4 = 10`）。
5. **Fig. 6 字号拥挤、SI 孤页与工程行话残留**：`v19` Fig. 6 含 `3.85 pt` 极小标注框，SI 第 19 页存在极稀疏续表页，正文/SI/图件仍残留 `same-ledger / unmixed / stored 0.404339 / Unmet. disagr. / Independent increments` 等内部账本词。
6. **独立只读盲读复核（`M14`）二轮拦截**：首版 `v20` 建成后，独立只读盲读子代理（`31914064-dec1-49fe-90ce-19f56d938d2d`）逐数检查拟投稿稿件与源数据，额外揪出 **6 项细节不一致与术语尾项**（主文 Results §6 下游横街 `Holm P = 0.9843` 与 Table S17b `1.0000` 冲突；SLC `Always - Ex-ante` 符号顺序倒置；SI 文档标题仍为旧版 `v19` 标题；Note 3 误把 baseline-scaled $t_{19}$ 区间标成 per-seed ratio；Methods 残留 `joinedS_25183389_367505` / `r_C_Danton`；Table 2 残留 `Wave-hold >0` 及 Table 1 `2,720` 与 Table S20 `2,400` 核对）。全部 6 项立即修补、加入永久自动化拦截正则，并重跑全链路 `TOTAL_ERRORS=0` 与离线确定性复现。

---

## 二、`M01–M14` 逐项推进记录、具体修改、科学依据与核验证据

### 2.01 `M01–M02`：巴黎 Rue Danton 2 跳转向修复、三城 1-to-1 守恒与 800 次有界重算

- **基线 (`v19.0`) 问题**：巴黎 Boulevard Saint-Germain / Rue Danton 合并信号处，1 车道横街支路经 0.45 m 交叉口短段左转进入下游主干道，原代码因仅做 1 跳直连检查且 `turn_to_aff = 0.0`，将该车流完全漏计于压力权重之外。
- **修改依据与科学理由**：压力控制的公平比较要求每一条流经受控横街进口道的车流路径都被**不重不漏（1-to-1）**地归入唯一激活的正通行能力流向；保留漏计代码会动摇巴黎压力对照实验的科学有效性。
- **本轮具体修改**：
  1. 编写 [`scripts/remote/v20_closure/run_v20_paris_danton_fix_worker.py`](../../scripts/remote/v20_closure/run_v20_paris_danton_fix_worker.py) 与 [`launch_v20_paris_fix_pipeline.py`](../../scripts/remote/v20_closure/launch_v20_paris_fix_pipeline.py)，增加合并信号内 2 跳连接解析与 `thru_disabled_all_turn_to_aff=True` 显式转向通道（`c_thru=0.0, c_turn=1.0, turn_to_aff=1.0`），并在真实三城 OSM XML 上执行严格 `verify_three_city_one_to_one_movement_coverage` 断言：**盐湖城 `10/10`、巴黎 `7/7`、巴塞罗那 `8/8`，0 漏计 / 0 重复**。
  2. 通过 `scheduleurm` 在 `gpu1`（Eclipse SUMO 1.25.0，16 分片：`P10` 4 片 × 50 次 = 200 次 360 s 20 种子 + `P10B` 12 片 × 50 次 = 600 次静态 $n=100$，合计 **800 次**）一次性执行完所有受影响的巴黎压力运行；运行过程零调参、零重选种子，远程汇总生成单文件 [`v20_paris_danton_fix_summary.json`](../../artifacts/remote_evidence/v20_closure_20261214/v20_paris_danton_fix_summary.json)（`9,754 B`，`0` 传送、`0` 碰撞步、`0` 信号违例，固定配时基准误差 $\le 4.7 \times 10^{-5}$ 车·时）。
  3. 同步更新主文 Results §4、`Table 2`、`Fig. 4b`、`Source_Data_Fig4.csv` 及单页完整排版的 **Table S4b**（SI 第 11 页），**完整并列披露 OLD（漏计 Danton）与 FIXED（计入 Danton）全部 12 组对比**（含 2 项向下变动 `-3.30 pp / -4.05 pp` 与静态 Grégoire 符号翻转）：修正后巴黎 360 s 全部 **8/8 压力基准严格为正（`+7.50%` 至 `+15.81%`**，95% CI 下界 `+0.86%` 至 `+8.21%`），静态 $n=100$ Grégoire 由 `-0.39% / -0.42%` 转为 **`+1.62% [-0.94, +4.04]%`（0% 旁路，跨零）** 和 **`+3.12% [+0.69, +5.62]%`（20% 旁路，严格为正）**。
- **核验证据**：[`test_v20_scientific_contracts.py`](../../tests/test_v20_scientific_contracts.py) `test_01` 直接对三城真实 `.net.xml` 执行守恒校验，`test_02` 逐项验证 800 次汇总安全门禁、基准误差 $<10^{-3}$ 与 `Table S4b`；独立盲读复核 §(B) 逐数核对 12/12 组全一致。

### 2.02 `M03`：单次探测时间 × 方向交叉分解跃升为全稿核心机制

- **基线 (`v19.0`) 问题**：`v19` 仅在文字与 Fig. 6 汇报总差 `+13.96` 与纯时间汇总（`+1.51` vs `+9.86`），未能把传播延迟、观测截断与分方向代偿用同一组证据贯通。
- **修改依据与科学理由**：既有冻结数据 `v14_c1_same_ledger_time_and_spatial_decomp.json` 已经给出 20 条独立历史下严格同口径的时间 × 方向交叉表，能直接回答管理者最关心的问题——“为什么只看观察窗内会产生受损主向几乎无代价的错觉？”
- **本轮具体修改**：在摘要、导言第 3 段、Results §6、讨论第 1 段、全新重排的 **Fig. 6b 顶部面板**、`Source_Data_Fig6.csv`（`6b_sp_time_class` 8 行）与 **Table S16d**（完整三城 15 行交叉表）全面呈现：观察窗内 $(t_1, t_2]$ 受损主向 **`+0.006 [-0.202, +0.214]`**（$P=0.89$）而关键横街立刻承担 **`+1.304 [+0.698, +1.910]`**（$P=7.25 \times 10^{-5}$）；窗后 $(t_2, 5400]$ 受损主向爆发 **`+5.111 [+2.021, +8.201]`**（$P=0.0020$）并叠加关键横街 **`+2.744 [+0.991, +4.497]`**（$P=0.0046$；上游横街 `+0.200 -> +2.003` 跨零；下游横街 `+0.0004 / +0.0008`；合计 `+1.5105 + +9.8592 = +11.3697`）。
- **核验证据**：`test_v20::test_04` 与独立盲读 §(A5) 逐格核验 MS、CSV、Table S16d 零差。

### 2.03 `M04`：拆分 `0/44` 与 `+13.96`、补齐第 4 类下游横街、全稿统一符号与双 $P$ 值

- **本轮具体修改**：
  1. 摘要、Results §6 与讨论严格拆分“44 次实际探测全为阳性且相对固定不干预 $\pi_0$ 零翻转（`0/44`；`44/208 = 21.15%`；316/320 under $\pi_0$ vs 315/320 under $\pi_{>i}$）”与“探测策略相对删失更新增加 `+13.96 [+6.42, +21.49]` 车·时/班”，杜绝因果跳跃。
  2. 在摘要、Results §6、Fig. 6d、`Source_Data_Fig6.csv` 与 **Table S17b** 完整补齐第 4 类下游横街 **`+0.0004`**（raw $P=1.0000$，Holm $P=1.0000$），使四类精确相加等于 **`13.9583`**（主对照）与 **`50.7609`**（次级对照 `Probe − Always`），并同步全稿“前者减后者”符号（含 SLC 0%/20% 显式标注 `Always − Ex-ante: -8.68 / -180.86`）。
- **核验证据**：`test_v20::test_03` 验证 4 类精确求和与双 $P$ 值，盲读 Catch #1/#2 修补后全稿零符号矛盾。

### 2.04 `M05–M08`：NGSIM、加州、巴黎四态、盐湖城 2×2、巴塞罗那交互、M61 与 TraCI 碰撞步

- **NGSIM (`M05`)**：正文、Fig. 1b 标注框与 SI Note 4 明示 Peachtree 148 周期为 **`111` 缩退、`2` 持平、`35` 增长（中位数 `-0.84 m`）**，并在 `Source_Data_Fig1.csv` 动态导出 `1b_lankershim_summary`（`246, 12, 20, 16, 0`）。
- **加州 (`M06`)**：由精确月度整数计数（`634/349, 712/373, 736/371, 689/409, 628/321`）修正广义拖尾为 **`1.68–1.98×`**（2024-11 **`628/321 = 1.96×`**）；明示 $\Phi \in [3, 100)$ 含 **`23,976`（`35.65%`）** 事故与 **`23,112`（`34.37%`）** 对照（网格总计 `67,228` vs `67,233`）；`Fig. 2a` 全 26 格正对照导出上游未二次舍入比值（如 **`2.910`**），5 格零对照标 `NA_zero_ctrl`。
- **巴黎 149 对四态 (`M06`)**：新增 **Table S2b**（SI Note 2）列出四互斥时态计数（`27/21/9/92` vs `9/5/22/113`，不一致对 `7 vs 20`，精确 McNemar $P=0.0192$，`-8.72 pp`），精确定性为“不同观察窗下的首击反转”。
- **盐湖城 2×2、巴塞罗那 2×2 交互、M61 与 TraCI 碰撞步 (`M07–M08`)**：
  - `Fig. 4e` 与 `Table S9` 展示完整 SLC $2\times 2$ 定向软保持矩阵（`2/5, 1/5, 3/6, 5/6`，含 20% Ref. 旁路 `+0.0369 [-0.1771, +0.2508]` 车·时 / `+1.04%`）；正文补齐 SLC 0% 定向压力（Varaiya `+49.53% [+5.92, +109.66]%`、Grégoire `-5.30% [-36.90, +39.75]%`）。
  - 正文与 `Table S4` 明确写出巴塞罗那需求 × 协议束交互项（Soft hold **`-53.32`** 车·时、Fixed hold **`-39.85`** 车·时）。
  - M61 统一纠正为 `overstated savings by 33.43 veh-h per action`（`+52.30` 预测 vs `+18.86` 实得，总延误仍降 `-6.32` 车·时/事件），永久封禁 `loses 33.43`。
  - 全稿、SI Table S20 与词典将 TraCI 碰撞指标精确表述为 `summed per-second colliding-vehicle steps`（静态单事件合计 `6 + 4 = 10` 车·秒步，非 10 起独立物理撞车），永久封禁 `collision warnings`。
- **核验证据**：`test_v20::test_05..test_09` 全通过，盲读 §(C) 逐数手算复核全一致。

### 2.05 `M09–M14`：50 篇文献（含 `Haidar-Wehbe 2025`）、Fig. 6 重构、行话清零、盲读修补与离线复现

- **50/50 参考文献与标题统一**：在 [`build_v20_bibliography_and_archive.py`](../../scripts/paper_v20/build_v20_bibliography_and_archive.py) 以经 Project Euclid 官方元数据与摘要核验的 **`Haidar-Wehbe, S., Emerson, S. R., Aslett, L. J. M. & Liley, J. (2025)`**（*Ann. Appl. Stat.* **19**(2), 1190–1213, DOI `10.1214/24-AOAS1982`）替换 `geroliminis2008`（维持精确 **`50/50`** 顺排）；主文与 SI 标题统一为 `Delayed traffic costs of learning from unmetered urban queues`（61 字符零标点），主文正文减脂至 **`3,421` 词**（$\le 3,500$）、摘要 **`149` 词**（$\le 150$）。
- **Fig. 6 彻底重构与 SI 版面精修**：[`v20_fig56_panels.py`](../../scripts/paper_v20/v20_fig56_panels.py) 全面重排 Fig. 6（全部字体 $\ge 5.1$ pt，零 3.85 pt 极小标注；6b 顶部为单次探测时间 × 方向交叉条形图，6b 底部为 60-s 累计曲线，6d 为零轴居中双对照四类直配森林图）；Fig. 5 将 `"Unmixed"` 替换为领域术语 `"Single-target"`；SI 通过 `\clearpage` 调整实现 `Table S4b` 单页完整呈现（p. 11）、`Table S5` 单页完整呈现（p. 12），并消除原 p. 22 孤页，总页数收口为饱满 **31 页**（0 右溢、0 稀疏内页）。
- **永久行话拦截与盲读二轮闭环**：彻底清零 `same-ledger / unmixed / stored 0.404339 / Unmet. disagr. / Independent increments / collision warnings / Wave-hold >0` 及正文原始路网 ID（`joinedS_25183389_367505 / r_C_Danton`），独立盲读检出的全部 6 项交叉细节均已修补并复跑 [`verify_v20_scientific_integrity.py`](../../scripts/paper_v20/verify_v20_scientific_integrity.py)（`TOTAL_ERRORS=0`）与 [`run_v20_offline_reproduction_check.py`](../../scripts/paper_v20/run_v20_offline_reproduction_check.py)（`15/15` + `7/7` + `2/2`）。

---

## 三、`v19.0`（`0e05bcb`）vs `v20.0` 全维度前后对比表

| 对比维度 | `v19.0` 基线（`0e05bcb`） | **`v20.0` 终稿（本轮）** | 实质变化与科学依据 |
| :--- | :--- | :--- | :--- |
| 有界修正重算 | `0`（未发现巴黎 Danton 漏计） | **800 次巴黎 Rue Danton 修正重算**（`scheduleurm` 16 片，0 传送/0 碰撞/0 违例，基准误差 $\le 4.7\times 10^{-5}$） | 修复 2 跳交叉口内部短段转向漏计；三城 1-to-1 路径-流向守恒实测通过；修正后巴黎 360 s 8/8 压力基准全为正（`+7.50%–+15.81%`），`Table S4b` 并列披露 OLD vs FIXED |
| 核心机制与叙事主线 | 仅报 `0/44` 翻转与总差 `+13.96`（摘要存在因果跳跃） | **单次探测时间 × 方向交叉分解跃升为核心机制**（主向 `+0.006 -> +5.111` vs 关键横街 `+1.304 -> +2.744`），严格拆分 `0/44` 与 `+13.96` | 贯通传播、信息与干预三界，直接解释为何短窗评估会误导干道决策 |
| 巴塞罗那四类求和与符号 | 仅列 3 类（`+5.74 + +5.19 + +3.03 = 13.9579`）；正文偶现 `-50.76` | **补齐第 4 类下游横街 `+0.0004`（raw/Holm `1.0000`），精确求和 `13.9583`；全稿严格统一“前者减后者”（`+50.76`、`Always − Ex-ante = -8.68 / -180.86`）** | 彻底消除差值符号与四类求和尾差 |
| 实证统计精度（NGSIM / CA / 巴黎） | Peachtree 未写 `111/2/35`、缺 Lankershim CSV；CA 广义 `1.69–1.99×` / 二次舍入 `2.917`；巴黎缺四态表 | **Peachtree 明示 `111/2/35`（中位数 `-0.84 m`）+ Lankershim CSV；CA 整数广义 `1.68–1.98×`（Nov `628/321=1.96×`）、$\Phi \ge 3$ 分列 `35.65% / 34.37%`、未二次舍入 `2.910`；巴黎新增四态表 `Table S2b`（首击反转）** | 消除二次舍入误差、补全实证分布主体与首击反转机制 |
| 盐湖城、巴塞罗那交互与 M61/碰撞 | Fig. 4e 仅画 SLC 20% 两臂；缺 SLC 0% 定向压力与 BCN 交互项；M61/碰撞表述欠准 | **Fig. 4e & Table S9 完整 SLC 2×2（`2/5, 1/5, 3/6, 5/6`）；补 SLC 0% 定向压力（`+49.53%, -5.30%`）与 BCN 交互（`-53.32 / -39.85`）；M61 改为 `overstated savings by 33.43`；TraCI 改为 `colliding-vehicle steps`（`6 + 4 = 10`）** | 彻底杜绝选择性展示与指标语义失准 |
| Fig. 6 视觉与专业术语卫生 | Fig. 6 含 `3.85 pt` 极小标注；残留 `same-ledger / unmixed / stored 0.404339 / Unmet. disagr.` | **Fig. 6 全面重构（全字号 $\ge 5.1$ pt，新增 6b 顶部时间×方向面板与 6d 零轴双对照）；全部内部账本词与正文路网 ID 清零** | 达到 *Nature Cities* 出版级图面可读性与领域表达标准 |
| 参考文献与形式化边界 | `50/50` 含 `geroliminis2008`；Lean 范围表述较简略 | **`50/50` 以 `Haidar-Wehbe et al. (2025)` 替换 `geroliminis2008`；明确 Lean 4 `29/29` 为有限代数恒等式检查（非路网物理定律）** | 补齐留出集模型更新最邻近统计文献并严守形式化边界 |
| 合约单测与 Source Data | `pytest 101/101`；`110` 系列 / `2,475` 行 / `5,430` 项 | **`pytest 111/111`（含三城真实 OSM XML 1-to-1 守恒直测）；`116` 系列 / `2,503` 行 / `4,578` 数值格 + `954` 文本标签 = `5,532` 项零差** | 全面覆盖 `M01–M14` 永久回归防线 |
| 主文与 SI 篇幅与排版 | Title `66 ch`；MS `16 pp`（Abs `147 w`, Prose `3,490 w`, Meth `1,815 w`）；SI `28 pp`（标题旧、p. 19 疏页） | **Title `61 ch`（主文与 SI 同步）；MS `16 pp`（Abs `149 w`, Intro `257 w`, Disc `456 w`, Prose `3,421 w`, Meth `1,569 w`）；SI `31 pp`（单页 Table S4b p. 11、单页 Table S5 p. 12、实嵌 Fig. S1 p. 29）；`0` 右溢 `0` 稀疏内页** | 字数进一步精炼、全册零孤页与零溢出 |

---

## 四、`50/50` 聚焦参考文献双轴核验台账

完整 50 篇逐条记录归档于 [`v20_bibliography_verification_archive.md`](v20_bibliography_verification_archive.md) 与 [`v20_verified_bibliography.json`](../../paper/v20_verified_bibliography.json)。

- **本轮精确替换（`+1 / -1`，保持 `50/50` 顺排）**：
  - **新增**：`haidarwehbe2025_holdout` — `Haidar-Wehbe, S., Emerson, S. R., Aslett, L. J. M. & Liley, J. Holdout sets for safe predictive model updating. *Ann. Appl. Stat.* **19**(2), 1190–1213 (2025).` DOI `10.1214/24-AOAS1982`（经 Project Euclid 官方条目与摘要核验；作为干预后留出集安全模型更新的统计学最邻近方法论参照，在导言与讨论中与耦合干道排队代价形成鲜明对照）；
  - **移除**：`geroliminis2008`（与本文具体回溢/控制机制关联度弱于 `geroliminis2011_spillover` 与 `geroliminis2013`）。
- **双轴独立计数（实时读取 `paper/v20_verified_bibliography.json`，总计 `50`）**：
  - **`verification_tier`（文献核验层级）**：`official_metadata_and_abstract = 39`、`fulltext_relevant_sections = 7`、`repository_record_and_metadata = 2`、`official_metadata_only = 1`、`author_manuscript_and_metadata = 1`；
  - **`claim_support_status`（论点支撑审计状态）**：`carried_forward_not_fulltext_audited = 25`、`primary_source_verified = 4`、`abstract_verified = 4`、`verified_for_specific_claim_in_v13 = 3`、`verified_for_specific_claim_in_v14 = 3`、`verified_for_specific_claim_in_v19 = 3`、`abstract_and_intro_verified = 2`、`verified_for_specific_claim_in_v16 = 2`、`verified_for_specific_claim_in_v15 = 1`、`verified_for_specific_claim_in_v17 = 1`、`verified_for_specific_claim_in_v18 = 1`、`verified_for_specific_claim_in_v20 = 1`。

---

## 五、与三篇已发表 *Nature Cities* 论文的客观四维对标（严格沿用 Astra 原标尺）

严格沿用 Astra 原始四列标尺与三篇已发表论文精确分项锚点（主观学术判断标尺，非录用概率；本轮不自评虚高分数，明确陈述真实补齐项与客观剩余差距）：

| 论文 / 版本 | 重要性与深度 | 创新与贡献 | 可读性 | 期刊匹配度 | 均分 | 客观定位与剩余差距 |
| :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| Arora et al. (*Nat. Cities*, 2026) 十城导航干预 | 9.0 | 8.5 | 8.5 | 9.5 | **8.88** | 强在十城真实在线导航交替试验与实测邻近外溢 |
| Wang, Saiz & Li (*Nat. Cities*, 2024) 全球城市自然分割 | 8.5 | 8.5 | 8.5 | 9.0 | **8.63** | 强在全球大规模跨城统一实证指标 |
| Fang et al. (*Nat. Cities*, 2026) 306 城洪水级联损失 | 8.5 | 8.0 | 8.0 | 9.0 | **8.38** | 同属模型反事实，强在广域跨城覆盖与本地/外溢损失清晰分离 |
| 本稿 `v18.0` / `v19.0`（Astra 独立实评） | 8.5 | 8.0 | 8.0 | 8.0 | **8.13** | `v19` 因巴黎基准漏计、摘要因果跳跃与 Fig. 6 拥挤被扣分 |
| **本稿 `v20.0`（本轮修订后，待外部独立再评）** | **已补齐基准与机制闭环** | **时间×方向机制重构** | **Fig. 6/SI 版面大幅升级** | **机制与评估协议定位清晰** | **待外部独立评审** | **已彻底修复巴黎基准漏计（800 次重算反强化结论）、消除摘要因果跳跃并把时间×方向交叉错位立为主轴；与三篇已发表论文的客观剩余差距仍在“完整闭环控制后果来自三城微观仿真而非真实道路大规模随机干预”，诚实以城市交通机制与评估协议论文冲击 *Nature Cities*** |

---

## 六、三级复现边界、诚实离线重算回执与 `v20.0` 本地提交 SHA-256 存证清单

### 6.1 三级复现边界

- **Tier A（完整 Git 仓库离线重算 `v20.0` 全部交付物）**：基于完整本地检出（含 `v8..v16` 冻结证据 JSON、`v20_paris_danton_fix_summary.json`、`ne_110m_land.geojson`、真实三城 `.net.xml`、`tests/test_v10..v20`、`CascadeWaveTheorems.lean` 与 `scripts/paper_v20/`），一键离线重跑以下命令即可 100% 重算并校验全部 `v20.0` 交付物：
  ```powershell
  python scripts/paper_v20/run_v20_offline_reproduction_check.py
  ```
- **Tier B（原始微观仿真与 800 次巴黎重算再生）**：重跑 3 城走廊 SUMO 轨迹或本轮 800 次巴黎 Rue Danton 修正重算需安装 Eclipse SUMO 1.25.0 并运行 `scripts/remote/v8..v15` 及 [`scripts/remote/v20_closure/run_v20_paris_danton_fix_worker.py`](../../scripts/remote/v20_closure/run_v20_paris_danton_fix_worker.py)。
- **Tier C（上游公开现场档案）**：NGSIM（FHWA 2016）、UDOT Signal 7181、California TraffiDent（NeurIPS 2025 + XTraffic GitHub + 作者 Kaggle 入口，5 个实评月份）、Paris Open Data、Austin Open Data、Barcelona 2024 流量计与 40 城 OpenStreetMap 原始输入均来自公开官方档案。

### 6.2 实测前后复现对比回执（[`v20_reproduction_verification_receipt.json`](../../artifacts/remote_evidence/v20_closure_20261214/manifests/v20_reproduction_verification_receipt.json)）

- 文本 / CSV / JSON 产物：**`15/15` SHA-256 字节全等**；
- 图件 PNG 产物：**`7/7` SHA-256 字节全等**；
- 主文与 SI PDF 抽取全文 SHA-256、页数与 PyMuPDF 矢量绘图对象总数：**`2/2` 一致**（`manuscript_v20_nature_cities.pdf`: `16 pp`, `drawings=2,644`, `extracted_text_sha256:756fd3ddfbccea9c`; `supplementary_information_v20.pdf`: `31 pp`, `drawings=645`, `extracted_text_sha256:aae4a813e7114ea8`；**显式声明不宣称 PDF 原始字节或逐像素全等**）；
- 全流程子步骤 `6/6` 返回码 `0`，末端 `verify_v20_scientific_integrity.py` 通过 **`TOTAL_ERRORS=0`**（Lean 4 `29/29`、pytest `111/111`、`5,532` Source Data 项零差）。

### 6.3 本轮 `v20.0` 新增及更新文件 SHA-256 存证清单（全部纳入本次本地提交）

| 类别 | 文件路径 | SHA-256 前 16 位 | 字节数 |
| :--- | :--- | :--- | ---: |
| 触发独立审阅（Markdown，20 章） | `docs/audits/paper1_v19_independent_review_and_revision_plan_20261214.md` | `9b51a64d06e11e63` | 43,131 |
| 触发独立审阅（20 页 PDF） | `output/pdf/paper1_v19_independent_review_and_revision_plan_20261214.pdf` | `2e95f6693181105e` | 692,888 |
| 锁定执行方案（`M01–M14`） | `docs/first_paper_v20_comprehensive_revision_and_paris_fix_plan_2026-12-14.md` | `f216367b4dde818e` | 10,063 |
| 巴黎修正工作器与守恒验证 | `scripts/remote/v20_closure/run_v20_paris_danton_fix_worker.py` | `322de9600d38a52c` | 24,885 |
| `scheduleurm` 16 分片派发脚本 | `scripts/remote/v20_closure/launch_v20_paris_fix_pipeline.py` | `dc03879069a39604` | 13,624 |
| 巴黎 800 次重算汇总 JSON | `artifacts/remote_evidence/v20_closure_20261214/v20_paris_danton_fix_summary.json` | `bea361de5225efe1` | 9,754 |
| 离线确定性重算回执 | `artifacts/remote_evidence/v20_closure_20261214/manifests/v20_reproduction_verification_receipt.json` | `89847d4b00bddb73` | 4,308 |
| 远程分片派发存证（3 份） | `artifacts/remote_evidence/v20_closure_20261214/manifests/v20_paris_fix_submitted{,_gpu1,_gpu2}.json` | 远程派发回执存证 | 3 files |
| 书目库（`50/50`，含 `Haidar-Wehbe 2025`） | `paper/v20_verified_bibliography.json` | `dad224516f152756` | 31,339 |
| 书目核验档案 | `docs/audits/v20_bibliography_verification_archive.md` | `d9b7be400aea1c00` | 16,204 |
| 主文终稿 Markdown | `paper/manuscript_v20_nature_cities.md` | `f392fcdf897f3026` | 62,319 |
| 主文终稿 LaTeX | `paper/manuscript_v20_nature_cities.tex` | `8695e414cf54f0af` | 69,887 |
| 主文终稿 PDF（16 pp） | `paper/manuscript_v20_nature_cities.pdf` | `a00c65ab51b5b8e0` | 782,532 |
| SI 终稿 Markdown | `paper/supplementary_information_v20.md` | `79e10c71730e0ba4` | 139,999 |
| SI 终稿 LaTeX | `paper/supplementary_information_v20.tex` | `8540831f8bc94be8` | 159,477 |
| SI 终稿 PDF（31 pp） | `paper/supplementary_information_v20.pdf` | `70a30ed6044ae91a` | 506,087 |
| 合同回归单测（10 项，含三城 XML 直测） | `tests/test_v20_scientific_contracts.py` | `f9730a9bd2106e31` | 14,228 |
| 证据台账（`20.0.0`） | `evidence_ledger/claim_evidence_ledger.yaml` | `95def6e17817786b` | 10,956 |
| 项目工作记录 | `AGENTS.md` | `96efc17bda72c96e` | 169,415 |
| 本溯源与前后对比总报 | `docs/audits/paper1_v19_to_v20_comprehensive_traceability_and_comparison_report_20261215.md` | 本文件（随本次提交入库） | New |
| 构建与校验脚本（8 个） | `scripts/paper_v20/{build_v20_bibliography_and_archive,generate_nature_v20_figures,v20_fig56_panels,build_si_v20,build_manuscript_v20,build_nature_v20_pdfs,verify_v20_scientific_integrity,run_v20_offline_reproduction_check}.py` | `9d0ba508` / `4d9bee64` / `a55990a7` / `efbdba75` / `b8de0409` / `151115cf` / `2a4bb980` / `548ccd9b` | 8 files |
| 图件终稿（14 个） | `paper/figures_v20/Fig{1..6,S1_osm40}.{png,pdf}` | PNG `7/7` 离线重算 SHA-256 字节全等 | 14 files |
| Source Data（9 个） | `paper/source_data_v20/{Source_Data_Fig1..6,Source_Data_FigS1_osm40,Source_Data_Dictionary}.csv` + `plotted_series_manifest.json` | `116` 系列 / `2,503` 行 / `5,532` 项零差 | 9 files |
| 既有跨版本核心依赖 | `artifacts/remote_evidence/v8..v16`、`artifacts/local_data/real_osm_v4/*.net.xml`、`artifacts/local_data/global_osm_v9/ne_110m_land.geojson`、`scripts/remote/v8..v15`、`formal_proofs/CascadeWaveTheorems.lean`、`tests/test_v10..v19` | 已全部位于基线提交 `0e05bcb` 及前序提交中且零改动 | Verified tracked |

---

## 七、投稿系统上线前作者端待确认项

以下项目须由通讯作者及全体作者于 *Nature Cities* 投稿系统填写签署，本轮未代填：

1. 作者姓名、署名顺序、所属单位、通讯作者邮箱与 CRediT 贡献声明；
2. 基金资助编号、利益冲突声明与按期刊政策如实填写的 AI 辅助工具使用披露；
3. 审稿期可实测打开的只读代码与数据仓库链接（含软件开源许可证及录用后公开 DOI 归档计划），并核实不含受限第三方原始数据的未授权再分发。
