# CASCADE-PINN：极端扰动下城市路网回溢级联

本仓库研究突发、局部、可定位的道路供给损失何时经有限存储、节点接收能力下降、排队回溢和行为改道演化为网络级运营崩塌，以及这种风险能否被事前测量并安全干预。

范围定义：本项目中的“网络”或“路网”仅指道路交通网络（路段、交通节点、转向关系、车辆流与信号控制），不涉及计算机网络、网络攻击、漏洞利用或渗透测试。文中的“反证”“压力测试”和“完整性核验”均指道路交通模型的科学反证与数值软件质量检查。

当前状态：`DRAFT / P0`。研究方向经审计判定为**有条件科学可行**，但现实数据、主终点、城市角色、统计功效和确认性阈值尚未冻结，因此任何 Gate 均不得视为已经通过，也不得作 Nature 级结论。

## v2.2 的核心收窄

- 旗舰主线是“现实机制、事前预测、可干预性”，不是“提出一个更大的 PINN”。
- 首要方法任务是稀疏异步观测下的状态—事件联合反演。
- Pure PINN（P）是必须检验的科学分支；Hybrid（H）是默认工程候选；Reference（R）是独立强基线。
- weak/entropy PINN、图神经算子和可微 LTM 已有直接前沿工作，不能单独作为首创。
- 测试集失败后禁止反复调参“直到成功”；每个 Gate 最多两次预注册结构修订，且必须使用新的开发数据。
- 多城市现实数据、独立端点和可识别干预是旗舰路线的一票否决项。

## 目录

- 原始 v2.1 文档：项目根目录中的两份中文 Markdown，保持不变。
- v2.2 研究方案与 SOP：项目根目录中新版本文件。
- `configs/governance/`：冻结、统计、盲测、资源和 Gate 合同。
- `configs/observations/`：四时钟、任务隔离与稀疏异步观测合同。
- `src/cascade_pinn/`：参考物理、反演、机制与控制实现。
- `src/cascade_pinn/evaluation/`：冻结协议使用的 proper-score 基元。
- `tests/`：T0–T8 分层验证。
- `data/registry/`：仅保存元数据、许可证、哈希和污染台账；原始数据不入库。
- `docs/audits/`：科学、工程、新颖性和外部资产审计。

## 当前允许执行

1. P0 治理、资产登记和新颖性核查；
2. P1 城市/数据可行性外联；
3. T0 单路段 Godunov-CTM、T1 小型同步 DAG/环状网络、full-FIFO/priority 节点物理、
   有限存储回溢和局部供给冲击生成器；

单商品、固定转向、正优先级的一般 M×N full-FIFO 已实现，并在开发态确定性检查中由
公开算例和 1,000 个冻结状态的加权 leximin/HiGHS 不同算法路径交叉验证（含双向静态
直接依赖守卫与运行时源码绑定，但不冒充独立人员复现）。事件候选现按 binary64
所表示的精确有理比值排序；`-65/-63/-8/-1/0/+1/+8/+63/+65` ULP 分支区分严格先后
与真实并发，并保留一个量级为一的假并发/假阻塞反例。互限区间 partial-FIFO 另由
240/240 唯一冻结案例的精确 `Fraction` 路径交叉验证；Wright et al. (2017)
Example 1 Table 1 仅作为内部复现审计对象，不作为数值金标准，相关差异尚需外部
数学复核。

当前开发态检查还覆盖一个冻结配置的冲突安全 GREEN–YELLOW–ALL_RED golden
trajectory 和 8 个 fail-closed 状态/时间/结果完整性案例，以及 100 场同步环状网络
拓扑、目标支撑、因子传播和质量守恒 smoke/stress。反馈 movement 在 100/100 场为正
仅是描述性观察，不是冲击因果效应。冻结注册表与实现位于同一 source commit，只提供
版本控制审计锚点，不是外部预注册。正式 v7 双提交证据闭环完成前，这些结果不称为
版本化正式证据；它们也不是现实世界科学验证，更不表示已达到 Nature 水平。组件统一
网络接入、校准反证战役、级联方向反转、车道/改道行为和真实控制仍必须 fail closed。
详细数值边界见
[`T1 urban-junction audit supplement`](docs/audits/t1_urban_junction_audit_2026-08-26.md)。

4. 不进入正式主分析的 GP1 探索性原型。

在 G0/GP0 冻结前，禁止正式 GP1–GP5、盲城市解锁、城市级大训练、主图主表冻结和真实控制下发。
Pure-PINN 与快速算子是可证伪的可选分支；失败结果必须保留，但不得阻断 H/R 测量与机制路线。

## 快速验证

```powershell
$env:PYTHONPATH="src"; python -m pytest -q
python scripts/validate_pipeline_dag.py --strict
python scripts/verify_p0_readiness.py --strict
python -I -B -X utf8 scripts/verify_t0_t1_evidence.py --help
```

第三条 `verify_p0_readiness.py --strict` 在 G0/GP0 尚未冻结时应以非零状态退出；这正是
fail-closed 行为，不是软件失败。第四条 `--help` 只检查正式证据验证器的命令行接口，
正常返回零，不构成正式证据验证。正式 v7 生成、index 验证和 committed 验证必须遵循
[`reports/verification/README.md`](reports/verification/README.md) 的双提交协议。
所有论文结果最终必须从注册数据、冻结配置和唯一运行清单经 CLI 重建。Notebook 只能用于探索。

## 安全

远程凭据不得进入仓库、配置、命令行、日志或运行清单。已在聊天中披露的密码应轮换，并改用项目专用 SSH 密钥。研究系统不得绕过本地信号冲突、黄灯、全红和故障安全逻辑。
