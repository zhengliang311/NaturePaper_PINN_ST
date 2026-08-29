---
title: "突发局部供给冲击、路网回溢级联与物理智能测量：统一执行管线"
version: "v2.2"
date: "2026-08-25"
status: "DRAFT / P0_RUNNING"
---

# 0. Go-Live 判定

范围定义：本管线中的“网络”或“路网”仅指道路交通网络（路段、交通节点、转向关系、车辆流与信号控制），不涉及计算机网络、网络攻击、漏洞利用或渗透测试；所有压力与完整性检查均为道路交通模型的科学和数值检查。

v2.2 允许立即执行 P0、P1 启动、T0/T1 参考物理和探索性 GP1。确认性运行只有在对应配置、数据、MDE、预算、失败规则和审计人冻结后才可标为 `GATE_READY`。

当前禁止：

- 把探索性结果放入确认性主表；
- 访问锁定城市的结果或标签；
- 城市级 Pure-PINN 大训练；
- 未通过 GP5/G9/G12 的实时动作下发；
- 反复查看同一测试集并修改模型；
- 将旧项目结果或同一生成器当作独立证据；
- 把敏感数据、凭据或控制接口输入公共 AI 服务。

# 1. 状态机与冻结层级

## 1.1 阶段状态

`DRAFT -> READY -> RUNNING -> REVIEW -> PASSED | CONDITIONAL | FAILED -> DEPRECATED`

执行进度必须另行记录：

- `NOT_STARTED`
- `STARTED`
- `PILOT_COMPLETE`
- `GATE_READY`
- `PASSED`

“第几周启动”不等于“该周完成并过门”。

## 1.2 七级冻结

| 冻结 | 对象 | 解锁后变化 |
|---|---|---|
| F0 | 协议、主张、端点、时钟、estimand | 原分析保留；新分析探索性 |
| F1 | 数据来源、schema、采样框、split | 必须 CR；测试集不得回流 |
| F2 | 模型、基线、超参预算、环境 | 冻结 commit/config hash |
| F3 | 统计分析、MDE、alpha、缺失和 harm | 不得看结果后降低标准 |
| F4 | 原始结果和失败运行 | write-once，产物哈希 |
| F5 | 图表、Source Data、文字主张 | 逐图 lineage |
| F6 | 投稿包、相关稿件与披露 | 签名 tag/归档 DOI |

# 2. 唯一执行 DAG

```text
P0 governance + novelty ─> P1 data/city ─> P2 endpoints ─> P3 reference physics
P2 + P3 ─> P6 atlas/pilot ─> P6B mechanism-definition freeze ─> P7/GP3 measurement
                                   │                         └─> P9 P/H/R freeze
optional P branch: P4/GP1 ─> P5/GP2 ───────────────────────────────┘
optional operator: P8/GP4 ─────────────────────────────────────────┘
P6 + P9 ─> P10 frozen mechanism validation ─> P11/GP5 ─> P12 red team
P9 + P10 + P12 ─> P13 two locked cities ─┬─> P13B breadth/theorem
                                         └─> P14 shadow ─> P15 field
P13 ─> P16E evidence-matched portfolio; P13B + P15 ─> P16N Nature flagship
```

硬依赖：

- P4 正式运行依赖 GP0 + T0 参考解；
- P5 依赖 GP1 + 节点参考模型；
- P4/P5 和 P8 是可失败的可选分支；其失败不得阻断 P7/P9 的 H/R 测量路线，也不得改写为成功；
- P7/P8 依赖 G5F 机制操作定义冻结，不以 GP2 成功为前提；
- P11 依赖 P/H/R 候选和机制定义冻结；
- P13 依赖独立红队；
- P14 shadow 依赖 GP5/G9/G10/G11；P15 现场依赖 G12 和独立安全批准；
- P16N Nature 旗舰路线必须同时通过 GP5/G11/G11B/G12/G13，P16E 不得使用 F-H3 或全球普适措辞。

机器可读版本位于 `configs/governance/pipeline_dag.yaml`。

# 3. P0：正式实验前的冻结包

P0 只有在以下产物无主字段 TBD、经唯一 accountable owner 和独立 auditor 签字后才通过：

- `project_freeze.yaml`
- `pipeline_dag.yaml`
- `split_and_unlock_contract.yaml`
- `statistical_analysis_plan.yaml`
- `baseline_fairness_contract.yaml`
- `feature_availability_registry.csv`
- `estimand_registry.yaml`
- `gate_registry.yaml`
- `configs/mechanisms/amplification_viability_contract.yaml`
- `gp_test_matrix.csv`
- `claim_evidence_ledger.yaml`
- `risk_register.csv`
- `compute_inventory.yaml`
- `retry_policy.yaml`
- `freeze_registry.yaml`
- 新颖性矩阵、因果 DAG、事件采样框和端点手册。

当前 P0 状态为 `RUNNING`，不是 `PASSED`。

# 4. 数据、特征与测试隔离 SOP

## 4.1 入库

1. 记录来源、许可、获取时间、相对路径、字节和 SHA256；
2. 原始数据只读，转换生成新版本；
3. 保存 UTC 与本地时间、坐标系、网络/地图版本；
4. 字段登记 `observed_at/available_at/revised_at`；
5. 对事件去重并保留报告概率、置信度和所有修订；
6. 敏感等级采用 Public/Controlled/Restricted/Prohibited；
7. 生成 Data Card、schema、质量和选择流程图。

F-H1/F-H2 当前采用 `incident-aware prognosis` 作为 `DRAFT_NOT_FROZEN` 的主信息制度候选，而不是已冻结决定。主抽样框只纳入经独立事件内在证据确认的 `unplanned_abrupt_localized_supply_loss`；计划性施工或封道只进入独立的计划扰动/控制验证总体，不得进入 F-H1/F-H2 主总体。`t0` 候选定义为首个不可变、带版本且可合法使用、并把供给损失唯一定位到一个冻结有向路段、movement 或预指定连续走廊的运营记录版本的 `available_at`；issue time 为 `t0 + tau0`，其中 `tau0` 当前是未冻结候选，须在查看锁定结果前冻结。该位置单元必须同时用于模型条件化、供给损失构造和端点传播起点，后续更细 geocode 或修订不得倒签。issue-time landmark 筛查必须机器保留 `PRESENT`、`ABSENT`、`UNKNOWN` 三态：仅 `ABSENT` 在其他前瞻资格条件同时满足时进入 prospective 主风险集，`PRESENT` 作为既有级联事前排除，`UNKNOWN` 保留在筛选分母和不确定性核算中且其主规则须在查看结局前冻结；三态不得用 issue time 后的修订、结局裁决或模型输出回填。资格 `UNKNOWN`、issue-time 级联状态 `UNKNOWN` 和随访端点 `UNKNOWN` 分别登记。

## 4.2 split

- 四层：train、tune、calibration、locked_test；
- 按事件、日期、走廊和城市隔离；
- 同一事件、相邻泄漏窗口和重复报告实行 purge/embargo；
- scaler、插值器、缺失模型、图嵌入和后验/共形校准只能在合同允许的数据上拟合；
- 测试解锁由独立角色执行，只返回预注册指标；
- locked_test 第一次获准访问后永久标记 `SPENT`，不存在“重新锁回即恢复独立性”。
- 每次访问追加到 `test_access_log.jsonl`，不得修改既有行。

## 4.3 迭代上限

每个 Gate 最多两次预注册结构修订。失败后：

1. 保留失败结果；
2. 提交 Change Request；
3. 只能用新的开发数据调整；
4. 只有同一冻结模型的预注册序贯查看可用 alpha-spending；
5. 依据测试结果作任何结构修改后，原集所有重跑均为探索性，再确认必须使用新独立锁定集；
6. 连续失败执行 pivot/kill，不能降低基线或删除失败场景。

# 5. 基线公平合同

所有主要模型比较采用三种视角：

1. **best-practice 主比较**：相同原始信息、时钟、动作/安全层，各方法按领域最佳实践充分调优；
2. **资源 Pareto**：冻结成本、能耗和时延层级下报告 accuracy-cost-energy-latency 前沿；
3. **统一硬件敏感性**：只在技术上可比时使用相同硬件与精度。

必须报告：参数量、训练/校准/推理、内存、能耗代理、失败率、维护成本、一次性场景和 many-query 摊销 `N*`。消融需要在相同预算下独立重调，不能只拆模块却保留原超参。
若候选只在人为等 GPU 小时或等网格约束下胜出、却输给 best-practice R/H，不得称必要增量。

机器环境不是科学样本或独立复现单位。不同 CPU/GPU、操作系统、数值精度和软件栈的结果不得朴素混池；跨机器敏感性必须报告环境特异结果、按事前等价界实施的 cluster-aware TOST、method-by-environment 交互，以及单位级和 seed 级交互的异质性分位数/上界。差异不显著不等于等价，平均 TOST 通过也不能单独支持“配置无关”。成对候选—比较器仍须在同一环境内执行。

# 6. T0/T1 参考物理 SOP

## 6.1 必测场景

- 均匀平衡和闭合守恒；
- Riemann 激波/稀疏波；
- 固定和时变局部容量瓶颈；
- 完全封闭、清障和分阶段恢复；
- 开放边界质量账本；
- 合流、分流、信号、有限存储和回溢；
- 网格/CFL 收敛；
- 与第二独立实现或解析解比较。

## 6.2 硬门

- 闭合系统累计相对质量误差 <= `1e-6`；
- 开放系统完整账目误差 <= `0.1%`；
- 节点、非负、容量和信号硬违例为 0；
- 激波位置/速度呈预期网格收敛；
- 60–90 分钟无随时间增长的非物理漂移。

任一系统性物理失败，禁止扩网和正式 GP1。

# 7. GP1/GP2 SOP

## 7.1 GP1

比较标准强形式 PINN、wPINN/WEPINN、v2.2 候选、成熟有限体积法。至少覆盖 Riemann、移动激波、固定/时变瓶颈和事故接口。

锁定前先导默认：至少 4 类问题、200 个独立参数场景；场景是统计单位。

Go：

- 相对最强当前 PINN 至少非劣；
- 相对标准强形式 PINN主误差改善 >= 15%，配对 95% CI 不跨 0；
- 质量残差 <= 0.1%，熵违例无系统空间簇；
- 不变量域和容量硬越界 0；
- 成功率 >= 90%，总成本在预算内。

两次结构修订仍失败：终止城市级 P，允许修复后的 H/R。

## 7.2 GP2

在至少 1,000 个随机节点状态和 100 个 60–90 分钟小网络场景上验证节点 LP/Riemann solver、FIFO/部分 FIFO、信号和回溢。

Go：约束违例 0；质量漂移 <= 0.1%；激波跨节点到达误差不超过一个输出时间间隔或一个空间单元；固定活动集 AD/方向有限差分一致。失败时禁止城市级 P。

# 8. GP3、机制、控制与外部验证

## 8.1 GP3

候选场景覆盖 5%/10%/20% 观测、异步、MNAR、漂移和不同传感器类型；这些覆盖水平仍须在确认性运行前冻结。当前主任务候选是 `incident-aware prognosis`，状态为 `DRAFT_NOT_FROZEN`；只能读取逐字段登记并在 issue time 已 `available` 的初报信息，初报位置采用首个合格记录中的冻结位置单元且不得再作 F-H2 主端点。`sensor-only detection/localisation` 不读取事故报告、按固定监测周期发报，仅作为支持性任务。端点开发先导必须对候选模型输出盲化且锁定评估结果保持封存；用于端点开发的事件不得进入锁定复现或确认总体。

GP3/F-H2：主对象是 issue-time 路网交通状态、局部供给损失严重度和恢复轨迹的多分量边际预测分布。当前候选规则要求 P/H 胜者在三个语义分量拟定权重严格各为 `1/3` 的 dimensionless weighted-mean marginal CRPS 上胜过最强 R+同化与纯数据比较器并达到 MIE；先在分量内汇总，再在母事件簇内折叠区间和算法重复，较长事件和额外重复不得获得更大科学权重。候选主效应尺度是 `1 - cluster-weighted mean candidate CRPS / cluster-weighted mean comparator CRPS`，正值有益；边际覆盖、OOD 和 p95 时延同时过门。该 score、效应尺度、各分量无量纲化、missing-truth 规则和比较器集合须由最终 SAP 与独立统计审查在结果前冻结。边际 CRPS 不识别联合后验依赖，联合依赖主张须另冻 multivariate proper score；不得在 error/CRPS 或多个任务之间事后择优。

`gp_test_matrix.csv` 中 GP3/GP3P 的 `10%` 相对改善和 `5` 个百分点边际覆盖偏差是明确的未冻结候选，不是现行确认门槛。score、效应尺度、两项阈值、p95 周期和推断规则未在查看锁定结果前冻结时，GP3/GP3P 确认性运行与 Go 决策均保持阻断。

GP3P/S-CORE-P：P 单独在完全相同的主任务、proper score、信息和预算下胜过最强 H、R+同化与纯数据比较器。H 胜出只能支持 F-H2，不能支持 PINN 必要性；GP3P 失败不阻断 H/R 路线。

## 8.2 G5 机制

G5F 必须先于 GP3 冻结增广输入、有限幅增益、非预知反馈可生存裕度和唯一联合边界定义。GP3 run manifest 携带合同 hash；P10 只能验证冻结定义。必须有活动集/网格/范数/行为敏感性和反证集。

F-H1 当前主任务候选是 incident-aware prospective spillback prognosis，并未冻结。风险集由 issue time 可得证据建立；landmark 筛查必须输出 `PRESENT`、`ABSENT`、`UNKNOWN` 三态，只有 `ABSENT` 在其他前瞻资格条件同时满足时进入 prospective 主风险集。`PRESENT` 事前排除；`UNKNOWN` 保留且其主处理规则须在查看结局前冻结，不得用 issue time 后信息或随访端点裁决回填，也不得强制为二元状态。结局候选要求回溢沿冻结的有向上游影响图的一条 simple path 依次穿越 `K` 个不同物理交叉口边界，每个阻塞持续 `D` 且完整落在 `H` 内。图允许环，不采用全局拓扑序；合流/分流按冻结 lane-to-lane 转向连通性，回环、振荡和重复边界不得重复计数。

资格 `UNKNOWN` 与端点 `UNKNOWN` 必须分别保留和核算：资格未解决者不进入主风险集，其他方面合格但端点不明者留在风险集核算，均不得把 UNKNOWN 强制为 0/1 或静默删除。Brier 只对独立裁决的二元结局定义；missing-outcome/partial-identification 规则尚未冻结时 fail closed。

Go：母事件簇内预测重复折叠后的配对 Brier 差（candidate minus comparator）的冻结决策上界低于 `-MIE`；校准、提前量和净获益同时过门。机制措辞另需剂量—响应、局部容量干预、拓扑/位置负对照、参数消融和经验算子闭环；Brier 改善不能单独证明机制。

## 8.3 GP5/G9

- AD/有限差分方向一致率 >= 95%，余弦 >= 0.90；
- 每个候选动作独立前向重算；
- p95 求解低于控制周期 50%，p99 低于 80%；
- 超时/OOD/通信失败 100% 回退；
- 超时/OOD 回退保留原分配并进入 F-H3 的 ITT 与失败率核算；
- 压力场景零硬违例只证明冻结 suite 覆盖；不能据此估计目标运营分布的违例概率或风险上界；
- 只有来自结果前冻结的目标运营分布之有效独立样本才可给概率风险上界；目标分布、聚类/独立抽样单元、暴露分母、cluster-aware 一侧上界方法与置信水平、最大可接受阈值和多重性必须在查看结果前冻结；
- “100% 回退”仅限已测试场景，formal guarantee、运营分布风险界与 stress-suite coverage 必须分开报告；
- 相对最强 best-practice 与资源 Pareto 控制，唯一冻结主效应达到 MIE，CVaR 和全部救援/公平 soft harm 同时过门；
- `phase_conflict_violation`、`minimum_green_rule_violation`、`yellow_clearance_rule_violation`、`all_red_clearance_rule_violation`、`emergency_access_hard_violation` 是五项精确硬否决：任何一次观测违例均使 F-H3 失败并禁止部署，不能由收益、soft harm 非劣或失败运行最坏分数抵消；零观测仍须报告事前规定的一侧风险上界。

任何 F-H3/equal-safety 旗舰判定都是无条件合取判定：冻结直接运营 ITT 达 MDE、全部 soft harm 满足非劣界、五项硬否决均无观测违例，以及目标运营分布一侧风险上界低于结果前冻结的 `p_max`，必须同时成立；任一项失败或所需风险界未事前定义即失败或保持不可判定。纯 stress-suite 报告可以只给覆盖结论，但不得作 F-H3 运营效应或 equal-safety 主张。

失败时禁用梯度或现场路线，不强行输出绿信比。

## 8.4 G10/G11/G11B/G13

- G10：独立生成器方向一致，冻结效应保留率及其区间超过 margin，无 harm；不能用事后“模型偏差解释”放过。
- G11：两个锁定城市一次性解锁；每个城市的 candidate-minus-comparator Brier 差的冻结决策上界均须低于该城市事前冻结的复制门槛，门槛沿用负值有益尺度，是否取 `-MIE` 由最终 SAP 在结果前冻结；无结果后调参并分别报告失败城市。
- G11B：Nature 主刊路线需要 4–6 个异质城市的冻结广度证据，或覆盖适用域的强定理；两城只允许两地措辞。
- G13：F-H3 原始端点为前瞻固定需求队列的有限时域延误，分母是分配前固定且不受政策影响的预分配需求量或外生实测尝试需求量；端点内部不作 treatment-control 相减，集群 ITT 只计算一次对照差。采用无条件合取判定：设计功效 >= 80%、ITT 达 MDE、soft harm 满足非劣界、五项硬否决为零，且目标运营分布一侧风险上界低于结果前冻结的 `p_max`；任何一项失败均使 F-H3 失败并禁止部署。

# 9. 远程服务器执行 SOP

## 9.1 前置安全门

- 轮换聊天中披露的密码，改用项目专用 SSH 密钥；
- 核验 host-key 指纹；
- 禁止凭据进入 Git、命令行、日志、manifest 或 shell history；
- 只部署已提交的 commit 和不可变配置；
- 正式数据和锁定标签按最小权限隔离。

## 9.2 资源角色（待 preflight 验证）

- CPU1：参考求解器、解析/合成真值和场景生成；
- CPU2：ETL、统计、强基线和 Gate 报告；
- GPU1：开发训练；
- GPU2：冻结配置独立复现和消融。

成对候选—比较器必须在同一机器环境内复跑；跨机器只按预注册的计算环境等价性与异质性设计解释，不得把机器、设备或 seed 当作科学样本，也不得朴素混池。主机分工不是盲法本身，独立复现者仍需隔离测试标签。

上述名称只是计划角色，不是机器准入证据。CPU1/CPU2 若为 Windows 环境，必须使用独立的 Windows runtime lock 与 processor-group aware 采集器，或提供可验证的 Linux 虚拟化/容器边界；不得直接复用 Linux 裸机锁。超算 node001--node006 必须逐物理节点建档，不能合并成一个“超算 CPU”角色；node007 的每个 GPU UUID 必须独立绑定。在分布式训练合同实现前，node007 只允许相互独立的单卡作业，不允许把四卡 DDP 结果作为正式科学输出。

## 9.3 作业清单

每个 attempt 有唯一 run ID，并记录 commit、dirty、配置/数据/环境哈希、不可变容器 digest，或经准入的裸机 runtime-lock 与同一 allocation 的 host-completion receipt、完整命令、主机/GPU UUID、调度 ID、父 run、UTC、stdout/stderr、退出码、资源、checkpoint 和输出 SHA256。不适用字段必须显式记为 `NA` 并给出机器可读原因，不能用空值冒充已记录。

- 基础设施失败：同配置最多自动重试 2 次；
- NaN/数值失败：隔离产物，不自动改超参；
- 科学失败：不得重跑“补过”，提交 Gate verdict/CR；
- checkpoint 原子写入并校验；运行目录 write-once。

# 10. Nature_SignalControl 导入 SOP

只允许先登记，不允许整仓复制。可复用对象是网络输入、代码骨架和格式夹具；既有结果不能作为独立证据。

每个导入资产必须记录源仓 commit、原路径、哈希、许可、敏感等级、污染状态、转换脚本和本项目角色。已参与旧项目开发/调参的 Berlin、LuST、Dublin、Nagoya、InTAS 等仅作开发/回归。LIS/RIO 只能在当前项目完成污染复核和协议冻结后作为候选锁定网络解封。

旧 demand/weather 场景不是本项目的局部供给冲击；必须新建 topology-aware 连通路段/走廊事件生成器，并验证 onset、duration、severity、partial/full closure、rerouting、恢复和配对无事件对照。

旧 Webster、MaxPressure、perimeter 名称不得直接沿用为强基线，须重新实现并用 toy network 证明其动作语义。

# 11. 八周现实执行表

| 周 | 允许目标 | 不承诺 |
|---|---|---|
| 1 | P0、资产/许可、新颖性、数据可行性 | G0/G1 自动通过 |
| 2–3 | T0/T1、事故接口、账本、独立实现 | 城市级模型 |
| 3–5 | GP1 开发与一次锁定复现 | PINN 胜出 |
| 5–7 | GP2、小网；事件图谱/机制先导 | GP4/GP5 正式通过 |
| 7–8 | GP3/有限幅度机制 smoke、空环境复现、红队 | 盲城市、现场、论文 |

八周决策：`CONTINUE_DUAL_CORE`、`CONDITIONAL`、`PIVOT_METHOD`、`PIVOT_MECHANISM` 或 `STOP_CLAIM`。

# 12. G14 投稿包

G14 需逐项核验：主文、Methods、Extended Data、Supplementary Information、逐图 Source Data、Reporting Summary（适用时）、伦理/隐私/现场批准、数据和代码声明、Cover Letter、作者贡献、利益冲突、致谢、相关稿件/预印本、AI 使用、推荐/回避审稿人、图像完整性、统计/代码审计和从空环境复现。

只有 F-H1/F-H2/F-H3 均由锁定证据支持、所有主图可重建、独立编辑红队通过发现性/广度/决定性证据/透明安全四项测试，才考虑 Nature 主刊。
