# T2 v0.5 道路交通需求与行为执行协议

版本：`0.5.0-DRAFT-NOT-RUN`
日期：2026-08-27
机器合同：`configs/physics/t2_demand_behaviour_contract_v0.5.yaml`
状态：`DRAFT_NOT_RUN / HOLD_BEFORE_ANY_SUMO_TRAFFIC_RUN`

## 1. 范围与证据边界

本文中的“网络”只指道路交通网络，包括道路节点、边、车道、movement、车辆、路径与
交通信号；不涉及计算机网络、网络攻击、漏洞利用或渗透测试。

本协议只替换 T2 结构合同 v0.4 中尚未闭合的需求生成和 B0/B1/B2 行为语义，不修改
v0.4 的原创路网、TLS、事件 adapter、整数账本或安全门。它是开发期软件反证合同，
不是现实交通因果证据、城市外推、Gate 通过或期刊水平证据。所有 SV/DB-SV、smoke
和 campaign 都只可在服务器执行，且仍为 `NOT_RUN`。本地只允许 pure reference
tests、XML parse 和不产生交通步的 netconvert；本地 `simulationStep` 调用与任何
SUMO traffic run 均为禁止。

## 2. 八条完整路径与固定 OD

四个固定 OD 是 U0→U3、U0→L3、L0→L3 和 L0→U3。合同列出的八条路径恰好是这
四个 OD 在原创有向路网中的全部无重复节点、无重复 edge 简单路径：

- `UU_DIRECT`：`u_w u_c u_e`；
- `UU_VIA_LOWER`：`u_w x1_down l_c x2_up u_e`；
- `UL_VIA_X1`：`u_w x1_down l_c l_e`；
- `UL_VIA_X2`：`u_w u_c x2_down l_e`；
- `LL_DIRECT`：`l_w l_c l_e`；
- `LL_VIA_UPPER`：`l_w x1_up u_c x2_down l_e`；
- `LU_VIA_X1`：`l_w x1_up u_c u_e`；
- `LU_VIA_X2`：`l_w l_c x2_up u_e`。

其中 `UU_VIA_LOWER` 和 `LL_VIA_UPPER` 是 v0.4 六条开发路径中缺失的两条同目的地
跨走廊绕行。每条 route record 逐 movement 嵌入 exact TLS、from-lane 和 to-lane，
并由测试直接与 v0.4 结构合同的 12 条权威记录做 canonical-byte 交叉绑定。任何 B1/B2
决策只能在同一 OD 的两条路径之间选择；改变 sink edge 或目的地是硬失败。

对经过 `u_c` 的路径，ordered event-lane requirements 是入口 movement 的 to-lane 和
出口 movement 的 from-lane。`LU_VIA_X1` 明确要求 `[u_c_0,u_c_1]`，即内部 0→1
换道；`UL_VIA_X2` 要求 `[u_c_1,u_c_0]`，即内部 1→0 换道。不得再用单一
`u_c_lane_chain` 近似这两条路径。

## 3. 精确需求与无版本随机性

发车窗口为左闭右开 `[300000, 3300000)` ms，步长 500 ms，共 6000 个发车格。
每个外部 source 的整数车数为：

```text
N = vehicles_per_hour_per_source × 3000 / 3600
```

因此 NOMINAL 每 source 恰好 750 辆、合计 1500 辆；HIGH 每 source 恰好 1000 辆、
合计 2000 辆。NOMINAL 的每车分层宽度为 8 格，HIGH 为 6 格。

所有变化只来自 SHA-256，不调用 Python、NumPy、SUMO 或其他库的随机数生成器。计数器
消息严格使用 ASCII：

```text
T2DB05|purpose|seed|profile_id|source_id|ordinal
```

bundle 的 `generator_algorithm_ids` 逐键冻结为
`counter=T2-SHA256-COUNTER-v1`、`departure=T2-STRATIFIED-DEPARTURE-v1`、
`od=T2-HASH-RANK-BALANCED-OD-v1` 和
`initial_route=T2-HASH-RANK-VARIANT-v1`。reference 必须直接读取这份 mapping，
不得在实现中重新硬编码四个值。

seed 与 ordinal 用无符号十进制、无符号且除 0 外无前导零。取 SHA-256 前 8 bytes 的
big-endian 无符号整数。对 source ordinal `i`：

```text
stratum_start = 600 + i × width
offset = counter_u64(DEPART_SLOT, ...) mod width
depart_step = stratum_start + offset
depart_time_ms = depart_step × 500
```

同 source 的 strata 不相交，因此无发车并列；不同 source 同时发车允许。XML 中车辆按
`(depart_step, source_order, source_ordinal)` 排列。ID 分别为 `veh_U_0000` 至
`veh_U_0999` 和 `veh_L_0000` 至 `veh_L_0999` 的适用前缀。

每个 source 内以 `OD_RANK` digest、再以 ordinal 破碰撞排序。前 N/2 辆去同走廊
destination，后 N/2 辆去跨走廊 destination，故两类 OD 各占恰好一半。每个 OD 组内再按
`ROUTE_RANK` 排序，组内 rank mod 2 决定初始路径；奇数组由 variant 0 多一辆。此规则
唯一确定 profile、seed 下所有 planned vehicle records。每辆车的 `sink_edge_id`
必须从已选中的完整 route record 派生，禁止按 U3/L3 字符串分支重新推断。

车辆类型与 depart/arrival 属性必须逐项显式写入，不允许依赖未声明的 SUMO 默认值。
DB-SV01 的直接读回范围仅限两版冻结 SUMO 均有官方 TraCI getter 的 vType 字段、八条
route 的有序 edge sequence，以及完整 loaded-vehicle ID 集合。`carFollowModel`、车辆级
type/route/depart/arrival 属性与数值 XML 字面量只由 canonical XML 源字节和 SUMO 原生
完整加载共同约束，不得宣称为直接读回。planned departure 若出现插入延迟、拒绝或非法
trip，run 与当前 batch 硬失败，不得通过换 seed 或放宽需求掩盖。

## 4. 完整 bundle 与配对身份

每个 profile–seed 先生成保留明文 preimage 的
`T2-DEMAND-ROUTE-BUNDLE-v0.5.0`。preimage 必须嵌入：

- 完整 vehicle type；
- 两个 source records；
- 十条 edge records；
- 与 v0.4 逐字段相等的十二条 movement lane-binding records；
- 嵌入 exact movement records 的八条 route records；
- 1500 或 2000 条完整 planned vehicle records；
- B0、B1、B2 的完整行为记录。

只保存分项 hash 而不保存完整 records 不合格。preimage 采用 sorted-object-key、
固定 array 顺序、无空格 UTF-8 JSON，并以 LF 结束；digest 是这些 bytes 的 SHA-256。
binary float、NaN 和 Infinity 不得进入 preimage。

EVENT 与 NO_EVENT 在首步前各自生成 arm manifest，但两者引用的 paired-input preimage
必须逐 byte 相同。preimage 嵌入完整 demand bundle、行为、profile、seed、TLS plan、
severity、潜在事件日程和初始状态；不包含 `arm_id` 或 adapter plan。车辆 ID、计划发车、
OD、车辆类型、潜在初始路径、seed、TLS 和初态任一不同都在首步前硬失败。唯一外生差异
是 event adapter arm；运行中的路线决策只可因已到达的信息和被观测的 adapter 状态而异。

首个交通步前还必须通过服务器专用硬门 `T2-TLS-SV01`。编译后的 TLS plan 文件必须
在每个受控 TLS 含 `OFFSET_0` 与 `OFFSET_STAGGERED` 两个 program；禁止假定 SUMO
默认激活了正确 program。EVENT 与 NO_EVENT 必须保留并逐 byte 匹配完整 plan bytes，
逐 TLS 显式设置选中 program，刷写 setup receipt 和 active-program readback receipt，
并精确匹配 initial TLS state。该门当前为 `NOT_RUN`；任一证据缺失或不等都禁止执行
第一次 `simulationStep`。

netconvert 原生输出与实际启动网络必须分别完整留存并绑定摘要。由于 netconvert 不保证
保留输入 TLS program block 的顺序，实际启动网络只允许在原生输出上执行一次确定性的
顶层 `tlLogic` 完整 block 置换，使选中 program 成为每个受控 TLS 的最后加载定义；
block 内部字节、block 多重集和所有非 TLS 字节必须完全不变。离线验证器必须从原生输出
重新执行该置换，并要求结果与启动网络逐 byte 相同；随后再次验证 program 全集、相位、
offset 和最后加载顺序。显式 `setProgram` 因而是时间零点上的幂等确认，而不是对未知初态
的修补。

## 5. B0 固定路径

B0 使用冻结的初始路径，不读取事件信息、edge 动态观测或未来 SPaT。首步后
`setRoute`、`setRouteID`、`rerouteTraveltime` 和 `rerouteEffort` 的调用数都必须为零。
每车仍写一条 `B0_FIXED_INITIAL_ROUTE` 记录，使零决策可以被核验。

## 6. B1 登记事件响应

B1 在 1,560,000 ms 精确发行，信息 cutoff 恰为 1,500,000 ms，延迟 60 s。EVENT arm
只接受已刷新的 `INCIDENT_REGISTERED` adapter receipt；NO_EVENT 接受同一时钟下的
`NO_INCIDENT` receipt。receipt 在车辆 snapshot 前缺失、过期或不匹配即硬失败。

PARTIAL 关闭 `u_c_1`。凡 ordered requirements 的入口或出口含 `u_c_1` 都不兼容，
因此恰好替换三条初始路径：

```text
UU_DIRECT -> UU_VIA_LOWER
UL_VIA_X2 -> UL_VIA_X1
LU_VIA_X1 -> LU_VIA_X2
```

FULL 同时关闭 `u_c_0` 和 `u_c_1`，在上述三条之外再替换：

```text
LL_VIA_UPPER -> LL_DIRECT
```

每个映射均保持目的地。未命中 severity-specific 表的路径原样保留。表中每个 key 只有
一个 target，所以不存在运行时随机 tie；重复或缺失映射是合同错误。

发行时 active 车辆只有同时满足下列条件才可决策：无既往决策；`getRoadID` 等于计划
source edge；`getRouteIndex == 0`；lane position 位于该 source edge 的
`[0, length)`。已经下游或终止的车辆永久失去资格。deferred 集合严格等于 planned IDs
减去 issue-time 已刷新账本的 cumulative-departed IDs；arrived/removed 已经 departed，
不得误入 deferred。集合内车辆尚不可访问，不对其调用任何 vehicle mutator。

发行边界的调用顺序是：精确读时；验证 adapter receipt 与 issue-time 账本；取 active ID；
按排序 ID 逐车
读取 road、route index、lane position 和 route；刷写完整 eligibility/deferred snapshot；
按排序 ID 可选调用一次 `setRoute` 并立即 `getRoute`；刷写 receipts。

deferred 车辆只能在刷新的 `departed_step` 账本 receipt 中首次出现后处理。控制器读取
其 source-edge 状态并先刷 eligibility，再在下一次 `simulationStep` 前可选
`setRoute`→`getRoute`。每车最多一次决策。合同不假定 pending 车辆支持 `setRoute` 或
`setRouteID`。

## 7. B2 严格滞后的动态路径选择

进入任一物理时刻 t 的全局顺序固定为：`simulationStep` 到 t；读回并刷新 exact t；
刷新 departed/arrived/active ledger；若 t 落在 5 s 网格则读取并刷新 last-step edge
sample；若 t=1,500 s 再执行 event setter 并刷新 availability；若 t 是 1,560 s 等
issue/update epoch 再消费此前已刷证据并决策；最后才允许下一次 `simulationStep`。
因此 1,500 s sample 是事件前已完成区间，恰在 1,560 s departure 的车辆进入 active，
不得被误分到 deferred。

B2 在 1,560、1,620、1,680、1,740 和 1,800 s 精确更新五次。每 5 s 对十条外部 edge
按 edge ID 排序调用 last-step vehicle count 和 mean speed，并刷写 receipt。时刻 t 的
last-step sample 精确代表 `[t-500 ms,t]` 已完成区间。第 k 次更新只使用：

```text
[update_time - 120 s, update_time - 60 s)
```

窗口内恰好 12 个样本；最大样本时刻严格小于 `update_time - 60 s`。不得使用当前或未来
清障、当前或未来 SPaT，也不得以最终结果反向修正样本。

所有权重转换为整数微秒。raw speed 以 round-half-even 转为 µm/s；有车时使用不低于
0.10 m/s 的速度下限。单样本 travel time 为：

```text
round_half_even(edge_length_um × 1,000,000 / effective_speed_um_per_s)
```

若样本车辆数为 0，则该样本使用按 13.89 m/s 算出的 exact free-flow time。一个窗口有车
时，用 vehicle-count 加权的 sample travel time 并 round-half-even；12 个样本全空时，
窗口值回退 free-flow。count 非整数/负数、需使用的 speed 非有限/负数、样本缺失均硬失败。

每条 edge 的初值是 free-flow time。五次 EWMA 严格顺序执行：

```text
W[e,0] = free_flow_us[e]
W[e,k] = round_half_even((W[e,k-1] + observation[e,k]) / 2)
```

这把 observation weight 精确固定为 1/2，避免库版本和 binary-float tie 歧义。

可达性来自 cutoff 时刻之前最近的 durable lane-state receipt，不从 severity 名称或未来
状态推断。上游 router 对 movement 的 exact from-lane 或 to-lane 任一被禁止即移除该
movement。测试不手工复述 blocked sets，而是从 v0.4 exact movement from/to lanes 和
v0.5 impaired lanes 自动派生并与 YAML 对比。PARTIAL 精确派生
`{U1_ST,U2_ST}`；FULL 精确派生 `{U1_ST,U1_MERGE,U2_ST,U2_DIV}`；
NO_EVENT 为空。禁止粗暴 block 整条 `u_c`。

router blocking 只约束上游新路径选择，不得阻止已在 event/exact-via lane 的
grandfathered 实车按 adapter 授权退出。跨 adapter/router 的 executable test 是
`DB-SV13 / P1_IMPLEMENTATION / NOT_RUN`；静态合同测试不是该执行证据。无效 travel
time 导致 run failure，不能被偷换成 unavailable。

Dijkstra 在 movement-resolved road line graph 上运行：state 是外部 edge，arc 是已声明
movement；起点是 source edge，终点是 sink edge。路径成本是含起终 edge 在内的整数
微秒总和。label 先按总成本，再按完整 edge-ID 序列字典序排序；settled state 不重访。
结果必须恰好匹配八条冻结路径之一且保持 OD、无环。

每个 epoch 先验证 lagged receipts，再按 edge ID 更新全部权重，按 OD ID 运行四次
Dijkstra，刷写完整权重和 route table 后，才可 snapshot active 车辆并逐车决策。active
资格与 B1 相同。deferred 车辆实际 departure 后使用不晚于实际 departed receipt 的最近
已刷 route-table epoch。`setRoute` 的首 edge 必须等于车辆当前 source edge，随后立即
`getRoute` 核对。每车最多一次 B2 决策。

## 8. SUMO API 假设与硬 HOLD

本合同不把 wrapper 文档当作跨版本执行证据。以下均为 `NOT_RUN` 微测门：

- `DB-SV01` 要求 canonical route XML 在两版 SUMO 中原生完整加载，并仅对官方 TraCI
  支持的 vType 字段、八条 route edge sequence 和 loaded-vehicle ID 集合作精确读回；
- 计划车辆在目标 500 ms step 插入且无 depart delay；
- departed receipt 后、下一步前车辆可被 getter/mutator 访问；
- `setRoute` 在首 edge 等于当前 source edge 时接受全部八条路径；
- `getRoute` 精确读回 edge sequence；
- source-edge 三个 eligibility getter 的时序一致；
- edge last-step count/speed 确实指向刚完成的上一步；
- 空 edge 的 speed 返回不会破坏显式 free-flow fallback；
- event lane receipt 在 B2 availability selection 前可见；
- pending 车辆在 departed 前没有任何 route mutator；
- 八条路径各以一辆隔离 passenger 从 exact source 完整到达 exact destination；
- 上述八路测试特别覆盖 `u_c` 内 0→1 与 1→0 换道，且 teleport、stuck、removal、
  rejection 和 route error 全为零；
- 同刻 golden trace 证明 1,500 s ledger/sample 先于 event setter，且 1,560 s departure
  在 B1/B2 分类前已经属于 departed/active；
- `DB-SV13` 在双服务器环境验证 upstream router block 与 grandfathered adapter exit
  authority 共存；该 P1 微门当前 `NOT_RUN`；
- `T2-TLS-SV01` 验证两个编译 program、完整 plan bytes、显式 setup/readback receipt
  与 initial TLS state 的配对精确一致；该首步硬门当前 `NOT_RUN`。

`DB-SV01` 的正式矩阵是 2 个冻结环境 × 12 个 profile–seed route XML，共 24 个相互
独立的零步会话；canary 不计入正式证据。每个会话必须设置 `--route-steps 0` 与
`--ignore-route-errors false`，在首次 `simulationStep` 前完成观测，且前后仿真时钟均为
exact 0、active vehicle 集为空。vType 数值读回按冻结十进制解析所得的有限 IEEE-754
binary64 位模式精确比较，不声称保留 XML 数值字面量；无序 ID 集合按 exact set、exact
cardinality 且无重复比较，有序 edge sequence 按顺序逐项比较。`carFollowModel`、车辆级
type/route/depart/departLane/departPos/departSpeed/arrivalLane/arrivalPos/arrivalSpeed 以及
数值 XML 字面量均只属于 source-bytes + native-load evidence。禁止用 generic `<param>`
影子字段、未文档化 getter 或 future loaded vehicle 上的 active-vehicle getter 代替直接
读回。任一会话不一致都使整个正式 batch 失败并保持 `NOT_RUN`。

这些 SV/DB-SV 及所有 smoke/campaign 只可在
`frozen_server_sumo_1_25_reference` 和
`frozen_server_sumo_1_18_compatibility` 两个冻结服务器环境执行。本地仅可运行 pure
tests、XML parse 和不产生交通步的 netconvert。任一门失败都保持 `NOT_RUN`，保留
反例并升版；禁止猜测 pending `setRouteID` 能力或降低硬门。production generator
实现、source bytes 冻结及两个服务器环境中的全部必需门通过，都是 smoke 的前置条件。

## 9. 失败与停止规则

任一 count、ID、OD、route、pair bytes、时间 cutoff、样本、权重、Dijkstra、TraCI
intent/call/receipt/readback 或车辆账本不一致，立即硬失败当前 run 和 batch。失败、null、
反向与异常输出全部保留。禁止自动换 seed、调阈值、删失败 pair 或只保留成功 run。
结果后修改本合同必须升版并重跑全部 smoke。

reference source SHA、contract payload SHA 和授权 seed 的 golden bundle digest 已由
本版本 reference 测试回填并验证，但 production generator 尚未实现。这些静态闭包只表示
规范自洽，不表示任何 SUMO traffic run、`T2-TLS-SV01`、`DB-SV13` 或科学结论
已经成立。
