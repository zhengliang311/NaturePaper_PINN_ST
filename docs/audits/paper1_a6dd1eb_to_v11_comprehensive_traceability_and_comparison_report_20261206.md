# Paper 1 `a6dd1eb` (v10.1) → `v11.0` 全链路可追溯修订与对标报告（2026-12-06）

- **审计基线提交**：`8f1f564`（v10.0）→ `1111b6a`（v10.1）→ **`a6dd1eb`**（分支 `codex/v2.2-t1-integrated-v8`）
- **触发独立审稿**：GPT-6 Astra 17 页、30 项具体意见（`R01–R30`）报告 [`paper1_v10_1_independent_review_and_revision_plan_20261206.md`](paper1_v10_1_independent_review_and_revision_plan_20261206.md)（PDF 见 `output/pdf/paper1_v10_1_independent_review_and_revision_plan_20261206.pdf`）
- **预注册修订方案**：[`first_paper_v11_unified_clock_scientific_revision_plan_2026-12-06.md`](../first_paper_v11_unified_clock_scientific_revision_plan_2026-12-06.md)
- **保留历史版本**：全部 `v10` 文件（`paper/manuscript_v10_*`、`supplementary_information_v10_*`、`figures_v10/`、`source_data_v10/`）**保持原样未覆盖**，与 `v11` 并列归档。
- **核心统一命题**：有限存储城市干道短时阻塞控制受**三重耦合时钟**支配——物理释放波清空时延、观测核验时延、行动诱导的反事实标签删失；仅当**触发条件净收益** $B_A = p_A G_A - (1 - p_A) C_A > 0$ 时，上游信号限流才降低全需求系统延误。

---

## 一、核心产物与 SHA-256 存证清单

| 产物 | 字节数 | SHA-256 前缀 | 关键核验结论 |
| :--- | ---: | :--- | :--- |
| `paper/manuscript_v11_nature_cities.pdf` | 806,970 | `c6e41479a94fbb5d` | 15 页，`right_margin_overflows = 0`；Title 68 字符（零标点）、Abstract 134 w、Intro 386 w、Discussion 511 w、MainProse 3,489 w (`<=3,500`)、Methods 959 w、`55/55` 顺排文献 |
| `paper/supplementary_information_v11.pdf` | 207,981 | `33b3ae78f932e925` | 11 页，`right_margin_overflows = 0`；Notes 1–8、Tables S1–S14；无内部阅读层级表泄露 |
| `formal_proofs/CascadeWaveTheorems.lean` | 33,848 | `71565d702e862009` | **22/22 定理**，`rc=0`，0 警告 / 0 `sorry` / 0 自定义公理（新增 `theorem_2d`、`theorem_6a`） |
| `paper/v11_verified_bibliography.json` | 28,798 | `4ecf76611484c70e` | `55/55` 核验条目（新增 `horvitz1952`，修正 `wang2024_nc` 密度方向，逐项保留阅读层级） |
| `paper/source_data_v11/plotted_series_manifest.json` | 6,292 | `1fe6d49ff513496e` | **81/81 绘图系列** 1-to-1 CSV 精确对齐 |
| `artifacts/remote_evidence/v11_closure_20261206/v11_b1_identity_and_stats_closure.json` | 137,670 | `0205591705e611f2` | HPC `t45029`：既有 213 分片 **`8,540/8,540` 唯一键（0 重复）**、40 格四象限 `PPV*`、$B_A$、同时 max-$|t|$ CI、BCN 车道分层、IPW 文件回执 |
| `artifacts/remote_evidence/v11_closure_20261206/v11_c2_bcn_single_factor_demand.json` | 22,168 | `b145183c023310d4` | HPC `t44889..t44904`（16/16 分片）：**`800/800` 配对运行**（BCN $2\times 2$ 单因素需求×协议），0 瞬移 / 0 碰撞 / 0 违例 |
| `artifacts/remote_evidence/v11_closure_20261206/v11_c1_model_bundles.json` | 27,362 | `0a98e447cba2e0e9` | HPC `t44905..t44916`（12/12 分片）：**`720/720` 运行**（统一物理端点 + 4 传感层级），0 瞬移 / 0 碰撞 / 0 违例 |
| `artifacts/remote_evidence/v11_closure_20261206/v11_c1_unified_endpoint_and_live_mondrian.json` | 163,317 | `8f701fb5a0277910` | HPC `t45030..t45053`（24/24 修复后分片 `c1_live_r2`）：**`1,152` 连续 110-min 班次 / `5,760` 重叠实时阻塞**，0 瞬移 / 0 碰撞 / 0 违例 / 0 空集触发 |
| `artifacts/remote_evidence/v11_closure_20261206/v11_c3_ngsim_conservative_bounds.json` | 1,349 | `3cc3f9d6bbd793f7` | `gpu2` `t45027`（10.55 s）：Peachtree 3 全局情景 + 可证混合赋值单调界 |
| `artifacts/remote_evidence/v11_closure_20261206/v11_c3_40city_topology_audit.json` | 22,519 | `3fa686cacd8844cc` | `gpu2` `t44887`（3.39 s）：40/40 城有向直行 $L_{\mathrm{sig,thru}}$ + 精确 Boeing WCC 对比 + 去重裁剪段 |
| `artifacts/remote_evidence/v10_closure_20261205/v10_1_slc_holdout_probing_ipw_summary.json` | 86,856 | `2fb3f166241f00d2` | 既有 1,000-MC 静态 IPW 回执（UTC `2026-12-06T01:46:25.938869+00:00`，主机直跑 18.59 s；未重算） |

- **有界完整性门禁**：`python scripts/paper_v11/verify_v11_scientific_integrity.py` → **`TOTAL_ERRORS=0`**（同时说明：技术门禁仅验证脚本内声明的编译、单测、字数、引用顺序、28 条禁用术语正则、关键披露词、JSON 安全性、81 条绘图系列 CSV 对齐及 0 右溢，**不等同于独立同行评审的科学总验收**）。
- **单测回归**：`tests/test_v10_scientific_contracts.py` (`12/12`) + `tests/test_v11_scientific_contracts.py` (`10/10`) = **`22/22 PASSED`**。

---

## 二、逐项关闭总表（`R01–R30` 全部 30 项）

| 编号 | 级别 | 审稿问题摘要 | `v10.1` 问题状态 | `v11.0` 具体修复与新增证据（含不利/零结果原样保留） | 对应文件 / 表格 / 图 |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **R01** | P1 | 三城非同一物理回溢端点 | 占有率阈值 `0.65 / 0.45 / 0.9737` 并称同目标 | 明确区分城市特定占有率阈值与统一物理端点；新增 **720 次运行**测试同一物理接触算子（停车尾距上游入口 `<=25 m`，另报 5-s 持续与入口 `>=50%` 占有率）：SLC `72.5% / 36.3% / 16.3%`；BCN `98.8%`（与 `rho>=0.65` 一致率 `99.58%`）；**Paris `100.0% (240/240)` 退化原样保留** | Main Results、Fig. 5a、SI Table S7、`v11_c1_model_bundles.json` |
| **R02** | P1 | BCN p70 阈值开发时间线与“零测试窥视” | 仅以训练集公式论证“零窥视” | 删除“零窥视”强宣告；在正文与 SI Note 8 明示开发期因固定阈值 `0.55` 在 `test_nominal` 全阳性（AUROC 未定义）而引入训练 p70（`0.9737`），明确标为**探索性严重饱和目标** | Main Results、SI Note 8 |
| **R03** | P1 | 三类运行混称为“在线闭环” | 独立反事实、MC 回放、连续班次混报为 `6,620` | 新增 **Table 1（证据层级表）** 与分层总账，严格分离：观测档案 / 固定事件 (`2,720`) / 静态回放 (`5,900` + `720` 传感 + `1,000` MC) / 连续实时双侧班次 (`1,152` 班次 / `5,760` 阻塞) | Main Table 1、SI Note 8 |
| **R04** | P1 | 旧 40 班次实为单侧负类排除 | 仅更新 `alpha_0_live`，以 `p>q0` 触发 | 将旧 40 班次（720 次）明确重命名并移入 SI Note 7；新增 **`1,152` 次真双侧完整 Mondrian ACI 连续 110-min 班次**（`alpha_0, alpha_1 in [0.001,0.999]`, `gamma=0.04`，`900 s` 间隔 `< 1,200 s` 成熟窗，**严格仅当 `C_i={1}` 触发，`0.0%` 空集触发**），如实报告 SLC `n0=17` 过保守、BCN 探测成本 `1.61 pp`、Paris 滞留漂移负覆盖 `40.5%→42.9%` | Main Results、Fig. 5c、SI Table S3 & S12 & Note 7、`v11_c1_unified_endpoint_and_live_mondrian.json` |
| **R05** | P1 | IPW 被写为部署覆盖保证且混淆警报/动作率 | 称“完全恢复”，`22.2%` 混称动作率 | 改称固定 200 事件静态回放的均值恢复（`90.0%`），明示 **`[82.1%, 95.7%]` 为 5–95th MC 轨迹波动带**（非总体 95% CI）；严格区分 **警报率 `22.2%`** 与 **实际执行率 `18.8%`**（~6.6 次探测）；Lean `5e` 明确限定裁剪前单步无偏期望 | Main Results、Fig. 5b、SI Table S1 & S10 |
| **R06** | P1 | 短事故 `PPV*` 遗漏 `80.34%` 反例 | 主文概括 `0–6.7%` 漏报 `80.34%` | 主文 Results、Discussion、Table 2 与 SI Table S5 **全部显式披露 `80.34%`**（冻结对称 `SA_WH` @ 20% 旁路 180 s，`G=+5.74, C=+23.45 veh-h, Q++=0.49`），完整限定 `0.0–6.72%` 适用子集 | Main Results/Disc./Table 2、SI Table S5、`v11_b1` |
| **R07** | P1 | `PPV*` 条件象限区间、$B_A$ 与 Fig. 3d 跨域线 | 仅报有效象限分位数；Fig. 3d 混画 CA PPV 与 SLC `PPV*` | (a) SI Table S5 报告全部 40 格 **四象限份额 `(Q++,Q+-,Q-+,Q--)`** 及仅在 `Q++>=0.50` 下标注的**条件 95% 区间** + 无条件净收益 CI；(b) 新增 Lean `theorem_6a` 与 SI Table S8 核算精确 **$B_A = p_A G_A - (1-p_A)C_A$**，暴露 SLC `0%` `FixedHold` **符号反转（朴素 `+5.31` vs 实际 `B_A = -29.54 veh-h/次`，差 `-34.85`）**；(c) Fig. 3d 移除跨域阈值线，改为上 panel 纯 CA（vs `8.95%` 基率）+ 下 panel 同走廊 SLC $B_A$ vs 朴素池均值 | Main Fig. 3d、SI Table S5 & S8、`theorem_6a` |
| **R08** | P1 | 巴塞罗那新旧反转混杂需求与协议 | 将 `-0.73% → +29.90%` 归因负荷 | 新增 **`800` 次受控单因素 $2\times 2$ 需求×协议析因**（同种子 `9001..9020`）：固定 `P_old` 纯需求效应（`0%` 旁路 `NoHold +4.83, FixedHold +38.86, SA-WH +39.32, Gregoire +15.79 veh-h`）；固定 `1,874.9` 纯协议效应（`P_old→P_new`: `-7.57 / -50.77 / -69.59 [20/20 cap] / -30.04 veh-h`），明示二者共同主导反转 | Main Results/Disc.、Fig. 5e、SI Table S4、`v11_c2` |
| **R09** | P1 | 官方 IMD 身份升级 & “real blockages” 措辞 | `IMD×0.070` 称近似实测；模拟阻塞称 `real` | 统一改称 **official-IMD-derived demand scenario**，明示 2 车道站点 (`4073/4063`) 映射至 4 车道走廊与假设 `K=0.070`；全文将模拟事件统一改称 `physically imposed lane blockages` | Main Results/Methods、SI Note 3 |
| **R10** | P1 | NGSIM 三全局赋值非严格混合包络 | 将 `min/tie-break/max` 称为严格包络 | 保留 3 全局情景，并利用队尾连通单调性新增**可证混合赋值界**：共同集 `n=147` 为 **`[26,26]` (`>=5 m`)、`[16,17]` (`>=10 m`)、`max<=44.72 m`**；并集 `n=148` 为 **`[26,27]`、`[16,18]`**（含边界周期 `1245-0100|sec3|SB|ln1|g3361`） | Main Results、Fig. 1b、SI Table S6、`v11_c3_ngsim` |
| **R11** | P1 | 封闭阻塞非单调性论断错误 | 用 `q_res=15/8` 两点例声称封闭阻塞非单调 | 彻底删除错误非单调结论；新增 Lean `theorem_2d` 证明 **$q_{\mathrm{res}}=0, q_{\mathrm{in}}=a\gamma q_{\mathrm{cap}}$ 下 $s/\bar{w}_{\mathrm{sec}}(\gamma)$ 严格递减**，限定 `theorem_2c` 仅适用于 `q_res>0` 两点数值比较 | Main Results、SI Note 1、`theorem_2d` |
| **R12** | P1 | 140/260 m 未获验证的操作律与政策处方 | Table 1 切尺度归类；Discussion 给减碳/公交处方 | 重写 **Table 2 按已评估走廊情景组织**（不做跨城外推）；`140/260 m` 降为描述性分箱；Fig. 5f 去除跨城连线；删除公交/应急/减碳/基建投资既成处方 | Main Table 2/Disc.、Fig. 6 |
| **R13** | P2 | UDOT 共同入流 ≠ 共同观测算子 | 称分离脉冲与波速纯效应 | 明示 5 模型各有原生状态→占有率映射，RMSE 下降 `0.657→0.448` 反映**动力学与观测算子联合差异** | Main Results、SI Note 4 |
| **R14** | P2 | 40 城 OSM 三尺度定义、高架数、裁剪计数 | 无信号分岔中断；“911 高架”；`2,398` 称独立边 | 新增**有向直行信号链 $L_{\mathrm{sig,thru}}$**（偏角 `<=45°`，通过 `200 m` T 口夹具）：**`40/40` 城、`11,758` 链、城中位 `164.8 m`**；披露 `cos(lat)`、剔除 `*_link`、`40–1,500 m` 截断；区分 **`2,398` 端点裁剪操作 vs `2,393` 唯一动脉段**；区分 **`911` 改编 40-m 路径 vs `5,941` 精确 Boeing 诱导子图 WCC 额外分量**（均不称真实高架） | Main Results、Fig. 6、SI Note 6 & Table S13、`v11_c3_40city` |
| **R15** | P2 | 形式化证明范围夸大 | 仅列定理总数，未逐条标“未证明项” | SI **Table S1** 逐条列出全部 **22 条 Lean 4 引理**的“已形式化证明”与“**未**证明”边界 | SI Table S1 |
| **R16** | P2 | 线圈假阳性归因“车队”过强 | 称 `platoon FPR` | 统一改称 **occupancy false-positive rate relative to the queue-duration target** | Main Results、Fig. 3a |
| **R17** | P1/P2 | 分组均值、边际 CI 与无害承诺混用 | 仅报边际 CI | 新增 **同时 max-$|t|$ 学生化 95% CI 与 Holm–Bonferroni Wilcoxon $P$**：`0% Dir. ACI {1}` 5/5 均值负、3/5 边际负、**2/5 同时负**（`2/5` Holm `<0.05`）；`20% Dir. Always` **5/6 同时负**（`4/6` Holm `<0.05`；分流 `[-0.40,+0.36]` veh-h） | Main Fig. 4d、SI Table S9、`v11_b1` |
| **R18** | P2 | 合并静默覆盖与“100% 本地离线复现”过强 | `dict[key]=row` 可静默覆盖 | 服务端严格拒重扫描既有 213 分片 **`8,540/8,540` 唯一键（0 重复）**；新 `v11` 合并器全部 `assert key not in seen`；分层声明复现级别（摘要制图 / 原件重算 / 冻结环境重跑） | SI Note 8、Main Data/Code avail.、`v11_b1` |
| **R19** | P2 | 安全/碰撞数与作业替代记录 | 易被简写为全零碰撞 | 显式披露全 **`11,212` 主试验合计 `10` 次微观碰撞告警**（6 次在 `1,600` 套件 + 4 次在 `2,600` SLC 套件 + **0 次**在全部连续班次/Paris/BCN/新 2,672 运行）；`v11_scheduleurm_job_ledger.json` 完整记录 108 条任务及替代关系 | Main Scope、SI Note 8、job ledger |
| **R20** | P2 | 图表与 Source Data 1-to-1 缺漏 & 旧 bug 曲线 | Fig. 5f 漏 Grégoire、panel 标错、Fig. 4c 展旧 bug | 删除 Fig. 4c 旧 bug 曲线；Fig. 5f 改为 BCN 车道分层；新增 **`plotted_series_manifest.json`（81/81 绘图系列）** 并在门禁自动断言每条系列与 CSV 1-to-1 对齐 | `paper/source_data_v11/`、`verify_v11` |
| **R21** | P1 | Wang et al. (2024) 密度结论写反 | 误写地形碎片化“降低”密度 | 引言与书目修正为 **increases urban density**（`Nature Cities 1, 642–653, 2024`） | Main Intro、`v11_verified_bibliography.json` |
| **R22** | P1/P2 | 缺少 Horvitz–Thompson 1952 与 Wang & Simeone 2026 对比 | 缺 HT 1952，未正面对比 Wang & Simeone IPW | 补入 **`horvitz1952`**（DOI `10.1080/01621459.1952.10483446`）；引言与讨论正面对比 `wang2026_preprint`（指出干道限流增加的是**行动诱导反事实删失与真实物理排队探测代价**）；修正 6 篇最近邻（Liu 2009、Wu & Liu 2011、Han 2014、Han & Gayah 2015、Taylor 2017、Boeing 2025）描述 | Main Intro/Disc.、`v11_verified_bibliography.json` |
| **R23** | P2 | 内部代码术语与防御性长文 | 正文出现 `Live_Conformal_1`、`VersionID` 等 | 门禁强制 **28 条禁用术语正则**，正文（`## Code availability` 之前）清零内部标识符；统一在 Discussion 末设单段 `Scope and limitations` | Main Text、`verify_v11` |
| **R24** | P2 | CA 事后目录入组 vs 在线首次上报流 | 仅强调 `t_issue` 特征因果 | 正文与 SI Note 2 明示加州实验条件于**事后组装的发布事件目录**，属回顾性固定时钟回放且 2024-11 复用于建模迭代 | Main Results、SI Note 2 |
| **R25** | P2 | 跨城本地重训与反馈重叠差异 | 易误读为零适配冻结迁移 | 明示 Paris/BCN 均为本地重新拟合/标准化/校准及各自成熟规则（非冻结 SLC 模型），且指出 BCN 并列值导致训练/测试阳性率 `60%/69%` | Main Methods、SI Note 5 |
| **R26** | P2 | ACI 裁剪区间与事前/事后等率对照 | 笼统写 `[0,1]`，混称等率对照 | **SI Table S3** 逐版本列出精确裁剪区间（`[0.001,0.999]` / `[0,1]` / `[0.005,0.50]` / `[0.001,0.999]`）；严格区分 **事前校准冻结阈值（`-9.93 veh-h`）** 与 **事后等动作率诊断（`-12.10 veh-h`）** | Main Results、Fig. 5d、SI Table S3 & S8 |
| **R27** | P2 | 理想化全街区传感假设 | 未对比现实固定线圈 | 新增 **4 传感层级对比（720 次运行）**：6-m 线圈仅测 `0.7458` / 线圈+受损车道 `0.8107` vs 全街区 `0.8310` / 全街区+车道 `0.8438`（SLC 持续 5-s 接触），诚实界定信息制度 | Main Results/Disc.、Fig. 5a、SI Table S7 |
| **R28** | P2 | 异质 BCN 含全封闭 4 车道 | 统称“部分封堵” | 更名为**异质 2–4 车道阻塞组（`18 / 41 / 41`）**并新增完整车道分层（SI Table S11 & Fig. 5f）：收益集中于 `2L (-10.24% / -5.30%)` 与 `3L (-8.75% / -4.54%)`，**`4L` 跨零（`-2.88% [-7.17,+1.94]` / `-0.59% [-4.12,+3.79]`）** | Main Results、Fig. 5f、SI Table S11 |
| **R29** | P2/待核 | 状态退出滞后与共享车道服务率 | 易误读为精确清障观测与精确共享车道 | 改称 **state-based recovery exit** 与 **660-s maximum action limit**（明示 SLC 中位提前 `-5..-6 s`、BCN `37–46%` 触上限）；SI Algorithm S1 显式披露共享直转车道按独立可用车道近似 | Main Methods、SI Note 3 |
| **R30** | P2 | IPW 执行来源回执缺失 | 226 任务表内无成功 ID | **未重算 IPW**；在 SI Note 8 与 `v11_b1` 补存原始文件 SHA-256（`2fb3f166241f00d2...`, `86,856 B`, UTC `2026-12-06T01:46:25.938869+00:00`）并明示该次为修复键名后在计算节点直接执行 18.59 s | SI Note 8、`v11_b1` |

---

## 三、开发期自查拦截与透明纠错记录（零隐瞒）

1. **`C1-live` 首批作业 `t44917..t44961` 代码缺陷拦截与隔离替换**：在核查首批 `results_v11/c1_live/` 时，发现 `run_v11_c1_unified_and_live_worker.py` 存在 3 处真实 bug——(i) `conformal_quantile(scores, 1.0 - a0)` 误传 `1 - alpha_t`（取到 10 分位而非 90 分位）；(ii) 旁路类键名误写 `"main_bypass"`/`"main_through"`（生产键为 `"r_bypass_aff"`/`"main_affected"`）；(iii) 误读 `"class_delay_vehh"`（生产键为 `"subgroups"`）。**处置**：全部修复后新增永久回归单测 `test_10_conformal_quantile_alpha_direction`（`22/22` 通过），未覆盖、未混用旧目录，直接在独立目录 `results_v11/c1_live_r2/` 重跑全部 24 条完整轨迹（**`t45030..t45053`，24/24 DONE**）；旧 24 条记录在 `v11_scheduleurm_job_ledger.json` 中显式标记 `done_prefix_bug_excluded_superseded_by_t45030_t45053`。
2. **`scheduleurm` 108 条纯 Paper 1 `v11.0` 任务账本**：`55` 条规范终态 `done`（`1` OSM `t44887` + `1` NGSIM `t45027` + `1` B1 `t45029` + `16` C2 `t44889..t44904` + `12` C1-phys `t44905..t44916` + `24` C1-live `t45030..t45053`）+ `24` 条排除旧 `c1_live` + `1` 条初版 B1 `t44888` + `1` 条失败 NGSIM `t44886`（`AttributeError`）+ `27` 条排队期干净取消（`t45001..t45026, t45028`，因 `cpu=4` 阻塞或补加 `--skip-launch-staging`）= **108 条，0 运行中**。
3. **主图与渲染 PDF 逐页目检拦截**：
   - 主图 5 处修复：`Fig4a` Paris 标题间距、`Fig5a` `ylim(0.43,0.90)` 避让图例、`Fig5b` 标注框避让曲线、`Fig5d` `Grégoire exact` 键名修复恢复真实非零柱形、`Fig6c` 统一三行均为城市中位数份额。
   - PDF 逐页目检 6 处修复：主文 Table 1 `$4\times 4$` 转义修复（消除 `4imes4`）、正文移除 2 处残留 `` `Always_Meter` `` 代码体、SI Table S2 补齐精确 `(k_min)/(k_max)` 与 `Info-4c` 名称、SI Table S5 缩短列头避让碰撞、SI Table S6 与主文/Note 6 区间改用数学括号 `$[26,26]$` 与 `12 / 23 / 5`（消除 LaTeX 误转上标）、**SI Table S10 修复 `mean_delta_vehh` 键名（消除 `+0.00` 占位）**、SI Table S12 缩短策略标签消除列重叠。

---

## 四、主试验运行总数精确对账（`11,212` 主试验 + `1,000` 辅助）

| 套件 | 预期运行数 | 实读原始数 | 唯一键数 | 重复 | 瞬移 | 碰撞告警 | 安全违例 |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 既有压力基准 & `PPV*` (`v10.0`) | 1,600 | 1,600 | 1,600 | 0 | 0 | 6 | 0 |
| SLC 同钟基线 + 200 事反事实回放 (`v10.0`) | 3,100 | 3,100 | 3,100 | 0 | 0 | 4 | 0 |
| SLC 旧单侧 40 班次审计 (`v10.0`，已移 Note 7) | 720 | 720 | 720 | 0 | 0 | 0 | 0 |
| Paris 同钟迁移回放 (`v10.1`) | 1,400 | 1,400 | 1,400 | 0 | 0 | 0 | 0 |
| BCN-1875 异质 2–4 车道同钟回放 (`v10.1`) | 1,400 | 1,400 | 1,400 | 0 | 0 | 0 | 0 |
| BCN-1875 固定 360-s 4 车道 (`v10.1`) | 320 | 320 | 320 | 0 | 0 | 0 | 0 |
| **新增 BCN 单因素 $2\times 2$ 需求×协议 (`v11.0`)** | **800** | **800** | **800** | **0** | **0** | **0** | **0** |
| **新增三城统一物理端点 & 4 传感层级 (`v11.0`)** | **720** | **720** | **720** | **0** | **0** | **0** | **0** |
| **新增连续双侧完整 Mondrian 班次 (`v11.0`)** | **1,152** | **1,152** | **1,152** | **0** | **0** | **0** | **0** |
| **主试验合计** | **11,212** | **11,212** | **11,212** | **0** | **0** | **10** | **0** |
| 降级辅助：旧外生警报压力测试 (`v9.0`) | 1,000 | — | — | — | 0 | 0 | 0 |

---

## 五、与三篇 *Nature Cities* 论文的诚实四维对标（沿用 Astra §8.2 标尺，分辨率 `±0.5`）

> **声明**：下表为基于 Astra 审稿报告 §8.2 同一标尺（10 分制、分辨率约 `±0.5`）的**内部自查估计**，不是编辑部录用概率，也不替代新一轮独立外部审阅。

| 论文 | 重要性与深度 | 创新性 | 可读性与叙事 | 期刊匹配度 | 均分（参考序） | 核心结构优势 / 差距说明 |
| :--- | ---: | ---: | ---: | ---: | :--- | :--- |
| **Arora et al. (2026)** | 9.0 | 8.5 | 8.5 | 9.5 | **8.88** (1) | 10 城真实导航路由 switchback 现场干预，端到端真实因果链不可替代 |
| **Wang, Saiz & Li (2024)** | 8.5 | 8.5 | 8.5 | 9.0 | **8.63** (2) | 全球自然地形碎片化—密度—交通—增长统一实证解释框架 |
| **Fang et al. (2026)** | 8.5 | 8.0 | 8.0 | 9.0 | **8.38** (3) | 306 城洪水风险 × 区域间投入产出级联模型，宏观政策清晰 |
| 本稿 `v10.1`（Astra 独立评） | 7.5 | 7.0 | 7.0 | 7.5 | 7.25 (4) | 30 项错配、选择性概括、内部术语、过度外推 |
| **本稿 `v11.0`（诚实自估）** | **8.0–8.5** | **7.5–8.0** | **8.0–8.5** | **8.0** | **~8.0** (4) | 全部 `R01–R30` 闭环，统一“三重耦合时钟 + $B_A$”主线，新增 2,672 次决定性实验与 0 术语精修；**但仍不能宣称四维领先三篇已发表论文** |

**仍客观存在的结构性上限（未夸大）**：
1. 缺少类似 Arora et al. (2026) 的**真实市政信号现场 switchback 试验**（本稿闭环仍为 3 座真实 OSM 走廊的微观仿真 + 外生 0%/20% 旁路）。
2. 40 城 OSM 仅为静态街道间距审计，经验覆盖广度低于 Wang et al. (2024) 全球计量与 Fang et al. (2026) 306 城经济级联。
3. 55 条文献中仅部分核心条目已完成全文逐句核对（完整阅读层级留存内部档案 `docs/audits/v11_bibliography_verification_archive.md`，投稿前仍建议对剩余仅元数据/摘要条目做最终逐句核查）。
