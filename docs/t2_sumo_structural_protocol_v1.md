# T2 原创双走廊 SUMO 结构绑定协议 v0.4.0

日期：2026-08-27
状态：`DEVELOPMENT_FROZEN_BEFORE_EXECUTION / REMOTE_ENVIRONMENT_NOT_LOCKED`
机器合同：`configs/physics/t2_sumo_structural_contract.yaml`
机器合同 schema：`0.4.0`

## 1. 目的和证据边界

本协议只研究道路交通网络。它把原创双走廊 toy 路网的 link、lane、movement、TLS、
局部道路供给冲击、车辆路径和整数车辆账本绑定为一个可失败的 SUMO 技术合同。它用于
发现结构错配和软件实现错误，不是现实级联、因果控制、城市外推、Gate 通过或期刊水平的
证据。本协议是版本控制下的内部开发冻结，不是外部预注册。

本机只读探测在 2026-08-27 观察到 SUMO、netconvert、duarouter 1.25.0，且 Python
可导入 traci、sumolib。该事实仅表示当前 Windows 开发机可用；服务器尚未探测，活动环境
尚未冻结，12 个 smoke pair 和 120 个冻结 pair 均未运行。

## 2. 资产隔离先于仿真

本阶段只从本项目内手工定义的节点、边、连接和 TLS 文件生成 toy 路网，不从
`Nature_SignalControl` 复制任何字节。LIS/RIO 保持 `SEALED_CANDIDATE / NO_IMPORT`；
Berlin、LuST、Dublin、Nagoya、InTAS 永久是 `DEVELOPMENT_ONLY`，且许可、哈希、凭据与
导入 Gate 未完成前仍为 `NO_IMPORT`。旧结果目录不得读取数值，不得充当标签、阈值、
功效估计、数值 oracle 或结果预期。

## 3. 原创双走廊和结构绑定

路网是 2×3 有向网格：上、下两条 1.5 km 东向走廊各由三个 500 m 路段组成，在两个
中间横截面用四条 300 m 单向连接路段相连。U1、L1、U2、L2 为信号节点；U0/L0 是显式
入口，U3/L3 是显式出口。车辆路线不得重复节点或边。

网络只能由显式 node、edge、connection 和 TLS 输入经 netconvert 生成。禁止依赖隐式
连接推断或手工改 `.net.xml`。每个正流量转向必须有唯一 `movement_id`，并与
`from_lane -> to_lane -> tls_id -> linkIndex` 构成可逆映射。生成后以 sumolib 重新读取
网络并逐项核对；多映射、缺映射或未登记连接均为硬失败。

上游走廊入口和中段均保留独立的直行/转移车道。这样可以检验：下游直行受阻时，使用
独立横向空间的转移 movement 是否仍能排放。该检验是 SUMO 车道结构语义，不把微观
仿真直接等同于任何连续 partial-FIFO 定理。

## 4. 时钟、SUMO 选项、TLS 和 lost time

每次运行从 0 s 到 4,500 s，共 75 min；仿真步长 0.5 s，输出间隔 5 s。所有事件、
控制和观测时刻必须落在步边界，区间采用左闭右开语义。边界时刻统一规范为整数毫秒。
每个冻结边界首先通过 `traci.simulation.getTime` 读回时刻，只有与目标毫秒精确相等时
才能继续；六个边界必须按 1,500、2,400、2,550、2,700、3,000、4,500 s 顺序各执行
一次，跳过、重复或乱序均为硬失败。

以下九个 SUMO 参数按列出顺序冻结，命令行原始参数不得被后续配置覆盖：

1. `--route-steps 0`；
2. `--ignore-route-errors false`；
3. `--no-internal-links false`；
4. `--time-to-teleport -1`；
5. `--collision.action warn`；
6. `--collision.check-junctions true`；
7. `--collision.mingap-factor 1.0`；
8. `--emergencydecel.warning-threshold 1`；
9. `--scale 1`。

命令行 option lock 先于进程启动。连接 TraCI 后、任何基线 getter、plan template 或
`simulationStep` 前，必须按同序调用 `traci.simulation.getOption`，保存并核对原始参数、
原始返回、声明类型和规范化值。每个 prelaunch TraCI 调用也执行
`CALL_INTENT → exactly one call → CALL_RECEIPT`，写入并刷新独立 hash-chain；任一 option
不匹配、intent/receipt 缺失或刷新失败都在首步前硬失败。option readback 的文件哈希和
prelaunch trace chain head 随后绑定到基线、plan template 和 launch manifest。

运行循环只使用无参数 `simulationStep()`；该调用也进入同一事务规则。边界内部不得推进
仿真，4,500 s 终态审计后不得再推进。执行器的接口语义在 SUMO 1.25.0 本地和冻结远端
微测全部通过前仍为 `NOT_RUN`。

四个 TLS 的冻结周期为 60 s：走廊绿 28 s、黄 3 s、全红 2 s、连接绿 22 s、黄 3 s、
全红 2 s。每周期 lost time 固定定义为全部黄灯和全红之和，即 10 s。每个 TLS 的完整
SUMO state vector 只有在 netconvert 生成 linkIndex 后才能冻结；冻结前必须证明每一位
对应唯一 movement、全红时正通行 movement 为零、冲突 movement 不同时为绿。两个相位
方案仅改变预先列出的 offset，不改变周期或安全语义。
## 5. 局部封闭与恢复

### 5.1 冻结几何和科学含义

事件固定发生在上走廊中段 `u_c`：1,500 s 开始，2,400 s 结束强受损阶段，
随后在 2,400、2,550、2,700 和 3,000 s 切换恢复状态。netconvert 后的
lane—movement 审计是唯一几何真值：`u_c_1` 承载 `U1_ST → U2_ST` 直行链，
`u_c_0` 承载 `U1_MERGE → U2_DIV` 合流—分流链。

`PARTIAL_ONE_OF_TWO_LANES` 只影响 `u_c_1`，`u_c_0` 全程保持基线权限和速度。
`FULL_TWO_OF_TWO_LANES` 同时影响两条 lane。partial 是登记直行 movement 链关闭，
不是半条 edge、50% 车道供给或 50% 道路容量损失。两个 severity 的校准容量损失均为
`null`。

### 5.2 基线绑定、静态 template 与运行 trace

事件实现冻结为 adapter `TRACI_PERMISSION_SPEED_EXPOSURE`、版本 `1.0.0`。它只允许在
合同边界调用 `lane.setDisallowed`、`lane.setAllowed`、`lane.setMaxSpeed` 和
`vehicle.updateBestLanes`。不得删除、移动、改类、改单车速度、改变车辆路线或自动
reroute；incident 不是车辆源或汇。

九项 option 读回验证并刷新后，首步前捕获两条 event lane 的基线权限、最大速度和
IEEE-754 十六进制值。`baseline_state_sha256` 的规范 preimage 不仅包含这两条 lane：
它还必须内嵌经验证的完整 12 条 movement/via 记录、由其派生的 exact
via→affected-lane pairs、完整 road/lane/movement/TLS model↔SUMO 映射、compiled-network
SHA-256、映射 schema 与规范化规则。只保存各子项哈希而不保存完整规范记录不合格；
任何缺失、重复、歧义或未在 compiled network 中解析的映射都在 template 前硬失败。

首步前冻结 `plan_template_schema=2.0.0`。该 template 只包含静态可执行结构和已冻结
artifact 哈希：按具体 lane 和 TraCI method 展开的 setter/getter 行、六个边界的两条
lane getter、4,500 s 终态只读模板、符号化 baseline 参数源及两个 runtime selector
声明。它不得包含具体动态 vehicle ID、selector 成员、运行观测、TraCI 返回或结果值；
通用 operation row 不再要求 `vehicle_id`。template 摘要为
`adapter_plan_template_sha256`，写入 launch manifest 后不可变。

动态证据使用 `execution_trace_schema=1.0.0`。首步前的 option/baseline TraCI 调用进入
prelaunch hash-chain；launch 后所有 TraCI getter、setter、vehicle update 和
`simulationStep()` 进入 adapter execution hash-chain。每次调用都必须依次：先追加并
刷新 `CALL_INTENT`，恰好调用一次，再追加并刷新成功或异常 `CALL_RECEIPT`。不得无 intent
调用、自动重试、重复调用或漏 receipt。具体 selector vehicle ID 和动态 observation
只写入运行 hash-chain，不回填 template 或 manifest。

`launch_manifest.json` 与 `completion_manifest.json` 严格分离。launch manifest 在首步前
写入并刷新，只绑定源码、环境、option/readback、prelaunch trace、mapping、baseline、
静态 template 和场景身份，不含结束时刻、退出码或结果。completion manifest 在原生输出
关闭后引用 launch SHA，登记 trace chain head、退出状态、终态证据和可用文件哈希；失败时
能写多少保留多少，并以显式 `null + reason` 标注缺失，绝不改写 launch manifest。

### 5.3 runtime selector、grandfather 与边界步序

关闭参数严格为 `baseline_disallowed ∪ {passenger}`；恢复参数严格使用捕获的
`baseline_allowed`。任何 partial setter 触及 `u_c_0` 都是硬失败。

grandfather 分类只承认冻结的 netconvert `<connection via="...">` 属性中的完整、
精确内部 lane ID。必须冻结 exact via→affected-lane 映射及哈希；禁止冒号前缀、字符串
前缀、子串或正则猜测。缺失、重复或歧义映射在 smoke 前硬失败。

活动 passenger selector 不调用不存在的 `traci.vehicle.getVehicleClass`。其固定算法是：

1. 调用 `traci.vehicle.getIDList`；
2. 对排序后的每个 vehicle ID 调用 `traci.vehicle.getTypeID`；
3. 对规范化、排序、去重后的每个 type ID 调用
   `traci.vehicletype.getVehicleClass`；
4. 只选择 vehicle-type class 精确等于 `passenger` 的车辆，并按 ID 排序。

上述每个 getter 都执行 intent→call→receipt。1,500 和 2,400 s 的
`FOREACH_ACTIVE_PASSENGER_SORTED` 只在静态 template 中声明 selector；runtime 成员快照
必须先进入 hash-chain 并刷新，随后才可按排序 ID 每车恰好调用一次
`updateBestLanes`。具体 ID 不得预写进 template。

1,500 s 的 grandfather capture 是 setter 前 runtime snapshot。执行器对已解析的精确
passenger 再调用 `traci.vehicle.getLaneID`，分别形成“在 frozen impaired lane”与
“在 frozen exact via lane”集合。onset receipt 必须绑定并逐项匹配：精确时刻
1,500,000 ms、冻结 severity、mapping bundle SHA、baseline SHA、plan-template SHA、
active-passenger snapshot SHA 和 grandfather snapshot SHA。receipt 必须在第一个 setter
前写入并刷新；不匹配或刷新失败时不得调用 setter。

已在受影响 lane 的 passenger 只可原生继续至首次退出；exact via passenger 只可进入其
映射的受影响 lane 一次并退出。两类 ID 并集不是永久权限。首次离开后立即进入
`AUTHORIZATION_EXPIRED`；2,400 s 前不得重入。若 exact via 车辆下一条 lane 不是映射
目标，授权同样失效。每次状态转换和重入尝试都必须引用运行 trace 留痕。

EVENT arm 的冻结边界操作为：

- 1,500 s：精确 time receipt；grandfather 与 active-passenger snapshot；刷新 onset
  receipt；逐 impaired lane `setDisallowed`；两条 event lane 原始 getter snapshot；
  最后执行 1,500 s 的 FOREACH `updateBestLanes`。
- 2,400 s：精确 time receipt；逐 impaired lane 先 `setMaxSpeed(E25)`，再且仅在此调用
  `setAllowed(exact baseline)`；两条 lane snapshot；刷新新的 active-passenger selector；
  最后执行 2,400 s 的 FOREACH `updateBestLanes`。
- 2,550 和 2,700 s：只以 `setMaxSpeed` 写入 E50/E75，随后读取两条 event lane。
- 3,000 s：只以 `setMaxSpeed(exact baseline)` 恢复速度并读取两条 lane；禁止
  `setAllowed` 和 `updateBestLanes`。
- 4,500 s：只读两条 lane 与终态车辆分区；无 setter、无 `updateBestLanes`，也不再
  `simulationStep`。

每个边界内部不调用 `simulationStep`；正常非终态边界完成后才由外层循环调用一次无参数
`simulationStep()`。E25/E50/E75/E100 只表示 lane 最大允许速度相对基线的 adapter
exposure，不是容量、饱和流、可用车道数或经验恢复比例。

### 5.4 NO_EVENT 与失败证据

NO_EVENT arm 在 1,500、2,400、2,550、2,700、3,000 和 4,500 s 六个时刻各执行一次：
先精确读取时间，再 getter-only 读取 `u_c_0` 和 `u_c_1` 的权限与最大速度；4,500 s 另读
终态车辆分区。其静态 template 展开所有固定 getter 行，但不得调用任何 setter、
`updateBestLanes`、runtime FOREACH 或 grandfather capture。六次读回均须为 exact
baseline，交通输出还须等于完全不加载 adapter 的参考运行。

任一边界、selector、调用或 receipt 失败后，禁止新的 setter/update。执行器仍须在不推进
仿真的条件下，尽力对 `u_c_0`、`u_c_1` 分别读取 allowed、disallowed 和 max-speed 原始值；
一个 getter 失败不能阻止其余 getter 尝试。所有尝试仍使用 intent→call→receipt，并记录
每个 lane/field 的 attempted、status、raw value 或显式 missing reason。不得伪造缺失值；
不完整快照本身作为失败证据保留并尽力刷新。

正常或失败边界均由 hash-chain trace 作为动态事实源。`event_lane_state.csv` 和
`event_trace.csv` 只做带 trace-record SHA 的派生投影；grandfather 投影不复制明文动态 ID，
而以 trace subject hash 和记录 SHA 关联。4,500 s 只读结果写入带哈希的
`terminal_state_audit.json`。
### 5.5 SV01–SV13 执行门

以下微测必须在本地 SUMO 1.25.0 参考环境和冻结远端环境各通过一次：

- `SV01`：2,400 s 只恢复权限，3,000 s 只恢复速度，最终读回精确等于基线。
- `SV02–SV03`：partial/full 既有单车保持身份并原生清空。
- `SV04`：exact-via 车辆只获一次映射 lane 进入权，退出后不能重入。
- `SV05–SV06`：2,400 s 前未授权 passenger 不进入受影响 lane。
- `SV07`：固定路线车辆不被自动改道、删除、拒绝或隐藏路线错误。
- `SV08`：2,400/2,550/2,700/3,000 s 操作精确，4,500 s 只读。
- `SV09`：受阻车辆只在重开后进入，E25 速度与合同一致。
- `SV10`：潜在无事件 adapter 零 setter，输出等于 adapter-absent 参考。
- `SV11`：只按 exact connection-via ID 分类，完全禁用冒号前缀启发式。
- `SV12`：确认 ST 与 MERGE—DIV 链和两个 severity 的可达性。
- `SV13`：以空白及受控急减速微例验证：原生 statistic-output 闭合并先哈希后解析，
  三个 safety 属性严格解析，且 native emergencyStops 与 TraCI last-step 指标相互独立。

任一环境不是 13/13 PASS 就不得启动 smoke。当前 micro-suite、12-pair smoke 和
120-pair 活动全部为 `NOT_RUN`，不能支持经验交通效应、现实因果或期刊水平结论。

## 6. B0、B1、B2 行为臂

- `B0`：出发前固定路线，运行中不改道，也不读取事件信息。
- `B1`：事件信息在 1,560 s 才可用；仅未出发或尚在第一个登记决策点上游的车辆可按
  冻结 OD—事件 route map 改道，每车最多一次，不读取未来清障或 SPaT。
- `B2`：目的地固定的动态路径选择；每 60 s 用至少滞后 60 s 的旅行时间更新一次，
  dijkstra、adaptation weight 0.5、5 个历史步均在执行前冻结，路线仍须无环。

三种行为是独立敏感性臂，不得在一个 run 中混合，也不得根据 smoke 结果修改信息时钟。
所有车辆决策记录决策时刻、信息截止时刻、旧/新路线和原因。

## 7. 整数车辆账本、安全观测与输出

账本以 `vehicle_id` 集合而非浮点流量重建。`on_network_active` 是当前实际位于
SUMO 普通 lane 或内部 lane 的车辆；`teleport_buffer` 是仍由 SUMO 登记、但在
teleport 过程中暂时不在 lane 的车辆。两者必须互斥，且：

```text
on_network_active ∩ teleport_buffer = empty
registered = on_network_active ∪ teleport_buffer
```

每一步分别保存 before/after 的 active、buffer 和 registered 集合，并保存本步
departed、arrived、removed、`teleport_start_ids` 和 `teleport_end_ids`。所有集合均用
排序 ID 数组及其整数基数表示。核心恒等式为：

```text
registered_before
= on_network_active_before ∪ teleport_buffer_before

registered_after
= on_network_active_after ∪ teleport_buffer_after
= (on_network_active_before ∪ teleport_buffer_before ∪ departed_step)
  - arrived_step - removed_step
```

teleport start/end 只是在 active 与 buffer 之间转移 registered 车辆的诊断事件，不是
终止类别，也不得再次扣除。运行冻结 `time-to-teleport=-1`；但只要任一步 buffer 或
teleport start/end 集合非空，该 run 仍硬失败。触发步的全部 ID、计数、原始输出和
版本化失败记录必须保留，禁止选择性隐藏。

在非法或拒绝 trip 为零时，终端 planned 集合形成以下互斥分区：

```text
planned
= pending ⊎ arrived ⊎ removed
  ⊎ on_network_active_final ⊎ teleport_buffer_final
```

累计恒等式为初始 registered 加累计 departed，减累计 arrived 和 removed，等于最终
registered。正常通过要求最终 pending、active、buffer、registered、removed、
teleport start/end 事件和累计唯一 teleported 车辆计数全部为 0。

安全门使用两类独立来源。逐步来源只有
`traci.simulation.getEmergencyStoppingVehiclesIDList`：每一步先把原始 ID 列表与计数写入
并刷新 step trace，再判零门；run 指标是逐步计数最大值。不得声称 TraCI 提供逐步或启动时
`stats.safety.emergencyBraking` 累计 getter。

最终来源是新鲜 SUMO 进程正常关闭后的原生 `statistic-output.xml`。先保留闭合文件并登记
SHA-256，再按 XSD 要求 `<safety>` 恰好出现一次，并把 `collisions`、`emergencyStops`、
`emergencyBraking` 三个属性严格解析为非负整数。新鲜进程的三个计数原点声明为 0，三个
run delta 均为最终值减 0，且各自必须等于 0。文件缺失、未闭合、未先哈希、元素缺失或
重复、属性无效或非整数均为硬失败。

TraCI last-step emergency-stop IDs/run maximum 与 native final `emergencyStops` 是独立双源；
通过要求两者都为 0，任何一方不能替代另一方。由于前者是逐步最大值、后者是最终累计量，
非零失败情况下不要求数值相等。native `collisions` 和 `emergencyBraking` 也分别判零。

每个 run 必须分开生成并哈希 `launch_manifest.json` 与 `completion_manifest.json`，并保留
prelaunch TraCI trace、`plan_template_schema=2.0.0` 静态 template、
`execution_trace_schema=1.0.0` 运行 hash-chain、整数账本、TLS、movement/lane、event、
grandfather、终态、安全和 route-decision 证据，以及 `summary.xml`、`tripinfo.xml`、
`statistic-output.xml` 和完整 stdout/stderr。所有文件使用 UTF-8/LF、稳定键与显式单位；
计数为整数、累计量单调、数值有限、0–4,500 s 网格完整。completion manifest 只能引用
不可变 launch manifest，不能反向补写运行结果。
## 8. 12 个 smoke pair 和 120 个冻结 pair

12 个 75-min smoke pair 由 2 个封闭强度 × 3 个行为 × 2 个开发 seed 组成；每个 pair
包含事件和无事件两个 run，因此共 24 个 SUMO run。它们只用于开发，不能选择科学效应。

只有全部结构硬门和 12/12 pair、24/24 run 通过后，才能生成独立的 120-pair manifest：
2 强度 × 3 行为 × 2 需求 × 2 TLS offset × 5 seed，共 120 pair、240 run。manifest、
源码、网络、路线、TLS、事件、行为和远端环境哈希必须先冻结，输出根 write-once。

`scenario_pair_id` 只是技术执行与描述汇总单元，不是现实科学推断的独立样本。车辆、
步、车道、detector record 和 seed 都不能扩充科学样本量。允许完整报告配对描述量与失败
计数；禁止确认性推断。

## 9. 硬门与停止规则

执行前必须依次通过：冻结远端环境；九项 option lock/readback 与 prelaunch trace；完整
12 条 movement/via、derived via→affected、model↔SUMO 和 compiled-network 基线绑定；
静态 plan template 与 launch manifest 首步前刷新；确定性网络、TLS 安全与 lost-time；
以及 SV01–SV13 在本地 1.25.0 和冻结远端环境各 13/13 PASS。

每个成功 run 要求退出码 0，且所有 TraCI 调用均有已刷新 intent、恰好一次 call 和
receipt；六个边界精确读时、顺序正确且各执行一次；1,500 s onset receipt 在 setter 前
匹配并刷新；1,500/2,400 s selector 快照在 FOREACH 前刷新；NO_EVENT 六时刻只有 getter；
3,000 s 只有 speed setter；4,500 s 只有 getter。碰撞、非法 trip、冲突绿、非有限值、
未登记 movement、逐 lane 读回错误、未授权进入、grandfather 重入、路线改变和账本错误
均为 0。失败快照必须尝试两条 event lane，并显式登记所有未取得字段。

安全硬门分别要求：逐步 TraCI emergency-stop ID 计数的 run 最大值为 0；闭合并先哈希的
native statistic `<safety>` 中 `collisions`、`emergencyStops`、`emergencyBraking` 三项
非负整数相对新鲜进程零原点的 delta 均为 0；TraCI 与 native emergency-stop 双源同时为
零。不得用一方替代另一方，也不得使用不存在的启动/逐步累计 stats getter。launch 与
completion manifest 必须分离并互相校验，runtime trace hash-chain 必须完整。

任何硬失败立即停止当前批次，保留输出并写版本化失败记录；不得自动换 seed、需求、阈值
或删除失败 pair。纯基础设施故障可在相同 bits 下最多重试两次。smoke 后改源码或合同必须
升版并重跑全部 smoke。120 场景一旦访问任一结果即整体 `SPENT`；失败结果永久保留，任何
修改都需要新文档版本和不相交 manifest。两次版本控制下的结构修订仍失败时，停止该 SUMO
结构主张或转向，不降低硬门。
## 10. 确认性隔离

本 toy、smoke 和 120 场景永久是 `DEVELOPMENT_ONLY`，不能为现实端点、阈值、功效、城市
角色或主图提供选择依据。未来确认必须使用另行许可、校准和冻结的独立道路交通数据或城市
活动，并拥有自己的事件真值、运营端点、统计合同、解锁时间线和独立审阅。
