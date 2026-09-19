# NDW 元数据有向可联结性序列设计审计

状态：设计与非数据实现已完成；正式快照尚未开始。官方 VILD 压缩包仍须在服务器做一次
schema-only 预检，因此当前 runner 会在任何产品下载前返回
`VILD_SCHEMA_PREFLIGHT_REQUIRED`。

## 研究问题与边界

本序列只检验：按既定规则前瞻选择的当前 NDW 事件，能否通过同一版官方 Alert-C/VILD
引用，唯一放置在一条有向 VILD successor 路径上，并由两个不同测点在不同拓扑位置形成
上游—事件—下游次序。该结果不读取交通流量或速度，也不构成事件真实性、容量损失、传播、
恢复、交通信控系统韧性或 PINN 性能证据。

上一 v0.2 结果不被回溯重判。3 km 空间半径、45° 方位差、事件资格与排序均保持不变；
不得换用次名事件、放宽阈值、解码设备名，或用道路名称、道路编号、坐标投影制造拓扑关系。

## 前瞻序列

配置预先固定 6 个 UTC 快照，始于 2026-09-22 00:00，间隔 6 h，末次为
2026-09-23 06:00；每次最多迟到 300 s。缺失时点不补做，技术失败只能重试同一时点，
不得增加额外时点。即使较早快照成功，仍须解析完全部既定时点。

每个时点先按既定事件规则选出第一名，再以
`(situation_id, situation_record_id, record_creation_time_utc)` 判断是否与先前事件 episode
重复；重复时不删除该事件后改选次名。record version 不属于 episode key。

## 元数据获取和解析次序

只有 VILD schema 合同冻结后，runner 才允许按以下次序获取服务器临时文件：

1. 当前 v3 测点配置；
2. 旧版 SOAP/DATEX II v2 测点表；
3. 官方 VILD 6.13.A 拓扑；
4. 当前测量产品，但只提取 publication/source measurement times；
5. 当前事件产品。

全部当前候选必须先完成 exact-ID 旧版映射。旧版映射仅接受一个
`AlertCMethod4Point` 容器，完整保留 country/table number/table version、正负方向、primary
specific location 与 offset；`locationForDisplay` 坐标独立验证，不跨容器拼字段。事件的
Point/Linear Alert-C 引用同样按单个位置容器解析；坐标与 bearing 必须能绑定到该引用最近的
同一位置祖先，不能从同一记录的其他位置容器借用。

VILD 6.13.A 的 DATEX 身份固定为 country `8`、table number `6.13`、table version `A`。
官方有效日期固定为 2025-10-22 至 2026-11-03，runner 会验证全部六个时点都处于该区间；
已发布但要到 2026-11-04 才生效的 6.14.A 不用于本序列。
不同表身份不联结。正方向只沿 `POS_OFF`，负方向只沿 `NEG_OFF`；successor 必须指向唯一存在
的 `LOC_NR`。`LIN_REF` 随路径保留并记录 segment 转换，但不要求沿途相等，因为合法 successor
链可跨相邻线段。Point 事件要求一站在事件点上游、一站在下游；Linear 事件要求一站早于
secondary 边界、另一站晚于 primary 边界。

有序定位目前只支持 `alertCAffectedDirection=aligned`，并严格沿 `alertCDirectionCoded` 指定的
方向解释 primary/secondary 与 offset。`opposite` 或 `both` 不会自动改写 Alert-C 几何引用；
仅把同一 primary/offset 放到反向 successor 链会产生错误顺序。遇到这两个官方合法枚举时，
固定事件不被替换，而是返回
`SELECTED_EVENT_AFFECTED_DIRECTION_REQUIRES_OFFICIAL_REVERSE_POSITION_TRANSFORM`。只有以后取得并
事先验证官方段长/几何转换，才可另行扩展，不能在本序列结果出来后补算反向位置。

OpenLR 原始坐标或 bearing 的存在不等于完成 OpenLR 解码，不能替代 VILD successor 拓扑。
v0.3 没有冻结经过验证的 OpenLR decoder profile，因此不以 OpenLR 补救缺失或歧义的 Alert-C
引用；这类固定事件仍保留并按预设非联结状态结束，而不是换事件。

参考依据为 NDW 官方[位置参考说明](https://docs.ndw.nu/en/locatiereferentie/)与
[VILD 技术手册](https://docs.ndw.nu/blob/TechnischHandboekVILD620191101.pdf)。

## 尚待服务器预检的技术事实

官方手册说明 VILD 主数据采用 dBase IV，但公开说明没有给出当前 ZIP 中主 DBF 的精确 member
名和本次实际字段布局。配置因此没有猜测文件名或解析 profile，而是明确要求一次只读预检：
member 名、实际存储格式、适用编码、字段名、空 successor 表示、location 唯一性、successor
引用完整性，以及 archive 内表身份来源。预检只看 VILD 元数据结构，不获取 NDW 动态产品，
也不读取交通值。完成后只允许补齐 schema/parser profile，不改变事件规则、序列、3 km、45°、
去重或停止规则。

## 交通值访问条件

v0.3 没有交通值 reader。只有结果状态为
`DIRECTED_EVENT_SITE_PAIR_FROZEN_TRAFFIC_VALUES_NOT_READ`，且同时固定一个唯一有效方向、一个
唯一 successor 路径以及两个不同测点/不同拓扑位置后，后续另行设计的历史值研究才有资格
提出读值方案。即使满足该状态，本 runner 仍只写 `run-summary.json` 与 `run.log`，临时原始
产品随进程退出删除。

## 本地非数据验证

2026-09-20 在未联网、未获取官方产品、未读取交通值的条件下运行 focused tests：19 passed。
测试覆盖 6 时点与 8/6.13/A 身份、Alert-C 容器隔离、重复测点引用拒绝、事件坐标不跨位置
借用、Linear primary/secondary/itinerary 保留、先选择后去重且不选 runner-up、跨 `LIN_REF`
segment 的 successor 路径、XML/拓扑表身份不一致拒绝、`opposite/both` 不伪造反向 offset、
dBase 字段解析、schema 未冻结时下载前失败，以及 v0.3 源码中不存在交通值解析入口。
前序时点凭据还必须具有已知的 resolved status；非空 episode key 必须恰含三个冻结字段，未知
或不完整凭据不能让序列跳过时点或绕过去重。
VILD 活动日期越界和冻结的 successor 字段缺列均作为技术错误拒绝，不能把 schema 漂移误报为
“无有向路径”的科学阴性。

同次运行还联合执行既有 NDW legacy v0.1、current-event v0.1 与 structured v0.2 回归测试；
四组共 57 passed。

因此，当前实现可以进入一次服务器端 VILD schema-only 预检；在预检合同冻结并通过对应
非数据回归测试前，不可进入正式六时点快照，更不可读取交通值。
