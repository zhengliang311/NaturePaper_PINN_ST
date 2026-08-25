---
title: "突发局部供给冲击、路网回溢级联与 CEG-PINN：统一执行管线与标准作业程序"
subtitle: "机制—PINN 双核心、P/H/R 三分支、G0–G14 与 GP0–GP5 的 Go-Live SOP"
version: "v2.1"
date: "2026-08-24"
status: "可立即启动 P0–P4；Day 10 完成 G0/G1/GP0 预审"
language: "zh-CN"
---

# 文件二｜机制—PINN 双轨统一执行管线与 SOP v2.1

> **文件定位**  
> 本 SOP 把科学研究方案转化为团队可直接执行、审计、回滚和复现的项目状态机。PINN 是必须研发和验证的核心方法分支；但任何性能、泛化或工程优势都必须由预注册证据决定。未经 Gate 允许，不得扩大网络、查看盲城市、修改主要终点或向真实控制系统下发动作。

---

# 0. Go-Live 总则

## 0.1 允许立即启动的工作

今天即可执行：

- 建立仓库、环境、数据注册和证据账本；
- 冻结旗舰命题、事件类、城市角色和独立端点草案；
- 下载并登记开放数据元数据；
- 实现 CTM/LTM 最小参考求解器；
- 实现单路段 weak/entropy PINN 原型；
- 启动城市外联、数据许可、真值窗口和计划性扰动协议；
- 建立 CEG-PINN 架构说明和 GP0–GP5 测试矩阵。

暂不允许：

- 未冻结端点和 split 的城市级大模型训练；
- 反复查看盲法复现城市；
- 把合成仿真输出写成现实机制结论；
- 使用未来清障信息计算在线指标；
- 未通过 GP5/G12 的实时控制；
- 将敏感城市数据上传到公共 AI 系统。

## 0.2 二十条硬规则

1. **机制—PINN 双核心**：机制和 PINN 均是正式主线，任何一条不得被静默删除。
2. **PINN 必研但不预设胜出**：P/H/R 三分支必须公平比较，负结果保留。
3. **旗舰事件锁定**：主分析只纳入突发局部供给/容量损失。
4. **现象先行**：现实重要性未建立前，不把模型规模作为主要成果。
5. **独立端点**：运营崩塌不得由 CEG-PINN 或机制指标生成。
6. **城市角色冻结**：发现、两个复现、干预城市不得结果后互换。
7. **测试隔离**：按事件/日期/城市锁定，STAT 托管。
8. **同一生成器不得自证**：训练源不能是唯一验证源。
9. **事故不是质量源项**：容量折减、界面供给和拓扑变化分别建模。
10. **弱守恒与熵优先**：RH 只作辅助诊断。
11. **GNN 不替节点物理**：节点守恒、供需、FIFO 和信号安全尽量硬编码。
12. **PINN 扩网受 Gate 控制**：GP1/GP2 不过，不进入城市级 Graph-PINN。
13. **所有模型同信息集**：PINN 不得使用基线没有的未来信息或额外标签。
14. **简单基线优先**：需求/容量、剩余存储、CTM+同化等先实现。
15. **速度比较计入训练与维护**：报告盈亏平衡查询数。
16. **梯度必须认证**：未经 GP5 不得用于安全关键控制。
17. **允许结论为不可控**：低控制权时输出非信号措施。
18. **影子不等于有效**：影子只验证可靠性，现场效果需可识别设计。
19. **安全、隐私和审稿访问一票否决**。
20. **主张—证据一致**：每项论文措辞映射到 Claim–Evidence Ledger。

## 0.3 项目状态

| 状态 | 含义 | 允许动作 |
|---|---|---|
| DRAFT | 输入/协议未冻结 | 探索；不得触碰锁定测试 |
| READY | 前置 Gate、数据和配置完整 | 执行 SOP |
| RUNNING | 按冻结配置运行 | 只记录预定运行和故障 |
| REVIEW | 产物完成待独立 QC | 禁止覆盖原结果 |
| PASSED | Gate 通过 | 进入下一阶段 |
| CONDITIONAL | 限期修复非关键问题 | 仅执行指定补充动作 |
| FAILED | 关键标准不达标 | 回滚、缩题或终止主张 |
| DEPRECATED | 被新版本替代 | 保留哈希和原因 |

## 0.4 标准 Gate 证据包

```text
reports/gates/<gate_id>/<version>/
├─ decision_summary.md
├─ inputs_manifest.json
├─ preregistered_metrics.yaml
├─ results.parquet
├─ qc_report.html
├─ claim_evidence_delta.csv
├─ failures_and_counterexamples.md
├─ changes_since_previous.md
├─ reviewer_signoff.yaml
└─ machine_readable_status.json
```

---

# 1. 组织、RACI 与独立性

## 1.1 角色

| 代号 | 角色 | 不可替代职责 |
|---|---|---|
| PI | 项目负责人/交通流理论 | 旗舰问题、资源、城市合作、最终 Gate |
| MATH | 应用数学/守恒律 | 弱解、熵、网络理论、反例 |
| PHY | 交通物理工程 | CTM/LTM、节点、行为、单元测试 |
| PINN | PINN/SciML 负责人 | CEG-PINN-I/O、P/H 分支、训练和性能 |
| ML-UQ | 不确定性/算子工程 | 后验、校准、OOD、迁移 |
| CTRL | 控制负责人 | MPC、可控性、回退 |
| SAFETY | 系统安全与人因 | ODD、STPA/FMEA、危害日志 |
| DATA | 数据工程 | 许可、ETL、时钟、数据注册 |
| STAT | 统计/复现 | 预注册、测试集、统计、独立复现 |
| CAUSAL | 因果/试验设计 | 目标试验、负对照、现场 estimand |
| PHEN | 现象图谱/事件登记 | 事件发现、发生率、选择偏差 |
| ADJ | 独立终点盲审组 | 不接触模型输出，判定运营端点 |
| CITY | 城市合作方 | 数据释义、授权、控制接口 |
| OPS | 控制中心操作员 | 动作可执行性、否决、回退 |
| SEC | 信息安全 | 访问、签名、通信、攻击演练 |
| RED | 外部红队 | 数学、PINN、控制、编辑视角审查 |
| PM | 项目经理 | 状态机、版本、风险、会议 |

ADJ 不得由 PINN 调参者兼任；STAT 托管测试集；SAFETY/OPS/SEC 对现场动作具有独立否决权。

## 1.2 RACI 摘要

| 活动 | A | R | C |
|---|---|---|---|
| 旗舰命题/终点 | PI | STAT/PM | MATH/PINN/CITY/ADJ |
| 数据许可/审稿访问 | PI/CITY | DATA | 法务/SEC/STAT |
| 参考物理 | MATH | PHY | PINN/CTRL |
| CEG-PINN | PINN | PINN/ML-UQ | MATH/PHY/STAT |
| 机制与定理 | PI/MATH | MATH/PHY | PINN/STAT |
| PINN 盲测 | STAT | 独立复现人 | PINN 只知 API |
| 控制与安全 | CTRL/SAFETY | CTRL | PHY/PINN/OPS/SEC |
| 多城市验证 | STAT/PI | DATA/STAT | LOCAL/CITY/CAUSAL |
| 现场试验 | CITY/PI | TRIAL/CTRL/DATA | SAFETY/OPS/STAT |
| 发布投稿 | PI | PM/STAT/作者 | 外部红队/合作方 |

## 1.3 变更控制

任何科学假设、主要终点、数据 split、基线、损失定义、Gate 阈值或城市角色变化必须提交 CR：

```yaml
change_id: CR-YYYY-NNN
original_version: ""
proposed_change: ""
reason: ""
test_results_seen: false
impacted_claims: []
impacted_gates: []
primary_or_exploratory: ""
rollback_plan: ""
approvers: []
```

测试结果解锁后的变化，原分析保留为主分析，新分析标为探索性。

---

# 2. 工程基线

## 2.1 仓库结构

```text
traffic_cascade_pinn/
├─ configs/
│  ├─ governance/
│  ├─ data/
│  ├─ network/
│  ├─ physics/
│  ├─ pinn/
│  ├─ hybrid/
│  ├─ mechanism/
│  ├─ inverse/
│  ├─ control/
│  └─ experiments/
├─ data/
│  ├─ registry/
│  ├─ raw/              # 只读、敏感，不入公开仓库
│  ├─ interim/
│  ├─ processed/
│  ├─ locked_test/
│  └─ external/
├─ src/
│  ├─ physics/
│  ├─ node_models/
│  ├─ route_choice/
│  ├─ pinn/
│  │  ├─ field_networks/
│  │  ├─ weak_forms/
│  │  ├─ entropy/
│  │  ├─ graph_context/
│  │  ├─ hard_junction/
│  │  ├─ incident_latent/
│  │  └─ operator_mode/
│  ├─ hybrid/
│  ├─ assimilation/
│  ├─ uncertainty/
│  ├─ mechanism/
│  ├─ control/
│  ├─ causal/
│  ├─ atlas/
│  ├─ adjudication/
│  ├─ safety/
│  └─ metrics/
├─ tests/
│  ├─ unit/
│  ├─ physics/
│  ├─ pinn_shock/
│  ├─ junction/
│  ├─ inverse/
│  ├─ operator/
│  ├─ gradient/
│  ├─ safety/
│  └─ security/
├─ experiments/{T0,T1,T2,T3,T4,T5,T6,T7,T8}/
├─ workflows/
├─ evidence_ledger/
├─ reports/gates/
├─ artifacts/
├─ deployment/
└─ docs/
```

## 2.2 环境

- 使用 `conda-lock`/`uv.lock`/Poetry 锁定 Python 和包；
- 固定 PyTorch 或 JAX 小版本、CUDA、编译器和优化器；
- 提供 CPU 最小复现与 GPU 生产容器；
- CI 运行静态检查、配置 schema、物理账本、PINN T0 smoke test 和安全测试；
- notebook 仅探索；论文主表/主图必须由 CLI 生成；
- 运行目录只写一次，结果不可覆盖。

## 2.3 稳定 CLI 合同

```bash
python -m workflows.audit_novelty --config configs/governance/novelty.yaml
python -m workflows.ingest_data --config configs/data/<source>.yaml
python -m workflows.build_event_registry --config configs/data/events.yaml
python -m workflows.adjudicate_endpoints --config configs/data/endpoints.yaml
python -m workflows.build_network --config configs/network/<city>.yaml
python -m workflows.verify_physics --suite T0_T1 --config configs/physics/base.yaml
python -m workflows.train_pinn --mode inverse --config configs/pinn/ceg_inverse.yaml
python -m workflows.train_pinn --mode operator --config configs/pinn/ceg_operator.yaml
python -m workflows.train_hybrid --config configs/hybrid/ceg_hybrid.yaml
python -m workflows.verify_pinn --gate GP1 --config configs/experiments/gp1.yaml
python -m workflows.run_identifiability --config configs/inverse/identifiability.yaml
python -m workflows.estimate_mechanism --config configs/mechanism/amplification.yaml
python -m workflows.compare_operator_triads --config configs/mechanism/triangulation.yaml
python -m workflows.certify_gradients --config configs/control/gradient.yaml
python -m workflows.optimize_control --config configs/control/risk_mpc.yaml
python -m workflows.run_independent_redteam --config configs/experiments/t5.yaml
python -m workflows.run_cross_city --config configs/experiments/t7.yaml
python -m workflows.build_gate_report --gate GP3 --run-manifest <run>.json
```

命令是实现合同，不代表代码已经存在。每项关键结论必须能由一条冻结命令从注册数据和配置重建。

## 2.4 Run Manifest

```yaml
run_id: RUN-YYYYMMDD-NNN
branch: "P|H|R"
analysis_type: "primary|secondary|exploratory|replication|failure"
git_commit: ""
dirty_tree: false
data_versions: {}
data_hashes: {}
split_id: ""
config_hash: ""
seeds: []
software_lock_hash: ""
hardware: {}
claim_ids: []
pre_registered_metrics: []
started_at_utc: ""
ended_at_utc: ""
exit_code: 0
exceptions: []
resource_usage: {}
```

## 2.5 Claim–Evidence Ledger

```yaml
claim_id: CLM-001
claim_text: ""
core: "mechanism|pinn|control|flagship"
causal_level: "descriptive|predictive|mechanistic|interventional"
required_gates: []
evidence_ids: []
counterexample_ids: []
status: "pending|supported|mixed|refuted"
allowed_wording: ""
forbidden_wording: ""
owner: ""
auditor: ""
last_updated: ""
```

---

# 3. Gate 体系

## 3.1 总体 G0–G14

| Gate | 必须回答 | 失败动作 |
|---|---|---|
| G0 双核心范围 | 机制和 PINN 主张、事件、端点是否清晰？ | 缩题/拆分 |
| G1 城市/数据承诺 | 发现、复现、干预城市和审稿访问有路径吗？ | 暂停 Nature 路线 |
| G2 独立端点 | 事件登记和盲审可靠吗？ | 重做 ETL/只做合成 |
| G3 参考物理 | CTM/LTM、节点、行为和真值协议通过吗？ | 禁止扩网 |
| G4 现实重要性 | 级联是否常见/重要且非简单指标充分？ | 转专业方法课题 |
| G5 机制信号 | $A_H^{on}$–$m_H$ 有增量价值吗？ | 机制降级 |
| G6 三角/理论 | 物理、经验、扰动与定理/反例一致吗？ | 只报关联 |
| G7 PINN 核心 | GP1–GP4 是否通过？ | 限定 PINN 适用域 |
| G8 反演/UQ | 后验是否校准并能拒识？ | 输出集合/保守回退 |
| G9 控制/GP5 | 梯度、策略和安全是否可靠？ | 禁止现场 |
| G10 独立红队 | 跨生成器、行为、攻击是否稳健？ | 报告模型依赖 |
| G11 多城市盲测 | 两个复现城市方向和校准是否保持？ | 收缩普适性 |
| G12 影子准备 | 在线可靠性、ODD、安全 case 是否通过？ | 仅离线 |
| G13 现实干预 | 计划扰动/试点是否有可归因效果？ | 不声称现实阻断 |
| G14 投稿就绪 | 主线、证据、开放和期刊是否匹配？ | 改投/拆稿/补证据 |

## 3.2 PINN GP0–GP5

| Gate | 通过条件（概括） |
|---|---|
| GP0 设计冻结 | 任务、P/H/R、公平预算、端点、基线、禁止主张冻结 |
| GP1 激波/熵 | T0 激波误差、弱守恒和熵优于标准 PINN；无系统性越界 |
| GP2 节点/滚动 | 节点硬约束零系统违例；车辆账本与长滚动通过 |
| GP3 稀疏/反演 | 在预注册稀疏区间对至少一项状态或事件任务有实质增量价值 |
| GP4 算子/迁移 | 未见事件/拓扑可用，重训率和总成本达到协议要求 |
| GP5 梯度/控制 | 导数认证、独立前向重算、独立仿真和零硬违例通过 |

任何 GP Gate 失败必须保留原结果，不得通过降低基线、删场景或看测试后改阈值“补过”。

---

# 4. P0–P15 逐阶段 SOP

## 通用八格执行卡

每阶段开始前冻结：目标、输入、操作、主终点、硬 QC、产物、Gate、回滚。

---

## P0 双核心命题、范围与 GP0 冻结

| 项目 | 内容 |
|---|---|
| 工期 | 5–10 个工作日 |
| A/R | A: PI；R: PM/STAT；C: MATH/PINN/PHY/CTRL/CITY |
| 输入 | 原始三份材料、v2.1 科学方案、团队/数据盘点 |

### 操作

1. 冻结一句话旗舰命题和 F-H1–F-H3；
2. 冻结 M-H、P-H、C-H 假设及失败后的降级措辞；
3. 主事件只保留局部供给/容量损失；
4. 建立 P/H/R 分支，规定相同数据、预算和评估；
5. 冻结 CEG-PINN-I/O 的职责，不在此阶段固定网络层数；
6. 建立 GP0–GP5 测试矩阵；
7. 新颖性审计覆盖可微 LTM、weak/entropy PINN、超曲图算子、交通 PINN 和拥堵级联；
8. 外部专家各从交通物理和 PINN/SciML 提交一页 desk-reject 风险。

### 强制产物

- `protocol_v2.1.md`
- `scope_one_page.md`
- `pinn_architecture_contract.md`
- `gp_test_matrix.csv`
- `novelty_matrix.csv`
- `claim_evidence_ledger.yaml`
- `risk_register.csv`
- G0/GP0 报告

### QC/Gate

- 非交通专家可在 60 秒理解科学问题；
- PINN 的四类任务和不可替代性检验明确；
- 任何模型模块能映射到假设，否则移出主线；
- 不出现“8 周 Nature、所有指标最优、无数据泛化”等承诺。

### 回滚

若团队/数据不足：保留“受控机制+CEG-PINN 方法基准”，取消短期城市/主刊时间表。

---

## P1 城市、数据许可、审稿访问与计划性扰动

| 项目 | 内容 |
|---|---|
| 工期 | 2–8 周，可与 P0 并行 |
| A/R | A: PI/CITY；R: DATA；C: STAT/CAUSAL/SEC/法务 |
| 数据 | 开放数据和候选合作城市样例 |

### 操作

1. 为每个数据源填 Data Card；
2. 用评分卡指定 $C_D,C_{R1},C_{R2},C_I$ 候选；
3. 核对网络、SPaT、交通、事件、需求/行为、控制日志字段；
4. 书面确认编辑/审稿受控核验路径；
5. 识别至少一个施工/封道/维护现实窗口；
6. 完成 DPIA、保留期限、访问日志和 AI 禁止输入清单；
7. 抽取样例检查时区、漂移、ID、坐标和联结；
8. 测试集索引由 STAT 加密托管。

### 产物

- `city_scorecard.csv`
- `data_registry/*.yaml`
- `data_access_matrix.csv`
- `license_inventory.md`
- `reviewer_access_plan.md`
- `planned_disruption_candidates.csv`
- `DPIA.md`
- G1 报告

### QC/Gate

- 至少一个发现城市有数据/合作意向；
- 两个复现候选有字段证明和联系人；
- 计划扰动或真值窗口有现实路径；
- 许可允许研究和论文核验。

### 回滚

90 天仍无现实路径：继续开放数据/PINN 方法，暂停 Nature 主刊和现实因果主张。

---

## P2 网络、信号、事件登记与独立端点

| 项目 | 内容 |
|---|---|
| 工期 | 2–6 周 |
| A/R | A: PHY/DATA；R: DATA/PHEN；C: CITY/OPS/ADJ/STAT |

### 操作

1. 生成 links/nodes/movements/lane-groups；
2. 解析计划和实际 SPaT，建立冲突矩阵；
3. 映射传感器、轨迹、AVI、视频和关键设施；
4. 建立事件 registry：first-detectable time、修订起点、置信度、资格；
5. 编写独立终点手册；
6. ADJ 双人试标一批事件，计算一致性；
7. 建立 B0/B1/B2 行为字段和控制执行日志；
8. 选择真值窗口路口和传感器组合。

### 产物

- `network/*.parquet`
- `signals.parquet`
- `sensor_map.parquet`
- `event_registry.parquet`
- `incident_ontology.yaml`
- `endpoint_manual_v0.1.md`
- `adjudication_report.md`
- `observability_gap_map.pdf`
- G2 报告

### 硬 QC

- ID 稳定唯一；
- 无非法转向、负长度、零存储和冲突相位；
- ADJ 不接触模型预测；
- 事件不因是否崩塌而选择；
- 机制输入和终点来源物理隔离。

### 回滚

车道/转向不足则聚合到可识别运动组；不得用 GNN 猜未知连接。

---

## P3 参考求解器、行为模型与真值协议

| 项目 | 内容 |
|---|---|
| 工期 | 4–8 周 |
| A/R | A: MATH；R: PHY；C: PINN/CTRL/STAT |

### 操作

1. 实现 Godunov-CTM、LTM/LKWM；
2. 实现通用节点、信号、有限存储、事故界面和四阶段恢复；
3. 实现 B0，准备 destination-based LTM/DNL 的 B2 基线；
4. 编写 T0/T1：Riemann、瓶颈、信号、合流、分流、回溢、封闭、恢复；
5. 全车辆账本记录边界、源汇、节点和内部界面；
6. 与解析/独立实现做网格收敛；
7. 比较一阶、capacity drop/滞回、二阶/车道组模型；
8. 冻结真值采集同步、抽检和误差模型。

### 产物

- `src/physics/`
- `src/node_models/`
- `tests/physics/T0_T1/`
- `physics_verification_report.md`
- `model_sufficiency_report.md`
- `truth_window_protocol.md`
- G3 报告

### 初始 QC 建议

- 闭合系统参考求解器累计相对质量误差 $\le10^{-6}$；
- 有边界/源汇账目误差 $\le0.1\%$；
- 节点流在数值容差内零违例；
- 激波速度/位置随网格收敛。

阈值可在先导后正式变更，但不能看锁定测试后修改。

---

## P4 GP1：单路段 CEG-PINN 激波、弱守恒与熵

| 项目 | 内容 |
|---|---|
| 工期 | 3–6 周；第 2 周即可启动 |
| A/R | A: PINN；R: PINN；C: MATH/PHY/STAT |
| 前置 | GP0、T0 参考解 |

### 操作

1. 实现标准强形式 PINN 基线；
2. 实现随机多尺度控制体弱损失；
3. 实现熵不等式/离散熵诊断；
4. Riemann、移动激波、固定瓶颈、时变容量；
5. 自适应采样：激波、事件界面和高残差区域；
6. 比较无/有粘性、域分解、weak/entropy；
7. 扫描网络宽深、激活、采样和优化预算；
8. 由 STAT 在锁定参数组上复现。

### 产物

- `src/pinn/weak_forms/`
- `src/pinn/entropy/`
- `tests/pinn_shock/`
- `gp1_results.parquet`
- `shock_error_report.md`
- GP1 报告

### 主指标

- $L^1$ 状态误差；
- 激波位置/速度误差；
- 控制体质量残差；
- 熵违例率/幅度；
- 负密度、超阻塞密度和超容量流；
- 训练失败率和计算成本。

### Gate

弱/熵 CEG-PINN 必须相对标准 PINN 在预注册主指标上有实质改善，且守恒/熵无系统失败。否则不扩展到 Graph-PINN，先修正方法或转混合通量分支。

---

## P5 GP2：节点硬约束与小网络 Graph-PINN

| 项目 | 内容 |
|---|---|
| 工期 | 4–8 周 |
| A/R | A: PINN/MATH；R: PINN/PHY |
| 前置 | GP1 通过，节点参考模型通过 |

### 操作

1. 实现硬节点 LP/凸层和可重复 tie-breaking；
2. 单信号路口、合流、分流、部分 FIFO；
3. 串联 2–5 路口，测试回溢跨节点传播；
4. 3×3/4×4 图网络，共享参数而非每路段独立 MLP；
5. 比较软节点损失、硬节点层和纯参考模型；
6. 运行 60–90 分钟滚动；
7. 检查节点活动集与反向导数初步一致性；
8. 搜索车辆凭空产生/消失和边界误差累积。

### 产物

- `src/pinn/hard_junction/`
- `tests/junction/`
- `gp2_results.parquet`
- `mass_ledger_report.md`
- GP2 报告

### Gate

- 节点/信号硬约束零系统违例；
- 内部车辆账本闭合；
- 长滚动无不可解释漂移；
- 激波跨节点方向和到达时间正确。

失败则禁止城市级纯 P 分支；H 分支可在修复后继续。

---

## P6 多城市事件图谱与机制先导

| 项目 | 内容 |
|---|---|
| 工期 | 4–12 周，与 P4/P5 并行 |
| A/R | A: PHEN/PI；R: DATA/STAT |

### 操作

1. 多源发现事故/施工/封道；
2. 构造匹配无事件基线；
3. 计算额外车辆小时、生产率、最大簇、恢复和救援影响；
4. 评估事件报告概率和数据完整性；
5. 分层分析城市、网络形态、初始拥堵和严重度；
6. 与需求/容量、剩余存储、time-to-spillback 比较；
7. 冻结现实重要性最小标准；
8. G4 决策。

### 产物

- `atlas_event_table.parquet`
- `matched_baselines.parquet`
- `atlas_v1_report.md`
- `ascertainment_sensitivity.md`
- G4 报告

### Gate

若级联少见、后果有限或简单指标充分解释，旗舰机制降级；PINN 方法工作仍可继续。

---

## P7 GP3：CEG-PINN-I 稀疏状态与事件反演

| 项目 | 内容 |
|---|---|
| 工期 | 6–12 周 |
| A/R | A: PINN/ML-UQ；R: PINN；C: PHY/STAT/DATA |
| 前置 | GP2、事件真值/合成真值、观测噪声模型 |

### 操作

1. 定义事件隐变量、稀疏先验和恢复曲线；
2. 实现多初值优化/变分或贝叶斯近似；
3. 扫描传感器覆盖、位置、类型、异步、MNAR、漂移；
4. 比较 CTM/LTM+EnKF/4D-Var、纯数据和标准 PINN；
5. 做 Fisher/Gramian、profile likelihood 和后验多峰；
6. 输出 Top-$k$ 位置、容量区间和恢复区间；
7. 实现事件块/日期块校准与 OOD 拒识；
8. 真实事件只用当前信息。

### 产物

- `src/pinn/incident_latent/`
- `src/uncertainty/`
- `sensor_parameter_map.pdf`
- `gp3_results.parquet`
- `identifiability_report.md`
- GP3 报告

### Gate

在至少一个预注册现实稀疏区间，CEG-PINN 对状态或事件反演提供超过最小重要效应的增量价值，并具有校准覆盖。否则限定任务或转 H 分支。

---

## P8 GP4：CEG-PINN-O 参数算子与跨场景/拓扑迁移

| 项目 | 内容 |
|---|---|
| 工期 | 8–16 周 |
| A/R | A: PINN；R: PINN/ML-UQ |
| 前置 | GP2、场景库、P/H/R 公平预算 |

### 操作

1. 编码初值、边界需求、信号函数、事件函数和图；
2. 建立共享参数算子模式；
3. 训练场景覆盖：位置、严重度、恢复、需求、信号、B0/B1/B2；
4. 未见事件位置、严重度、时间函数和网络拓扑测试；
5. 比较每场景重训 PINN、FNO/DeepONet、HypNO 类基线和可微 LTM；
6. 评估分辨率/网络规模迁移；
7. 测量训练、推理、维护和盈亏平衡 $N^\star$；
8. 报告重训率和 OOD 拒识。

### 产物

- `src/pinn/operator_mode/`
- `operator_model_card.md`
- `gp4_results.parquet`
- `cost_break_even_report.md`
- GP4 报告

### Gate

必须在预注册 OOD 任务中保持可用校准，且重复查询超过 $N^\star$ 后有总成本优势；否则不称通用快速算子。

---

## P9 Hybrid CEG-PINN、多保真、UQ 与 P/H/R 冻结

| 项目 | 内容 |
|---|---|
| 工期 | 6–14 周 |
| A/R | A: PINN/PHY；R: PINN/ML-UQ |

### 操作

1. 实现共享界面通量的 Hybrid 更新；
2. 只学习参数、事件、节点、行为或物理可解释通量修正；
3. 宏观、独立微观、真实数据多保真训练；
4. 分离生成器/城市偏差；
5. 比较 P、H、R 的精度、物理、UQ、成本；
6. 冻结候选 P/H 模型和适用域；
7. 由 STAT 执行盲测；
8. 形成 deployment recommendation：P、H 或 R+同化。

### 产物

- `src/hybrid/`
- `p_h_r_comparison.parquet`
- `model_bias_report.md`
- `deployment_model_card.md`
- G7/G8 报告

### Gate

PINN 主线必须得到清晰结论：哪类任务 P 最好、哪类 H 最稳、何时 R 足够。禁止只展示获胜子集。

---

## P10 放大—可生存机制、经验算子、理论与反例

| 项目 | 内容 |
|---|---|
| 工期 | 8–20 周，与 P7–P9 并行 |
| A/R | A: MATH/PI；R: MATH/PHY/STAT |

### 操作

1. 定义风险状态、正锥、$W$ 和 $H$；
2. 计算 $A_H^{oracle/on}$ 与 $m_H$；
3. 独立估计 $A_H^{emp}$；
4. 搜索非正规瞬态、多阈值、放大但恢复、无放大却切换崩塌等反例；
5. 分解物理回溢、行为改道和共同需求；
6. 比较简单指标；
7. 三角验证物理、经验和现实扰动；
8. 尝试证明结构守恒、比较系统、有限时界和可控性；
9. 外部数学红队复现一条证明和一类反例；
10. 决定“相变/临界转变/放大边界”措辞。

### 产物

- `mechanism_spec.md`
- `operator_triads.parquet`
- `theorem_proofs.pdf`
- `counterexample_catalog/`
- `red_team_math_report.md`
- G5/G6 报告

### Gate

至少两条三角证据支持且第三条无系统反证；简单基线增量有实质意义；理论措辞与适用域一致。

---

## P11 GP5：PINN 梯度、机制靶向风险 MPC 与可控性

| 项目 | 内容 |
|---|---|
| 工期 | 8–16 周 |
| A/R | A: CTRL；R: CTRL/PINN；C: SAFETY/PHY/STAT |

### 操作

1. 实现固定、现行、Max-pressure、确定性/鲁棒 MPC 基线；
2. CEG-PINN 作为概率世界模型，不称 Critic；
3. 词典序安全目标和机会/CVaR 约束；
4. AD vs 有限差分、活动集方向、KKT 导数；
5. 每个建议动作前向重算；
6. 同预算比较机制靶向、随机、中心性、Max-pressure、通用 MPC；
7. 检验 $A_H^{on}$ 下降先于风险下降；
8. 计算控制杠杆、可达集和 $m_H$；
9. 不可控时输出非信号措施；
10. 故障、延迟、丢包、伪造、服务器离线压力。

### 产物

- `src/control/`
- `tests/gradient/`
- `gradient_certificate.md`
- `control_benchmark.parquet`
- `controllability_map.pdf`
- `safety_case_draft/`
- GP5/G9 报告

### 初始硬门

- 相位/黄灯/全红等硬违例为零；
- p95 求解时间小于控制周期 50%，p99 小于 80%（先导可正式调整）；
- 超时和 OOD 100% 触发回退；
- 独立前向重算方向一致率达到冻结阈值；
- 独立仿真器不出现明显 model exploitation。

---

## P12 独立仿真器、行为与安全红队

| 项目 | 内容 |
|---|---|
| 工期 | 6–12 周 |
| A/R | A: STAT/RED；R: 独立小组 |

### 操作

1. 使用不同微观平台/独立宏观实现；
2. 独立标定，不共享训练参数；
3. 交叉改变节点、路径选择、capacity drop、车辆行为和信号执行；
4. 只给冻结 P/H API；
5. 检验机制、反演、算子和控制；
6. 进行传感器漂移、通信攻击和断网；
7. 保留所有失败，不允许覆盖盲测；
8. 第二版本必须重新盲测。

### 产物

- `independent_sim_manifest.yaml`
- `blind_redteam_results.parquet`
- `model_exploitation_cases.md`
- `security_stress_report.md`
- G10 报告

### Gate

主要方向、校准和安全跨生成器保持，或差异能被验证的模型偏差解释。

---

## P13 两个城市盲法外验证

| 项目 | 内容 |
|---|---|
| 工期 | 8–20 周 |
| A/R | A: STAT/PI；R: DATA/STAT/LOCAL |

### 操作

1. 解锁前冻结端点、$H,W$、P/H 模型、基线和分析；
2. $C_{R1},C_{R2}$ 一次性解锁；
3. 不调核心超参，不重定义端点；
4. 只使用事件早期信息；
5. 评估 P/H/R、机制和简单基线；
6. 层次模型报告城市异质性；
7. 历史控制用目标试验模拟，做负对照/安慰剂/重叠诊断；
8. 失败城市完整报告。

### 产物

- `cross_city_lock.yaml`
- `cross_city_results.parquet`
- `calibration_transfer_report.md`
- `heterogeneity_report.md`
- G11 报告

### Gate

两个复现城市至少保持风险排序方向和可接受校准；PINN 的增量价值允许异质，但不能靠城市特定重训获得。

---

## P14 在线影子、计划性扰动与有限现场试点

### P14A 影子运行

- 只读实时数据；
- P/H/R 同时在线但不下发；
- 记录数据新鲜度、后验、$A_H^{on}$、$m_H$、建议、No-Go、回退和时延；
- 操作员盲评可理解性和可执行性；
- 每周故障注入；
- 影子中的“预计改善”不作为现实效果。

### P14B 计划性扰动/试点

- 只从城市批准安全策略集合选择；
- 走廊/区域 cluster crossover、stepped wedge 或 encouragement；
- 冻结 buffer、exposure mapping、ITT 和 spillover；
- 独立安全监测和立即停止规则；
- 操作员可否决并记录；
- 先建议模式，再人工确认，最后才考虑有限自动。

### 产物

- `shadow_SLA_report.md`
- `operator_review.md`
- `trial_protocol.yaml`
- `trial_results.parquet`
- `safety_monitor_report.md`
- G12/G13 报告

### Gate

零未解释硬安全事件；现实设计可识别；机制靶向效果和风险外溢按预注册分析。未达到则只保留预测/方法成果。

---

## P15 开放复现、论文组合与投稿

| 项目 | 内容 |
|---|---|
| 工期 | 8–16 周，持续执行 |
| A/R | A: PI；R: PM/STAT/全体作者 |

### 操作

1. 从空环境复现所有主图/主表；
2. 发布 P/H/R 代码、配置、容器、模型卡和失败案例；
3. 提供公开最小数据或受控数据室；
4. 完成 Reporting Summary、数据/代码可用性、AI use 和贡献声明；
5. Claim Ledger 冻结；
6. 外部编辑红队按四项 Nature 测试给文字 verdict；
7. 决定旗舰、PINN 方法、控制稿的拆分和目标期刊；
8. 任何主张与证据等级不匹配时降级措辞。

### 产物

- `reproduction_bundle/`
- `data_code_availability.md`
- `final_claim_ledger.csv`
- `paper_A_mechanism/`
- `paper_B_CEG_PINN/`
- `paper_C_control/`
- `paper_D_flagship/`
- G14 报告

---

# 5. 数据 ETL 与质量规范

## 5.1 标准顺序

1. 原始文件哈希、许可和只读归档；
2. UTC+本地时间双字段；
3. 空间参考和地图版本；
4. 网络/运动/传感器映射；
5. SPaT 实际区间；
6. 观测质量和缺失原因；
7. 多源事件登记；
8. 匿名化与访问分级；
9. split 和锁定；
10. 生成处理报告和数据卡。

## 5.2 缺失机制

区分：MCAR、MAR、MNAR、通信中断、设备漂移、维护和地图匹配失败。PINN 和基线使用相同缺失掩码；不得把插值后的数据当真值。

## 5.3 事件纳入

不因是否发生崩塌而纳入。低质量事件保留 `unknown`，可用于发生率/探索，不进入决定性机制主分析。

## 5.4 数据发布等级

- Public：开放数据、合成场景、聚合衍生量；
- Controlled：去标识事件、受控运行脚本；
- Restricted：原始轨迹、关键设施、控制接口；
- Prohibited：个人身份、未批准安全配置。

---

# 6. 统一实验和统计规范

## 6.1 实验矩阵

因子至少包括：

- 事件位置、容量损失、发生/恢复；
- 初始需求与 OD；
- 信号计划；
- 路段存储和网络形态；
- 行为 B0/B1/B2；
- 传感器覆盖、异步、MNAR；
- 模型 P/H/R；
- 仿真器/城市；
- 控制策略；
- OOD 与通信故障。

采用空间填充/分层设计，禁止只做容易获胜的单因素图。

## 6.2 主要比较顺序

1. 参考物理 vs 真实/独立仿真；
2. 标准 PINN vs weak/entropy PINN；
3. soft junction vs hard junction；
4. CTM/LTM+同化 vs CEG-PINN-I；
5. 可微 LTM/神经算子 vs CEG-PINN-O；
6. P vs H vs R；
7. 简单机制指标 vs $A_H^{on}$–$m_H$；
8. 通用控制 vs 机制靶向控制。

## 6.3 统计单位

- 解析/数值：独立初值/边界问题；
- 场景实验：独立事件场景/网络；
- 真实验证：事件；
- 跨城：城市为外层；
- 现场：走廊/区域集群；
- 随机种子不是有效样本量。

## 6.4 最小重要效应

在先导期由统计、运营和物理专家共同冻结：

- 激波位置改善达到多少才有科学意义；
- Brier/log score 和提前量最低增益；
- 状态/事件后验改善；
- 控制崩塌概率和 CVaR 最低下降；
- 计算成本/查询数阈值。

不能只以 $p<0.05$ 判定成功。

## 6.5 报告

- 效应量、95% 区间、预测区间；
- 优效、非劣、等效；
- 失败运行和缺失；
- 超参数预算；
- 负结果、反例和断点；
- 模型卡与适用域。

---

# 7. 立即执行时间表

## 7.1 前 48 小时

创建并填写：

- `project_freeze.yaml`
- `city_scorecard.csv`
- `event_ontology.yaml`
- `primary_endpoint_form.md`
- `data_access_matrix.csv`
- `novelty_matrix.csv`
- `claim_evidence_ledger.yaml`
- `gp_test_matrix.csv`
- `risk_register.csv`
- `run_manifest_template.yaml`

同时：创建仓库、指定角色、安排 Day 10 预审、下载开放数据元数据、启动 CTM 和单路段 PINN 两个最小分支。

## 7.2 十日冲刺

| 日 | 输出 |
|---|---|
| 0 | RACI、仓库、状态机 |
| 1 | 旗舰命题和假设 |
| 2 | 城市评分和合作清单 |
| 3 | 事件/端点 schema |
| 4 | CEG-PINN 架构和 GP0 |
| 5 | 新颖性与基线 |
| 6 | 参考物理测试合同 |
| 7 | GP1 配置和第一批运行 |
| 8 | 数据/隐私/AI/安全草案 |
| 9 | 8 周 MVP、预算和 split |
| 10 | G0/G1/GP0 外部预审 |

## 7.3 八周 MVP

| 周 | 目标 | 关键决策 |
|---|---|---|
| 1 | P0–P2 | 范围/数据/端点是否清楚 |
| 2 | P3+P4 | 参考物理和 GP1 是否可行 |
| 3 | P5 | 硬节点和小网络是否通过 |
| 4 | P6+P7 | 现实图谱先导、稀疏逆问题 |
| 5 | P10 先导 | online/empirical 机制信号 |
| 6 | P8/P9 先导 | 算子和 P/H/R 比较 |
| 7 | P11 先导 | 梯度、控制权和安全 |
| 8 | 独立复现 | `CONTINUE_DUAL_CORE` 或 pivot |

## 7.4 九十日 G-E90

必须有：

1. G0/G1/G2/GP0；
2. 发现城市承诺与复现/干预候选；
3. 独立端点和事件 registry；
4. T0/T1 参考物理；
5. GP1/GP2 完整结果；
6. GP3 先导及 CTM+同化强比较；
7. atlas 先导；
8. $A_H^{on}/A_H^{emp}/m_H$ 初步锁定比较；
9. 梯度/控制原型；
10. 外部红队 verdict。

决策：

- `CONTINUE_DUAL_CORE`
- `CONDITIONAL_90D`
- `PIVOT_PINN_METHOD`
- `PIVOT_MECHANISM`
- `PIVOT_FIELD_TOP`
- `STOP_CLAIM`

---

# 8. 安全、网络安全与人因

现场前必须完成：

- ODD：城市、时段、天气、事件、数据新鲜度、控制权限；
- STPA/FMEA/HAZOP；
- 危害日志：严重度、可检测性、缓解、剩余风险；
- 本地安全控制器独立监控；
- 签名、ACK、超时、重放保护和权限；
- 数据延迟、乱序、丢包、伪造、断网；
- 操作员 UI、解释、告警疲劳和培训；
- 自动停止、人工接管、恢复和事后报告。

研究系统不得绕过本地相位冲突与故障安全逻辑。

---

# 9. Nature 与论文决策

## 9.1 Flagship 四测试

- E1 发现性：非显然机制，不是模型提升；
- E2 重要性/广度：多城市现实损失和基础设施意义；
- E3 决定性证据：独立端点、三角验证、盲城市、现实扰动；
- E4 透明/安全：代码、最小数据、审稿访问、负结果和安全 case。

任一失败不投 Nature 主刊。

## 9.2 PINN 方法稿 Gate

可独立投稿的最低条件：

- GP1/GP2 必须通过；
- GP3、GP4、GP5 至少两项形成强贡献；
- 有网络守恒律上的方法理论或结构证明；
- 不仅单一城市调参；
- 与最新 weak/entropy PINN、神经算子和可微交通求解器公平比较。

## 9.3 最终允许的结论

| 结果 | 允许结论 |
|---|---|
| P 全面强、H 稳定 | PINN 方法与部署均成立 |
| P 在逆问题强、H 在滚动强 | 明确任务分工，双模型系统 |
| P 不优、H 有价值 | 物理智能混合模型；纯 PINN 假设否定 |
| P/H 均不优 R | 机制研究继续；PINN 负结果公开 |
| 机制不成立、PINN 方法强 | 转 PINN/计算方法论文 |
| 机制强、PINN 不必要 | 旗舰机制稿不把 PINN 放主贡献；另报 PINN 负结果 |

“PINN 是必须研究的核心分支”不等于“最终论文必须宣称 PINN 获胜”。

---

# 附录 A. `project_freeze.yaml`

```yaml
project_id: CASCADE-PINN-001
flagship_claim: ""
primary_event: "abrupt_localized_supply_loss"
discovery_city: "TBD"
replication_city_1: "TBD"
replication_city_2: "TBD"
intervention_city: "TBD"
primary_hypotheses: [F-H1, F-H2, F-H3]
pinn_modes: [CEG-PINN-I, CEG-PINN-O]
branches: [P, H, R]
primary_endpoint: "TBD"
t0_definition: "TBD"
early_window_tau0: "TBD"
prediction_horizon_H: "TBD"
followup_tau: "TBD"
locked_simple_baselines: []
locked_physics_baselines: []
locked_pinn_baselines: []
gp_gate_owners: {}
freeze_date: ""
approvers: []
```

# 附录 B. `gp_test_matrix.csv` 字段

```text
gate,test_id,scenario,data_split,branch,baseline,primary_metric,
minimum_effect,hard_qc,compute_budget,owner,auditor,status
```

# 附录 C. 独立端点表

```yaml
event_id: ""
adjudicator_id: ""
blinded_to: [pinn_prediction, A_H_online, recommended_control]
observation_window: ""
direct_sources: []
production_drop: null
largest_congested_cluster: null
critical_od_loss: null
rescue_corridor_impairment: null
recovery_half_life: null
operational_collapse: "yes|no|uncertain"
gridlock: "yes|no|uncertain"
confidence: 0.0
rationale: ""
```

# 附录 D. 现场试验最小协议

```yaml
trial_id: ""
unit: "corridor_or_zone_cluster"
design: "cluster_crossover|stepped_wedge|encouragement"
eligibility: []
time_zero: ""
approved_strategy_set: []
assignment_method: ""
buffer_zone: ""
exposure_mapping: ""
primary_estimand: "ITT_cluster_effect"
spillover_estimands: []
primary_endpoint: ""
mechanism_mediator: "A_H_online"
minimum_effect_of_interest: ""
ODD: ""
stop_rules: []
operator_override: ""
independent_safety_monitor: ""
analysis_lock_date: ""
```

# 附录 E. 危害日志

| hazard_id | 危害 | 触发 | 严重度 | 检测 | 缓解 | 剩余风险 | 责任人 | 状态 |
|---|---|---|---|---|---|---|---|---|

# 附录 F. AI Use Register

| use_id | 工具/版本 | 输入是否敏感 | 用途 | 科学影响 | 人工验证 | 披露位置 | 负责人 |
|---|---|---|---|---|---|---|---|

