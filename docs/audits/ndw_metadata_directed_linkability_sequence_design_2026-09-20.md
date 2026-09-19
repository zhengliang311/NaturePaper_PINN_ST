# NDW 元数据有向可联结性序列设计审计

状态：设计、VILD DBF schema/content 预检、正式图解析验证和六时点调度实现均已完成；正式快照
尚未开始。预检与验证没有获取 NDW 动态产品，也没有读取交通流量或速度值。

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
不得增加额外时点。技术状态只在同一 300 s 启动窗口内最多尝试 3 次，尝试间隔 30 s；只有
最终 resolved summary 才进入后续 episode 历史。即使较早快照成功，仍须解析完全部既定时点。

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

## VILD DBF 合同与内容预检结果

服务器 header 预检确认 ZIP 有 38 个 member；唯一主库为 `VILD6.13.A.dbf`，解压后
3,463,464 bytes、header 记录数 11,939、DBF version byte 3、language-driver byte 87，按
`cp1252` 解码。已冻结的必需字段描述为 `LOC_NR N(6)`、`LOC_TYPE C(10)`、
`FIRST_NAME C(39)`、`LIN_REF N(6)`、`POS_OFF N(6)` 与 `NEG_OFF N(6)`，decimal count
均为 0。WGS84/RD 路径下的
`vild_point.dbf` 只有 `LOC_NR`，只是几何属性附属表，不能充当主拓扑库。实际格式统一称为
DBF，不再误写为 dBase IV。

主库同时包含点、线、面和一条版本记录，不能整表建图。服务器 content preflight 确认 11,939
个 `LOC_NR` 均非空且唯一，内部版本记录为 `LOC_NR=0, LOC_TYPE=V1.0,
FIRST_NAME=6.13.A`；`0` 在 successor 字段中是合法空后继，不能解析成版本记录。

实际出现的 P 类型与官方手册列举完全一致。正式图冻结 23 类链节点并明确排除 76 条浮动点位
`P3.7/P3.8`；共得到 9,768 个节点。所选节点正负方向各有 1,435 个零后继，空白和未解析非零
后继均为 0，全部非零后继只指向这 23 类。所选节点的 `LIN_REF` 空白、零值和未解析引用也均
为 0，并只指向实际 L 类型。用同一正式解析入口重读保留 ZIP 后得到 9,768 节点的闭合图。

该合同依据 VILD 技术手册的点、浮动点、successor 和线性引用语义冻结；未列出的新 P 类型会
停止解析，不按前缀自动纳入。预检没有获取 NDW 动态产品，也没有读取交通值；其后不得改变
事件规则、序列、3 km、45°、去重或停止规则。

## 交通值访问条件

v0.3 没有交通值 reader。只有结果状态为
`DIRECTED_EVENT_SITE_PAIR_FROZEN_TRAFFIC_VALUES_NOT_READ`，且同时固定一个唯一有效方向、一个
唯一 successor 路径以及两个不同测点/不同拓扑位置后，后续另行设计的历史值研究才有资格
提出读值方案。即使满足该状态，本 runner 仍只写 `run-summary.json` 与 `run.log`，临时原始
产品随进程退出删除。

## 本地非数据验证

2026-09-20 在未联网、未获取官方动态产品、未读取交通值的条件下运行单时点 runner focused
tests：24 passed；六时点调度 focused tests：8 passed。
测试覆盖 6 时点与 8/6.13/A 身份、Alert-C 容器隔离、重复测点引用拒绝、事件坐标不跨位置
借用、Linear primary/secondary/itinerary 保留、先选择后去重且不选 runner-up、跨 `LIN_REF`
segment 的 successor 路径、XML/拓扑表身份不一致拒绝、`opposite/both` 不伪造反向 offset、
DBF 字段解析、混合点/线/面行内容统计、只选冻结点类型建图、schema 未冻结时下载前失败，
以及 v0.3 源码中不存在交通值解析入口。
前序时点凭据还必须具有已知的 resolved status；非空 episode key 必须恰含三个冻结字段，未知
或不完整凭据不能让序列跳过时点或绕过去重。
VILD 活动日期越界和冻结的 successor 字段缺列均作为技术错误拒绝，不能把 schema 漂移误报为
“无有向路径”的科学阴性。

同次运行还联合执行既有 NDW legacy v0.1、current-event v0.1 与 structured v0.2 回归测试；
四组共 62 passed，加入调度器后共 70 passed。

因此，当前实现可以部署正式六时点 metadata-only 序列；v0.3 仍不可读取交通值。只有六个固定
时点全部解析完成，才可依据预先定义的状态决定是否另行设计历史值研究。
