# T2 SUMO 资产角色与首周治理冻结审计

日期：2026-08-27
审计编号：`T2-SUMO-ASSET-ROLE-FREEZE-2026-08-27`
决定：`CONTINUE_ORIGINAL_TOY / EXTERNAL_ASSETS_NO_IMPORT / CAMPAIGN_NOT_RUN`

## 冻结结论

T2 只使用本项目从空白定义的双走廊道路交通 toy。机器合同为
`configs/physics/t2_sumo_structural_contract.yaml`，解释协议为
`docs/t2_sumo_structural_protocol_v1.md`。本次只冻结结构、资产隔离、整数车辆账本、
12/120 配对设计、硬门和停止规则；它是版本控制下的内部开发冻结，不是外部预注册，也不
表示环境、SUMO 活动、GP2/G3 或论文证据已通过。

2026-08-27 的本机只读探测观察到 SUMO、netconvert、duarouter 1.25.0，并可导入 traci、
sumolib。这仅证明当前 Windows 开发环境可用。服务器尚未探测，远端环境未锁定，12 个
smoke pair、120 个冻结 pair 及所有服务器 campaign 均为 `NOT_RUN`。

## 外部资产角色

| 资产 | 本阶段决定 | 科学用途上限 |
|---|---|---|
| LIS、RIO | `NO_IMPORT / NO_OUTCOME_ACCESS` | 保持 `SEALED_CANDIDATE`，仅元数据和污染审计 |
| Berlin、LuST、Dublin、Nagoya、InTAS | 许可和导入 Gate 前 `NO_IMPORT` | 永久 `DEVELOPMENT_ONLY` |
| 全部旧结果 | 不读取数值、不导入 | `CONTAMINATED_FOR_CONFIRMATION`；不得用于标签、调参、阈值、功效或 oracle |

补齐许可证只能解除法律或工程阻断，不能提高污染决定给出的科学用途上限。旧资产不得决定
原创 toy 的需求、信号、事件强度、恢复曲线、硬门或预期效应方向。

## 原创性和执行边界

toy 的 8 个节点、10 条有向边、12 个 movement、4 个 TLS、两种局部封闭和三种行为均在
本项目内定义。实现只能从版本化 plain XML 经 netconvert 生成；不得复制外部
`.net.xml`、route、TLS、控制代码或结果。

当前可继续 clean-room 实现、纯 Python 单测、单车 mapping/TLS/封闭恢复/账本微测，以及
不暴露凭据的远端版本探测。只有远端环境锁和全部结构硬门通过后，才可在服务器执行
12 个 development smoke pair；只有 smoke 12/12 pair、24/24 run 全过并先冻结 manifest，
才可执行 120-pair 技术活动。

`scenario_pair_id` 只是技术执行和描述汇总单元；车辆、时间步、车道、detector record
与 seed 均不是现实科学独立样本。toy 结果永久 `DEVELOPMENT_ONLY`，不得选择现实城市、
端点、阈值或功效，不得写成经验、因果、Gate 或 Nature 级证据。

## 一票停止项

- 远端环境无法锁定或 SUMO 1.25.0 兼容微测失败；
- link–lane–movement–TLS linkIndex 映射不完整或有歧义；
- 黄灯、全红、lost time 或冲突绿不闭合；
- 封闭/恢复隐式删除、vaporize 或 teleport 车辆；
- departed/arrived/removed/pending/active 整数账本任一步不闭合；
- B1/B2 读取未来清障、未来 SPaT 或未登记信息；
- 选择性保留场景、结果后换 seed/阈值，或破坏确认性隔离。

命中任一项必须停止当前批次、保留失败并升版。两次版本控制下的结构修订仍失败，则停止
该 SUMO 结构主张，不得降低硬门。

## 未证明事项

本审计没有证明服务器安装、SUMO 路网生成、任何 run 完成、75 min 仿真合格、局部封闭
具有真实容量解释、B0/B1/B2 是现实行为模型、现实级联或干预因果效应成立、G3/GP2 通过，
也没有证明材料达到任何期刊水平。
