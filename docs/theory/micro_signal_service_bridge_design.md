# 单路口微观服务与执行桥接

2026-11-10。用户明确同意本项有界方法扩展：判断条件性服务机会能否成为可按时实施、减少完整需求损失且不转移方向伤害的动作。只用一个公开路口、一个相位对，不重启nt1、旧400或R/P。本文件集中保存本次执行、信息和账本三路结论；当前只完成有限准备，独立交通评价NOT_RUN。

## 固定目标与单一动作

目标为[SUMO官方v1_25_0教程](https://github.com/eclipse-sumo/sumo/releases/tag/v1_25_0)的`tests/complex/tutorial/traci_tls`，对应官方提交`ac6c5a6752d9f7e45b94d776a32c47d3b16e3041`。固定[网表](https://raw.githubusercontent.com/eclipse-sumo/sumo/v1_25_0/tests/complex/tutorial/traci_tls/data/cross.net.xml)的原拓扑、三条route与车型，不改成共享单出口。它是微观跟驰模型，不能继承[点式缓冲命题](sending_void_shared_receiver_service_reallocation.md)的保证。

参考取网表原静态程序：`GrGr 31 → yryr 6 → rGrG 31 → ryry 6`，周期74s。[教程runner](https://raw.githubusercontent.com/eclipse-sumo/sumo/v1_25_0/tests/complex/tutorial/traci_tls/runner.py)实际反复重设phase2并按北向线圈切换，不是这个静态参考；两者不混用。唯一候选在一个phase0区间内执行`p前r1 → 原黄灯6 → q绿h → 原黄灯6 → p后r2`，满足`r1+h+r2=19`、`r1,r2≥gPmin`、`h≥gQmin`，在原31s边界自动回到共同phase1及以后原绝对时钟。必要条件是`2gPmin+gQmin≤19`。相对该区间起点的纯时序核心不选择实际事件或绝对执行周期。

受控link0北4i→3o、link1东2i→1o、link2南3i→4o、link3西1i→2o；所有黄灯、q及回接尾部都纳入权限比较。0/2为被减权限群，1/3为受让群；原route虽没有南向车辆，也保留link2的变化，不临时加入有利需求。四个中央连接各有独立出口，南北与东西内部冲突仍存在。

固定[TraCI源码](https://raw.githubusercontent.com/eclipse-sumo/sumo/v1_25_0/tools/traci/_trafficlight.py)和[C++实现](https://raw.githubusercontent.com/eclipse-sumo/sumo/v1_25_0/src/libsumo/TrafficLight.cpp)支持三次最少命令：r1处设phase1，原生q开始处只改本次剩余绿h，原生返p开始处只改本次剩余绿r2；31s及以后不再reset。`setPhase`即便设当前phase也会重启，不能替代无操作或剩余时长。原程序无minDur、all-red或行人相位；31s不是最小绿。[FHWA最小绿说明](https://ops.fhwa.dot.gov/publications/fhwahop08024/chapter5.htm)依赖设施、行人及检测，不给本教程唯一现场值。5/5/9及min5仅为人工时序夹具；实际最小绿、执行步长/误差及完整合成执行合同尚未固定，不称现场合法认证。

## 当时信息与有限影响界

可研究明示的合成精确当前/过去全状态制度，不能将教程单线圈当作完整测量。决策前记录须覆盖全部D上游后缀、停止线、内部车道、全入口过去实际通行及时码，并区分在网车辆与已到期未插入的attempt。固定版`lane.getPendingVehicles`能区分待插入需求，`getLoadedIDList`包含未来departure，不能作为在线输入。未来供给恢复、完整未来route清单及事后轨迹不进入选择器。`getLinks.isOpen`只反映当前步且忽略已在路口内的部分foes，不提供整个未来无冲突证明。

微观红灯可能在车辆越过停止线前引起制动，所以只用L/v最早到达不能保证不增害。固定北route的54o和4i合计505.25m；typeNS长度7m、accel0.8、decel4.5、maxSpeed25。固定[MSLane](https://raw.githubusercontent.com/eclipse-sumo/sumo/v1_25_0/src/microsim/MSLane.cpp)/[MSBaseVehicle](https://raw.githubusercontent.com/eclipse-sumo/sumo/v1_25_0/src/microsim/MSBaseVehicle.cpp)默认源插入速度为0，base前端为长度加epsilon。[Krauss](https://raw.githubusercontent.com/eclipse-sumo/sumo/v1_25_0/src/microsim/cfmodels/MSCFModel_Krauss.cpp)、[通用模型](https://raw.githubusercontent.com/eclipse-sumo/sumo/v1_25_0/src/microsim/cfmodels/MSCFModel.cpp)和[车辆调用链](https://raw.githubusercontent.com/eclipse-sumo/sumo/v1_25_0/src/microsim/MSVehicle.cpp)支持一个局部判断：若issue时完整北路段为空、后来车辆按默认0速从原源插入，1s Euler下17步位移至多122.4m；多计一步并将起始前端放宽至8m，余距仍≥360.45m。正常停止线偏移未另行改变时，保守有效间距350m的安全停车速度为647/12>53m/s，高于车型25m/s上限，中央红灯停车约束在这17s内不活跃。该判断允许未来立即恢复，但仅排除这段时间的直接红灯制动。

**未闭合的是后遗效应：** 返p时受让车辆可能仍占内部冲突区，后来北向车辆仍可受其让行/跟驰影响；上述距离界不证明内部清空、其他方向无害或严格获益。不得把它称完整微观保护窗。当前不继续加强条件或展开一般微观定理，不以人工距离界宣布可派独立评价。

## 完整需求与后续评价边界

未来若能固定实验，保持同一全部`r_i<H`的attempt身份、方向、原route、计划出发r及车型。每臂记录实际入网d、到达a或H时删失，以及pending/active/arrived/removed/teleport互斥身份。方向总时间代价为`C_g=Σ[min(a_i,H)−r_i]`，未到达取a=∞；外等待`Σ[min(d_i,H)−r_i]`与入网后的时间必须闭合C。逐方向同时报告ΔC、Δ未入网、Δ未完成，整体改善不能抵消任一方向伤害。不得只算tripinfo已完成车辆、借用旧54s自由流下界或把未完成当技术失败。

已有`sumo/ledger.py`身份守恒和安全观察可复用，但旧`assert_completion_hard_gates`要求pending/active清空，不适用于此固定H评价。碰撞、emergency braking/stop、teleport、意外移除及route变化须明确观察并保留，不把消失当完成。母事件内参考/动作保持同输入及决策前共同状态；相同seed不等于动作后逐车随机扰动完全相同。只有实验合同和当前环境成立后，才由Scheduleurm运行完整配对，在服务器核身份、覆盖、实际退出及账本后汇合，小拉摘要；不按核心数造科学样本，不拼接不同attempt。

## 本轮实际状态

纯时序核心`src/cascade_pinn/sumo/local_service_bridge.py`与人工测试已实现，36项pytest实际退出0；四组Fraction有限算术实际退出0，见[小型记录](../../artifacts/local_fixtures/micro_signal_service_bridge_20261110.json)。二者均无SUMO/TraCI交通运行。本次可行性判断得到执行的参数化可表达性和局部制动界，尚未建立完整冲突清空及微观逐方向保护，也未固定最小绿、事件输入、独立评价源码/预算或服务器环境。零SSH、调度、环境安装或科学事件；原nt1、400及主文/SI科学结果不变。
