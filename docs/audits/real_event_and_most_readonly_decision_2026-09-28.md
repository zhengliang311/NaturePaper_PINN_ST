# 真实事件数据与 MoST 无事件基线：只读核查

2026-09-28。按 v2.2 方案核对官方字段和 GPU2 原有日志/路网；未下载整批数据，未运行新交通仿真，原 MoST 不合格结果不变。

## 真实事件数据

[Transport Victoria 未计划道路扰动 v3](https://opendata.transport.vic.gov.au/dataset/unplanned-disruptions-road/resource/1b185c7f-d4b2-404d-a65c-b5a80da7582d)列有事件/影响 ID、位置、受影响方向与车道数及记录时间；接口需 `KeyID`，未证实可取历史逐版快照。官方明确 `endTime` 目前与预计下次更新时间一致，不是实测清障时间。[SCATS 检测器](https://opendata.transport.vic.gov.au/dataset/traffic-signal-volume-data/resource/74a90543-78fa-4759-8ab0-aea64748e698)公开 15 分钟计数；[信号运行配置表](https://opendata.transport.vic.gov.au/dataset/traffic-signal-configuration-data-sheets)只描述站点相位/检测器功能，不能替代事件日执行相位。[Bluetooth 有向路段](https://opendata.transport.vic.gov.au/dataset/bluetooth-travel-time/resource/2d23f4aa-fb70-46fd-b2c4-93a0c8e9a437)有近实时行程时间/延误及最近一小时 5 分钟趋势，但不是队列或占有率，历史可得性未证实，许可为 CC BY-NC 4.0；其 `average_density` 指距最近有效探针的秒数，也不是交通密度。故公开字段可支持候选位置联结，尚不能裁决同日双上游路口回溢或恢复轨迹。

最小外部访问核验限于一个有向路段的单日未计划事件、两处预选上游信号站点：事件逐版 `observed_at/available_at/revised_at` 与实际封闭/清障，执行相位历史，独立高频排队或占有率及合法使用条款。缺其中任一关键项，不提升为现实验证面板。

## 下一开发城市静态候选

只读检查 `E:\papers\Nature_SignalControl` 素材：InTAS 的网络、配置、24 个路线文件和 GPLv3 许可文件齐备，配置引用的 28 项均存在，但未有本研究的无事件安全结果；Nagoya 的网络、配置、48 个路线文件及许可文件齐备，原 README 已记录 561 次瞬移，不能直接视为安全基线；Berlin 登记目录为空。故仅按素材可用性暂定 InTAS 优先、Nagoya 后备，均为开发仿真候选。InTAS 原配置抑制警告，须在新隔离配置中恢复诊断输出，先核对许可，再只在服务器做有界无事件基线，不运行事件臂。旧项目有另一机器上已运行的记录，但未给出本研究所需安全审计；另有 6/6 因离线环境缺 `libsumo` 而在依赖解析阶段失败的批次。这些机器/依赖差异均不计为交通效应，也不能推定当前机器可运行。

## MoST 基线

GPU2 原 `t2_most_baseline_7271980_r1/sumo.error.log` 与 `in/most.net.xml` 的只读核查显示：18 次瞬移有 15 次 `yield`、3 次 `jam`，其中 11 次在 `152672#2_1`。该居民道路进口有三条合法机动车出口，均为次优先连接；抽查的商用车、乘用车和公交车均在此左转穿越优先级更高的道路。21 条无连接警告指向其他边或步行连接，不能解释这 11 次集中让行瞬移。提高瞬移时限、任意改变优先权或需求均没有现有交通组织证据支持，不能据此重标原基线。当前停止 MoST 事件臂，转向其他开发城市的同口径静态准入与无事件安全基线筛查；开发仿真仍不能替代现实数据。
