# 首篇论文 `v20.0` 巴黎压力分类修复有限复核、时间×方向核心机制深化与投稿前终审修订方案（2026-12-14 事前锁定）

- **制定时间**：`2026-12-14 19:46:00 +0800`
- **基线锚点**：本地提交 `0e05bcb`（`v19.0`）及 GPT-6.3 Astra 20 页独立评审报告 [`docs/audits/paper1_v19_independent_review_and_revision_plan_20261214.md`](audits/paper1_v19_independent_review_and_revision_plan_20261214.md)
- **历史资产保全原则**：既有 `v10–v19` 全部主文、补充材料、图件、Source Data、脚本与冻结结果**零改动原样保留**；所有本轮计算与修订产出独立写入 `scripts/remote/v20_closure/`、`artifacts/remote_evidence/v20_closure_20261214/`、`scripts/paper_v20/`、`paper/*v20*` 与 `tests/test_v20_scientific_contracts.py`。

---

## 一、事前锁定的有限计算范围（仅复核受影响的巴黎压力基准，共 800 次单事件仿真）

### 1.1 精确缺陷定位（经生产函数与 `paris_bsg_real.net.xml` 复现确认）
在联合信号 `joinedS_25183389_367505`（巴黎 Rue Danton / Boulevard Saint-Germain）上，横街进口 `22706102`（1 车道，长 `186.87 m`，`r_C_Danton` `159.2 veh/h`）经 `linkIndex=0` 进入长仅 **`0.45 m`** 的路口内部短段 `40432022#0`，随后在同一 `CROSS_G`（`'GGGggrrrrr'`）相位内经 `linkIndex=3,4` 左转并入受阻主干道下游 `204056329#4`（`201.66 m`，属 `med["dn_aff"]`）。
旧版 `P10` (`run_v10_r2_movement_and_ppv_worker.py`) 与 `P10b` (`run_v10_1_multicity_same_clock_worker.py`) 中：
1. `_build_route_turn_lookup` 向前看 3 条边将 `r_C_Danton` 标为 `turn_aff`；
2. 但 `spec["tls_mp_edges"]["joinedS_25183389_367505"]["cross_movements"][0]` 配置 `turn_to_aff = 0.0`（`c_turn = 0.0`）；
3. 压力主循环把 `r_C_Danton` 车辆计入 `x_turn`，却仅在 `c_turn > 0 and turn_to_aff > 0` 时加入运动权重，导致 **`r_C_Danton` 在 Varaiya 与 Grégoire 压力计算中完全漏计**。
全三城核查确认：Salt Lake City 与 Barcelona 零路线漏计，**全三城唯一受影响路线仅为巴黎 `r_C_Danton`**。

### 1.2 物理精确修复与 1-to-1 运动守恒不变量
- 在 `run_v20_paris_danton_fix_worker.py` 中解析同一联合信号（`tl == tid`）内经内部短段的两跳合法连接（`22706102 -> 40432022#0 -> 204056329#4`），将 `joinedS_25183389_367505` 的 Danton 横街运动精确记为 **`c_thru = 0.0, c_turn = 1.0, turn_to_aff = 1.0`**，对应实际下游接收路段 `dn_aff = ["204056329#4", "668237354"]`（避免将 0.45-m 短段当作 1 车接收容量的失真）。
- 启动强制断言：遍历全部 3 城、全部路口、全部已配置主/横/转向/旁路路线，断言**每条进入受控横街进口的路线恰好归入且仅归入 1 个 `c > 0` 的有效压力运动**（零漏计、零重复计）。

### 1.3 精确受影响单元与一次性终止规则（总计 800 次，绝不扩跑或挑选种子）
1. **套件 A（对应 `P10` / `v10_2a_movement_level_pressure`，Fig. 4b 巴黎 360-s 固定场景）**：
   - `paris_bsg_osm` × `{main_b0 (0% bypass), div_b1_20 (20% bypass)}` × 原 20 种子（`seeds 1..20`）× 5 臂（`Baseline_Fixed` + `Varaiya_2013_MP_Exact` + `Varaiya_2013_MP_IncAware_Exact` + `Gregoire_2015_CA_BP_Exact` + `Gregoire_2015_CA_BP_IncAware_Exact`）= **`200` 次**（4 个分片，每片 50 次）。
2. **套件 B（对应 `P10b` / `v10_1_multicity_same_clock_worker`，SI Table S8 巴黎 `n=100` 测试集静态回放）**：
   - `paris_bsg_osm` × `{b0 (0% bypass), b20 (20% bypass)}` × 原 100 条测试事件（`inc_id 201..300`）× 3 臂（`Baseline_Fixed` + `Varaiya_Exact` + `Gregoire_Exact`）= **`600` 次**（12 个分片，每片 50 次）。
3. **验证与并列披露规则**：
   - 核验 `Baseline_Fixed` 延误与 `v10` 历史归档逐事件/逐种子精确一致（差值 `0.0000`），确认路网、需求、时钟与 SUMO 环境 100% 锁定；
   - **新旧结果并列公开**于 Supplementary Table S4b 与 Table S8（无论修复后巴黎压力表现变好还是变差，一次性定稿，绝不二次调参或重跑）；
   - 通过 `scheduleurm` 调度器派发至空闲 CPU 节点，在跳板机聚合为单一紧凑 JSON 摘要后仅拉回摘要文件。

---

## 二、`M01–M14` 完整可执行修订管线与验收标准

| 编号 | 模块 | 对应 Astra 章节 | 核心改动与验收标准 |
| :--- | :--- | :--- | :--- |
| **`M01`** | 巴黎 Danton 分类修复与全三城守恒断言 | §11 | 编写 `run_v20_paris_danton_fix_worker.py`；全三城每条横街路线恰入 1 个 `c > 0` 运动；零漏计 |
| **`M02`** | `scheduleurm` 16 分片并行复核（800 次） | §11 | `P10` 200 次 + `P10b` 600 次全部 `teleports=0, safety_violations=0, summary_xml_verified=True`；`Baseline_Fixed` 与 `v10` 零差；产出 `v20_paris_danton_fix_summary.json` |
| **`M03`** | 零翻转与主效应因果边界严格拆句 + 4 类方向恒等 | §04, §05, §14 | 摘要/正文/图注彻底分句陈述“44 次实际探测全为阳性且与固定不限流回放一致（`0/44` 翻转；`44/208=21.15%` 实现抽探率）”与“20 条配对历史整策略 `+13.96 [+6.42, +21.49]`”；补入第 4 类 `downstream_cross (+0.0004 [-0.0018, +0.0026], Holm P=0.9843)` 实现精确恒等；统一 `前者减后者`（修正 `+50.76 [+42.72, +58.81]`）；明确区分原始 $P$ 与 Holm 校正 $P$ |
| **`M04`** | 时间 × 方向交叉分解跃升为核心机制主线 | §06, §16 | 从既有冻结 `J14` 提取巴塞罗那单次探测交叉分解（主向窗内 `+0.006 [-0.202,+0.214]` / 窗后 `+5.111 [+2.021,+8.201]`；关键横街 `+1.304 [+0.698,+1.910]` / `+2.744 [+0.991,+4.497]`；上游横街 `+0.200` / `+2.003`；下游 `+0.0004` / `+0.0008`）写入摘要、Results §6、Fig. 6 主板与讨论；改“到达”为 `trips scheduled to start after the observation window`，改 `Independent increments` 为 `successive differences of cumulative delay` |
| **`M05`** | NGSIM 分布先行、Lankershim CSV 实导与门限细分 | §07 | Peachtree 先报全分布（`111` 缩、`2` 平、`35` 增，中位 `-0.84 m`，`18` 次 $\ge 10\,\mathrm{m}$ [`16–18`]，`0/148` 首次跨口）；`Source_Data_Fig1.csv` 实导 `1b_lankershim_summary` 且制图动态读取；SI Note 4 写清 `[-0.5, 0] s >= 10 m` 入组、普通 `[-5, L+40]` vs 延伸 `[L-10, L+60]` 门限及 Int5 NB `90/190` |
| **`M06`** | 加州分母、未二次舍入率比与操作细则补全 | §08, §09 | 修正 `23,976` 事件（`35.65%`）与 `23,112` 对照（`34.37%`）非“配对数”及 `67,228/67,233` 界外数；`2a` 26 个正对照格改用上游未二次舍入率比（首格 `2.910`），5 个零对照格维持 `NA_zero_ctrl`；Fig. 2a 标明裁剪显示；修正五个月宽口径粗率比为精确整数比 **`1.68–1.98`**、11 月 **`1.96`**；Methods/SI 补齐 CA/UDOT/虚拟线圈完整操作定义 |
| **`M07`** | 巴黎 4 态时序还原表与奥斯汀筛选规则 | §10 | 在 Results §2 / SI Note 2 补齐巴黎 149 对 4 态边际表（事件 `27/21/9/92` vs 对照 `9/5/22/113`；配对不一致 `7 vs 20`），将 `temporal-resolution reversal` 改为 `first-hit reversal under different observation windows`；补全巴黎 `Ouvert->Barré->Ouvert` 与奥斯汀完整门槛 |
| **`M08`** | 盐湖城完整 2×2 矩阵、巴塞罗那交互与静态/碰撞口径 | §12, §13, §14, §18 | Fig. 4e 升级为完整 SLC 2×2 矩阵（`2/5, 1/5, 3/6, 5/6` + 披露 20% 旁路 `+0.0369` 与 0% 固定保持下游横街 `+1.0489`）；Results §4 补全盐湖城定向 20 种子压力臂（`+49.53%`, `-5.30%`）与 30/20 种子软保持区分；巴塞罗那 2×2 突出交互 **`-53.32` / `-39.85`** 车·时；修正 M61 为 `overstated savings by 33.43 vehicle-hours per action`；SI 各表增补静态 vs 连续配置差异行、巴塞罗那横街流量、配对均值比区间说明；修正碰撞表述为 `10 summed per-second colliding-vehicle steps (6 + 4)` |
| **`M09`** | 新增近邻文献 `Haidar-Wehbe et al. (2025)` | §15 | 引入经 Project Euclid 核验的 `Haidar-Wehbe et al. (2025)`（*Ann. Appl. Stat.* 19(2):1190–1213, DOI `10.1214/24-AOAS1982`），替换宽泛宏观综述 `geroliminis2008` 维持精准 `50/50` 顺排，强化引言空白表述 |
| **`M10`** | 宏观叙事、标题、摘要、引言与减负精写 | §16, §18 | 标题精炼为 `Delayed traffic costs of learning from unmetered urban queues`（61 ch）；重写摘要（`<=150 w`）与三段式引言；清除 `same-ledger`、`unmixed`、`stored 0.404339`、`Unmet. disagr.` 等账务/缩写语汇；`MainProse` 压减至 **`~3,250–3,350 w`**（留足 150+ 词安全余量） |
| **`M11`** | Fig. 4 & Fig. 6 视觉升级与全套重绘 | §06, §12, §16, §18 | Fig. 4b 嵌入修复后巴黎基准，Fig. 4e 展示完整 SLC 2×2；Fig. 6 全图字号 $\ge 6.5$ pt、新增单次探测时间×方向交叉面板及以零线为中心的探测减删失 4 向图；消除 SI p. 19 少量续表并逐页视觉验收 |
| **`M12`** | 10 项 `v20` 永久科学合同单测（累计 `111/111`） | §03–§18 | 编写 `tests/test_v20_scientific_contracts.py`，硬锁三城路线-运动 1-to-1 守恒、巴黎复核新旧并列、4 向精确恒等、时间×方向交叉数、加州 `1.68–1.98`/`2.910`、SLC 完整 2×2、`33.43` 节省高估、碰撞步数口径与 `Haidar-Wehbe 2025` |
| **`M13`** | 有界完整性检查（`TOTAL_ERRORS=0`）与离线确定性复现 | §18 | `verify_v20_scientific_integrity.py`（Lean `29/29`、pytest `111/111`、`50/50` 文献、Source Data 逐点核验、双 PDF 零右溢/零孤页）+ `run_v20_offline_reproduction_check.py`（`15/15` + `7/7` + `2/2`） |
| **`M14`** | 独立只读盲读复核、台账与 `AGENTS.md` 更新 | §20 | 仅凭摘要与图 6 检验陌生读者能否复述“谁减谁、谁都没限流、哪两个数只加到 11.37、主向与横街何时受损”；核实全部 20 章问题归零；更新 `claim_evidence_ledger.yaml`（`20.0.0`）与 `AGENTS.md` |
