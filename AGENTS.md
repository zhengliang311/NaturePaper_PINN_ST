# Project working instructions

## 首篇论文 v18.0 零新仿真投稿前最终科学口径对齐定稿：巴塞罗那 Fig. 4b 七臂分离、加州警报率/PPV/表 1 拆行与精确 2.91 楔区比、生产级 20-s 尾随均值检测器与跨班更新实测、53 篇文献含 `Heydecker 2004`（2026-12-13当前）

针对 GPT-6.2 Astra 对 `15e6a0d`（`v17.0`）的独立审阅报告（`docs/audits/paper1_v17_independent_review_and_revision_plan_20261211.md`，8 页 PDF，历史分 `8.5 / 8.0 / 8.5 / 8.0 = 8.25/10`，“建议定向修改后投《Nature Cities》，不建议原样提交，也不建议再跑仿真”），按 `docs/first_paper_v18_final_scientific_alignment_plan_2026-12-13.md`（**零新仿真**；既有 `v10–v17` 全部交付物零改动原样保留）完整闭环 **`K01–K10`**，经 `scripts/paper_v18/verify_v18_scientific_integrity.py` 通过 **`TOTAL_ERRORS=0`**（有界内部技术一致性检查，不等同独立同行评审）：

- **三项改变科学判断的核心纠偏（`K01–K03`）**：(1) **巴塞罗那 1,350 场景 7 臂严格分列无覆写**：纠正 `v17` Fig. 4b/正文/表 2 将固定保持 `+0.74%` 误归软保持且在源数据用事后不保持 `-0.73%` 覆写 `Upstream_FixedHold` 的错误，现 `Fig. 4b`（7 独立柱 / 7 独立 CSV 序列）、正文 Results §4 与 `Table 2` 严格同步为固定保持 **`+0.74% [+0.08, +1.44]%`**（20%）、软保持 **`+0.93% [-0.25, +2.35]%`**（20%）与 **`+6.64% [+5.02, +8.17]%`**（0%）、事后不保持 **`-0.73% [-1.20, -0.21]%`**（20%），并对巴黎各臂及盐湖城 0% 压力基线对称披露跨零 95% 区间；(2) **加州报警率与精确率严格分母分离**：清除“精确率由 12.38% 升至 26.69%”误写，明示全部 `13,969` 发布中单一阳性 `{1}` 报警率 **`12.38%`**（`1,730` 次；弃权 **`56.95%`**），在有结局的 `1,727` 次单一阳性报警中阳性预测值 **`26.69%`**，对应有结局队列阳性基率 **`8.95%`**（`1,248/13,940`）；(3) **主表 1 拆列加州双时钟并修正楔区粗率比**：将加州拆为 `California propagation (Fig. 2)`（发生起 5 min、`67,249` 匹配对）与 `California forecasting (Fig. 3)`（`t_0+10 min` 发布、`10–470 min` 变窗、`13,969` 发布 / `13,940` 有结局），SI 改“发布时可入组”为“回溯筛入”，目录事件类型 `0.7583` 与实时特征分栏，2024 年 11 月楔区改由整数 **`30/597` vs `10/580`** 末步舍入得精确粗率比 **`2.91`**（5 月范围 **`1.88–4.67`**）。
- **生产代码 1-to-1 对齐与直接导入实测（`K04–K05`）**：正文 Methods、SI Note 2、`Algorithm S2`（标明为方法伪代码）、`Table S3` 与 `Table S14` 补齐生产级恢复检测器细节——约 10 s 滞后观测的 **20-s 尾随均值**（速度 $\ge 0.50 v_{\mathrm{ff}}$、蓄车密度比 $\rho \le 0.25$）加**瞬时**滞后停驶数 $\le 2$、30 s 最短激活锁定、连续 15 拍（含首拍），或自**事件发生时刻起算** `t_0 + 660 s` 安全上限，并显式区分清障放行、检测恢复/超时、保持期结束三个时间戳；`Table S3` 修正为各名义发生时刻独立扰动 $\pm 30\,\mathrm{s}$（相邻间隔 `840–960 s`）；`tests/test_v18_scientific_contracts.py` 直接导入生产模块 `CausalClearanceDetector` 与 `run_v12_c1_causal_bifurcation_worker` 常量（$\gamma=0.04$、裁剪 `[0.001, 0.999]`、$q=0.20$），以秒级人工序列与合法首班末次事件（`t_0=3300`，同班成熟并于次班首发布前出队）实测通过。
- **图件、源数据、53 篇聚焦文献与诚实离线复现（`K06–K10`）**：`Fig. 4a` 补齐 $\ge 0.65$ 饱和色标与灰色未监测底图语义，`Fig. 6` 直接标注双对照口径，`Source_Data_FigS1_osm40.csv` 的 `S1a` 完整导出全部 40 城 × 4 尺度，全稿统一 `post-release` 上位词与 Lankershim 准确表述（`did not use cycle-by-cycle executed signal logs`）；**`53/53`** 顺排文献新增经官方核验的 **`Heydecker (2004)`**（*J. Intell. Transp. Syst.* 8:63–76, DOI `10.1080/15472450490437762`），NGSIM 更新为 FHWA 推荐 **2016** 题录，加州声明增补作者 Kaggle 入口与实评月份，并在 `docs/audits/v18_bibliography_verification_archive.md` 透明登记 `v17` 溯源报告第 153 行 `Huang` 题名笔误勘误；Lean 4 **`29/29`**，`pytest` **`91/91`**（`v10=12, v11=10, v12=9, v13=10, v14=10, v15=10, v16=10, v17=10, v18=10`）；终稿 `paper/manuscript_v18_nature_cities.{md,tex,pdf}`（16 页，`0` 右溢，`0` 稀疏内页，Title `66` ch，Abstract `143` w `<= 150`，Intro `293` w，Discussion `422` w，MainProse `3,462` w `<= 3,500`，MainInclCapsTables `4,730` w，Methods `1,632` w，`53/53` 顺排）、`paper/supplementary_information_v18.{md,tex,pdf}`（26 页，`0` 右溢，`0` 稀疏内页，第 24 页实嵌 Fig. S1）、`paper/figures_v18/`、`paper/source_data_v18/`（`109` 系列/`2,464` 行/`4,484` 数值格 + `920` 文本标签 = `5,404` 项）、诚实口径离线复现回执 `artifacts/remote_evidence/v18_closure_20261213/manifests/v18_reproduction_verification_receipt.json`（`text/csv byte 15/15`、`PNG byte 7/7`、`PDF extracted text + pages + drawing count 2/2`）及 `evidence_ledger/claim_evidence_ledger.yaml` (`18.0.0`)。下节保留 v17.0 历史记录。

## 首篇论文 v17.0 零新仿真投稿前最终口径对齐收口：NGSIM 双时钟、加州变窗 $2\Delta$、观测与撤限流分离、可运行 `Algorithm S1/S2` 与清障后保持期、Fig. S1b 完整 4 序列与 Fig. 6 原始 20 历史配对差、52 篇聚焦文献含 `Huang 2016`（2026-12-10历史）

针对 GPT-6.2 Astra 对 `fa2274c`（`v16.0`）的独立审阅报告（`docs/audits/paper1_v16_independent_review_and_revision_plan_20261210.md`，9 页 PDF，历史分 `8.5 / 8.0 / 8.5 / 8.0 = 8.25/10`，“建议保留现有结果，完成一次定向实质修订，再投《Nature Cities》。不建议按当前稿件直接提交，也不建议为提高评分再派仿真”），按 `docs/first_paper_v17_final_alignment_closure_plan_2026-12-10.md`（**零新仿真**；既有 `v10–v16` 全部交付物零改动原样保留）完整闭环 **`J01–J10`**，经 `scripts/paper_v17/verify_v17_scientific_integrity.py` 通过 **`TOTAL_ERRORS=0`**（有界内部技术一致性检查，不等同独立同行评审）：

- **双时钟、变结局窗、传感反馈边界与物理控制全相位 1-to-1 对齐（`J01–J04`）**：(1) **NGSIM 双时钟严格分列**：Peachtree 采用官方 FHWA 信号相位记录（`0/148` 绿灯后首次跨口），Lankershim 缺乏相位记录、由停滞转运动（$\ge 85\%$ 停 10 s $\to \ge 50\%$ 动 2 s，最晚至下一次停滞或 45 s）推定放行（`20/246` 放行前曾跨、`16/246` 放行后曾跨、`0/246` 放行后首次出现，不再作第二份官方绿灯零结果，清除 `before red onset` / `remained crossed`）；(2) **加州变窗 $[t_0+10, t_0+2\Delta)$ 明确披露**：固定发布时刻 $t_0+10\,\mathrm{min}$ 对应 **`10–470 min`** 变长事后观察窗，阳性在首个有效跌速格 $t_{\mathrm{hit}}+1$ 停时确认，阴性在 $t_0+2\Delta$ 且有效格占比 $\ge 75\%$ 时确认（否则删失 $M=29$），并诚实说明事后时长层级（`0.7842`）隐含观察窗长且不解释为固定时距在线预报；(3) **撤去限流 $A_i=0$ 与获得仿真器逐车真值标签解耦**：建立三层信息分类（发布时特征 / 在线反馈观测与成熟时钟 / 反事实评价标签），并在正文 Methods、SI Note 5、Table S14 与 `Algorithm S2` 完整落盘 **`0.001 m/s` 阻塞限速 $\to$ 10-s 滞后恢复检测（30 s 最短激活、15 s 确认或 660 s 上限、`7 m/veh` 蓄车密度比 $\rho \le 0.25$）$\to$ 恢复后保持期（SLC `60 s`、BCN `28 s`、Paris 配置 `24 s`）$\to$ 恢复名义配时**；(4) **`Algorithm S1 / S2`（`algorithm2e`）可执行闭环**：明示 5-s 持续全窗内约束、每条 4 班历史仅初始化一次并跨班在累计绝对时间上延续 $(\alpha_0,\alpha_1,\mathcal{Q}_{\mathrm{fb}})$、固定 $\pi_0$ 仅至 $\tau_{\mathrm{hor},i}$ 复用、强制放行探测臂权重 $1/q$ vs 删失臂跳过（$w=0$），并在 `tests/test_v17_scientific_contracts.py` 通过 2 事件跨班合成演练回归验证。
- **统计队列定义、Lean 范围、图件与 Source Data 完整性及文献聚焦（`J05–J09`）**：(1) 明确 $J(h;a)$ 按**计划出发（尝试进入）时刻** $t_{\mathrm{dep},i}$ 分区（含未进入车辆、于 $H=5,400\,\mathrm{s}$ 截断），纠正 `+7.00` 为 `demand scheduled to depart after t_2 (including unentered vehicles)`，明确同世界覆盖对比系同一反事实定义下的全策略对比、Farey(16) 还原约简有理值；(2) `Table S1` 第 29 行严格限定为整数域代数等价与 `(0, 200, 1, 5, 40)` 数值校验（连续时间两波推导归入 Note 1）；(3) **`Source_Data_FigS1_osm40.csv` 与 `Table S19` 补齐全部 4 列间距**（新增 `L_sig_unbranched_m` / `$L_{\mathrm{sig}}$`，Nairobi 显式标 `NA`，S1b 改名 `20-city display subset`）；**`Source_Data_Fig6.csv` 新增 20 条原始历史配对差 `6a_hist20_paired`**，支持直接独立复算巴塞罗那 `+13.96 [+6.42, +21.49]` ($t_{19}$) 与 `P = 7.90e-4`；`Fig. 4a` 标题与图注直接标明模拟固定配时峰值占有率及各城旁路条件（SLC `0%`、Paris `0%`、BCN `20%`）；(4) **聚焦 `52/52` 顺排参考文献**：引入交通双重控制直接前作 **`Huang, Viti & Tampère (2016)`**（*J. Adv. Transp.* 50:1386–1412, DOI `10.1002/atr.1407`），将 `Arora et al. (2026)`（含 2026 Author Correction 档案记录）同时引入导言与讨论并删减 11 篇泛化目录引文；改写摘要 `downstream delay` $\to$ `subsequent network-wide delay`，清除 Methods/SI 修订日志措辞（`256 vs 276`、`5.01e-5`、`0/9` 等）。
- **终稿、单测与离线全等复现（`J10`）**：Lean 4 **`29/29`**（零警告/零 `sorry`/零公理），`pytest` **`81/81`**（逐文件精确计数 `v10=12, v11=10, v12=9, v13=10, v14=10, v15=10, v16=10, v17=10`）；终稿 `paper/manuscript_v17_nature_cities.{md,tex,pdf}`（15 页，`0` 右溢，`0` 稀疏内页，Title `66` ch，Abstract `149` w `<= 150`，Intro `309` w，Discussion `422` w，MainProse `3,395` w `<= 3,500`，Methods `1,538` w，`52/52` 顺排）、`paper/supplementary_information_v17.{md,tex,pdf}`（26 页，`0` 右溢，`0` 稀疏内页，第 24 页实嵌 Fig. S1、第 25 页完整 4 列 Table S19）、`paper/figures_v17/`、`paper/source_data_v17/`（`106` 系列/`2,383` 行/`4,401` 数值格 + `839` 文本标签 = `5,240` 项）、`artifacts/remote_evidence/v17_closure_20261210/manifests/v17_reproduction_verification_receipt.json`（完整仓库检出离线全等复现）、`evidence_ledger/claim_evidence_ledger.yaml` (`17.0.0`) 及完整可追溯总报 `docs/audits/paper1_v16_to_v17_comprehensive_traceability_and_comparison_report_20261211.md`。下节保留 v16.0 历史记录。

## 首篇论文 v16.0 零新仿真投稿就绪收口：SI 物理联合充要条件与 Lean 29/29、时钟/城市归属纠偏、同口径 5-s 与奥斯汀速度降、精确未舍入 Table S15、SI Fig. S1 实图嵌入与盲读重建验收（2026-12-10历史）

针对 GPT-6.2 Astra 对 `f113386/6883caf/88b2b35/063dc69`（`v15.0`）的独立审阅报告（`docs/audits/paper1_v15_independent_review_and_revision_plan_20261210.md`，历史分 `8.5/8.0/8.0/8.0 = 8.13`，“修正下面几项后，值得以城市交通机制论文冲击 *Nature Cities*……下一步不派新仿真”），按 `docs/first_paper_v16_submission_readiness_closure_plan_2026-12-10.md`（**零新仿真**；既有 `v10–v15` 成稿与历史方案零改动原样保留）完整闭环 **`H01–H12`**，经 `scripts/paper_v16/verify_v16_scientific_integrity.py` 通过 **`TOTAL_ERRORS=0`**（有界内部技术一致性检查，不等同独立同行评审）并通过独立只读盲读复核验收：

- **形式化、单测与最邻近文献（Lean 4 `29/29` + `pytest 71/71` + `62/62` 顺排）**：新增第 29 条 `theorem_1e_strict_post_reopening_arrival_iff_and_counterexample`（严格证明清障后正持续时间到达的联合充要条件 $\Phi < 1 \land \Psi > 1$ 及 Astra `50 m < 200 m` 反例，零警告/零代码 `sorry`/零自定义公理）；修正 SI Note 1 充分条件错漏并在 Table S1 补齐 Proposition 29；新增 `tests/test_v16_scientific_contracts.py`（`10/10`，全套 `71/71` 通过）；引入最邻近干道回溢/过饱和实证文献 **`Geroliminis & Skabardonis (2011)`**（*IEEE T-ITS* 12:1107–1115）与 **`Wu, Liu & Gettman (2010)`**（*Transp. Res. Part C* 18:626–638）替换导言无关广义城市类比（`wang2024_nc`, `fang2026_nc`），维持 **`62/62`** 顺排并在 `docs/audits/v16_bibliography_verification_archive.md` 严格分列 `verification_tier` 与 `claim_support_status` 双轴计数。
- **时钟、城市归属、现场口径与精确未舍入 `Table S15`**：(1) 严格区分 4 次**不重叠封闭**（`60–480 s`，名义 `900±30 s` 间隔，相邻至少隔 `360 s`）与重叠的 `1,200 s` 结果观察窗及跨阻塞队列延续，统一 `19 min (1,140 s)` 发布后窗（止于发生后第 `20 min`）并修正 SI “900-s blockages” 误写；(2) 导言第 4 段严格拆分为三城筛查（巴黎按规则停止）、巴塞罗那探测与横街代价、盐湖城三目标负覆盖不足；(3) 修正奥斯汀指标为 **15-min 蓝牙路段平均速度下降（$\ge 5$ mph）**（非旅行时间下降）；(4) 修正同口径 5-s 含内链计数（SLC 混池 `61→61`、**贯通 `60→59`**，BCN `174→174`，Paris **`199→194`**），更新 Fig. 5a 图注与三名词体系（局部慢车接触 / 下游锚定队列延伸 / 上游路口受阻）；(5) 经 `compute_v16_unrounded_s15_audit.py` 利用 Farey(16) 唯一有理数还原全部 18 组 `Table S15` 对比（`18/18` 与 `v13/v15` 零差），修正正文 SLC 0% `P > 0.75` 为精确 **`0.3750, 0.7695, 0.9697`**、统一 SLC 20% 固定 $\pi_0$ 轨迹均值至 **`+5.6 [+0.2, +11.0]` pp**（SI `+5.60 [+0.19, +11.02]`）并显式列示 BCN 有效历史分母 **`2/20`、`3/20`**；(6) 明确分离加州经验 `"higher"` 分位（`1+ceil((n-1)(1-α))`、事后时长与母事件筛入、记录结束时刻 `after recorded incident end`）与 SUMO 增广/截断规则及 3 级输入可见性，并不对仅 `6` 阴性的 BCN 传感做排序。
- **关键交付物修复、Source Data 完整配对重建、标准 `algorithm2e` 伪代码与独立盲读验收**：(1) 修复 SI Fig. S1 占位符漏洞，`supplementary_information_v16.pdf` 第 23 页实嵌矢量世界地图及全部分面标签（PyMuPDF `drawings=484`，零 `SIFIG:` 占位符），`Table S17a` 按城市拆为可读三子表 `S17a-1..3`，且 **`Algorithm S1` / `Algorithm S2`（pp. 4–5）全面升级为纯数学符号 + 标准 `algorithm2e`（`ruled, lined, linesnumbered`）伪代码**；(2) `Source_Data_Fig6.csv` 增补 `6b_paired_contrast`（`+8.35 [+2.87, +13.83]`）与 `6d_direct_paired`（`+5.73 [+0.79, +10.66]` vs Always、`+3.03 [-2.40, +8.46]` 跨零 vs Censored）完整配对行，`Source_Data_Fig5.csv` 增补 `5a_sust5s_audit`（`60→59`、`199→194`），清零 Fig. 5b / 字典残余工程词，并将正文序列化/舍入/重放计数日志移入 Methods/SI；(3) 终稿：`paper/manuscript_v16_nature_cities.{md,tex,pdf}`（15 页，`0` 右溢，`0` 稀疏内页，Title `66` ch，Abstract `148` w `<= 150`，Intro `342` w 第 1 页直击机制，Discussion `442` w，MainProse `3,485` w `<= 3,500`，Methods `1,318` w，`62/62` 顺排）、`paper/supplementary_information_v16.{md,tex,pdf}`（25 页，`0` 右溢，`0` 稀疏内页）、`paper/figures_v16/`、`paper/source_data_v16/`（`103` 系列/`2,303` 行/`4,322` 数值格 + `759` 文本标签 = `5,081` 项）、`manifests/v16_{sha256_receipts,reproduction_verification_receipt}.json`（`109` 项全依赖含 Natural Earth 底图与旧书目注册表、`16/16 + 7/7 + 2/2` 离线全等复现）、`evidence_ledger/claim_evidence_ledger.yaml` (`16.0.0`) 及溯源总报 `docs/audits/paper1_v15_to_v16_comprehensive_traceability_and_comparison_report_20261210.md`，并通过独立只读盲读复核（5/5）及 12 项微调复验。下节保留 v15.0 历史记录。

## 首篇论文 v15.0 巴黎严格贯通车道排除死端与内链敏感性、9 行规范传感表、精确符号翻转检验与 *Nature Cities* 投稿前定点收口定稿（2026-12-10历史）

针对 GPT-6.2 Astra 对 `e7096e2/e2cb2f3/22f859d/fa8f649` 的 8 页独立审阅报告（`docs/audits/paper1_v14_independent_review_and_revision_plan_20261209.md`，`G01–G12`，历史分 `8.5/8.0/7.5/8.0 = 8.00`，“值得在定点修订后尝试投稿 *Nature Cities*，不建议原样提交，也不需要再开一轮大规模仿真”），以**真实事前 Git 提交 `f113386`（`2026-12-10 10:46:52 +0800`）+ 派发器参数对齐 `6883caf`（`10:48:21 +0800`）**严格早于首笔 `v15` 作业锁定方案 `docs/first_paper_v15_surgical_submission_closure_plan_2026-12-10.md`（定点收口再分析，非未见现场验证集；既有 `v10–v14` 成稿及历史方案原样保留；3 处纯工程封装/路径适配在溯源报告逐行公开），逐项闭环 **`G01–G12`**，经 `scripts/paper_v15/verify_v15_scientific_integrity.py` 通过 **`TOTAL_ERRORS=0`**（有界内部技术一致性检查，不等同独立同行评审）：

- **形式化、单测与文献（Lean 4 `28/28` + `pytest 61/61` + `62/62` 顺排）**：新增第 28 条 `theorem_6g_paired_post_minus_in_variance_identity`（平行四边形方差恒等式，零警告/零代码 `sorry`/零自定义公理）；`tests/test_v15_scientific_contracts.py` (`10/10`，首项复现并拦截 Astra 11 车巴黎死端反例，全套 `61/61` 通过)；增补 **`Lei & Candès (2021)`**（*JRSS-B* 83:911–938，反事实共形推断），`62/62` 顺排；真实核验档案存 `docs/audits/v15_bibliography_verification_archive.md`。
- **零新仿真精确核查 `V15-B`（`v15_b_surgical_audit.json`，`1/1`）**：(1) SLC 20% **自身**校准池 `cal_b20` 落入 `[0.404281, 0.404339]` 为 **`0/100`**（复用 `cal_b0` `0/100`，线上 `0/320`）；(2) 同世界负覆盖精确中秩符号翻转枚举暴露 SLC 20% 外部基线（5 并列正差）精确 **`P_enum = 0.0625`** vs 渐近 `0.0422`（主固定 `π_0` 无并列精确 **`P_enum = 0.0469`**）；(3) 探索性窗后减窗内配对比较（锁定 `V14-C1` 历史，不等长窗累积非强度）：BCN **`+8.35 [+2.87, +13.83]`** veh-h/shift（精确 `P = 9.65e-4`，公式与分片 SD 差 `3.4e-7`），`+7.00` 窗后出发队列三分母 **`61.6% / 71.0% / 50.2%`**，60–90 min 60 格正差计数 `halt_cr 60/60`, `halt_up 40/60`, `halt_upcr 55/60`, `halt_crit 20/60`, 全网 `waiting_unentered 60/60`, 全网 `running 60/60`；(4) **规范 9 行 `Table S7b`** 拆列巴黎三端点 **`240/240`、`239/240`（测试 `80/0` 单类）、`4/240`（`2/100` 训练阳性未拟合）** 并显式标注 BCN `y_recv_50` 仅 `6` 测试阴性（`74/6`）。
- **严格贯通车道（彻底排除死端）+ 路口内链物理核查 `V15-C2`（`24/24` 分片，`600/600` 锁定基线运行，`fallback=0`，`dead_end_excluded=True`，`600/600` primary 零差，`0` 碰撞/`0` 瞬移/`0` 安全违例）**：SLC 5 轨 `63=63=63`（+49.99 m 内链；5-s `61/60/61/59`）；BCN 4 轨 `177=177=177`（+3.00 m；5-s `174` 全等）；**Paris 2 合法贯通轨（排除死端 `204056329#4_0`）** **`199=199=199`（`dead_chg=0`；+6.32 m 内链 5-s `199→194`）**；SLC 无 `blk_slow` 阳性 pre-60s 命中 **`0/13`**（全 13 例均在复通后首次触达 `+3..+261 s`）。
- **关键口径修正与终稿台账**：修正 SLC 3 世界全范围 **`67.0%–73.0%`**（固定 `π_0` `67.1%–71.4%`）与 Discussion 标准增广方向（略改善 `66.0%→67.1%`, `69.3%→71.4%` 但仍 `<90%`）；误差上界严格向上取整 **`≤ 4.6e-13` / `≤ 9.1e-13`** 并诚实披露 `256` vs `276` 与 `5.01e-5` 4 位小数容差；清除全部残余内部词（`hard gate`、`IDs chk/bad`、`fallback`、`Static_Mondrian_1`、原始边号、`bounded-mixing`）；将巴塞罗那窗后代价（`+1.51` vs `+9.86`）与无歧义横街对照（`+5.73` vs always / `+3.03` vs censored）提到第 1 页引言末段与图 6。终稿：`paper/manuscript_v15_nature_cities.{md,tex,pdf}`（15 页，`0` 右溢，`0` 稀疏内页，Title `66` ch，Abstract `146` w `<= 150`，Intro `367` w，Discussion `404` w，MainProse `3,488` w `<= 3,500`，Methods `1,053` w，`62/62` 顺排）、`paper/supplementary_information_v15.{md,tex,pdf}`（21 页，`0` 右溢，`0` 稀疏内页，`Table S7b` 9 行整页、`Table S17a` 60 行整页）、`paper/figures_v15/Fig1..6.{png,pdf}` + `FigS1_osm40.{png,pdf}`、`paper/source_data_v15/`（`97` 系列/`2,286` 行/`4,295` 数值格 + `742` 文本标签 = `5,037` 项）、`manifests/v15_{scheduleurm_job_ledger,sha256_receipts,reproduction_verification_receipt}.json`、`evidence_ledger/claim_evidence_ledger.yaml` (`15.0.0`) 及修复 `G11` 三处统计逻辑的溯源总报 `docs/audits/paper1_v14_to_v15_comprehensive_traceability_and_comparison_report_20261210.md`（固定 4 列 `重要性与深度 | 创新与贡献 | 可读性 | 期刊匹配度 | 均分`，自评 `8.13–8.25`，不宣称反超三篇已发表基准）。下节保留 v14.0 历史记录。

## 首篇论文 v14.0 严格同账本逐车分时分解 `J(h)`、零回退 XML 车道核查、传感表纠错与 *Nature Cities* 6 主图精修定稿（2026-12-09历史）

针对 GPT-6 Astra 对 `ff5e27b/830e15f/a2bcf07` 的独立审阅报告（`docs/audits/paper1_v13_independent_review_and_revision_plan_20261208.md`，`E01–E10`，历史分 `8.5/7.5/7.0/8.0 = 7.75`），以**真实事前 Git 提交 `e7096e2`（`2026-12-08 19:05:56 +0800`）+ 派发器参数对齐 `e2cb2f3`（`19:08:32 +0800`）**严格早于首笔 `v14` 作业 `t45728`（`19:09:45 +0800`）锁定方案 `docs/first_paper_v14_same_ledger_and_clarity_closure_plan_2026-12-08.md`（声明为既有 `v12` 历史的事前锁定再分析，非未见现场验证集；既有 `v10–v13` 成稿及历史方案原样保留；2 处工作器纯技术修正 [`round(...,4)` 容差 + `analyze_c2` `mode_arm` 过滤] 与 `launch_v14_pipeline.py` 移除 `--max-auto-retry 0` 在溯源报告逐行公开），逐项闭环 **`E01–E10`**，经 `scripts/paper_v14/verify_v14_scientific_integrity.py` 通过 **`TOTAL_ERRORS=0`**（有界内部技术一致性检查，不等同独立同行评审）：

- **形式化、单测与文献（Lean 4 `27/27` + `pytest 51/51` + `61/61` 顺排）**：新增 `theorem_6f_cumulative_cutoff_telescoping`（零警告/零代码 `sorry`/零自定义公理）；`tests/test_v14_scientific_contracts.py` (`10/10`，独立及全套 `51/51` 通过)；补齐 `Bojinov, Simchi-Levi & Zhao (2023)`、`Murphy (2003)`、`Shapley (1953)` 并修正 4 处引文分组（`Arora 2026` 精准标为十城**导航应用**交替试验）；真实阅读层级存 `docs/audits/v14_bibliography_verification_archive.md`。
- **零新仿真核查 `V14-B`（`v14_b_zero_sumo_audit.json`，`1/1`）**：(1) 直接核查 **`303/480`** 相同动作对归档延误 **`max_diff = 0.0`**；(2) `Table S15b` 精确整数分式两步覆盖纠偏（SLC 0% `118/165 [71.52%] → 118/169 [69.82%, −1.69 pp 重载] → 104/155 [67.10%, −2.73 pp 统一目标]`；SLC 20% `123/161 [76.40%] → 123/167 [73.65%, −2.74 pp] → 110/154 [71.43%, −2.22 pp]`）；(3) 精确存储 `p_thr = 0.404339`（单换 `C` `0.3073` vs 单换 `G` `0.0303`；`0/100` 校准、`0/320` 线上落在近似与精确值之间）；(4) BCN `upstream_cross` 直接配对差（`n=20`）：**`IPW20−Always = +5.73`（同时 `[+0.79,+10.66]`，边际 `[+1.47,+9.99]`，`P=0.0049`）**、`IPW20−Cens = +3.03`（`[−2.40,+8.46]`，`P=0.0602`）；(5) **全动态 `Table S7b` 纠正 `v13` SI 传感排序反转**：BCN `y_recv_50` = **`0.6486 / 0.6937 / 0.5653 / 0.6306`**（线圈+已知受损车道 `0.6937 >` 全段+已知受损车道 `0.6306`）。
- **三项事前锁定 HPC 精确重算（`82/82` 分片全成，`v14_r1/r2` `overlap=0`，与 `13,992` 主试验严格分列；`0` 重复/`0` 瞬移/`0` 碰撞/`0` 安全违例）**：
  - **`V14-C0` 扩展状态恢复门禁（`9/9` 分片，45 次展开）**：默认 `saveState`（`passed 0/9`，观测窗车辆数积分最大差 `55.85 veh-h`）与 `rng+prec8`（`passed 0/9`，最大 `146.12 veh-h`）；`common_prefix_replay_t0` **`passed 9/9`**，补齐 `nextSwitch`、控制器计时器、队列尾、清障检测器、观测缓存与末期连续绿全部 `0.0` 差。
  - **`V14-C2` 零回退 XML `<connection>` 同车道核查（`12/12` 分片，`600/600` 运行，`fallback=0`，`600/600` 逐 `inc_id` 与 `v12_c1a` `bad=0`）**：SLC `5` 轨 `63=63`（5-s `61/60`，`ρ=0.9571`）；BCN `4` 轨 `177=177`（`174/174`，`ρ=0.6532`）；**Paris 仅 2 合法 XML 直通轨（`1→0, 2→1`，去除死端 `204056329#4_0`）** `199=199`（`ρ=0.4888`）；SLC 无 `blk_slow` 阳性三分类清障时序 **`0 / 0 / 13`（`<t_c / =t_c / >t_c`，`+3` 至 `+261 s`）**；`Algorithm S1` 修正为单下游首车起链。
  - **`V14-C1` 严格同账本逐车正部延误 `J(h)` 分时与空间队列分解（`60/60` 分片，`480/480` 班次对，`256` 独立去重 `5,400 s` 运行，`hard_gate_passed=True`，残差 `4.55e-13`）**：**撤回 `v13` “92.7% 物理恢复尾迹”标签**。BCN 0%（`+13.96 [+6.42,+21.49], P=7.90e-4`；Shapley `ϕ_P=+14.49`, `ϕ_E=−0.53`；截断差 `−0.00009`）：单探测独立增量窗内 **`+1.51 [+0.77,+2.25]`**（未截断 `+1.51059` == 旧 `n_exp` 积分 `+1.51059`）+ 窗后 **`+9.86 [+4.02,+15.70]`**（其中 **`+7.00 [61.6%]`** 落在 `t_2` 后出发车辆）；探索性多探测交互 $M(h)$ **`+3.08 [+0.33,+5.83] (P=0.0425)`** 拆为窗内 **`+0.02`** + 全窗后 **`+3.06 (P=0.0210)`**；前向 `other|probe` **`−0.49`** 与 Shapley `−0.53` 严格分列；60–90 min 30-s 空间队列持续偏高（`halt_cr +3.13`, `halt_up +1.98`, `halt_upcr +1.41`, `halt_crit +0.58`, `waiting_unentered +4.18`），反映残余队列与后续 `900 s` 阻塞及信号周期的叠加交互。SLC 0% (`+48.52`) 与 SLC 20% (`−54.49`) 均跨零。
- **终稿、6 主图 + 2 表（8 项）、Source Data 与台账**：`paper/manuscript_v14_nature_cities.{md,tex,pdf}`（15 页，`0` 右溢，`0` 稀疏内页，Title `66` ch，Abstract `147` w `<= 150`，Intro `294` w，Discussion `388` w，MainProse `3,411` w `<= 3,500`，Methods `989` w，`61/61` 顺排）、`paper/supplementary_information_v14.{md,tex,pdf}`（21 页，`0` 右溢，`0` 稀疏内页，`Table S5` 全 40 行单页、`Table S7a+S7b` 同页、`Table S16a–c` 完整）、`paper/figures_v14/Fig1..6.{png,pdf}` + `FigS1_osm40.{png,pdf}`（零字体告警）、`paper/source_data_v14/`（`97` 系列/`2,286` 行/**`4,295` 数值格 + `742` 文本 `x` 标签分列** = `5,037` 项）、`manifests/v14_{scheduleurm_job_ledger,sha256_receipts,reproduction_verification_receipt}.json`、`evidence_ledger/claim_evidence_ledger.yaml` (`14.0.0`) 及总报 `docs/audits/paper1_v13_to_v14_comprehensive_traceability_and_comparison_report_20261208.md`（严格沿用固定 4 列 `重要性与深度 | 创新与贡献 | 可读性 | 期刊匹配度 | 均分`，自评 `8.00–8.25`，不宣称反超三篇已发表基准）。下节保留 v13.0 历史记录。

## 首篇论文 v13.0 精确 `t=0` 同前缀重放门禁、三纯世界全事件无混合覆盖、同账本 `5,400 s` 零残差 Shapley 探测分解与 *Nature Cities* 定稿（2026-12-08历史）

针对 GPT-6 Astra 对 `daa9ec9/4012f55/2b6122d` 的 14 页、11 组（`D01–D11`）独立审阅报告（`docs/audits/paper1_v12_independent_review_and_revision_plan_20261208.md`），以**真实事前 Git 提交 `ff5e27b`（`2026-12-08 12:09:21 +0800`）**严格早于全部 `v13` HPC 作业锁定方案 `docs/first_paper_v13_exact_causal_and_target_closure_plan_2026-12-08.md` 与零修改仿真工作器 `run_v13_c_exact_causal_worker.py`（仅 2 处纯技术修正：`run_v13_b_existing_c1_audit.py:67` 文件名与 `launch_v13_pipeline.py` `OPENBLAS_NUM_THREADS=1` 线程上限；既有 `v10`/`v11`/`v12` 成稿及历史方案原样保留），逐项闭环 **`D01–D11`** 并完成三项重大诚实科学纠偏，经 `scripts/paper_v13/verify_v13_scientific_integrity.py` 通过 **`TOTAL_ERRORS=0`**（显式声明为有界技术核验，不等同独立同行评审）：

- **形式化与单测（Lean 4 `26/26` + `pytest 41/41`）**：新增 `theorem_6d_average_selection_bias_identity`（`D06`）与 `theorem_6e_exact_shapley_hybrid_policy_decomposition`（`D03`），零警告/零 `sorry`/零自定义公理；`tests/test_v13_scientific_contracts.py` (`10/10`)，合计 `41/41` 通过；参考文献增补 `Lakkaraju et al. (2017)`、`Perdomo et al. (2020)`、`Brown et al. (2022)`（`58/58` 顺排）。
- **既有资产核查 `V13-B`（`v13_b_existing_c1_and_stats_audit.json`）**：补齐 SLC `n=200` Table S8 未舍入精确 Wilcoxon $P$ 值（零 `P=0`）；新增 **`n=20` 动态班次同时 max-`|t|` 公平性表（Table S17）**：SLC 0% 选择性臂 `5/5` 同时严格负（Always/ExAnte `3/5`），SLC 20% `0/6`，**BCN 0% 选择性臂在 `upstream_cross` 上造成显著正伤害（`+3.86 [+0.47,+7.24]` / `+6.89 [+0.67,+13.10]` vs Always 中性 `+1.16`）**；披露 SLC 20% 复用 0% 旁路逻辑回归模型（`7/100` 标签翻转、`AUROC 0.9144→0.9053`、`Brier 0.1534→0.1460`），确认 `ExAnte` 欠触发主因为孤立 **`C_cal` 均值 `+23.79` vs 中位 `+0.67`（35× 右尾偏斜）**（Table S18）。
- **四项事前预注册 HPC 精确重算（同种子反事实重放与 `13,992` 主试验严格分列，不重复计数；`v13` 全部 `0` 重复/`0` 瞬移/`0` 碰撞/`0` 安全违例）**：
  - **`V13-C0` 状态恢复硬门禁（9 叉 / 45 次展开）**：SUMO 1.25.0（`sigma=0.4`）下默认 `saveState`（`0/9`、`1/9` 翻转、最大 `55.85 veh-h`）与 `--save-state.rng true --save-state.precision 8`（`0/9`、`1/9` 翻转、最大 `146.12 veh-h`）均失败；**`common_prefix_replay_t0` 通过 `9/9`（`0.0` 误差，含相对归档 `v12` 延误 `0.0`）**。
  - **`V13-C1-lane` 端点谱系（`12/12` 分片，`600/600` 运行）**：精准命名 `downstream-anchored critical-link queue chain`（`y_chain_25m`，仅 `E_crit`，窗 `(t_0+60, t_0+1200]`），剔除 SLC **`79/200 (39.5%; 79/142 = 55.6% 局部阳性)`**、BCN `7/200 (7/184)`；严格同车道链 **`0/600` 跨车道拼接**（`SLC 63=63, ρ=0.9571`; `BCN 177=177, ρ=0.6532`; `Paris 199=199`）；SLC 无 `blk_slow` 阳性 **`13/13` 严格复通后首次触达**。
  - **`V13-C1-hom` 三纯世界全事件覆盖（`60/60` 分片，`2,880/2,880` 臂-事件，`1,922` `pi_0` + `1,466` `pi_{>i}` = `3,388` 次显式重放）**：清除 `v12` 未存 RNG 重载噪声（`14/174`、`10/156` 翻转）与警报-非警报混合（掩盖 `13–23` 非警报翻转），纠偏 **`+4.4..+5.0 pp` 虚假负覆盖抬升**（SLC 0% `71.5%→67.1%`；SLC 20% `76.4%→71.4%`），探测无 RNG 干扰降至 **`1/33` / `0/26`**；三纯世界下 `Aug. IPW20` 负覆盖为 SLC 0% **`68.2% / 67.1% / 67.0%`**、SLC 20% **`73.0% / 71.4% / 72.8%`**（同世界 `pi_0` 较删失 **`+6.49 pp`, 轨迹 `+5.60 [+0.20,+11.00], P=0.0469`**），后续限流推高**阳性覆盖 `+5.2..+9.5 pp`**；BCN 有 `3–6/320` 阴性且 `100.0%` 覆盖。
  - **`V13-C2-tel` 同账本 `5,400 s` 零残差分解（`60/60` 分片，`480/480` 班次对，`276` 独立运行，最大残差 `0.0`）**：**纠偏 `v12` “81% 策略级联”标签**——BCN（`Aug. IPW20−Cens = +13.96 [+6.42,+21.49], P=7.90e-4; P=44, E=3`）Shapley 探针 **`+14.49 [+7.46,+21.51] (P=4.20e-4)`** vs 内生适应 **`-0.53 (P=0.50)`**，四项前向分解：**窗内 `+1.51 (10.8%)` + 窗后物理恢复长尾 `+9.86 (70.6%, 6.5× 窗内)` + 多探测交互 `+3.08 (22.1%, P=0.0425)` + `adapt|probe -0.49`**（92.7% 为物理恢复尾迹）；SLC 0% (`+48.52`) 与 SLC 20% (`-54.49`, 探 `-27.13` / 适应 `-27.37`) 均跨零。
- **终稿、图件、Source Data 与台账**：`paper/manuscript_v13_nature_cities.{md,tex,pdf}`（14 页，`0` 右溢，`0` 稀疏内页，无 `\textbackslash`，Title `66` ch，Abstract `143` w，Intro `365` w 4 段，Discussion `450` w，MainProse `3,391` w `<= 3,500`，Methods `1,007` w，`58/58` 顺排）、`paper/supplementary_information_v13.{md,tex,pdf}`（18 页，`0` 右溢，`0` 稀疏内页，Notes 1–7 / Tables S1–S20 / Fig. S1）、`paper/figures_v13/Fig1..5.{png,pdf}` + `FigS1_osm40.{png,pdf}`（零字体告警）、`paper/source_data_v13/`（`84` 系列/`1,007` 点/**`2,279` 数值格逐点校验**）、`manifests/v13_{scheduleurm_job_ledger,sha256_receipts,reproduction_verification_receipt}.json`、`evidence_ledger/claim_evidence_ledger.yaml` (`13.0.0`) 及总报 `docs/audits/paper1_v12_to_v13_comprehensive_traceability_and_comparison_report_20261208.md`。下节保留 v12.0 历史记录。

## 首篇论文 v12.0 事前提交预注册、连通队列端点、`saveState` 精确孪生因果分叉与 *Nature Cities* 零行话精修定稿（2026-12-07历史）

针对 GPT-6 Astra 对 `145d5a1/5ef0e93` 的 14 页、11 组（`F01–F11`）独立审阅报告（`docs/audits/paper1_v11_independent_review_and_revision_plan_20261207.md`），先以**真实事前 Git 提交 `daa9ec9`（`2026-12-07 16:17:59 +0800`）**严格早于全部 `v12` HPC 作业锁定方案 `docs/first_paper_v12_decisive_causal_closure_plan_2026-12-07.md`（既有 `v10`/`v11` 原样保留，且诚实将 `v11` `c1_live_r2` 归为修订后开发验证，不回填日期），逐项闭环 `F01–F11`，经 `scripts/paper_v12/verify_v12_scientific_integrity.py` 通过 **`TOTAL_ERRORS=0`**（显式声明为有界技术核验，不等同独立同行评审）：

- **形式化与单测（Lean 4 `24/24` + `pytest 31/31`）**：新增 `theorem_6b_standard_augmented_quantile_threshold`（`F02`: $\lceil(n+1)(1-\alpha)\rceil>n \iff (n+1)a_n < a_d$）与 `theorem_6c_two_world_ht_gap_identity`（`F01`）；`Table S1` 修正 4 处 `F09` 范围映射（`2b` 两角点、`4a` 三账本恒等、`4d` 有限和重排、`5c` 标量余量不等式）并将原始 Lean 函数名移出 SI 至内部档案；`tests/test_v12_scientific_contracts.py` (`9/9`) 回归全部 Astra 人工反例；修复 `launch_v11_pipeline.py` 读写目录不一致并增加 `--dry-run`。
- **三项零新仿真既有资产核查（`V12-B1/B2/B3`）**：
  - `V12-B1`（`v12_b1_existing_live_and_paired_audit.json`, `t45311`）：`5,760/5,760` 唯一事件键（`0` 重复、`960` 外生槽）；按 `n=6` 独立校准历史重聚 `t_5` 95% CI（Paris 自适应与 SLC 20% `PriorCal` 均跨零；BCN `IPW15−Cens = +13.11 [-4.60, +30.82], P=0.156`）；揭示 Paris `28/105 (26.7%)` 未限流标签分歧（`85.1%` 未加权实得 / `46.2%` IPW 重加权实得 / `42.9%` 外部全基准负覆盖）；补齐 SLC `n=200` `b0/b20` 全部 4 格直接配对对比。
  - `V12-B2`（`v12_b2_ngsim_exact_unrounded_gate_audit.json`）：未舍入 `float64`（`eps=1e-9 m`）逐帧穷举 Peachtree 全部 `542/542` 歧义车长实体，**`0` 下门（`L-10`）/`0` 上门（`L+60`）穿越**、共同 `n=147` `[26,26]`（余量 `0.202 m`）/`[16,17]`（`0.071 m`）、并集 `n=148` `[26,27]/[16,18]`，独立证得并集上界 `<= 44.7182 m`。
  - `V12-B3`（`v12_b3_40city_true_directed_and_simplified_wcc.json`，40/40 SHA-256 核验）：`78.38%` 单行动脉段，真实 `oneway` 有向信号链 **`40/40` 城、`14,204` 有向链、城中位 `162.1 m`（`12/23/5`）**；度-2 简化使额外 WCC 骤降 **84.8%（`5,941 → 902`）**，与 40-m 全图路径 **`911`** 相差仅 `0.99%`；静态全球图移入 **SI Fig. S1**。
- **事前预注册 `V12-C1a`（`1,100` 次）+ `V12-C1b` 精确孪生因果分叉（`1,680` 班次 / `6,720` 事件 / `960` 外生槽，总试验 **`13,992` 次** + `1,000` 辅助；`v12` 全部 `0` 重复/`0` 瞬移/`0` 碰撞/`0` 安全违例）**：
  - `V12-C1a`（`22/22` 分片）：15-m 连通队列端点 `y_conn_25m` 剔除 SLC **`79/200 (39.5%)`** 孤立假局部接触（`ρ=0.9496`, cal AUROC `0.9144`）、BCN `7/200`（`ρ=0.6762`, `0.7303`, `cal n_0=11`）；Paris `199/200 (99.5%)` 自动触发事前终止规则停测（零事后换阈值）。
  - `V12-C1b`（`60/60` 分片，**`n=20` 独立 4 班次历史/层**，`t0+69 s` `traci.simulation.saveState` 双分支孪生）：(1) 双世界分歧：`{1}` 警报孪生 vs 全基准分歧 **`15.5%` (`27/174`) / `21.2%` (`33/156`)**，探测后 `pi_{>i}` 干扰 `9.1% / 3.8%`，孪生负覆盖高出 `+3.3..+4.1 pp`（`71.5% vs 68.2%`; `76.4% vs 73.0%`）；(2) 精确探测代价分解：**下游策略级联主导总差**（BCN 总差 **`+13.96 [+6.42,+21.49]`** = 直接 **`+2.65 (19.0%)`** + 级联 **`+11.31 (81.0%)`**；SLC 0% `+48.52` = `+1.25` + `+47.27`；SLC 20% 总差 **`-54.49`** = 直接 **`+3.04`** + 反向级联 **`-57.54`**）；(3) 标准增广 vs 截断 Mondrian：IPW-20% 推低 SLC `α_0 < 1/60` 使增广警报降 `57.8%→54.4%` / `52.8%→48.8%`，BCN 零负探测故完全一致；(4) 决策时 `ExAnte_NetBenefit` 在 BCN（`-14.52%, P=2e-6, 20/20`）与 SLC 0%（`-21.86%, P=0.0296`）追平 `Always_Meter`，**但在 SLC 20% 因单事件 `C_cal=+23.79` 在多事件滞留下漏触发 `46.9%`（`+6.85%` vs `Always -13.30%`，配对差 `-180.86, P=0.0042`）**。
- **终稿、5 主图 + SI Fig. S1、逐点核验 Source Data 与台账**：`paper/manuscript_v12_nature_cities.{md,tex,pdf}`（15 页，`0` 右溢，无主动动词题名 `Physical recovery and selective feedback in urban arterial control` `66` ch，Abstract `145` w，Intro `300` w，Discussion `475` w 3 主题小节 + 单段 `Scope`，MainProse `3,384` w `<= 3,500`，Methods `865` w，`55/55` 顺排，零内部审计行话/历史修 bug 炫耀）、`paper/supplementary_information_v12.{md,tex,pdf}`（13 页，`0` 右溢，Notes 1–7 / Tables S1–S15 / **Fig. S1**，零原始哈希/字节/作业号/UTC 日志）、`paper/figures_v12/Fig1..5.{png,pdf}` + `FigS1_osm40.{png,pdf}`、`paper/source_data_v12/`（`79` 系列/`991` 点/**`2,217` 数值格精确逐点校验**）、`DETERMINISTIC_MS/SI=True`、`manifests/v12_scheduleurm_job_ledger.json`（112 条纯 `v12` 记录）、`evidence_ledger/claim_evidence_ledger.yaml` (`12.0.0`) 及总报 `docs/audits/paper1_v11_to_v12_comprehensive_traceability_and_comparison_report_20261207.md`。下节保留 v11.0 历史记录。

## 首篇论文 v11.0 三重耦合时钟统一闭环、单因素 BCN 析因、统一物理端点与连续双侧 Mondrian 班次定稿（2026-12-06历史）

针对 GPT-6 Astra 对 `8f1f564/1111b6a/a6dd1eb` 的 17 页、30 项（`R01–R30`）独立审阅报告（`docs/audits/paper1_v10_1_independent_review_and_revision_plan_20261206.md`），按预注册方案 `docs/first_paper_v11_unified_clock_scientific_revision_plan_2026-12-06.md` 完整关闭全部 **`R01–R30`**（既有 `v10` 文件原样保留），经 `scripts/paper_v11/verify_v11_scientific_integrity.py` 通过 **`TOTAL_ERRORS=0`**（显式声明门禁为有界技术核验，不等同于独立同行评审）：

- **形式化与回归单测（Lean 4 `22/22` + `pytest 22/22`）**：`formal_proofs/CascadeWaveTheorems.lean` 新增 `theorem_2d_closed_blockage_demand_scaled_monotone_decreasing`（修正 `R11`：$q_{\mathrm{res}}=0$ 时 $s/\bar{w}_{\mathrm{sec}}(\gamma)$ 严格递减）与 `theorem_6a_trigger_conditional_net_benefit`（`R07`：精确选择差），零警告/零 `sorry`/零自定义公理；SI Table S1 逐条披露 22 条引理“已证 vs 未证”边界；`tests/test_v10_scientific_contracts.py` (`12/12`) + `tests/test_v11_scientific_contracts.py` (`10/10`，含永久防回归 `test_10_conformal_quantile_alpha_direction`) = `22/22` 通过。
- **服务端 1-to-1 键唯一性 & 统计补全（`v11_b1_identity_and_stats_closure.json`, `t45029`）**：既有 213 分片 **`8,540/8,540` 唯一键（0 重复）**；静态 IPW 文件 SHA-256 存证（`2fb3f166241f00d2...`, `86,856 B`，未重算）；40 格四象限 `PPV*` 完整披露短事故反例 **`80.34%`**（冻结对称 `SA_WH` 20% 旁路 180 s，`C=+23.45 veh-h`）；精确 $B_A = p_A G_A - (1-p_A)C_A$ 暴露 SLC 0% `FixedHold` **符号反转（朴素 `+5.31` vs 实际 `-29.54 veh-h/次`）**；SLC 分方向同时 max-$|t|$ 95% CI（`0% Dir. ACI {1}` `2/5` 同时负、`20% Always` `5/6` 同时负）；BCN 异质 2–4 车道分层（`2L -10.24%`, `3L -8.75%`, **`4L -2.88% [-7.17,+1.94]` 跨零**）。
- **新增 `2,672` 次真 OSM SUMO（总主试验 `11,212` 次，`0` 重复/`0` 瞬移/`0` 安全违例/`10` 总碰撞告警 [新 `v11` 全为 `0`] + `1,000` 降级辅助）**：
  - **BCN 受控单因素 $2\times 2$ 需求×协议（`800` 次, `t44889..t44904`）**：固定 `P_old` 纯需求效应（`0%`：`NoHold +4.83, FixedHold +38.86, SA-WH +39.32, Gregoire +15.79 veh-h`）；固定 `1,874.9` 纯协议效应（`P_old→P_new`：`-7.57 / -50.77 / -69.59 [20/20 cap] / -30.04 veh-h`）。
  - **三城统一物理端点 `<=25 m` & 4 传感层级（`720` 次, `t44905..t44916`）**：SLC 持续 5-s 接触（`36.3%`）6-m 线圈 `0.7458` / 线圈+受损车道 `0.8107` vs 全街区+车道 `0.8438`；BCN `98.8%` 阳性（与 `rho>=0.65` 一致 `99.58%`）；**Paris `100.0% (240/240)` 退化原样保留**。
  - **真双侧完整 Mondrian 连续 110-min 重叠班次（`1,152` 班次 / `5,760` 阻塞, `t45030..t45053` 修复后独立目录 `c1_live_r2`，排除旧 `t44917..t44961`）**：严格 `C_i={1}`（`0%` 空集触发）；SLC 滞留推高阳性率至 `82.9%/74.6%`，少负校准样本（`n0=17`）使双侧过保守（`-2.64%/-1.27%` vs `always-meter -43.83%/-31.23%`）；BCN `0%`（`100%` 阳性）`always-meter -18.79%`，15% 实时探测付出 **`1.61 pp` 真实物理代价（27 次探测 → `-16.35%`）**；Paris `0%` 全策略净害（`+2.30%..+4.52%`），滞留漂移致负覆盖 `40.5% / 42.9%`。
- **NGSIM 可证混合界 & 40 城有向信号链（`t45027`, `t44887`）**：Peachtree 单调界 `[26,26]/[16,17]`（共同 `n=147`）与 `[26,27]/[16,18]`（并集 `n=148`）；40 城 `2,398` 裁剪操作 = `2,393` 唯一动脉段、`911` 改编 40-m 路径 vs `5,941` 精确 Boeing WCC 额外分量（均不称真实高架）、有向直行 $L_{\mathrm{sig,thru}}$ 覆盖 **`40/40` 城（`11,758` 链，城中位 `164.8 m`，`12 / 23 / 5`）**。
- **终稿、图件、81 系列 1-to-1 Source Data 与溯源台账**：`paper/manuscript_v11_nature_cities.{md,tex,pdf}`（15 页，`0` 右溢，Title `68` ch，Abstract `134` w，Intro `386` w，Discussion `511` w，MainProse `3,489` w `<= 3,500`，Methods `959` w，`55/55` 顺排含 `horvitz1952` 与修正后 `wang2024_nc` 密度方向，28 条禁用术语清零）、`paper/supplementary_information_v11.{md,tex,pdf}`（11 页，`0` 右溢，Notes 1–8 / Tables S1–S14）、`paper/figures_v11/Fig1..6.{png,pdf}`、`paper/source_data_v11/`（`plotted_series_manifest.json` 81/81 系列对齐）、`manifests/v11_scheduleurm_job_ledger.json`（108 条纯 Paper 1 `v11` 记录：`55` 规范 `done` + `24` 排除旧批 + `1` 旧 B1 + `1` 失败 + `27` 排队取消）、`evidence_ledger/claim_evidence_ledger.yaml` (`v11.0.0`) 及总报 `docs/audits/paper1_a6dd1eb_to_v11_comprehensive_traceability_and_comparison_report_20261206.md`。下节保留 v10.1 历史记录。

## 首篇论文 v10.1 深度自查精修、IPW 留出探测修复与官方巴塞罗那 2024 线圈三城同钟迁移定稿（2026-12-06历史）

在 `v10.0`（提交 `8f1f564`）基础上，按对抗式 *Nature Cities* 七维自查结果完成全部 **4 项微瑕疵修复（`BUG-1..4`）**、**`Introduction` (`375` w) & `Discussion` (`524` w) 扩容（`MainProse = 3,412 <= 3,500` w）** 与 **2 项高杠杆科学升级（`V10.1-A` + `V10.1-B`）**，全链路通过 `scripts/paper_v10/verify_v10_scientific_integrity.py`（**`TOTAL_ERRORS=0`**）：

- **形式化与单测升级（Lean 4 `20/20` + `pytest 12/12`）**：`formal_proofs/CascadeWaveTheorems.lean` 新增第 20 条定理 `theorem_5e_ipw_holdout_probe_unbiased_step`（单步 Horvitz–Thompson IPW 留出探测无偏性及无权 $w=1$ 严格衰减，零警告/零 `sorry`/零自定义公理）；`tests/test_v10_scientific_contracts.py` 新增 `test_11`（IPW 无偏期望）与 `test_12`（Grégoire Eq. 5 转向存在指示符 $d_{a,b}$ 与饱和），`12/12` 通过。
- **`BUG-1..4` 精准修复**：(1) `SI Note 2` 加州 2024-11 尖锐 AUROC 表直读 `h2_prospective.lead_10m.ladder` 全部 7 层（含精确 `k_min/k_max` 与 `ECE`）；(2) `Methods` + `SI Note 3 Algorithm S3` 逐符号对齐生产 Grégoire (2015) Eq. (5)/Alg. 1（含 $d_{a,b}=\mathbf{1}[x(a,b)>0]$、$m=2$ 与 `IncAware` $P_b=1$）；(3) `Methods` + `SI Note 5` 明确披露 90-min 连续班次 `Live_Conformal_1` 班内因果单侧 $\alpha_{0,\mathrm{live}}\in[0.005,0.50]$ 更新律；(4) 修正 `Abstract` 量纲措辞、移除修订痕迹词 `"new"`、补齐 SLC 0% 旁路 20-seed 置信区间（`SA-WH Dir [-117.9, +26.4]`、`FixedHold [-121.7, +12.0]` veh-h）。
- **`V10.1-A` — SLC 随机留出探测与 IPW 动作删失修复（`v10_1_slc_holdout_probing_ipw_summary.json`, 1,000 MC seeds）**：无权探测（$w=1$）失败（`q=20%` 阴性覆盖仅 `83.3%`）；**Horvitz–Thompson IPW（$w=1/q$）在 `q=15%`（约 `6.6` 次探测）完全恢复 `90.0% [82.1, 95.7]` 阴性覆盖**（边际 `89.1%`、激增阳性 `88.2%`、`{1}` `22.2%`、PPV `74.7%`），且因抑制过度触发漂移，**`0%` 旁路 `SA-WH Dir` 净延误即便计入探测成本仍从 `-6.32` 改善至 `-7.41 veh-h`**（`20%` 旁路因 `PPV*=0%` 牺牲收益 `-19.45 → -13.51`）。
- **`V10.1-B` — 官方巴塞罗那 2024 `aforaments` 线圈流量与三城同钟迁移（`3,120` 次新真 OSM SUMO，总主试验 **`8,540` 次** + `1,000` 次辅助 = `9,540` 次；`t44765–t44824` `60/60` HPC 分片，`0` 瞬移/`0` 碰撞/`0` 安全违例/`100%` XML 核验）**：
  - 官方 2024 `aforaments`（`v10_1_barcelona_official_aforaments_2024.json`，CKAN 资源 `f24b813b` & `5b2c39d8` SHA-256 存证）：核心站 `4073` & `4063` 12 月工作日均值 `26,784.5 veh/day × K=0.070 → 1,874.9 veh/h`（显式声明 `IMD×K` 转换；下游 `4047` `19,388 × 0.070 = 1,357 veh/h` 吻合旧 `1,350` 合成峰）。
  - **巴塞罗那核心 IMD 4 车道 360-s（`320` 次）**：硬切 `NoHold` 急剧反转至 **`+29.08%` (`0%`) / `+29.90%` (`20%`, `0%` 胜率)**，`SA-WH` `+16.64%/+13.02%`，未告知 Grégoire 接近持平（`+0.64%/+0.81%`）。
  - **三城同钟在线闭环（`6,620` 次 = SLC `3,820` + Paris `1,400` + BCN `1,400`）**：**Paris**（`869.8 vph`, `th=0.45`）AUROC **`0.8273`**，`IPW-20%` 维持 `92.1%` 阴性覆盖并抑漂移 `42.0%→35.9%`，全截流策略净害（`+0.53%..+3.43%`）但 `{1}` **减半误伤**；**Barcelona core-IMD**（`1,874.9 vph`, `95%` 跨 `0.65`, 训练集 p70 `th=0.9737`）AUROC **`0.7359`**，`IPW-20%` 将阴性覆盖 `83.9% → 87.1%`，非全封闭 2–4 车道事故下**柔限流 `SA-WH` 显著省延误 `-11.85 veh-h (-6.39%, 0%)` 与 `-5.12 (-2.92%, 20%)`**（`y=0` 仅 `-0.06`，故 `Always_Meter` 持平先知 `-11.83`），而 `NoHold`（`+9.84%/+8.59%`）与 `FixedHold`（`+5.38%/+5.49%`）严重恶化（`660 s` 安全上限退出：`15–27%` Paris、`37–46%` BCN `SA-WH`）。
- **终稿、6 面板 `Fig5 (a–f)` 与台账**：`paper/manuscript_v10_nature_cities.{md,tex,pdf}`（14 页，`0` 右溢，Title `74` 字符、Abstract `141` w、Intro `375` w、Discussion `524` w、MainProse `3,412` w `<= 3,500`、Methods `1,272` w、`54/54` 顺排文献）、`paper/supplementary_information_v10.{md,tex,pdf}`（11 页，`0` 右溢，Notes 1–7 补齐官方 BCN 线圈、IPW 前沿与双城迁移表）、`evidence_ledger/claim_evidence_ledger.yaml` (`v10.1.0`)、实时 `queue_dump` 全量 226 条作业台账 `manifests/v10_scheduleurm_job_ledger.json`、官方 BCN 2024 原始 CSV（`artifacts/local_data/barcelona_aforaments_2024/`）及完整溯源总报 `docs/audits/paper1_ee28e29_to_v10_1_comprehensive_traceability_and_comparison_report_20261206.md`。下节保留 v10.0 历史记录。

## 首篇论文 v10.0 同目标同钟在线闭环、精确转向级压力基准、Boeing 2025 全球 40 城投影与 *Nature Cities* 终稿定稿（2026-12-05历史）

针对 GPT-6 Astra 对 v9.0（提交 `ee28e29 / 40b2cf1 / 3c0960c`）的 34 页独立审稿报告（`docs/audits/paper1_v9_independent_review_and_revision_plan_20261205.md`），按预注册方案 `docs/first_paper_v10_same_clock_scientific_closure_plan_2026-12-05.md` 完整执行 **V10-0 至 V10-7**，逐项关闭全部 **`I9-01..I9-10` 与 `C01..C09`** 及附录 A–E 问题，全部产物经有界完整性门禁 `scripts/paper_v10/verify_v10_scientific_integrity.py`（`TOTAL_ERRORS=0`）一次性通过：

- **V10-0 — Lean 4 (`19` 条定理) 与 `10/10` 生产反例单测**：`formal_proofs/CascadeWaveTheorems.lean` 增至 **19 条无 `sorry`/自定义公理定理**（修正 `theorem_5a` 删除 `"uniquely"` 并严格限定 `5a/5b/5c` 范围，新增 `theorem_5d_matched_policy_breakeven_ppv`；精确两波公式 $x^* = w(x_0+s\Delta)/(w-s)$ 逐符号对齐 `theorem_1d`）；`tests/test_v10_scientific_contracts.py` **`10/10`** 通过。
- **V10-1 — 三项实证与全球拓扑重建（`gpu2` → `artifacts/remote_evidence/v10_closure_20261205/`）**：
  - **NGSIM (`v10_r1_ngsim_ambiguity_summary.json`)**：Peachtree `542` 车长重叠实体包络（`>=5m: [26,27]`, `>=10m: [16,18]`, max `+44.7 m`）；`Int5 NB` `100` 红灯帧 = **`25` 辆独立车**；Lankershim 三端点分离（**`20/246` 红灯前已跨、`16/246` 复通后仍跨、`0/246` 严格首次跨**）；6-m 线圈严格 `NA`（Peachtree `300s = NA (0/0)`，Lankershim `10s = 0.36% (1/274)`、`30s = 0.89% (1/112)`）。
  - **UDOT Signal 7181 (`v10_r1_udot_matched_boundary_summary.json`)**：5 模型共享同一 CTM 准入入流（`3.864%` 共享上限、**`0.0 veh` 额外差异**，$\Delta x_{\mathrm{eff}}=28.96/29.72\text{ m}$）：`0.6573 → 0.6541 (-0.50%) → 0.5000 (-23.93%) → 0.4590 (-30.18%) → 0.4484 (-31.78%, r=0.634)`。
  - **Boeing (2025) 全球 40 城 OSM 三尺度几何投影 (`v10_r1_40city_boeing_morphology.json`)**：连通分量 25-m 合并（拆分 **`911`** 座高架）+ Liang–Barsky `4×4 km` 严格裁剪（**`2,398`** 条边），**`40/40` 城完整**；`L_all` (`12,826` 块) / `L_sig` (`8,613` 块, `39/40` 城, Nairobi 信号不足) / `L_major` (`5,856` 块) 呈 **5 倍 Band III 跃迁（`10.0% → 50.0%`）**；精准命名 `Africa (n=3)` 并披露 Johannesburg `1,022.2 m` 离群。
- **V10-2 — `1,600` 次精确转向级压力基准与严格同策略 $\mathrm{PPV}^*$（`v10_master_statistics.json`）**：
  - **真转向级有符号 Varaiya (2013 Eq. 21) & Grégoire (2015 Alg. 1)（`640` 次）**：Paris 仍净害（`+4.48%..+19.11%`）；Barcelona（合成高峰 `1,350 veh/h`，**预注册 wave-hold 未获证实**，post-hoc `NoHold -0.73%`）Grégoire 净害（`+9.59%..+10.21%`, `0%` 胜率）而有符号 Varaiya 接近持平（`-0.12%..+3.22%`）；**SLC 重大诚实修正**：未告知精确 Varaiya（`-8.78%`）与 Grégoire（`-8.84%`, `70%` 胜率）远优于旧截断版（`+46.1%..+55.4%`）及局部关停 `IncAware`（`+36.81%/+35.83%`）。
  - **严格同策略 $\mathrm{PPV}^*$（`960` 次）**：`dur=0` 误报下 `FixedHold@20%` **`8.95%`**（`[4.91, 26.87]`，无改道 `13.05%`）、`FixedHold@0%` **`15.70%`**、`SA_WH_Dir@0%` 校准 **`13.06%`** / 冻结 **`24.13%`**、对称冻结 `SA_WH@0%` 永不盈亏平衡；真实短事故 `120/180 s` 下降至 **`0.0%–6.7%`**。
- **V10-3 — `3,820` 次同目标同钟在线闭环（`100%` 真实物理封堵，`CausalClearanceDetector` `200/200` 恢复退出）**：
  - $t_0+60\text{ s}$ 因果 L2 逻辑回归 **AUROC `0.9057`**（激增 `0.9181`）；参考反馈延迟 Mondrian ACI ($\gamma=0.02$) 维持 **`90.5%` 边际 / `86.7%` 阳性 / `92.1%` 阴性（`0.0%` 空集，`PPV 74.4%`）**并在 `+15%` 需求激增下**恢复 `90.0%` 阳性覆盖**（静态 `83.3%`）；**动作删失 ACI** 暴露选择性漂移（阴性覆盖 **`92.1% → 81.4%`**）。
  - **纯 $2\times 2$ 单事故（`N=200`, `2,600` 次）**：`0%` 旁路 `SA_WH_Dir` (`PPV*=13.5%`) 下延迟 ACI `{1}` 削减 `98.6%` 非传播伤害并得严格负 CI **`-12.38 [-23.76, -2.75]` veh-h (`-7.82%`)**；`20%` 旁路 `SA_WH_Dir` (`PPV*=0.0% << p0=30%`) 下 `Always_Meter` **`-39.14 [-60.12, -18.83]` (`-22.63%`, 持平 Oracle `-38.97`)** 优于保守 `{1}` (`-14.42`)；`EqualRate_Prob_MatchedTest` 均值仅差 **`-0.26..-0.30 veh-h`**。
  - **连续 90-min 在线实时预测班次（`40` 班次 = `720` 次，`0` 碰撞）**：`b0_SA_WH_Dir` `Live_Conformal_1` **`-164.54 [-334.60, -30.52]` veh-h/班次 (`-18.4%`)**（稳健跨正常 `-161.3` 与激增 `-167.8`）；`b20_SA_WH_Dir` `Live_Conformal_1` **`-134.67 [-309.29, -6.99]`**（`Always_Meter -236.94`, `>500` 班次 `18→14`）。旧 v9 `1,000` 次降级为 SI Note 7 辅助外生警报压力测试并修正单位（`-11.38 [-67.62, +43.51]` veh-h/班次）。
- **终稿、6 幅主图与完整可追溯产物**：`paper/manuscript_v10_nature_cities.{md,tex,pdf}`（13 页，`0` 右溢，零标点 Title `74` 字符、Abstract `143` 词、MainText `3,246` 词、Methods `1,395` 词、`54/54` 严格顺排文献、零内部黑话，完整披露 Paris 窄阴影反转 `-8.72 pp, P=0.0192` 与具体数据集 ID）、`paper/supplementary_information_v10.{md,tex,pdf}`（9 页，`0` 右溢，Notes 1–7，阅读层级表移出至 `docs/audits/v10_bibliography_verification_archive.md`）、`paper/figures_v10/Fig1..6.{png,pdf}`、`paper/source_data_v10/Source_Data_Fig1..6.csv` + `Source_Data_Dictionary.csv`、台账 `v10.0.0` 及溯源报告 `docs/audits/paper1_3c0960c_to_v10_comprehensive_traceability_report_20261205.md`。下节保留 v9.0 历史记录。

## 首篇论文 v9.0 全球 40 城真实 OSM 形态学图谱、1,000 次动态多事件闭环 SUMO 验证与 *Nature Cities* 终稿跃迁定稿（2026-12-05历史）

在 v8.0（提交 `ee28e29`）基础上，完成全部三项 *Nature Cities* 高杠杆升级（**支柱 1 文献体例精修 + 支柱 2 全球六大洲 40 城真实 OSM 形态学图谱 + 支柱 3 1,000 次连续 `5,400 s` 动态多事件闭环 SUMO 验证**），全部产物一次性通过有界门禁 `scripts/paper_v9/verify_v9_scientific_integrity.py`（`TOTAL_ERRORS=0`）与 `10/10` 项契约单测：

- **支柱 1 — 最近邻文献直面定位、Barcelona 需求透明披露、Table 1 操作定律与 Methods 扩容**：正文开篇直接定位并区隔 **Wu & Liu [25]**、**Liu et al. [26]**、**Han & Gayah [27, 28]**、**Kouvelas et al. [46]**；明确披露 Barcelona Eixample 采用真实 OSM Cerdà 几何 + 合成校准高峰流量 `1,350 veh/h`（对比 SLC 实测 `1,396.5 veh/h`、Paris 实测 `869.8 veh/h`）；正文嵌入 **Table 1（三模态街区形态学与不确定性操作定律表）**；Methods 扩容至 **`1,251` 词**，Discussion 升级为面向全球不同街区形态与信号层级的城市基础设施投资与治理准则。
- **支柱 2 — 全球六大洲 40 城真实 OpenStreetMap 双尺度动脉形态学几何投影（`artifacts/remote_evidence/v9_elevation_20261205/v9_global_40city_osm_morphology.json` & `Fig. 6`）**：对全球 6 大洲 40 座城市核心区（`4.0 × 4.0 km = 16 km²`）真实 OSM 干道网执行 `25 m` 路口合并与跨 way-ID 拓扑链追踪（严格剔除 `deg == 1` 边界断头），提取 **`12,803` 条全交叉街区（$L_{\mathrm{all}}$）**与 **`6,669` 条主次干道街区（$L_{\mathrm{major}}$）**（显式界定为几何投影而非 40 城微观仿真），3 座 SUMO 锚点城市精准标定光谱（Paris `107.0/172.8 m`、Barcelona `107.8/195.8 m`、Salt Lake City `220.0/473.2 m`），揭示**欧美短街区（欧洲全交叉 `60.9%` Regime I）vs 亚洲/非洲宽街区超网格（亚洲主干道 `59.6%` Regime III）的地理分化**以及**信号分层驱动的 4 倍 Regime III 跃迁（$L_{\mathrm{all}}$ `10.0%` $\to$ $L_{\mathrm{major}}$ `40.0%`）**。
- **支柱 3 — `1,000` 次连续 `5,400 s` 动态多事件闭环真实 OSM SUMO 验证（`v9_dynamic_closed_loop_master_summary.json` & `Fig. 5b`）**：通过 `scheduleurm` 在 HPC（`t44494–t44513`, `20/20` 分片）运行 `100` 配对班次 $\times$ `5` 触发策略 $\times$ `2` 控制模式 = **`1,000` 次 90 分钟连续班次（`3,000` 警报时段）**，逐行对齐 v8 控制器并直接从加州 `2024-11 Info-2` 停时延迟 Mondrian ACI 实证联合混淆矩阵抽样（`0` 重复/瞬移/安全违例/碰撞，`maxG = 78/86 s`，100% 需求哈希不变）：
  - 全部 `82` 个无事故正常班次（`0` 倾覆）：共形 `{1}` 削减 **`91.3%`**（`20%` 旁路：`+44.5 -> +3.9 veh-h/班次`）与 **`90.7%`**（`0%` 旁路：`+29.1 -> +2.7 veh-h/班次`）误报延误（`100%` 胜始终截流）；
  - 全部 `100` 班次配对比较：共形 `{1}` 胜始终截流 **`94.0%`**（`20%` 旁路，中位 `-43.4 veh-h/班次`，Wilcoxon $P = 1.9 \times 10^{-12}$；胜不弃权 `83.0%`，$P = 6.6 \times 10^{-10}$）与 **`90.0%`**（`0%` 旁路，中位 `-27.5 veh-h/班次`，$P = 2.2 \times 10^{-9}$；胜不弃权 `80.0%`，$P = 3.1 \times 10^{-9}$）；
  - 重尾双稳态死锁倾覆（`>500 veh-h`）分离缓解机制：`20%` 旁路下共形 `{1}` 是唯一均值净省延误策略（`-11.4 veh-h/班次`，倾覆班次 `8 -> 5`），而 `0%` 旁路下长时 `420–480 s` 阻塞即便在完全先知 `Oracle` 下也有 `7/100` 班次倾覆（基准 `5/100`，均值 `+62.2`），证明空间旁路分流对多小时级尾风险韧性不可或缺。
- **终稿、6 幅封面级主图与 100% 非抽样 Source Data**：`paper/manuscript_v9_nature_cities.{md,tex,pdf}`（Title `76` 字符、Abstract `143` 词、Main Text `3,409` 词、Methods `1,251` 词、`50/50` 核验文献、原生嵌图且 `right_margin_overflows = 0`）、`paper/supplementary_information_v9.{md,tex,pdf}`（Notes 1–7，`right_margin_overflows = 0`）、`paper/figures_v9/Fig1..6.{png,pdf}`、`paper/source_data_v9/Source_Data_Fig1..6.csv`、台账 `v9.0.0`、`v9` 终态作业台账（`40/40 done`）及 `9eb025e/11698ca → v9.0` 全链路可追溯总报告 `docs/audits/paper1_9eb025e_to_v9_comprehensive_traceability_and_comparison_report_20261205.md` 全部闭环。下节保留 v8.0 历史记录。

## 首篇论文 v8.0 科学闭环、零调参第三城巴塞罗那迁移与 H2→H3 闭环共形耦合定稿（2026-12-05历史）

针对 GPT-6 Astra 对提交 `9eb025e/11698ca` 的 42 页独立审稿报告（`docs/audits/paper1_v7_independent_review_and_revision_plan_20261205.md`），按方案 `docs/first_paper_v8_scientific_closure_and_transfer_plan_2026-12-05.md` 完整推进 **V8-0 至 V8-6**，从底层数学/代码/统计逐项关闭全部 **24 项审稿发现（`F01–F24`）**，并新增**零调参第三实景城 Barcelona Eixample 迁移**与 **H2→H3 闭环共形弃权耦合**两大统合支柱，全部产物经有界一致性门禁 `scripts/paper_v8/verify_v8_scientific_integrity.py`（`TOTAL_ERRORS=0`）与 `8/8` 项反例回归测试一次性验收通过：

- **V8-0 — Lean 4 (`18` 条定理) 与 6 大审稿反例回归单测**：`formal_proofs/CascadeWaveTheorems.lean` 扩充至 **18 条无 `sorry`/无自定义公理定理**（新增精确 $O(n\log n)$ 最坏 AUROC 秩交换极值引理 `theorem_5a`、原版 Grégoire 2015 Eq. (5) 满容量饱和恒等式 `theorem_5b`、逐相位连续绿时上界不变式 `theorem_5c`）；`tests/test_v8_scientific_contracts.py`（`8/8` 通过）直接回归全部 6 组人工反例（含 $2^M$ 精确 AUROC、停时延迟反馈、`134 s > 86 s` 方向超绿夹具、原版 Varaiya/Grégoire、NGSIM `Lane_ID=0` 桥接与物理车身线圈、UDOT 5 模型逐拍守恒及 Barcelona 实景 SUMO 冒烟）。
- **V8-1 — 关系连接、聚类推断与实证全量修正（`artifacts/remote_evidence/v8_audit_20261205/`）**：
  - **UDOT Signal 7181（`v8_r1a_udot_relational_cluster_summary.json`）**：精确 May 2018 BIFF8 关系连接（`Signals ⋈ Approaches ⋈ Detectors`, `VersionID=1923`）确认 **NB Ph2 = `2` 严格直行 (`ch 19,20`) + `1` 直右 (`ch 21`)**、**SB Ph6 = `3` 严格直行 (`ch 32,33,34`)**；诚实撤回 v7 未聚类 2 车道楔形对比（精确 2L/3L 容量下 `0/5,471` 常规周期达均匀 $\Psi \ge 1$，且 2 车道敏感性在 `day×approach` 聚类后暴露南北向流量混杂 `P = 0.409`），同时确认 `43.5% (202/464)` 先行检测器到达首次发生在开绿后（中位 `+19.0 s`），并在精确 2L/3L 下以 **5 模型独立逐拍守恒**（含 `CycleAvg_108s_Rolling` 与 `3.86%–3.95%` 未准入流量账，质量误差 $\le 3.67 \times 10^{-10}$）稳定解耦脉冲门控（`PointQueue -24.4%`）与有限波速传播（`Newell-LTM -29.9%`, `Godunov-CTM -31.5%`, $r = 0.634$）。
  - **NGSIM 0.1 s 分时段 `v_length`、`Lane_ID=0` 桥接与解耦 6 m 物理车身线圈（`v8_r1b_ngsim_session_lane0_loop_summary.json`）**：消解 `1,659` 例跨时段 `vehicle_id` 碰撞、桥接 `114,613 + 14,307`（Peachtree）与 `3,708 + 194`（Lankershim）路口内部行、诊断 `1245-0100 Int5 NB`（`100` 次红灯穿越，中位距绿 `8.9 s`）；Peachtree `27/148 >= 5 m`、`18/148 >= 10 m`（最大 `+44.7 m`, `0` 越界）；物理车身 6 m 线圈清晰分离自由流车队错报（`10 s` `FPR 10.7%–18.4%`, 匹配时长 `FNR 0.0%`）与粗粒度时间冲刷漏报（`300 s` `FNR 68.2%` Peachtree / `46.7%` Lankershim）。
  - **Paris 精确配对 McNemar & Austin 剔除原始事故污染安慰剂**：Paris（`N=149`）`38.26% vs 24.16%`（`1.58×`，精确双侧 McNemar $P = 0.00246$，按日聚类差值 `[+4.79, +23.45] pp`）；Austin 剔除 `187` 例原始事故污染候选后余 `N=50` 干净对（`18.0% vs 20.0%`, McNemar $P = 1.0$）。
- **V8-2 — 固定时序回放、停时成熟、精确 $O(n\log n)$ 尖锐 AUROC 界与延迟反馈 ACI（`v8_r2_ca_stopping_sharp_summary.json`）**：加州 5 月（`72,348` 发布、`99.69%` 可观测、`67,249` 配对、挽救 `150` 长事故假阴性）；停时标签成熟在 `2024-11` 挽救 `4` 例阳性（`13,940` 可观测、`29 = 0.21%` 删失）。精确 $O(n\log n)$ 尖锐界验证 `Info-2` **`0.7484 [0.7451, 0.7495]`**（ECE `0.0071`，统一填补 `[0.7465, 0.7482]` 严格内嵌于尖锐界！）、`Info-3` `0.7583 [0.7551, 0.7595]`；停时延迟反馈 Mondrian ACI（$\gamma = 0.01$，阳性/阴性中位滞后 `20/60 min`）经验达到 **`89.99%` 边际 / `89.58%` 阳性覆盖（`0.0%` 空集，持平即时先知 `89.58%`）**，通过 `56.95%` `{0,1}` 弃权将单点 `{1}` PPV 提至 **`26.69%`**（$\alpha \in [0.05, 0.20]$ 为 `33.16%–20.92%`）。
- **V8-3 — `900` 次忠实原版控制、零调参巴塞罗那实景迁移与 H2→H3 闭环耦合（`v8_r3_faithful_sumo_master_summary.json` & `manifests/v8_scheduleurm_job_ledger.json`）**：`35/35` 分片、`41` 个 scheduleurm 任务（`t44407–t44447`）、`0` 缺失/瞬移/安全违例/连续最大绿超限（`maxG <= 86/58/68 s`）、原版 **Varaiya (2013)** 与 **Grégoire et al. (2015) Eq. (5)/Alg. 1**（零 `up_inc_coupling`）：
  - **三城形态学保持定律（Paris `86–140 m` $\to$ 零调参 Barcelona Eixample `115–159 m` $\to$ SLC `402 m`）**：`0%` 旁路下忠实原版 Varaiya/Grégoire 在**全部三城显著净害**（SLC `+46.1%..+55.4%*`，Paris `+12.1%..+21.3%*`，Barcelona `+10.9%..+11.7%*` `0%` 胜率）；`20%` 平行旁路下，短街区 Paris 仍无法击败固定配时（`+1.4%..+5.7%`）；中尺幅零调参 **Barcelona Eixample**（`151 m` 清空仅 `38 s`）由主动截流无保持 **`Upstream_NoHold -0.73% [-1.20, -0.21]`**（`75%` 胜率，上游横街 `-10.5%`）显著优于固定配时，`SA_WH` 将 `Passeig de Gràcia` 降 `-18.2%*` 并 `100%` 胜原版 Grégoire (`-8.94%*`)；宽街区 **SLC `700 East`**（`402 m` 清空 `89 s`）需完整清障后波传保持 **`Upstream_FixedHold -38.62% [-54.67, -14.56]`**（`0.0` 未进入，`5/6` 车类 CI 严格为负，`bypass_diverted -8.1% [-28.0, +7.4]` 诚实披露跨零）。`0%` 旁路逐相位安全单向相位（`maxG <= 86 s`）使 `SA_WH_Dir` 达 `-11.6%`（冻结）/ `-23.9%`（校准，`80%` 胜率），显著胜 `Gregoire_Dir (+46.8%)` 达 **`-39.8% [-61.6, -3.3]`**。
  - **H2→H3 闭环共形耦合**：SLC 正常日误报截流增延 `+6.57` 至 `+7.10 veh-h`（`0%` 胜率），确立精确盈亏平衡 PPV **`8.7%`**（`20%` 旁路）与 **`13.4%`**（`0%` 旁路单向）；耦合加州 `Info-2`（基础率 `8.95%`）显示始终截流单向净害 **`+2.35 veh-h/次`**，而仅对延迟 Mondrian ACI 单点 `{1}`（`PPV 26.7%`）行动并弃权 `{0,1}` 将净效益翻转为净节省 **`-0.87` 至 `-2.10 veh-h/次`**！
- **V8-4 至 V8-6 — 零套话 *Nature Cities* 终稿、分面 3 城 GIS 主图、100% 非抽样 Source Data 与零右溢 PDF**：`paper/manuscript_v8_nature_cities.{md,tex,pdf}`（Title `76` 字符、Abstract `149` 词、Main Text `2,981` 词、Methods `591` 词、`50/50` 文献含 TraffiDent DOI `10.52202/085713-2796`、`right_margin_overflows = 0`）、`paper/supplementary_information_v8.{md,tex,pdf}`（`right_margin_overflows = 0`）、逐像素目检 5 幅主图 `paper/figures_v8/Fig1..5.{png,pdf}`、100% 全量非抽样 `paper/source_data_v8/Source_Data_Fig1..5.csv`、台账 `v8.0.0` 及 24 项溯源对照报告 `docs/audits/paper1_v7_to_v8_scientific_closure_and_comparison_report_20261205.md` 全部闭环。下节保留 v7.0 历史记录。

## 首篇论文 v7.0 深度独立审稿后全面科学闭环、正式信号日志/延迟反馈 ACI 与教科书级 SUMO 基准定稿（2026-12-04历史）

针对 GPT-6 Astra 对提交 `96966bd/1938d93` 的深度独立审稿报告（`docs/audits/paper1_v6_independent_review_and_revision_plan_20261204.md`），按方案 `docs/first_paper_v7_post_audit_scientific_closure_plan_2026-12-04.md` 完整推进 **V7-0 至 V7-6**，从底层代码、实证口径、延迟反馈在线校准到教科书级控制算法与零套话 *Nature Cities* 写作实现全链闭环，全部产物经强化一致性门禁 `scripts/paper_v7/verify_v7_scientific_integrity.py`（`TOTAL_ERRORS=0`）与 `10/10` 项生产契约测试一次性验收通过：

- **V7-0 — Lean 4 (`15` 条代数与守恒定理) 及生产路径契约单测**：`formal_proofs/CascadeWaveTheorems.lean` 扩充至 **15 条无 `sorry`/无自定义公理定理**（新增任意初始排队 $x_0 \ge 0$ 推广 `theorem_1d`、归一化有界 Grégoire 压力 $\tilde{\psi}_\beta(\rho) \in [0, 1]$ 良定性与严格单调性 `theorem_4c`、Common-OD 有限视界系统占用时间守恒 `theorem_4d`），显式限定其证明范围为代数不等式与守恒恒等式（非 PDE 熵解或闭环稳定性）；`tests/test_v7_scientific_contracts.py`（`10/10` 通过）直接测试生产代码函数（发布时刻未来篡改不变性、延迟反馈最小堆 `t_avail <= t_issue`、Paris `0.20 m` 碎片长度加权密度 $\in [0, 1]$、`argmax` NEMA 安全、解耦需求/改道 RNG、BIFF8 RK 解码与精确 Fisher 检验）。
- **V7-1 — 正式信号日志与多城实证口径完全对齐（`artifacts/remote_evidence/v7_audit_20261204/`）**：
  - **UDOT Signal 7181（`v7_r1a_udot_biff8_atspm_summary.json`）**：纯 Python 完整 OLE2+DIFAT+BIFF8 矩阵解析全部 `21` 张表（32,965 检测器行）；核实 **`0` 次 `EC 105` 主动抢占进入**（仅 `33` 次 `EC 102/104` 输入请求，绝不称为紧急抢占）；严格因果 5 s 尾随均值 + `EC 1 / EC 10` 正式相位下 `5,471` 个工作日傍晚干净周期显示：阴影楔形区一般到达 `13.31% vs 7.79%`（`1.71×`, Fisher $P = 5.05 \times 10^{-6}$），**严格开绿后首次到达 `5.50% (38/691)` vs `3.43% (164/4,776)`（`1.60×`, Fisher $P = 0.0095$，中位滞后 `28.0 s` [IQR `18.2–49.2 s`] vs `18.0 s`）**；统一匹配 30 m 停车线区 4 模型守恒（全局最大质量误差 $\le 6.96 \times 10^{-10}$）清晰解耦脉冲释放（`PointQueue -28.8%/-28.0%`）与有限波速传播（`Newell-LTM -34.2%/-33.9%`，`Godunov-CTM -35.1%/-35.0%`）。
  - **NGSIM 0.1 s 分时段与官方 FHWA 信号日志（`v7_r1b_ngsim_01s_official_summary.json`）**：按帧基准严格分离双 15 min 时段（Peachtree `873,887` 行、Lankershim `1,607,319` 行）、100% 匹配官方 `v_length`、逐车道车尾连续排队；Peachtree 全面对齐官方 FHWA `BG_Thru/BR_Thru` 信号日志（停车线运动一致率 `81.5%`，主进口道 `91.2–95.7%`）：`28/148 (18.9%)` 车道周期开绿后较红灯全程峰值再增 $\ge 5\text{ m}$、**`18/148 (12.2%)` 再增 $\ge 10\text{ m}$**（中位 `+14.8 m`, 滞后 `+5.2 s`; 最大 `+43.9 m` 达 `69.7 m`, `L=126.0 m`），同时诚实报告 15 min 非事故片段内 **`0/148`（Peachtree）与 `0/246`（Lankershim）严格越过官方上游 `Int_ID` 边界**；分时段虚拟固定线圈 FNR：`43.9% -> 100.0%`（Peachtree）、`28.3% -> 80.4%`（Lankershim）。
  - **Paris 1:1 严格配对与 Austin 方向溯源**：Paris（`Europe/Paris` + 严格过去 45 天基线，`N=149` 1:1 配对）`38.26% vs 24.16%`（`1.58×`, $P = 0.0122$，1-h 阴影 `20.13% vs 18.12%`, $P = 0.77$）；Austin（`America/Chicago` CDT，`123 vs 114`）`19.51% vs 19.30%`（$P = 1.0$，其中仅 `1` 对显式门牌方向、`122/113` 对单向检测器链）。
- **V7-2 — 发布时刻队列、Manski 最坏界与真实延迟反馈在线 ACI（`v7_r2_ca_issue_time_delayed_aci_summary.json`）**：覆盖 5 个加州月份（含全新前瞻留出 **`2024-11`**，`72,348` 发布合格事件，`99.69%` 可观测，`67,249` 1:1 配对，挽救 `126` 例长事故假阴性）：5 个月上游拥堵 `2.39–2.77×`、广义阴影 `1.69–1.99×`、楔形无条件超额 `1.87–4.67×`（`2024-11` 为 `2.92×`）。在 `2024-11`（`13,969` 发布、`13,931` 可观测、`0.27%` 不可观测）上， strictly real-time `Info-2` HGB 达 **`0.7478`（Manski 界 `[0.7467, 0.7473]`，ECE `0.0103`）**，`Info-3` 达 **`0.7611`（`[0.7604, 0.7606]`，30-epoch MLP `0.7519`）**，对比后验严重度上限 `0.8520`。**真实延迟反馈 Mondrian ACI（$\gamma = 0.01$，`t_avail <= t_issue`，阳性中位核验延迟 `20.0 min`/阴性 `60.0 min`）**在 `Info-2` 维持 **`89.98%` 边际与 `89.63%` 阳性覆盖（`0.0%` 空集）**，显式揭示 **`56.23%` 弃权 `{0,1}` 集合**（`Info-3` `53.83%`，距即时先知仅差 `0.30 pp`）及完整 $\alpha \in \{0.05..0.20\}$ 覆盖—弃权前沿。
- **V7-3 — `3,280` 次清单全核验、教科书标准控制与 Common-OD 守恒 SUMO 基准（`v7_r3_fair_sumo_master_summary.json`）**：`54/54` 分片、`2,820` 未见测试 + `440` 独立固定网格 DEV 校准 + `20` 基线等价预检全部通过清单核验（`0` 缺失/多余/重复、`0` 瞬移、`0` 安全违例、`global_max_rho_observed = 1.0`、解耦需求/改道 RNG 验证通过）。统一 **Common-OD 有限视界超额行程时间**（计入绕行额外自由流距离）：
  - **Paris `Bd Saint-Germain` (`0%` 旁路，`N=30`, `0` 碰撞)**：忠实教科书 `argmax` 实现的 `Varaiya_MP_Std (+15.64%*)`、`Varaiya_MP_IncAware (+23.25%*)` 与归一化 `Gregoire_CA_BP_Std (+16.28%*)` 均造成显著净害；`SA_WH (+2.25%)` 显著击败三者（`-11.58%*` 至 `-17.04%*`），但单廊道控制仍无法优于固定配时（向关键/上游横街转移 `+18.3 / +21.1 s/veh`）。
  - **Salt Lake City `700 East`**：无旁路无单向时 `Local_Retiming (+43.38%*)` 与 `Varaiya_MP_IncAware (+59.38%*)` 净害，对称 `SA_WH (+20.53%)` 受阻于对向北行截流；一旦引入 **`20%` `500 East` 旁路改道（`N=20`）**，`SA_WH` 达 **`-38.02% [-54.72, -12.78]`**（`20/20` 种子 `0.0` 未进入，**全部 6 类群体一致性 Pareto 改善**）；一旦赋予**等动作空间南向单向相位（`0%` 旁路，`N=20`）**，`SA_WH_Dir` 达 **`-37.11% [-51.42, -15.39]`**（`0.0` 未进入，**全部 5 类群体统计显著 Pareto 改善 `-20.7%..-67.0%`**，显著击败 `Gregoire_Dir (+17.00%)` 达 **`-46.25% [-60.89, -22.45]`**，`85%` 胜率）。
  - **Suite A1/A2 因果解耦与 9 点时延扫描**：固定几何持续时长扫描（SLC `180–540 s`）与受控双因子分解（`L_up = 150..450 m` × `fixed/matched` 相位差）直接证明朴素街区长度扫描被绿波相位差重算强烈混杂（`L=150 m` `SA_WH` 从 `-11.71%` 反转为 `+67.99%*`，`L=450 m` 从 `-28.06%` 反转为 `+15.53%`）；9 点 $\tau_{\mathrm{blind}}$ 扫描证实 `Gregoire` 全程净害而 `SA_WH` 呈非单调周期谐波交互。
- **V7-4 至 V7-6 — 零套话 *Nature Cities* 终稿、逐像素目检 5 幅主图、全子图 Source Data 与相对路径 PDF**：主文 `paper/manuscript_v7_nature_cities.{md,tex,pdf}`（**Title `72` 字符 $\le 90$，Abstract `149` 词 $\le 150$，无 `## Introduction`，Main Text `3,493` 词 $\le 3,500$，Methods `1,040` 词 $\le 3,000$，`50/50` 核验文献且修正 `Diakaki, C.` / `NGSIM 2017` / `Nie et al. 2008` / `Samandar 2023`**，100% 相对路径 `figures_v7/Fig*.pdf`）、补充材料 `paper/supplementary_information_v7.{md,tex,pdf}`（含 50 篇文献透明核验层级表与 `gamma = 0.01` 代码同步）、5 幅逐像素目检图 `paper/figures_v7/Fig1..5.{png,pdf}`、全 `19/19` 子图 `paper/source_data_v7/Source_Data_Fig1..5.csv`、证据台账 `v7.0.0` 及完整审稿溯源对照报告 `docs/audits/paper1_v6_to_v7_scientific_closure_and_comparison_report_20261204.md` 全部闭环。下节保留 v6.0 历史记录。

## 首篇论文 v6.0 独立审稿后决定性实证、Lean 4 形式化证明与严格公平仿真闭环（2026-12-04历史）

针对 GPT-6 Astra 对提交 `39219f3` 的系统独立审稿报告（`docs/audits/paper1_v5_independent_review_and_revision_plan_20261203.md`），按修订方案 `docs/first_paper_v6_post_audit_revision_plan_and_pipeline_2026-12-04.md` 完整推进 Stages **R0–R6**，逐项根治传播、观测与干预三类边界漏洞，全部产物经非循环门禁 `scripts/paper_v6/verify_v6_scientific_integrity.py`（`TOTAL_ERRORS=0`）与 `9/9` 项 `pytest` 单元测试一次性验收通过：

- **R0 — Lean 4 (v4.36.0) 机器形式化证明与零泄露单测**：`formal_proofs/CascadeWaveTheorems.lean`（0 `sorry`、0 自定义公理、退出码 0）严格证明 `Theorem 1a–1c`（显式归功 Taylor et al. 2017 Eq. 10，区分开区间非零阻断与零测度掠过）、`Theorem 2a–2c`（精确割线界 `[1.9491, 2.4951] m/s` 及需求耦合非单调反例 $s/\bar{w}_{\mathrm{sec}}: 9/17 \to 67/1287$）、`Theorem 3` 与 `Theorem 4a–4b`；`tests/test_v6_zero_leakage_and_clock.py` 验证未来篡改逐比特不变性、长事故等长窗标签挽救、精确 Union-Find 与 `America/Chicago` 夏令时。
- **R1 — 决定性验证 #1（0.1 s 物理开绿—队尾实证与严格因果多城档案，`artifacts/remote_evidence/v6_audit_20261204/`）**：
  - **USDOT FHWA NGSIM** 9 信号连续轨迹（Peachtree `873,887` 行，Lankershim `1,607,319` 行，严格直行）：物理开绿后连续队尾增长 $\ge 10\text{ m}$ 占 `17/32` (`+22.6 m`) 与 `8/44` (`+31.4 m`, $w=4.00\text{ m/s}$)，直接观测到 Lankershim `sec 3 SB (L=165.2 m)` 开绿后队尾 `108.4 -> 145.3 m (+36.9 m)` 并于 **`+16.5 s`** 首次越过上游路口阈值；直接量化虚拟固定线圈相对物理队尾的错标率 `40.4%–60.7%`（10 s FPR `44.1%–66.1%`，300 s 达 `83.3%`）。
  - **UDOT Signal 7181**：BIFF8 解析 `All Important tables.xls` 确认 10 路口通道；33 次硬件优先抢占（5 次开绿后首达滞后 `+17.9..+96.8 s`）与 `4,280` 干净周期（阴影楔形区到达率 `13.28% vs 7.74%`, `1.72×`, $P<10^{-5}$）；统一停车线区域容量算子下 4 模型守恒重评（`Godunov CTM -31.7% / -34.6%`, 质量误差 $\le 5.19 \times 10^{-10}$）。
  - **Songdo / Paris / Austin 严格限定**：Songdo 两两重叠仅 `60–109 s`（三口 `0 s`），限定为单进口道局部运动学；Paris 严格 `Europe/Paris` IANA + 过去 45 天因果基线（`38.65% vs 24.16%`, `1.60×`，1-h 阴影 `20.86% vs 18.12%`）；Austin 严格 `America/Chicago` + 无歧义方向配对（`22.36% vs 19.88%`, $P=0.68$ 零结果）。
- **R2 — 决定性验证 #2（零泄露前瞻 California H1/H2 与未曝光 `2024-10` 一次评估，`v6_r2_ca_zero_leakage_summary.json`）**：严格前月基线（`p04->p05`, `p09->p10`）、冻结 `2023-04` 通道、精确 Union-Find、挽救 `122` 例长事故假阴性、全延展窗安慰剂排除；4 个月（`57,837` 例含未曝光 `2024-10`）上游拥堵 `2.28–2.65×`、广义阴影 `1.61–1.91×`、楔形无条件超额 `1.64–3.25×`（并列披露条件比例波动）。在**全新未曝光 `2024-10`** (`n=14,859`, `1,395` 阳性 = `9.39%`) 上，10 min 因果阶梯达 LR `0.7323`、**HistGB `0.7612` (ECE `0.0044`)**、MLP `0.7388`（拆分后验：仅知时长 `0.7591` vs 完整严重度 `0.8368`）；揭露朴素边际分裂共形仅 `3.80%` 阳性覆盖（`99.3%` 报 `{0}`），**Mondrian 类别条件共形恢复 `89.72%` 边际与 `90.75%` 阳性覆盖**，**在线 ACI (Gibbs & Candès 2021)** 逐日追踪 `90.03%`。
- **R3 — `3,120` 次严格等动作空间、等延迟、精确守恒 SUMO 仿真（`v6_r3_fair_sumo_master_summary.json`，`0` 瞬移/`0` 安全违例/全量守恒）**：
  - **Suite A 单网络因果蓄车扫描**（`L_up=120..480 m`, `L_crit=300 m`, `N=20`, `700` 次）：揭示双侧蓄车边界——`120–180 m`（`+33.0%..+69.4%`）与 `480 m`（`+32.6%`）对称截流净害，`250–350 m` 关键区 `SA_WH` 达 `-10.1%` 与 **`-40.2%`**（`0.0` 未进入，胜过刚性保持与 `CA_MP_Gregoire`）。
  - **Suite B 实景 OSM（SLC 精确南向重流 `1,396.5 vph` & Paris `Bd Saint-Germain`，`N=30` 未见种子 + Suite C 独立 DEV 校准 `480` 次 + 改道/时延/单向附录 = `1,940` 次测试）**：无改道时 `Local_Retiming (+48.6% / +20.2%)` 与 `Queue_MP (+133.5% / +19.8%)` 造成显著净害；Paris 短街区全部 6 种单廊道控制均相对固定配时净害（`SA_WH +7.8%`，削减关键横街 `-19.1 s/veh` 却将 `+70.9 s/veh` 移至上游横街）；SLC 开启真实 `500 East` `20%` 旁路改道后 **`SA_WH` 达统计显著 `-53.1% [-65.2, -29.7]`、`0.0` 未进入（`20/20` 种子）**；SLC 等动作空间单向相位附录中 `CA_MP_Gregoire_Dir` 达 `-32.9%`（`80%` 胜率）优于 `SA_WH_Dir (-6.3%)`；9 点 `tau_blind` 证实两城非单调周期谐波交互，放弃普适单阈值悬崖。
- **R4–R6 — *Nature Cities* 官方体例定稿、相对路径 XeLaTeX PDF 与非循环门禁**：主文 `paper/manuscript_v6_nature_cities.{md,tex,pdf}`（**Title `72` 字符 $\le 90$，Abstract `149` 词 $\le 150$，无 `## Introduction`，Main Text `3,481` 词 $\le 3,500$，Methods `860` 词 $\le 3,000$，`48/48` 核验文献**，100% 相对图像路径 `figures_v6/Fig*.pdf`）、补充材料 `paper/supplementary_information_v6.{md,tex,pdf}`、逐像素目检 5 幅主图 `paper/figures_v6/Fig1..5.{png,pdf}` 与 `paper/source_data_v6/Source_Data_Fig1..5.csv`、证据台账 `v6.0.0` 及审稿溯源报告 `docs/audits/paper1_v6_post_audit_revision_and_verification_report_20261204.md` 全部闭环。下节保留 v5.0 历史记录。

## 首篇论文 v5.0 *Nature Cities* 终极投稿重塑版与封面级实景 GIS 视觉升级闭环（2026-12-03历史）

经用户批准执行**选项 A（v5.0 *Nature Cities* 投稿终极重塑版）**，全面根治三轮深度自查挖出的最后残留问题（含参考文献 `[^7]` 误写、旧 `v4.0/t43937` 标签、篇幅超标、仅 11 篇文献、缺失强制投稿声明及图表缺少实景城市地图空间冲击力），所有交付资产落盘并一次性通过严格门禁 `scripts/paper_v3/verify_v5_integrity.py` 与 `14/14` `pytest` 单元测试：

- **严格对齐 *Nature Cities* Article 官方投稿体例与篇幅规范（`paper/manuscript_v5_nature_cities.md` & `.pdf`）**：
  - **Abstract 精确压缩至 `144` 词（≤ 150 词硬限）**；**Main Text（Introduction + Results + Discussion）精确重构至 `3,446` 词（≤ 3,500 词硬限）**，正文彻底清除内部 GPU 任务号（`t43938` 等）与版本工程代号；
  - 扩充至 **`60/60` 篇全量核验、严格顺序编号的跨学科权威参考文献**（彻底纠正 `TraffiDent` NeurIPS 2025 为 `Gou, X. et al.` 并补齐 `Fonod et al. 2025` `Transp. Res. Part C 178, 105205`）；
  - 补齐全部 *Nature* 强制栏目（`Data Availability`、`Code Availability`、`Acknowledgements`、`Author Contributions`、`Competing Interests`）与 `Extended Data Table 1`；在 `Methods` 与 `paper/supplementary_information_v5.md` 中透明披露 SLC 双向 `g_nb` vs `Sym` 动作自由度差异、SLC 保守一周期波速 $w=4.5\text{ m s}^{-1}$（`107 s`）与 `Dir Wave-Hold` `tau_blind` 锁死扫描口径。
- **全部 5 幅主图升级为 *Nature Cities* 杂志封面级视觉体系（`paper/figures_v5/Fig1..5.{png,pdf}` + `paper/source_data_v5/Source_Data_Fig1..5.csv`）**：
  - **Fig. 1（`2×2` 非对称 Hero 排版）**：首次将 Theorem 1b 信号绿信比扩展 $\bar{w}(\gamma)\approx\gamma w_{\mathrm{free}}$ 与 **Songdo 1 s 全 21 腿实测波速分布**并置可视化（误差 `<4%`），并配齐三城去混杂与 UDOT 0.1 s 四模型守恒；
  - **Fig. 4（`2-row` 封面级实景 GIS 压轴主图）**：通过 `scripts/local/extract_v5_real_osm_spatial_maps.py` 提取 `5` 种子（`301..305`）高峰阴影窗口（`t = 780..1260 s`）逐边真实占有率（`artifacts/remote_evidence/v4_flagship_20261202/v5_real_osm_spatial_occupancy.json`），直接渲染在 **100% 真实 OpenStreetMap 盐湖城 `700 East`（宽网格 + `900 East` 旁路）与巴黎左岸 `Bd Saint-Germain`（奥斯曼密街网 + 左岸旁路）精确街网几何**上，配合底部 Controlled 6-Signal、Real-OSM 去混杂锁死率与 95% CI 森林图；
  - **Fig. 5（`1×3` 双层缩放）**：新增独立高分辨 `Fig. 5c` Real-OSM 双城缩放子图（左轴 Paris 精确总延误 `%` + `80 s` 周期拍频，右轴 SLC `600 S` 去混杂锁死率 `3.46% -> 19.28%`），彻底解决实景曲线被压扁问题；全套图去除厚重圆角气泡框并经逐图像素目检零重叠。
- **双册 XeLaTeX 投稿 PDF 终稿与溯源报告**：`paper/manuscript_v5_nature_cities.pdf` 与 `paper/supplementary_information_v5.pdf`（`scripts/paper_v3/build_nature_v5_pdfs.py` 编译并逐页目检），证据台账升级至 `v5.0.0`，完整演进与五轮自查修改溯源报告落盘于 `docs/audits/paper1_v3_to_v5_evolution_and_audit_traceability_report_20261130_20261203.md`。下节保留 v4.1 历史记录。

## 首篇论文 v4.1 零容忍法医级物理修复、实景 OSM 精确重算与最终闭环（2026-12-03历史）

经用户批准执行**选项 1（v4.1 零容忍法医修复 + 实景 OSM 物理重算 + 全链 A/B 类彻底根治）**，针对 v4.0 二次深度法医自查暴露的全部 **8 项隐患（3 项 A 类硬误写/矛盾/代码断链 + 5 项 B 类口径/代理简化/统计过强/信息不对称）**完成 100% 根治，所有新证据落盘于 `artifacts/remote_evidence/v4_flagship_20261202/`，并通过升级版严格反作弊门禁 `scripts/paper_v3/verify_v4_integrity.py` 与 `14/14` 项 `pytest` 单元测试。

- **3 项 A 类硬伤彻底根除**：
  1. **UDOT B3 逐进口道 `Conf` 误写与最大质量守恒误差**：主文与 SI 精确修正为 `track_b3_udot_clean_summary.json` 原值（`Ph2 NB Conf`: `0.3159 / −36.15% / r=0.6285`；`Ph6 SB Conf`: `0.2978 / −44.98% / r=0.7109`；全进口道/双分片全局最大质量守恒误差 $\le 5.19 \times 10^{-10}$）。
  2. **SI Note 2 摘要表 vs Note 5.5 内部矛盾**：彻底统一两处对 `seed=999`、SLC 原始 OSM 内部节点轻微告警碰撞（`92/380 = 0.24/run`, `0` 瞬移/`0` 违例）与 Paris 实景（`seed=999` 边界未进入 `3/1,822 = 0.16%`，全 `360` 次 `0` 碰撞/`0` 瞬移/`0` 违例）的表述，纳入 `verify_v4_integrity.py` 自动化互斥门禁。
  3. **代码库与脚本路径断链**：将 **Theorem 1b** 正式实现为 `SignalizedWaveScale` 与 `compute_signalized_wave_extension()` 写入 `src/cascade_pinn/v3/wave_shadow_theory.py` 并纳入 `tests/test_v31_deconfound_and_ctm.py` 单元测试（`14/14` 通过）；修正主文 Data & Code Availability 指向真实脚本 `scripts/remote/v3_s3_s4/run_v4_real_osm_sumo_20seed.py` 与 `verify_v4_integrity.py`。
- **5 项 B 类物理/统计/公平性深层升级（含 `gpu2` `740` 次实景 OSM 重算：`t43938` SLC `380` 次 + `t43939` Paris `360` 次，`N=20` 种子 `301..320`）**：
  1. **精确有限视界未进入延误**（$\sum [\text{sim\_end} - t_{\mathrm{depart}}]$ 彻底取代统一 `300 s/veh` 近似，分列 `loaded_delay` 与 `unentered_delay`）+ **MUTCD 许可式 `'g'` 左转安全相位解析**。
  2. **去混杂锁死率指标**（分母归一化的 `crit_lockup_pct` = `% of CROSS_G blocked` + 独立于绿信比的 `crit_spill_occ_s`）彻底消除 `CROSS_G` 时长差异混杂。
  3. **新增真正等信息对照组 `Strong_MP_IncAware`**（共享与 `Regime-B` 相同的 $\tau=30\text{ s}$ 延迟事故派发标志），在物理层将**信息价值**与**控制结构机制**干净解耦：
     - **SLC 实景 `700 East` (`1.91 × 5.31 km`, `368` 边/`28` TLS，`t43938`)**：`Regime-B Sym Wave-Hold` 达**统计显著总延误削减 `−30.91% [-50.25, -3.80]`**、去混杂锁死率骤降 **`−77.4% [-87.5, -64.6]`**（`16.71% -> 3.78%`）、`crit_spill_occ_s −44.8%*`、且实现 **`20/20` 种子 `0.0` 未进入**！显著击败纯队列 `Strong-MP`（`+26.43%`, 直接配对 `−45.35% [-59.50, -22.40]`）；`Strong_MP_IncAware` 在宽街区凭借事故信息追平总延误（`−32.81% [-52.72, -4.89]`, `0.0` 未进入），但 `Sym Wave-Hold` 仍将其锁死率再砍半（`3.78%` vs `8.14%`）。
     - **Paris 实景 `Bd Saint-Germain` (`2.64 × 1.30 km`, `196` 边/`38` TLS，`t43939`, `0` 碰撞/`0` 瞬移/`0` 违例)**：局部 `Regime-A`（**`+7.43% [+5.61, +9.25]`**）、纯队列 `Strong-MP`（**`+10.68% [+7.05, +15.36]`**, 锁死率暴增 `+185.7%*` 至 `23.28%`）**乃至等信息 `Strong_MP_IncAware`（`+7.24% [+4.13, +12.37]`, 锁死率暴增 `+139.7%*` 至 `19.53%`）全部造成统计显著净害！** `Regime-B Sym Wave-Hold` 直接配对显著击败 `Strong-MP`（**`−7.23% [-11.02, -4.28]`**）与 **`Strong_MP_IncAware`（`−4.25% [-8.64, -1.23]`**）且稳住锁死率（`8.01%` vs 基线 `8.15%`）；透明披露 `86–140 m` 超短街区额外保持溢出（`+3.11%*` vs `No-Hold −0.41%`）与 `80 s` 协调周期拍频（全部 `9/9` `tau_blind` 点完整入表入图，含 `30 s: +2.68%` 与 `300 s: −1.10%` 谐波谷，而越过 $T_{\mathrm{cascade}}=130\text{ s}$ 后在 `180/240/420 s` 达统计显著净害 `+7.16%/+3.48%/+5.13%`）。
  4. **Austin 15 min 信号干道诚实统计校准**：主文/SI/Fig. 1b/Fig. 3c 明确标注 `N=200 vs 157` 属**方向一致性**（双侧 Fisher 精确检验 $p = 0.24 / 0.27$ 未达 `0.05`，碰撞层 `p = 0.21`）、完整披露 `<=30 min` 滞后安慰剂对照（`68.2%` vs `72.7%`, 同为中位 `15.0 min`）、并明确标注 `2021-03` 留出仅含 `k = 2` 例阳性回溢（OOT AUROC `0.6184` 无统计信息量，Fig. 3c 仅绘 `DEV n=189`）。
  5. **廊道+旁路 GIS 子网尺度定位与封堵口径透明化**：全篇明确 Tier 3B 为**廊道+真实并行旁路 GIS 子网**（适配 6 min 单事故 `0.4–1.2 km` 传播半径，区别于全城宏观 MFD 动态配流），并清晰区分 Tier 3A 双车道封堵与 Tier 3B 全向封堵物理设定。全部 5 幅主图、Source Data、证据台账（`v4.1.0`）与双册 XeLaTeX PDF 已同步重编验收。下节保留 v4.0 历史记录。

## 首篇论文 v4.0 *Nature Cities* 旗舰版全面升级、实景 OSM GIS 闭环与 XeLaTeX PDF 完稿交付（2026-12-03历史）

经用户批准执行**选项 2（v4.0 *Nature Cities* 旗舰升级 + 完稿编译 PDF）**，全部 2 项突破性升级 + 5 项深层精修 + 双册发表级 XeLaTeX PDF 编译已 100% 实证落盘于 `artifacts/remote_evidence/v4_flagship_20261202/`，并通过自动化门禁 `scripts/paper_v3/verify_v4_integrity.py`、完整全子图 `Source_Data_Fig1..5.csv` 与 `14/14` 项 `pytest` 单元测试。

- **突破 #1 — 真实 15 min 信号化城市干道实证（Austin, Texas，`scripts/local/analyze_austin_v4.py`）**：接入 `data.austintexas.gov` 379 万行 15 min 蓝牙行程（`v7zg-5jg9`）、911 警察事故（`dx9v-zd7x`）与 1,347 处信号灯（`p53x-x73x`），剔除高架高速、验证 UTC$\to$CST/CDT 时区对齐（$S_0$ 在 `lag=0` 精确阶跃）、严格门牌-路段匹配与事前自由流筛选。`2019 DEV`（`May+Oct`, `115` 信号路段, `60` 条 2-hop 链, 均距 `1.10 km`, `N=200` vs `157` 安慰剂）在精确 $\Delta$-matched 下复现回溢 **`23.0%` vs `17.8%` (`1.29×`**, 碰撞层 `28.6%` vs `21.0% = 1.36×`) 与清障后广义阴影 **`11.0%` vs `7.0%` (`1.57×`**, 狭义 `1.66×`, `<=30 m` 滞后 `68.2%`, 中位 `15.0 m`)；诚实披露疫情后低流量 `2021-03` 留出（$S_0$ 自身仍达 `2.41×`, 但 `1.1 km` $S_1$ 降至噪声 `7.3% vs 13.5%`）及 15 min 蓝牙零重叠 H2 阶梯坍塌至 **`0.5798 / 0.6184`**（直接实证 H2 混叠上限）。
- **突破 #2 — 100% 真实 OpenStreetMap GIS 双城 SUMO 1.26 压力测试（Tier 3B，`t43936` SLC `360` 次 + `t43937` Paris `340` 次 = `700` 次，全新 `N=20` 种子 `301..320`，100% 等信息 $\tau=30\text{ s}$ 延迟守卫，1.00× 未缩放实街流量，0 瞬移/0 违例）**：
  - **Salt Lake City 实景 `700 East` (UT-71, `368` 边/`28` TLS + 实景 `900 East` 旁路，透明披露原始 OSM 内部节点 `96` 次轻微告警碰撞 = `0.27/run`)**：`Regime-B Sym Wave-Hold` 将关键 `600 South` 横向锁死暴降 **−75.3%**（`173.8 -> 43.0 s`, 低于等信息 `Strong-MP 134.3 s` 达 `3.1×`、低于 `Regime-A 194.6 s` 达 `4.5×`，直接配对 vs `Strong-MP`: `−14.29% [-32.51, +1.05]`）；叠加实景 `900 East` `B1 20%` 改道后锁死再降至 **`21.3 s (−86.1%)`**、总延误 `−27.91%`、实现 **`10/10` 种子 `0.0` 未进入死锁**；`tau_blind` 扫描使 `600 S` 锁死从 `50.7 s` 单调升至 `212.2 s`。
  - **Paris 实景 `Boulevard Saint-Germain` (`196` 边/`38` TLS + 实景左岸旁路，挂接 `opendata.paris.fr` 逐街实测永久线圈 `Bd St-Germain 1,092.7 vph` / `Bd St-Michel 554.1` / `St-Jacques 400.4` / `Monge 219.7` / `Rennes 159.2`，`0` 碰撞/`0` 瞬移/`0` 违例)**：局部 `Regime-A`（**`+6.72% [+3.90, +9.45]`**, 锁死翻倍 `92.7 s`）与等信息 `Strong-MP`（**`+5.94% [+3.11, +8.57]`**, 锁死暴增三倍 `163.2 s`, `B1/B2` 仍显著净害 `+6.18%/+7.18%`）均造成**统计显著净害**；上游 `Regime-B No-Hold` 达**统计显著减缓 `−2.02% [-4.31, -0.24]`**（未进入降 `25%`）；`Sym Wave-Hold` 直接配对显著击败 `Strong-MP`（**`−4.42% [-5.97, -2.85]`**），同时诚实揭示奥斯曼 `86–140 m` 超短上游街区蓄车有限（额外固定 `64 s` 保持较 `No-Hold` 溢出 `+3.35% [+1.86, +5.25]`）；9/9 `tau_blind` 扫描验证从 `0 s` 显著减缓（**`−2.72% [-4.91, -1.05]`**）越过 $T_{\mathrm{cascade}}=130\text{ s}$ 在 `180 s` 翻转为**统计显著净害 `+3.74% [+0.81, +6.13]`**。
- **五项深层精修（Cures #1–#5）与完稿 PDF**：
  - **Theorem 1b 信号化绿信比扩展**：推导 $\bar{w}(\gamma) \approx \gamma w_{\mathrm{free}}$，从第一性原理精确解释高速 `5.0 m/s` 到 Songdo 信号干道实测 `2.386 m/s` 的尺度跃迁（误差 `<4%`），并诚实说明 CA `w=5.0 m/s` 参数化口径。
  - **统一 $\Delta$-matched 零重叠 H2 阶梯（`t43930`）**：Fig. 3a 与 Fig. 3c 锁定完全一致目标，`Strict 10 m` `Info-0..3` 为 `0.5977 -> 0.6235 -> 0.7272 (+0.104) -> 0.7478 / 0.7458`（`ECE 0.0083–0.0099`，严格冻结 `2023->2024` 90% 共形覆盖 **`89.74%`**，60% 拒识 **`0.8314`**）。
  - **洁净单版本 UDOT 多进口道（`t43929`）**：剔除 `7181 Ph6` 历史重复通道 `'43'`，主标定 `n_lanes=2`（并附 `n_lanes=3` 敏感性），质量守恒误差 $\le 8.92 \times 10^{-11}$：`1 s Godunov CTM` RMSE **`0.3261 (−38.34%, r=0.6319)`** DEV / **`0.3069 (−40.57%, r=0.6697)`** Conf，池化阴影 **`35/51 (68.63%)`** & **`31/36 (86.11%)`**（合计 `66/87 = 75.9%`）。
  - **全子图 `Source_Data_Fig1..5.csv` + 逐图目检 5 幅 300-DPI PNG/矢量 PDF + 双册 XeLaTeX 完稿 PDF**：输出 **`paper/manuscript_v4_nature_cities.pdf`** 与 **`paper/supplementary_information_v4.pdf`**（通过 `scripts/paper_v3/build_nature_v4_pdfs.py` 编译并逐页目检），证据台账升级至 `v4.0.0`。下节保留 v3.2 历史记录。

## 首篇论文 v3.2 零容忍法医级最终闭环完成（2026-12-02历史）

经用户批准执行选项 A（v3.2 零容忍最终闭环，Tracks A2–D2），彻底根除二次法医自查暴露的全部红线隐患（SI 表 3.1 CA 2024 安慰剂记忆误写、Track C 隐蔽 `×0.80` 流量缩放与 smoke 种子重合、2024 共形校准切半泄露、Fig. 3a 跨版本分母混用、UDOT 单进口道及 `Detectors.csv` 多版本通道重复计数），全部证据落盘于 `artifacts/remote_evidence/v32_audit_20261202/`，并通过**自动化主文/SI 文本—JSON 逐字核验门禁** `scripts/paper_v3/verify_v32_integrity.py` 与全部 12 项 `pytest` 单元测试。

- **Track A2（`t43923`）**：修正并程序化锁死 CA 2024 精确安慰剂值（`N=13,853`, 回溢 `4.62% [4.28, 4.95]`, 广义阴影 `2.74% [2.47, 3.02] = 2.00×`, `<=15 m` 滞后 `48.55%`, 诚实披露 2024 楔形区条件安慰剂仅 `13/15 = 86.67%` 小样本分母而无条件超额仍达 `2.24×`）；严格冻结 `2023 -> 2024` 分裂共形分位数（零 2024 泄露，90% 目标实测覆盖 **`89.73% / 89.80%`**，冻结 60% 选择性拒识 AUROC 达 **`0.8195 / 0.8301`**）；统一 Fig. 3a 为 $\Delta$-matched 级联网格（`DEV N=3,550`: `97.2% -> 37.8% -> 1.2%–6.3%`）。
- **Track B2（`t43928`，通道去重纠偏）**：在 10 路口全量 `Detectors.csv` 按直行通道严格去重后覆盖全部 **2/2 合格双检测器进口道**（`7181 NB Ph2 380 ft` + `SB Ph6 390 ft`, `n=28 DEV / 18 Conf` 进口道日，质量守恒误差 `<= 2.36e-10`）：池化 **`1 s Godunov CTM`** 10 s RMSE **`0.3378 / 0.3182`**（相对周期平均降 **−39.68% / −41.24%**，$r=0.575/0.617$），双进口道均优于 `Spatial Newell-LTM`（`−27.3% / −28.5%`）与 `Pulse Point-Queue`（`−27.2% / −28.5%`）；池化 0.1 s 上游清障后阴影达 **`24/30 (80.00%)`** (`DEV`) 与 **`11/12 (91.67%)`** (`Conf`, 中位滞后 `80 s`, p90 `160 s`)。
- **Track C2（`t43926` SLC + `t43927` Paris，1,000 次无缩放盲测 SUMO 1.26，全新 `N = 20` 种子 `201..220`，零缩放/零挑参/0 碰撞/0 瞬移/0 违例，精确 2,000 次配对自助法 95% CI）**：
  - **1.00× 原始未缩放实流参数化**（SLC `1,396.5 vph` EB / `862.3` WB / `328.4` 横向；Paris `1,408.1 vph` EB / `774.5` WB / `310.0` 风格化横向），双城统一 **`360 s` 双向直行双车道封堵**与纯物理下界 `g_EB = g_min`。
  - **宽街区 SLC（`350 m`）**：清障波保持（`Wave-Hold`）实现统计显著延误削减（定向 **`−43.35% [-63.84%, -9.06%]`**, `C3 −65.49%`, 死锁率 `45% -> 20%`; 对称 **`−58.26% [-73.74%, -34.06%]`**, 死锁率骤降至 `5%`，小幅领先等信息 `Strong-MP −51.73% [-72.54%, -21.48%]`），显著击败局部 `Regime-A`（`−10.36% [-51.16%, +55.90%]`）与无保持 `No-Hold`（`−20.40% [-49.79%, +27.05%]`，跨零不显著），`B1 20%` 改道保持显著（`−54.64% [-75.49%, -18.83%]`），并诚实披露 `B2 40%` 高改道自缓解过截流边界。
  - **短街区过饱和 Paris（`180 m`, 未缩放 `1,408.1 vph`, 基线死锁 `80%`）**：诚实揭示**短街区上游蓄车耗尽相变边界**——定需求下任意单一廊道信号方案（含 `Strong-MP +3.30% [-21.6%, +34.6%]`, `J3` 锁死 `424 s`; `Regime-B Dir Wave-Hold −11.39% [-29.3%, +6.6%]`, 锁死最低 `127.7 s`）95% CI 均跨零；一旦开启 `B1 20%` 并行旁路改道，`Strong-MP`（`−33.30% [-55.1%, -13.9%]`）与 `Regime-B`（`−10.41% [-26.8%, -1.6%]`）均恢复统计显著收益。
  - **双城全 9/9 $\tau_{\mathrm{blind}}$ 视界反转均达统计显著净害**：越过 $\tau_{\mathrm{blind}}/T_{\mathrm{cascade}} \approx 1$ 后双城均转为 95% CI 严格为正的净害（SLC `420 s`: **`+2.82% [+1.04%, +5.60%]`**, 中位配对 `+10.12%`; Paris `180–300 s`: **`+15.71% [+1.76%, +37.06%]`** 至 **`+18.09% [+5.52%, +38.75%]`**, 死锁升至 `95%`）。
- **Track D2 全链同步与自动化核验**：主文 `paper/manuscript_v3_nature_cities.md`、补充材料 `paper/supplementary_information_v3.md`、全部 5 幅重绘并目视逐图审计通过的 300-DPI PNG + 矢量 PDF（`paper/figures_v3/Fig1..Fig5`）、`Source_Data_Fig1..5.csv` 与 `evidence_ledger/claim_evidence_ledger.yaml`（`v3.2.0`）全部同步闭环。下节保留 v3.1 历史记录。

## 首篇论文 v3.1 法医级审计整改与全链加固闭环完成（2026-12-02历史）

经用户批准执行 v3.1 外科式全面整改（Tracks A–D），彻底根除 v3.0 法医自查暴露的全部 3 项红线硬伤与 5 项方法/口径瑕疵，严格遵守“零删点、零基线混拼、零事后挑参、零时间窗重叠、完整披露反证与失效边界、分离原始一次性盲测 `t43855` 与 v3.1 审计后确证”治理原则，全部证据落盘于 `artifacts/remote_evidence/v31_audit_20261202/` 并通过自动化反作弊核验脚本 `scripts/paper_v3/verify_v31_integrity.py` 与 12 项 `pytest` 测试。

- **Track A 去混杂 H1 + 零重叠 H2 + Paris 诚实审计（`t43913`）**：
  - California 精确 $\Delta$-matched 后窗 `[t_c, t_c+Δ]`（50/50 零对称）：Real 回溢 **12.37%** (`DEV`, `N=28,698`) / **12.90%** (`Conf 2024`, `N=14,333`) vs Placebo **4.34% / 4.60%**（**2.85× / 2.79×**）；广义阴影 **5.28% / 5.48%** vs **2.70% / 2.80%**（**1.96×**）；`<=15 min` 滞后高度集中 **72.48% / 73.16%**（中位 `10/5 min`）vs Placebo **49.60%**（`20 min`）。理论阴影楔形区是**唯一** Real 条件阴影率高于 Placebo 的区间（**68.29% vs 63.16%**, `+5.13 pp`）；定长分层 `10–20 min`（`N=8,907`）达 **4.64×**（楔形区 **82.61% vs 53.85%**, **5.28×**），长事故 `65–240 min` 收缩至 `1.12×`；21 格真实 2D 经验相图（`Phi in [1.0,1.5]`）随 $s_{\mathrm{back}}/w$ 呈现 **11×** 阴影超额跃升（`+0.85 pp -> +9.52 pp`）。
  - 严格零重叠 H2 阶梯（`0.0%` 目标-特征重叠）：`Strict 10 m lead`（`N=27,788/13,864`）`Info-0..3` 为 `0.605 -> 0.629 -> 0.725 (+0.096) -> 0.740/0.741`（`ECE 0.008–0.011`，90% conformal 覆盖 `89.0%`，60% 选择性拒识提升至 `0.821/0.836`，`Info-4` 事后上限 `0.825/0.820`）；`Strict 5 m lead` 为 `0.612 -> 0.641 -> 0.712 (+0.071) -> 0.736/0.737`。
  - Paris 110 天诚实审计：混池时 $\rho_0$（`0.6178`）与 $\Psi_{\mathrm{wave}}$（`0.6164`）持平；按日间（`0.599/0.585 > 0.550`）、夜间（`0.688 > 0.673`）或定长 `3–6 h`（`0.708 > 0.694`）分层后波记忆指标恢复占优。
- **Track B UDOT 四模型守恒 + 10 路口混叠 + Songdo 全 21 腿审计（`t43914` + `t43916`）**：
  - UDOT 0.1 s `Signal 7181`（质量守恒误差 `< 5.16e-10`）：**`1 s Godunov CTM`** RMSE **`0.3485 / 0.3289`**（相对周期平均降 **−37.48% / −40.62%**，$r=0.622/0.663$），优于 `Pulse Point-Queue`（`−29.9% / −32.6%`）与 `Spatial Newell-LTM`（`−27.0% / −29.6%`）。全廊道 10 路口（`n=548` 通道日）混叠曲线：`10 s: 100% -> 30 s: 69.6% -> 60 s: 47.6% -> 5 m: 11.9% -> 15 m: 7.7% -> 60 m: 4.8%`。
  - Songdo 全部 6 会话 **21 腿**无删节分布：$s_{\mathrm{back}}$ 中位 `1.644 m/s`（IQR `[1.377, 1.947]`），$w$ 中位 `2.386 m/s`（`[2.335, 2.810]`），$s_{\mathrm{back}}/w$ 中位 `0.678`（`[0.604, 0.807]`，透明保留异常腿 `B_AM3 leg_4 = 1.123`）；池化虚拟线圈 `30 m` 最优（$r=0.681$），最优布设与 $Q_{90}$ 正相关（$r=+0.486$）。
- **Track C 双城 6 路口+并行旁路实流校准 SUMO 1.26 矩阵（`t43922`，416 次仿真，8 相同配对种子 `101..108`，`0` 碰撞/`0` 瞬移/`0` 安全违例）**：
  - 事前实流校准双城均达 **`GEH < 5 = 100.0%`**（SLC `MAPE 1.74%`, Paris `MAPE 3.76%`, 事前锁死 `0 s`）。
  - SLC（`350 m`）：`Regime-B Dir Wave-Hold`（预指定 `g_ratio=0.35`, 保持至 $t_c + L/w$）降集合总延误 **−62.39%**（配对 `−27.99% [-59.1, -6.4]`）、`C3` 横向 **−82.67%**、`J3` 锁死 `0.1 s`、`unent = 0.0`（方差较基线降 `22×`、较 No-Hold 降 `13×`）；定需求下 `Strong-MP (tau=30 s)` 为 `−66.04%`，但 `B1 20%` 动态改道下失稳（`+1.1%` 集合 / `+85.3%` 配对, `197.8 s` 锁死）而 `Regime-B` 保持 `0.0` 死锁（`−47.4% / −42.8%`）。
  - Paris（`180 m`）：`Regime-B` 波前截流显著击败 `Regime-A`（`−12.6%`）与等信息 `Strong-MP`（`−15.5%`, `J3` 锁死翻倍至 `465.5 s`），其中 `Sym Wave-Hold` 达 **−54.53%**（配对 `−40.13%`, 锁死降 `96.6%` 至 `7.8 s`）、`Dir Wave-Hold` 达 **−40.29%**（`C3 −59.72%`）；诚实披露高改道（`B1 20% / B2 40%`）下短街区固定廊道截流失灵（`+0.2% / +21.0%`），需结合自适应横向分配（`Strong-MP −53.8% / −35.4%`）。
  - **全部 9/9 $\tau_{\mathrm{blind}}$ 零删点坍塌悬崖**：双城按 $\tau_{\mathrm{blind}}/T_{\mathrm{cascade}}$ 归一后全部 18 点无删节坍塌至 $\tau_{\mathrm{blind}}/T_{\mathrm{cascade}} \approx 1$（SLC `420 s` 净害 `+3.62%` 集合 / `+7.76%` 配对；Paris `90 s` 断崖跌至 `−14.3%` 并在 `240–300 s` 转为 `+6.1% / +12.8%` 净害）。
- **Track D 文稿、图件、证据台账与自动化门禁**：主文 `paper/manuscript_v3_nature_cities.md`、补充材料 `paper/supplementary_information_v3.md`、5 幅 300-DPI PNG + 矢量 PDF 主图（含 Fig. 2a 真实 2D 经验热图与 Fig. 5 9/9 零删点）`paper/figures_v3/Fig1..Fig5.{png,pdf}`、5 份 CSV `paper/source_data_v3/Source_Data_Fig1..Fig5.csv` 与 `evidence_ledger/claim_evidence_ledger.yaml`（含显式 `counterevidence` 与 `failure_domains`）全部更新同步。下节保留 v3.0 历史记录。

## 首篇论文 v3.0 全管线（Stage S0–S6）端到端闭环完成（2026-12-02历史）

首篇论文 v3.0 单核物理主线（目标期刊 *Nature Cities*，备选 *Nature Communications*）已按批准方案完整执行 **Stage S0–S6** 全部科学实验、一次性盲测验证、初稿、补充材料、发表级矢量化插图与 Source Data 打包，全过程严格遵循“零旧人工合成数据、100% 开源免邮件数据、下载 I/O 与科学计算解耦、`max_auto_retry=0`、事前冻结 `DEV/LOCKED_TEST` 一次性解锁、Scheduleurm 小拉取”治理规则。第二篇（守恒可微 LTM/CTM + 神经事故/改道闭合）按计划延后至首篇投稿后启动。

- **Stage S0 零邮件开源多城数据入库（`gpu2:/home/erzhu419/NaturePaper_PINN_ST_runs/v3_stage_s0/`）**：全部校验通过（MD5 / ZIP CRC32）：California `TraffiDent`（`t43800`，16 线程 HTTP 206 ZIP64 Range 提取，16,972 站点，2023 May/Oct `DEV` + 2024 May `LOCKED_TEST`）；Paris Open Data v2.1（`t43707`/`t43795`，2,977 条有向信号化干道弧，98.7% 具备 2-hop 上游链，110 天 `DEV` 786 万行 + 21 天 Nov 2026 `LOCKED_TEST` 100 万行）；Salt Lake City UDOT 0.1 s ATSPM（`t43699`/`t43700`，Zenodo `8229485` 10 个连续协调路口）；Songdo 1 s 航拍轨迹（`t43703`，Zenodo `17924857` 仅 HTTP 206 提取 6 个目标 CSV 101.6 MB，6/6 CRC32 精确通过，严格遵守 km/h $\to$ m/s 换算与不跨 hover 追踪 ID 规则）；Melbourne SCATS（`t43708`/`t43767`，完成 2025-10-04/05 DST 缺测时钟审计：`V07`–`V11` 为 100% `-1` 空白）。
- **Stage S1–S3 实证机制图谱（H1 + H2，`DEV`）**：
  - California `TraffiDent` 2023 `DEV`（`t43829`，`N=28,693` 独立母事件 vs. `28,353` 时空匹配安慰剂）：上游回溢 **13.41%** vs. **5.54%**（**2.42×**）；清障后广义回溢阴影占传播链 **49.23%** `[47.72%, 50.84%]`，严格狭义清障后阴影 **35.72%**（中位滞后 **10.0 min**）；理论阴影楔形区（$1 - s_{\mathrm{back}}/w \le \Phi < 1$）条件阴影率达峰值 **77.06%**（超临界 $\Phi \ge 1$ 为 **45.50%**）；$\Psi_{\mathrm{wave}}$ 相对静态 $\Phi$ 提升 AUROC **+0.0274**；H2 可操作视界由 **98.4%**（`300 m, 1 m, 0 rep`）骤降至 **39.2%**（`5 m + 5 m rep`）与 **1.1%–5.7%**（`60 m`）；严格因果 `Info-0..Info-3` 5 折 OOF AUROC 为 `0.6135 -> 0.6457 -> 0.7631 (+0.1174!) -> 0.7764`。
  - Paris 110 天信号路网 `DEV`（`t43830`，`N=325` 独立封路 vs. `344` 安慰剂）：上游回溢 **27.08%** vs. **12.21%**（**2.22×**；日间 **35.94%** vs. **17.61%**；夜间 **21.32%** vs. **8.42% = 2.53×**），$\Psi_{\mathrm{wave}}$ 提升 AUROC **+0.0269**（夜间 **+0.0303**）；60 min 采样导致清障后阴影被混叠。
  - Salt Lake City UDOT 0.1 s（`t43799`，Signal `7181` SBT Ph6，14 工作日 `DEV`）：脉冲解析 Newell-LTM 相对周期平均模型降 10 s RMSE **−29.87%**（$r$: `0.5925` vs. `0.2907`）；亚分钟 390 ft 上游清障后阴影 **9/13 (69.23%)**；真实硬件混叠曲线从 `10 s: 100.0%` $\to$ `30 s: 71.5%` $\to$ `60 s: 50.6%` $\to$ `5 min: 15.7%` $\to$ `15 min: 9.7%` $\to$ `60 min: 6.6%`。
  - Songdo 1 s 航拍腿段动力学（`t43826`）：实测 $s_{\mathrm{back}} = 1.48\text{–}1.95\text{ m/s}$、$w = 2.13\text{–}3.85\text{ m/s}$（$s_{\mathrm{back}}/w \in [0.44, 0.79]$）；虚拟 6 m 线圈验证单点检测盲区悖论（`15/30 m` 饱和 $r=0.26/0.18$，`80 m` 漏检 **36.8%**，中段 `50 m` 最优 $r=0.663$）。
- **Stage S4 双城校准微观 SUMO 1.26 反事实（H3，`--time-to-teleport -1`，0 安全违例，完整尝试需求核算）**：
  - Salt Lake City `350 m / 108 s`（`t43831`，5 seeds）：`Regime-A` 局部单周期加剧 `J2` 锁死（`54.4 s` vs. 基线 `42.4 s`，未观测清障净伤 **+6.28%**）；**`Regime-B Wave-Hold (t_c + 77.8 s)`** 将 `J2` 锁死彻底清零（**`0.0 ± 0.0 s`**），削减交叉口横向延误 **−48.40%**（方差降 **16×**），降低总尝试延误 **−1.06%**（配对扫描 **−3.21% 至 −3.54%**）。
  - Paris `180 m / 80 s` 短街区（`t43831` + `t43857`，5 seeds）：揭示双向对称截流在短街区会饿死对向车流导致次生锁死（`+73.1%`）；**容量匹配单向（仅 EB）波前截流（`g_EB = 20 s`，保留对向 WB 放行）** 在全部 **5/5 seeds** 彻底消除双稳态死锁（`unentered = 0.0`），总尝试延误骤降 **−43.11%**（`std` 降 **50×**），`J2` 横向延误 **−71.31%**、`J1+J2` 横向 **−65.62%**、对向 WB **−65.56%**、p95 延误 **−27.97%**。
  - **H2 $\to$ H3 普适信息—控制崩塌悬崖**：双城盲区延误扫描归一至 $\tau_{\mathrm{blind}} / T_{\mathrm{cascade}} \approx 1$ 发生普适相变，越过视界反转后上游截流翻转为显著净害（SLC `+5.0%` 至 `+11.4%`；Paris `+14.9%` 至 `+34.6%`）。
- **Stage S5 事前注册一次性跨时 `LOCKED_TEST` 解锁（`t43855`，`max_auto_retry=0`，三层全部精确复现）**：CA May 2024（`N=14,330`）：回溢 **13.90%** vs. **5.80%**（**2.40×**），广义阴影 **49.35%**，理论楔形区 **75.81%**，冻结 OOT `Info-0..Info-3` 为 `0.6186 -> 0.6484 -> 0.7585 -> 0.7730`；Paris Nov 2026（`N=55`）：**21.82%** vs. **7.55%**（**2.89×**）；UDOT May 21–31（9 工作日）：Pulse-LTM RMSE **−32.55%**（$r=0.6278$ vs. `0.2727`），亚分钟阴影 **12/16 (75.0%)**，`60 min` 峰值保留率 **0.0%**。
- **Stage S6 论文产出与复现校验**：主文 `paper/manuscript_v3_nature_cities.md`、补充材料 `paper/supplementary_information_v3.md`、5 幅 300-DPI PNG + 矢量 PDF 主图 `paper/figures_v3/Fig1..Fig5.{png,pdf}`、5 份 CSV Source Data `paper/source_data_v3/Source_Data_Fig1..Fig5.csv`、制图脚本 `scripts/paper_v3/generate_nature_v3_figures.py`、紧凑实证回执 `artifacts/remote_evidence/v3_stage_s0..s5_20261201/` 与本地 10 项 `pytest` 单元测试全部完成并相互一致。下节保留历史记录。

## 首篇论文 v3.0 真实多城单核主线批准与 Stage S0 启动（2026-11-30历史）

用户已正式确认并批准首篇论文 v3.0 重构方案与分阶段管线，总入口更新为 `docs/first_paper_v3_research_plan_2026-11-30.md` 与 `docs/first_paper_v3_execution_pipeline_2026-11-30.md`。目标期刊首选 *Nature Cities*（备选 *Nature Communications*）。首篇取消对称“双核心驱动”与 Pure-PINN 负担，聚焦单核物理主线：**H1（清障后回溢阴影与无量纲传播记忆相图）+ H2（观测盲区与信息—行动视界反转）+ H3（局部单周期微调上限 vs. 波前预测上游截流防跨方向锁死及 Pareto 公平边界）**；第二篇（守恒可微 LTM/CTM + 神经事故/改道闭合）延后至首篇投稿后启动。旧人工合成实验与旧人工图表继续永久退出新首篇主文、SI 与科学 Source Data。

数据路线全面升级为**100% 开源/开放门户免邮件三层闭环**（严禁跨城拼接单起事件）：Tier 1（California `TraffiDent` 无信号参照 + Madrid 15 min 流量/占有率/速度与 Calle 30 历史事故 + Austin Socrata 事故/GRIDSMART/蓝牙 + Melbourne/Paris 计划施工外部留出）、Tier 2（UDOT 0.1 s ATSPM `Zenodo 8229485` + Songdo `Zenodo 17924857` 仅 HTTP 206 Range 提取 6 CSV 净荷 101.6 MB + Bangkok Sathorn `Figshare 14643411` / Dongguan / Lankershim）、Tier 3（双城校准干净 SUMO 数字孪生：首选 Salt Lake City `300W/700E` 与 Madrid 信号干道—M-30 接入，依 Stage S0 覆盖以 Austin/Nagoya 为备选）。

工程治理经用户批准实现**下载 I/O 层与科学计算层解耦**：Stage S0 纯入库/对齐任务允许 HTTP 206 Range 按成员偏移提取、分块断点续传、网络抖动重试与 CRC32/结构校验，服务器数据存于 `/home/erzhu419/NaturePaper_PINN_ST_runs/v3_stage_s0/`（不改动历史 `songdo_abe_c364177_r1/`）；Stage S1–S5 科学运行继续严格执行 `max_auto_retry=0`、独立母事件分片、`DEV/LOCKED_TEST` 事前冻结与完整尝试需求核算。所有远程任务统一经 Scheduleurm 派发（优先 `gpu2` 空闲 CPU，不干扰运行中的 `ChicagoCordon`/`PaperB-SSRS-SO` 任务，排除 `cpu1`/`cpu2`），仅小量回传日志与紧凑 JSON 摘要。下节保留历史记录。

## Songdo按成员取数核验（2026-11-29历史）

GPU2项目目录未发现三份同名完整ZIP，原A部分文件原样保留。对固定Zenodo v2三包各取一次ZIP尾部，三次实际HTTP 206，目录中六个指定成员各唯一，压缩正文共101,620,362 B；未读取任何CSV，E0仍未闭合，Q1未知。三次均无强ETag，不能据小响应推断持续速率，也不拼接旧A部分文件。后续以原900s内可取六个成员的新依据或同版服务器原件为前提，另行固定一次正式读取；不重提`t42804`、不扩日期或预算。本轮无新Scheduleurm任务。见 `artifacts/local_metadata/songdo_abe_pilot_20261112/acquisition_feasibility_20261129.json`。

## Songdo真实原件核验（2026-11-28）

本次常规审批允许GPU2只读检查及固定源码部署。Scheduleurm任务`t42804`在GPU2实际执行一次，CPU23单线程、1GiB地址空间限制通过，下载达到900秒上限后实际退出2。A包保留81MiB不完整原件，B／E未请求，六成员均未读取。小回传的实际退出与摘要已核对；Q1仍未知，E0未闭合，E1–E5未推进。原尝试保留，后续取数须另有可行传输依据或同版服务器原件。分步记录见 `artifacts/local_metadata/songdo_abe_pilot_20261112/approved_access_attempt_20261128.json`。

## Songdo一次取数入口与真实观测待办（2026-11-25当前）

`scripts/remote/run_songdo_abe_pilot.py` 已把固定三包取数、六成员结构读取和终结摘要接成单一入口，新增11项人工检查通过，现有读取核心已通过的25项保持原记录。实际宋岛原件读取为NOT_RUN。见 `artifacts/local_metadata/songdo_abe_pilot_20261112/server_entry_preparation_20261125.json`。获准的远程访问恢复后，准备固定提交，按本次单核分配和Linux环境核验后经Scheduleurm执行一次。按实际退出、三包和六成员身份汇合，再依据有向道路及有效观测判定用途。科学判断需保留点位占用、传播归因和实际放行机会各自的证据。E0尚未闭合，E1–E5未运行。

## Songdo作者回复及六成员可观测性准备（2026-11-12历史）

用户已提供Robert Fonod的回复正文，并授权按计划推进。作者指定Zenodo v2记录17924857中2022-10-05的A／B／E三个ZIP各自AM3／AM4六个CSV：A记录碰撞后影响，B／E为邻口同期session。原文及有界读取范围保存于 `artifacts/local_metadata/songdo_abe_pilot_20261112/`，联系记录已更新为AUTHOR_REPLY_PROVIDED_BY_USER；依据为用户粘贴正文，未核原始邮件头。不重复发信或自动催信。六成员属于同一开发案例，使用原第四个E0片段名额，不增加Bangkok第五片段；两session均为事后，不充作事前对照。

当前已完成空间／时间解释准备，实际服务器读取NOT_RUN。共同Local_X／Local_Y使用EPSG:5186，正射图像素坐标不能跨口直接拼接；记录时段包络不等于连续有效观测，Visibility是车辆级字段。ID在文件、hover之间及hover内部均可能变化，不按ID直接追踪跨口车辆，也不将ID数作需求。此次仅判断事故影响方向、有效共同窗口及独立跨口排队端点是否可取得，不能预设B／E为有向上游或以低速／红灯排队代替回溢。确切事故／清障时刻和受损车道仍未知。

用户本轮明确同意将纯本地最小实现和独立人工测试前移，与访问恢复并行，替代此前reader也须等待访问的顺序。`scripts/remote/inspect_songdo_abe_members.py` 已实现仅检查服务器既有三ZIP中六成员的流式核心；25项人工检查通过（0.67s），本地help退出0，记录见 `artifacts/local_metadata/songdo_abe_pilot_20261112/preparation_receipt.json`。前两轮人工测试的父目录／Windows pytest临时目录错误保留，仅更换夹具目录方式，未改ACL或科学规则。六槽位及各自数据不混并，缺失／重复／错误保留PARTIAL，1s记录出现区间不是有效覆盖；不做车辆计数、跨口重识别或自动回溢判断。人工检查不是实际宋岛结果，不重复已通过测试或空写同义设计。

读取范围仍为三ZIP六成员、下载总上限550MiB／900s、成员检查900s／1GiB、单线程、自动重试0、本地回传不超过256KiB；见read_scope.json。下载器、Linux本次环境及1GiB进程限制、Scheduleurm部署尚未准备，当前CLI不能视为已准入正式任务。服务器既有托管SSH拒绝未解除，不重试、换入口、改权限或派任务；不是GPU2宕机证据。获准访问后才完成上述服务器准备并执行一次，先核指定成员与有效时空覆盖，不要求未知共同窗口预先成立。原件读取仍NOT_RUN；之后判定Q1用途、仅局部响应用途或证据不足，不扩其他日期／session、全80卷或仿真。Darmstadt等已结束检索不重开，E0未闭合、E1–E5未运行；旧人工结果仍退出新稿。

## Darmstadt一次定向检索已结束（2026-11-11）

用户明确同意的一次新官方方向原件检索已结束：三路共9条查询、2份新市政正文，未打开图纸或读取交通值。新增2022／2023绕行通知仅补背景；A003／A007仅有检索索引，尚无事故有向上游和2025适用依据，不冒充原图核验。记录见 `artifacts/local_metadata/e0_followup_20261111/darmstadt_bounded_direction_search_receipt.json` 及总盘点顶部。本例仍未建立独立传播链，当前结束其Q1核心验证取数推进；不推论全城无数据或未发生回溢，不扩城／换例／继续搜索。零SSH、调度和仿真，访问限制未变，E0未闭合。后续须具体新原件或另有依据的证据来源决定；泛化“下一步”不重开本检索。

## 三路补充元数据汇合后的当前状态（2026-11-11）

用户再次授权的Darmstadt事故方向、Melbourne4560工程单件与Bangkok人工观测三路已收束，见总盘点顶部及 `artifacts/local_metadata/e0_followup_20261111/`。Darmstadt有日期的施工资料支持事故前进城交通已走单向绕行，不能按原Rheinstraße直线联结上游；A018／A001／A002／A007静态坐标不含检测方向，尚无独立空间区间端点。Melbourne约2.66GB分包未取、4560单件未得，一次资源元数据SSL失败后结束，未确认成员或Range。Bangkok7月人工资料不能拼11月起自动灯态；三RAR原件及共同窗口仍未读，保持辅助观测用途，不作为核心事件工作的前置。

本轮零交通值分析、零SSH／服务器命令、零新Scheduleurm任务或安装。既有会话SSH安全拒绝未解除，不换入口绕过；不是GPU2宕机证据。E0未闭合、E1–E5未运行，没有待合并的本批计算结果。下一项仅随具体新方向图／单件或获准服务器访问而推进，不重复已结束搜索；Darmstadt若要读交通，先明确重分配既有四片段名额并固定成员／窗口／预算，不自动增第五片。缺同事件独立传播链时直接保留核心缺口，不以Bangkok解包、更多算力、模型队列或旧人工结果替代。以下四路是此前结论，不重做。

## 此前四路E0元数据汇合（2026-11-11）

用户授权的Portland／Nagoya／Toronto及独立端点四路已完成本次元数据核验，结论见 `docs/audits/real_city_asset_inventory_and_next_steps_2026-11-11.md` 顶部。四份小摘要在 `artifacts/local_metadata/e0_linkage_20261111/`，不是完整原件或科学结果。Portland四组系统检测器分散于Killingsworth、Fremont、Burnside、Flavel；885204两端及紧邻上游仍无独立队尾链，结束本例Q1主验证用途。Nagoya两日同源同版本的196→205→285定义以457／458连通，但赛事实际限制尚未连到该链。Toronto五调查点确在2024-06-20，属于Queen外围绕行网络，不是Queen连续五口。保持专项用途，不重查已解决空间事实，不以稀疏state补连续灯态或改称三问已就绪。

Bangkok官方v1元数据已确认2014人工signal／queue／volume三个RAR共99,831 B，尚未下载、未确定共同窗口；只可作为独立观测专项，不拼2016资料或补造供给事件。Songdo事故日期／路口／session仍未定位，公开视频仅10月7日PM5前60 s样片；不盲取80卷。第四片段未使用，四片段上限不增。

本次为Bangkok原包读取做GPU2只读依赖检查时，命令先被本地沙箱包装截断，正常提权又被会话安全审查拒绝，未观察远程命令执行。没有安装、服务器输出或Scheduleurm新提交，不是在等计算结果；不得通过另一入口绕过拒绝，也不能称GPU2宕机。获准访问恢复后，先实际核所需解包依赖，再固定一次服务器结构／共同窗口读取；不预装离线节点、不写无输入控制器。E0元数据子阶段完成，原件片段与独立传播端点联结未完成，E1–E5未运行。若有界范围仍不能建立供给事件独立端点，按现行管线报告决定性缺口，不自动扩城／换例。下节是本日前一安排，以本节为当前状态。

## 两份用户报告及全项目城市盘点后的当前安排（2026-11-11）

当前总入口为 `docs/audits/real_city_asset_inventory_and_next_steps_2026-11-11.md`，对应两份真实城市方案／管线。12页GitHub报告与14 CSV ZIP已原样保存在`artifacts/local_metadata/github_city_report_20261111/`；本轮读报告、README、25项目目录及CSV表头，未本地分析交通值、未SSH／派发。25仓库不是25城市或25完整事件。

Portland新PSU `/fhwa/` 原档入口可读，优先联结885204开发案例、两端实际相位与独立检测覆盖；全过程最大车道影响是事后汇总，lastupdate不是清障，32控制器仅4组系统探测器。Nagoya优先2026有向Type B/C链，split包含绿黄全红、不等于纯绿；Toronto优先2024 Queen五口同日state／多模式联结，旧TIFF单列，作者已查建网入口仅重建TLS不等于真实灯态回放。以上新依据替代旧入口不可取得的推论，不改写历史失败。

下一轮三路事件联结加Bangkok／Songdo独立端点准备。保持最多四个开发片段：Portland、Nagoya、Toronto各一，第四个仅Bangkok或Songdo之一，原未执行名额不累加。Bangkok 2014人工队列与2016实验分开，流量推断队列不作独立真值；Songdo尚未定位事故分卷，不盲下80卷。Darmstadt、Melbourne、Salt Lake City继续具体元数据准备；London、La Vergne、Xuancheng及其余城市按用途候补，不全城铺开。宣城重建需求是需求扰动辅助，不能替代供给主线。

用户已确认按同事件证据链收紧现行方案／管线。上述三城是联结优先，核心城尚未选定；独立传播端点先于大规模建模，Q3合法动作与完整方向需求依据同步准备，缺Q3不阻止已具证据的Q1。四片段仅本轮E0开发上限，不是最终样本量。E0一次汇合后明确核心、专项或停止的用途，单例用途不成立不等于全城无效；本轮若仍无供给事件独立传播端点，报告具体缺口，由用户决定有依据的新来源或论文范围，不自动扩片段／仿真。首篇保持实测机制—真实信息条件—已验证模型反事实的连接，不拼多城零散资料为同一事件或现场效果。

两报告已展示的事件／对照响应归开发曝光。总盘点与源字典不是E0完成，E1–E5未运行；必要交通片段先定成员／窗口／预算，Scheduleurm服务器处理并独立汇合，小回传。新公开原件可用则直接核，不默认联系机构，不重复旧失败探测。旧人工实验仍不进新稿、SI或科学Source Data。下节同日第一报告的四城顺序保留历史，以本节为准。

## 第一份用户数据资产报告后的城市分工（2026-11-11早先安排）

用户要求评判新PDF并采用可用城市。本轮全文与三路来源核验已完成，见 `docs/audits/city_asset_report_assessment_2026-11-11.md`；原PDF及内嵌六表保存为 `artifacts/local_metadata/city_asset_report_20261111/user_report.pdf`，未复算为项目科学数据。当前重点候选为Darmstadt、Melbourne（含Dandenong）、Nagoya、Salt Lake City；LA／Dongguan用于轨迹和端点专项，Hamburg／Zurich用于时钟与编码，Atlanta／Ingolstadt为背景或技术备选。按用途采用，不把多个城市零散资料拼成同一事件闭环，不默认联系机构。

下一轮仅四路最小原件联结，每城至多一个已曝光开发案例、总四个，替代原E0三个样例限额。Darmstadt先核闭塞主向／有序上游检测器；Melbourne先核4560操作表单件、时区／夏令时和方向；Nagoya先核2026 Type B/C有向映射；Salt Lake City先核事件供给性质、转向和历史信控。NUMo作者说明只有259/1593信号有周期对应且经过小时平均，绿信比为启发式，不称全网真实信控；报告的具体数值和文件内部对应本轮未独立重算。Melbourne AEST字典与报告当地时窗有待澄清，不默认一致，也不先断言表格错误。

报告展示的事件及对照响应已曝光，只作开发／联结，不恢复未见身份；未来独立范围按实际使用记录固定。原件先定必要成员、时窗、体积和一次性预算，真实交通分析通过Scheduleurm在服务器进行，小回传，不把大操作表包／交通月包落本地。当前无新科学任务派发，E0事件联结未完成、E1–E5未运行；旧人工结果仍退出新稿，旧失败入口不重试。以下先前11月11日的台北优先安排按本节更新，台北保留备选。

## 当前公开原件优先的城市筛选（2026-11-11）

用户已明确授权回到“可取得的公开原件 → 同一真实事件、同一有向路网、同一时间窗的联结 → 确定研究城市与实验”。可跨官方事件网站与GitHub组合，不要求一个压缩包；Portland/Pasadena不再预定为优先研究城市，联系机构／注册不作为默认下一步。具体新来源及停止点见 `docs/audits/public_city_originals_screening_2026-11-11.md`。

本轮公开元数据并行核验已汇合。台北两份官方时制表各读取4096B、均HTTP206，首记录设备S0SSA10及方案1可结构对应，InfoTime为2026-11-11T03:01:51+08:00；尚非事件／有向movement／历史实际执行联结。名古屋NUMo确有JARTIC周期和相位份额来源，但需求为2021年度普查校准；新版TUM Ingolstadt有明确2023日期配置，但为感应信号逐小时平均程序。以上均不是完整事件包。小记录保存在 `artifacts/local_metadata/public_city_sources_20261111/access_receipts.json`，未读交通响应、未下载大包或派发科学任务。

下一项仅补能完成单事件联结的具体公开原件：优先台北同窗事件／历史观测与时制适用依据，以及名古屋规制、控制和交通原件日期。实际计划可作有依据的模型输入，不冒充执行日志；普查／典型日需求不冒充事件日需求。低频响应与独立回溢端点分开。角色与最小服务器读取范围固定后才读事件交通，不从效果挑城市／事件。

Ingolstadt根目录公开不证明Datastream可读；本轮一次匿名有限元数据GET实际404。Bologna一次单记录事件元数据GET在TLS阶段失败，无事件ID；两者均已停止，不据失败推断需授权或数据不存在，不重复空请求。旧Box诊断与旧城市失效入口保持结束。旧人工结果退出新稿及Scheduleurm／小拉取规则不变。下方按日期保留历史安排，以本节及新方案当前入口为准。

## 当前首篇转为真实城市证据路线（2026-11-10）

本日授权的并行元数据与公开原件核验已汇合，见 `docs/audits/real_city_data_linkage_readiness_2026-11-10.md`。Portland/Pasadena后续定向检索未取得新相位／事件原包，不重复失败入口；历史its-rde.net本次已非原交通档案内容，不作为当前官方入口。FT-AED作者Box的event_data目录及六字段表头实际可读；human_label来自同一RDS速度图，速度缺失采用传播特征平滑，不可直接当独立传播真值或已证实因果输入。RDS目录仅见processed_data/smoothed_data分支，未取得未插补依据、缺失mask或完整时钟字典，不继续空探测。

用户“下一项”的单份事件日志结构任务已实际退出1：固定脚本26d2f826d610f0afcc4a3e70d319d00a1a3fd60a，Scheduleurm t30914，GPU2目录`/home/erzhu419/NaturePaper_PINN_ST_runs/ftaed_metadata_26d2f82_r1`。2026-11-10T08:49:09.781440Z–08:49:30.672384Z，Python3.11.15及前后CPU23符合，向Box请求产生URLError，正文／结构未取得；底层连接错误未细分。实际sentinel退出1已见，取日志时scheduler缓存仍running，不据此重复提交。原预算50s/512MiB、单次下载、自动重试0未扩；无新可靠取数路线不重试或迁机补过。1343B工具日志及1075B stdout摘要已存本地`artifacts/remote_evidence/ftaed_metadata_26d2f82_r1/`，无原CSV/雷达/交通响应回传。失败不等于数据无效或交通阴性；E0未完成、E1–E5未运行。后继仅新可靠访问或城市原件依据，联系机构仍另需授权；旧人工实验仍退出新稿。

后继连接诊断已结束：固定3735c085c9c26ec1a3b5fde16fa3f2fefc6f8e7e、Scheduleurm t30916，GPU2实际退出1。原域名完成TLS1.3并返回301，重定向至`vanderbilt.app.box.com`后连接失败，底层OSError errno101 Network is unreachable；未取得第二跳HTTP响应，不能独断为DNS、证书或仅IPv6故障。两次HEAD、零正文、无代理及网络配置变更，8.884s/45s、CPU23、自动重试0；小记录见`artifacts/remote_evidence/ftaed_connection_3735c08_r1/`。先取得该目标域名的可靠解析／出口恢复证据才另行有界恢复原取数，不重复诊断、强制改地址、关闭证书校验或迁机补过。原t30914调度状态现已failed/exit1。E0仍未完成，未派科学任务。

用户明确要求根据最新数据发现重新制定首篇方案与执行管线，目标 Nature Cities 等，争取传播边界—信息边界—干预边界的实质机制贡献。当前优先入口为 `docs/first_paper_real_city_research_plan_2026-11-10.md` 与 `docs/first_paper_real_city_execution_pipeline_2026-11-10.md`。Portland/Pasadena 为并行优先候选，FT-AED/Cambridge/TraffiDent或XTraffic/Hurricane Milton 仅按具体缺口作备选；尚未核实成套原件，不宣称真实城市已就绪或已派发实验。

下一项是 Portland/Pasadena 的小型事件—道路—相位—观测联结及三问独立端点/比较定义，先按资料覆盖确定可回答问题，再固定实际实验合同。事故、计划封路、需求转移与混合冲击分层；高速事故引发干道绕行不改名干道局部供给损失。真实观测、模型反事实和现场干预分别标明；当时可见时间无依据时不宣称现实在线性能。完整需求、全部受影响方向、合法执行、强简单对照和独立评价要求保持。

用户本轮明确：过去人工网络实验及其验证，无论有无借鉴意义，均不进入后续首篇主文、补充材料或作为其科学Source Data；只判断对真实事件场景研究的内部借鉴价值。旧400事件、256库存、传播记忆、图表和全部反例原样保存在历史与复现档案，不重标成真实城市结果。可复用的代码、账本或数学思路须在新场景重新明确适用依据，不能携带旧实验成绩作为新论文证据；已知限制仍约束新主张，新真实场景同条件结果完整保留。现有旧稿保留为历史稿，后续新稿重组按此范围执行，不因本次规则同步宣称已完成全文移除。

下方教程微观准备不再是当前自主下一项或城市工作的前置，不接续其训练/仿真/工具支线，不取消或覆盖未知状态作业。已结束R/P、nt1及其他旧工作不重开；原修订次数、预算、数据角色与未完成目标不重置。新方向授权不等于访问受限资料、注册联系机构或现场控制授权。

新任务仍通过Scheduleurm按独立母事件和实际资源派发，CPU1/CPU2排除，离线节点按需准备依赖；服务器合并先核身份、完整配对、真实退出和固定分母，小拉摘要。当前只更新研究与执行安排，不因计划写完自动派发。旧v2.2的适用科学标准与SOP第9节保持，历史当前字样按原日期理解。

## 历史单路口微观桥接授权与首轮准备（2026-11-10）

用户在理解目的和边界后明确回复“好，开始这一项工作”，已授权一次有界微观模型与执行桥接，不再重复索取这一方向授权。目标仅SUMO官方v1_25_0的TraCI4Traffic Lights原小路口，单一p=phase0/q=phase2插入返回；不是重开nt1或将点式缓冲定理直接移植。当前设计与三路结论见 `docs/theory/micro_signal_service_bridge_design.md`。原31/6/31/6程序的双黄灯和绝对回接可参数化表达；纯时序核心及36人工测试实际退出0，5/5/9、min5仅人工夹具，不是科学最小绿。有限源码/算术仅支持所列1s Euler、默认0速插入条件下17s内中央红灯直接停车约束不活跃，不证明回接后内部冲突清空或逐方向无害。

完整微观保护与最小绿/执行合同仍未闭合，独立评价NOT_RUN；未固定事件输入、实验源码预算或本次服务器环境，不派空批次、不扫描第二相位/目标/负荷/seed，不因人工测试通过便启动交通。全部attempt的计划/实际出发与到达及pending/unfinished必须保留，旧ledger的pending/active全清空资格不套用本次有限H端点。零新交通、SSH、调度或环境安装；原nt1、400及现有论文结果不变。当前关键项是内部冲突/后遗效应与合法模型执行依据，不是更多时序接口或重证既有命题。

## 当前共享出口条件机制已完成（2026-11-09）

用户同意的有界机制扩展两路已汇合，见 `docs/theory/sending_void_shared_receiver_service_reallocation.md`。完整上游空域与过去全入口实际零通行给出半开无到达窗口；在独立有限点式FIFO缓冲、无进口交叉阻挡、共同自由流出口及分配前联合请求界内，窗内撤去让出服务、逐点增加受让服务可保持逐方向完整需求损失不增，H内正面积完成优势才给严格收益。共同初始车辆、未就绪/外部等待及全部过渡回接均保留。独立证明核对一致，修正共同清空后的七组人工Fraction检查退出0；记录 `artifacts/local_fixtures/sending_void_shared_receiver_20261109.json`，零新交通/科学事件/SSH/调度或环境变化。条件命题已补主文/SI及成果入口，不是nt1成功或400事件迁移验证。

本次理论判断结束，不重复证明或自动加强条件。三份主要来源只支持条件依据，尚无新模型的独立目标输入、合法执行实例和用途收益尺度；独立评价NOT_RUN，不凭人工见证造批次、控制器或动作搜索。只有这些输入有依据后，才能固定一次独立母事件配对及Scheduleurm预算；原nt1和400结果、数据角色及停止规则不变。

2026-11-10用户“下一项”承接的一次新公开目标判断已结束：仅核SUMO官方TraCI4Traffic Lights教程、作者runner及车辆演化说明三份材料。该例三条route通往2o/1o/3o且为微观跟驰，不能直接作为本命题的共同单出口/独立点式缓冲目标；详情见原理论说明末节。零下载/SSH/调度/科学计算，不循环读取或自动换第二来源。进入新的微观模型与执行桥接须明确较大方法决定，不由泛化“下一项”自动授权；不改原nt1、400或稿件结果。

## 当前nt1有界迁移候选已结束（2026-11-09）

用户同意的执行与保护两路判断已汇合，见 `docs/theory/local_multimovement_service_bridge_design.md` 本次结论。RESCO原生路径能生成反向黄灯，但不实现规定的完整绝对时序回接；同一p/q候选六项直接权限变化覆盖四出路，两条受让左转又与被撤直行共接收车道，旧单出口保护及独立侧向正收益不能迁移。六项静态/人工核对符合预定结论，记录在 `artifacts/local_fixtures/nt1_bridge_feasibility_20261109.json`；零新交通、SSH、调度或环境变更，不是微观实验失败或所有动作不可行。本候选结束，无新证据不重复读取或核算；不换相位、扩周期/负荷或自动新建控制器。自定义控制器、改动作类或一般多转向微观保证需另作较大方法决定；原400事件、图表与科学数据保持，不重跑或隐去关键反例。

## 当前条件性独立评价与解析收口已完成（2026-11-08）

用户在获知“一次入口技术重启、同400身份/种子/动作/原预算、新目录保留失败”的具体安排后回复“下一步”，本轮仅承接这一次限定重启。决定见 `artifacts/deployment/t1_closure_4281dd2/restart-decision.json`；固定修复 `4281dd282ebeb174310a58db477c5aef5cc1e421`，原 `2e16ab5` 失败及t30663终结记录完整保留，不授权再次重启或自动重试。HPC `t1_closure_4281dd2_stage/source` 与GPU2复用的 `4281dd2_entrycheck_stage/source` 已干净部署；HPC初次clone因找不到git-upload-pack退出、未留下source目录，明确指定custom git upload-pack后部署退出0，均零科学。首次就绪检查t30776–t30779因未taskset而cpu_affinity不匹配被拒，其余检查（含实际parent_runtime_imports）均true。按原profile加 `taskset -c 0` 后，t30781–t30784均真实sentinel退出0、admitted=true、4281源码干净，四份原件12152B已收齐。新manifest batch `299cfb60844548a18aa6c63b5e014e88` 已核400 ID/index/streams及科学配置种子不变，401项attempt身份/路径与旧批无交集。t30785/node002、t30786/node003、t30787/node006的pool分别已COMPLETE 144/128/128母事件，400个实际parent均退出0；t30788/GPU2侧向实际parent、构造、独立均退出0，host为COMPLETED且checks均true。3200份小记录已按manifest在服务器间收取，GPU2最终merge t30789实际退出0、COMPLETE：400/400可评价、缺失0、802新连续解、科学失败0。输出 `t1_closure_4281dd2_r1`，完整母事件配对、原预算和自动retry=0不变；本批完成后不重复运行。下方11月7日的“待用户决定”等表述保留原时点，不替代本段当前结论。

规则在78/400母事件支持转移（19.5%，95%精确区间15.730325%–23.727879%），另322因过去物理零通行未获证实保持原配时。LOW/HIGH两负荷均为78/400严格获益、400/400逐方向三端点无增害，支持的78例主向完整累计流全部相等；全400平均延误下界减少5.212789948/12.591313073 veh·s，每attempt减少0.00283133649/0.00460077843 s，收益很小。相同事件全部固定转移的事后反事实中235/400增加主向延误，不能当可实施oracle或隐去。此结果仅完成本次固定信息、供给和执行模型下的条件性独立评价：量化/时码及延迟是假设而非设备性能，未验证现场有效性或迁移，不证明计数必要性、相对closure-only的增益、充分R/概率校准或FP_Q3全部完成。完整数值与分母见成果索引；原失败与同条件反例保留。

本轮A去计数、B收益上下界和C稿件/状态同步已汇合结束，不是在等结果。已知空初态、恒主需求391/2496 veh/s、实际基准相位/基本图和事件前满供给时，过去物理封闭本身就强制最迟1303 s触及接收上界，并由共同末端1513.5 s保护到1543.5 s，覆盖原撤绿；这不是新增closure-only 400事件评价，计数必要性优势不成立于此强已知输入模型。原7–8 s撤绿对应侧向收益LOW 26.732256–30.095163、HIGH 64.570836–72.693820 veh·s，且是单次动作总收益的结构上界；侧向需求/接收未知时主向记录不保证正收益。解析、SI表5及科学Source Data已保存，一次有限人工精确算术PASS，零新交通求解、旧曲线积分、SSH或任务。后继仅在独立目标场景、侧向与测量/执行输入依据、可解释收益要求到位后固定一次迁移评价；无依据不派空任务，不重证A/B、不扩动作矩阵。以下按日期保留历史状态，原400结果/角色/失败及旗舰未完成目标不变。

## 历史推进范围补充（2026-11-07）

用户选择保留首篇有效管控及独立 Q3，随后同意一次新的“供给点过去物理封闭记录＋有误差计数”可行性研究。两路解析已完成并写入原理论说明、主文/SI及 `docs/audits/first_paper_operational_rules_and_results_2026-11-05.md`：正上游发送积累下界 M 与历史服务积分 V 大于目标余量上界 U，可在结构性零出流过去下推出共同服务保护窗，允许严格正计数及时码误差。该条件不是现场数据、设备保证或独立 Q3，不以计划/命令/当前 CLOSED 代替实际零通行。原 J2 动作未改，旧科学表与反例保留；不恢复红灯候选、两周期动作或 R/P。

本项数学判断结束，不重复证明、扫描参数或派必然 KEEP 的任务。一次条件性独立设计已固定：`configs/physics/t1_historical_closure_independent_evaluation_design.json` 为400新母事件、LOW/HIGH事件内配对、共同量化计数及时码、实际过去封闭及原指令0–1 s晚执行，最多802新连续解。新观测/供给适配、独立物理与选择读出、父入口和合并已实现；当前状态以 `docs/audits/first_paper_operational_rules_and_results_2026-11-05.md` 顶部为准。固定 `2e16ab5d4d2a58e7324830b9994347f96628d703` 的 t30659–t30662 原尝试现为 FAILED_PRE_ADMISSION：HPC400个唯一父进程及GPU2侧向父进程均因入口 ImportError 在任何准入和科学输出目录创建前退出1，零事件或交通生成，不能继续称尚未派发或正在等科学结果。原固定merge t30663现已真实退出2，按预定PARTIAL_FIXED_DENOMINATOR结束：assigned400/evaluable0/not_evaluable400，核得新连续解0；400 event_id/run_id与原manifest精确一致，无重复或拼接，失败原件保留。仅父入口remote模块路径、readiness实际runtime导入及对应测试三个文件已技术修复，提交 `4281dd282ebeb174310a58db477c5aef5cc1e421`，27项与9子项人工检查通过，未改科学配置或预算。GPU2实际 `--check-runtime-imports` 退出0并准确解析两个remote模块；这只是零交通实际导入确认，不是修复科学准入通过或科学重启。一次技术重启例外仍待用户决定，未重派；不据此前泛化授权自动重启。假定误差不作设备性能，旧事件不转确认，不能把仅封闭信息模型人为设为KEEP来声称计数优势。后续计算遵守下方母事件配对及服务器合并规则。

## 当前推进范围（2026-11-06）

用户确认没有实际验证入口后，同意按“条件性机制与独立合成评价”的建议并行推进。首篇当前交付据此限定在明确模型与信息假设内；现场可执行性、现实有效性及跨场景适用性仍未验证，所需真实证据不补记完成。此决定替代下方将实际资料到位作为本轮数学准备前置的安排，不降低逐历程逐方向无害、独立 Q3、原数据角色或停止规则，也不恢复 R/P。

本轮固定观测类的解析判断与独立评价/稿件三路已汇合：在残差内点及小释放物理可达条件下，固定锚点的有误差计数不能确认原精确零出流前提，本类批次准备已结束，主文/SI已补。不得生成必然保持原配时的任务、扫描误差/锚点/动作补过或重复该证明。只有新的信息结构或具有明确必要性的充分条件研究能直接改变中心判断，才另行决定；有非平凡支持域后才能固定新评价输入、样本依据及一次性预算并通过 Scheduleurm 执行。结果与范围见 `docs/audits/first_paper_operational_rules_and_results_2026-11-05.md`，不新增同义路线报告。

后续实际伤害连接及用户明确同意的两周期服务重排可行性均已解析结束：同观测小释放可使原 TO_SIDE 主向完整需求损失严格增加；两种固定相邻周期 8 s 反向补偿均在保留的 LOW 情形增加侧向延误 9200/1261 veh·s。LOW 已否定两候选在原两负荷范围的保证，不推论 HIGH 或所有重排无解，不事后挑 HIGH-only 或扩周期/偏移/幅度找成功。结果已入主文/SI，零新服务器计算；本轮不派实验、不重复证明。新信息或适用域若无独立依据，不继续动作搜索；独立 Q3 和现场有效性保持未完成。

## 可操作机制目标（2026-11-05）

用户明确要求首篇三问最终形成能指导道路交通管控的可迁移、可操作机制，不以仅在精确合成状态下成立的理论实例作为最终交付。近期主任务收紧为观测到执行的可达性：有依据的联合测量误差和端到端时延是否允许在动作生效前识别并使用服务窗口。先整理可测输入、适用条件、允许动作与不支持原因，再在输入成立后固定新的独立配对及迁移评价；不以“普适”为既成结论，不放宽逐历程逐方向无害，不撤销独立 Q3 或现实证据要求，也不恢复 R/P 搜索。具体并行路线与核心成果索引见 `docs/audits/first_paper_operational_rules_and_results_2026-11-05.md`。

有用正向成果及分析应保留并突出呈现，同时保存全部同条件比较和影响其成立的反例；不因强调正面结果而修改原数据、隐藏方向伤害或重跑已完成实验。理论保证、可观测、可执行与独立有效性分别判断；持续拒识或微小正差不能单独证明工程有效。

## 首篇收口与调度安排（2026-10-15）

当前剩余工作及并行顺序见 `docs/audits/first_paper_completion_and_parallel_plan_2026-10-15.md`。2026-10-15 用户在一次有界 R 修订结束后明确同意收缩为“可识别范围、诚实拒识与保守决策”的独立评价，不再要求首篇证明概率推断方法优势。原充分 R、概率校准及旗舰目标仍未完成，不补记通过，也不恢复 R 搜索或局部 P。Q1、旧 Q2 见证与边际外界、Q3 有限竞争服务及消息回放已收束。

独立库存外界评价现已完成并结束，见 `docs/audits/t1_inventory_outer_result_2026-10-15.md`：256 个母事件全部可评价，三方法的九项库存同时包含均为 256/256、空集均为 0；平均归一化宽度依次为 STORAGE 1、计数 0.99979662554、计数加密度 0.98176032938。包含与信息分辨力分别解释；此结果不使 FP_Q2 整体通过，也不完成原充分 R 或概率校准。下一缺口仅为同场景联合历程—动作证据连接：先固定有依据的联合对象、信息与动作规则和新的独立评价角色，再决定是否执行；本批不事后转作 Q3 留出，不自动派发、扩原矩阵或恢复 R/P。旧边际不能冒充联合未来历程，逐历程无害条件不改为平均风险容许。

用户要求后续服务器训练、评价、批量与长期作业统一通过 scheduleurm，MCP 优先；若接口缺少必要字段，使用 `C:\Users\Liang\Documents\Codex\tools\scheduleurm\scheduleurm.cmd`。本轮环境准备排除 CPU1/CPU2，node001–007 离线安装包从 GPU1/GPU2/311linux 下载，保留旧环境。节点安装/导入成功不等于新科学任务准入；正式派发须先解决本次环境、真实退出和 scheduler 重试规则与 SOP/实验合同的相容性。已有作业不重复提交，服务器只小拉日志和摘要，自动结果目录同步保持关闭。

并行按独立任务和可分配资源，而不是机器数量或最大线程数。完整母事件内的对照、信息时点、动作与方向配对保持一致；不得把分片、核心、粒子或机器当独立科学样本，也不得跨不同环境朴素混池。

## 研究主线与收缩决定

2026-10-13 用户进一步确定：当前全部研究安排收紧到首篇论文，必须回答三个边界问题，而非完成所有历史方法目标。当前有效范围见研究方案顶部“首篇范围修订”与 SOP 顶部“首篇执行路径”；原旗舰假设、标准、结果和未完成状态保留，不能因改路线而补记通过。

- **传播边界**：相比简单需求—存储判据，显式信号服务与传播时延增加什么解释或预测能力？已知完整供给历程的机制解释与仅用当时信息的预测分别评价；不能把同时改变两因素的比较归因于一个因素。
- **信息边界**：哪些状态与供给变化可被当时观测区分，哪些不可区分，方法是否诚实表达不确定性？R/H/P 或简单方法均可采用，不要求 PINN 获胜，不以有限先验或粒子集中冒充识别。
- **干预边界**：有明确竞争交通流和安全约束时，何种服务重新分配减少完整尝试需求损失且不把伤害转给其他方向？必须同时计入受让、让出、未进入及未完成需求；无可信动作/需求输入不编造有利情景。

用户于 2026-10-11 要求纠偏收缩并在后续持续遵守：中心问题是突发局部道路供给损失如何形成跨路口回溢级联、能否用当时信息可靠测量，以及何时仍能安全干预。PINN 是待检验的方法分支，不是必须获胜的目标。

- 新工作须能用一句话说明它直接减少哪个中心问题的不确定性、形成什么可判读产出；仅“与课题相关”不足以继续。只在选择新问题、确定新实验或形成新论文主张时对照研究方案与执行管线，不在每次工具调用或无变化跟进中重做审计。
- 围绕核心结论安排验证：在明确适用范围内，必要的物理有效性、可信对照、独立证据和适用的预定标准已足以支持该结论，就结束该支线并整理成果。若继续细化不会改变结论或下一项科学决策，则不继续。未覆盖的问题明确留在适用范围外，不追求完整波谱系、所有局部性质或所有城市的穷尽验证。
- “故事主线”是待证伪的科学解释，不是预设正面结论。会改变核心结论的守恒缺陷、信息泄漏、无效对照、数值不充分或实质反例仍必须处理；不能以收束为由降低原标准、删除不利证据或把未验证范围写成已成立。
- 当前停止新增局部 P 表示、训练、波谱系和为这些任务配套的新工具。已派发作业只在可用连接下收取一次必要小记录并结束判读，不重复启动、不取消或覆盖未知状态作业；其结果不自动触发下一轮局部修订，也不阻塞机制、H/R 或现实数据工作。
- 四时长机制先导、完整需求时间损失及同输入传播记忆读出已经完成，不重跑或追加扫描。该传播记忆结果只属原四历程的事后机制解释，不是在线预测。后续仅补首篇三问之间尚缺的证据连接，优先可识别范围与诚实不确定性如何支持合法决策。真实数据合法访问和竞争交通流/合法动作资料是并行关键路径；强 R 仅围绕可信同信息比较的具体缺口定向推进，不另开无界方法搜索。
- 尊重 v2.2 的结构修订上限和停止规则，不能靠改任务名称或标为开发绕开。重启局部 P 须说明其对中心问题不可替代的必要性、剩余修订额度和一次性预算；不因希望发表 Nature 而降低比较标准。
- 2026-10-13 用户同意的公开文献依据合成竞争流比较已完成，见 `docs/audits/t1_competing_service_result_2026-10-13.md`。两负荷下长封闭侧向转移有小幅条件收益，早清障向主转移的总收益伴随侧向伤害；两个共同历史未来的获益动作交集均空。此有限配对已收束，不重跑或扩矩阵寻找有利动作。具体参数区分文献背景与合成选择，结果只属明确模型，不称现实安全或同观测闭环；现实数据合法联结仍未解决。当前转为三问联合判读及稿件收束，只有能改变核心主张的新缺口才形成新有界工作。
- 科学稿件聚焦可靠贡献与机制；影响核心主张的局限集中说明，完整同条件结果保留。技术失败、运行状态和审批语汇留复现档案。

2026-10-13 后续用户同意的执行前清障消息重选已完成，见 `docs/audits/t1_clearance_message_result_2026-10-13.md`。固定 `74c3d32` 在 GPU2 父/构造/独立退出均 0，16 行与 56 次判断一致，零新交通；即时准确 CLOSED 在原二点类内支持长封闭向侧转移，主向损失不变，已恢复/旧消息/缺失仍 KEEP。原设计与预算不变，不重跑或扩消息年龄/动作搜索，不恢复局部 P；真实未来未进入选择器，二点模型内支持不作现实安全或独立确认。结果及范围已补主文/SI，后续只有新合法资料或可改变核心主张的独立证据才新增任务，无变化保持安静。

当前具体安排见 `docs/audits/research_refocus_and_next_step_2026-10-11.md`。2026-10-13 首篇路径替代旧总纲作为当前执行入口，但不修改或宣告完成 v2.2 原旗舰假设、端点与验收标准；结构修订次数和已使用开发/测试资料不因首篇路径重新计数。

=== SCOPE LIMITS (these bound what you PROPOSE, never what you look for) ===
Report anything that is actually wrong here — including a rare-looking case, if
this project actually produces it. Then keep the fix in scope:
1. This is not a security paper. Verification is welcome; over-defense is not.
   Unless this project states otherwise, assume a cooperating operator on their
   own machine; if it has a real adversary, it will say so and that scope wins.
2. Do not add hashes, checksums or fingerprints unless the hash replaces a
   materially more expensive operation AND its result changes what happens next.
3. No defensive scaffolding: no feature flags, migration frameworks, compat
   layers or wrappers for cases that do not occur here.
4. No corner-case obsession: exotic encodings, symlink races, RTL text and
   millisecond races are out of scope unless the case is reachable through this
   project's supported use — its documented inputs, its published interface, its
   real data. Reachable is enough; you do not need a reproduction. Constructible
   in principle is not enough.
5. Where judgement is needed, judge. Do not replace it with a scoring table, a
   checklist, or a re-verification loop over something already settled.
6. None of this overrides security, migration, verification or review that the
   user, this project's own conventions, or a higher-priority rule asked for.
   Those were requested; they are the work, not scope creep.
7. Deliverable text is not a defense transcript. State plainly what holds;
   collect caveats in one section (Limitations, Known Issues) instead of
   sprinkling a disclaimer into every paragraph; and never write instructions
   into the product: "do not mention X" means X is absent — not "we do not
   address X".

Shapes already seen, for calibration. Examples, not a checklist — a real finding
is not dismissed by resembling one:
  H  hashing every row of two spreadsheets to answer what comparing cells answers
  H  writing checksum files that nothing ever reads
  E  hardening the accounts of an app that has no users and no deployment
  R  auditing your own patch all night while the feature stays unwritten
  R  a reviewer that returns a failing verdict on everything
  O  guards whose justification is the previous guard, not the requirement
And two that look like the above and are not. Report these:
  ✓  a digest that lets you skip re-reading a large file you already have
  ✓  a rare-looking input this project's own documentation example produces

Before running any check, answer: what specific failure would this detect, and
what would I do differently if it occurred? No answer means do not run it.
Say plainly when something is correct. Do not manufacture findings.

所有数据从服务器拉取只做小拉取，能用 log 解决问题就不拉 csv，能拉 csv 就不拉 ckpt，本地磁盘空间远不如服务器端富裕。

写多少代码就出多少报告，不需要几百行代码出整整一页报告，整整一页报告是几千上万行代码的标准，几百行代码就给下一步计划就行。

在项目推进过程中，如果需要准备论文的投稿材料，特别是在主文与电子补充材料的撰写过程中，所有用词和表达都需要采用相关领域的专业词汇和科技论文表达，版本号、资格阶段、锁、指纹、门槛、流水线和审批记录只留在复现档案，不进入科技论文叙事。诸如版本门、审批、流水线、证书记录等内部项目语言只保留在不可投稿的审计档案里，不进入论文正文与补充材料。
