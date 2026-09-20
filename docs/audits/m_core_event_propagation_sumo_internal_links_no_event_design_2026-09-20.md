# 默认内部连接条件下的无事件工况设计

日期：2026-09-20  
状态：`DEVELOPMENT_ONLY_PRE_RESULT / SERVER_ONLY`

## 研究问题与输入

本阶段只检验默认 SUMO 内部连接表示下，连续回流路网的无事件基线是否在两个实测服务边界均保持
K0。唯一服务输入来自 GPU2 新标定结果
`artifacts/remote_evidence/sumo_internal_links_service_467a670_gpu2_r1/run-summary.json`：

- `phi=0.5`：LOWER 为 `g=0.8 s, 0.5 veh/cycle`，UPPER 为
  `g=1.0 s, 1.0 veh/cycle`；
- `phi=0.0`：LOWER 为 `g=3.6 s, 1.0 veh/cycle`，UPPER 为
  `g=3.8 s, 1.5 veh/cycle`。

四个条件保持 LOWER/UPPER 的观测边界含义。隔离饱和 PRIMARY 流中的服务台阶只用于选定绿时，
不在线性插值后当作连续回流路网的容量，也不识别唯一容量。旧的
`--no-internal-links true` 无事件结果不进入本阶段。

## 内部连接与分类

netconvert 使用默认内部连接设置，并分别编译 `phi=0` 与 `phi=0.5` 网络。编译和运行时均核对
六条外部连接的 via lane、A 的 zipper/等可见距离/state Z、C 的 RETURN/PRIMARY linkIndex，
以及内部车道与唯一外部车道对的对应关系。

GPU2 已消耗尝试
`artifacts/remote_evidence/sumo_internal_links_no_event_e0d4da5_gpu2_r1` 在两个网络编译成功后、
首臂执行 0 个 SUMO 步时终止。原因为 `:B_0_0` 不长于车辆在一个 0.2 s 步内的最大行驶距离，
原实现错误地要求所有内部车道都必须在离散时刻形成可见占道状态。这不是交通动力学失败：对这种
短 via，车辆可在相邻观测间从 `UPSTREAM_0` 直接转为 `DOWNSTREAM_0`，而编译连接仍唯一指定
`:B_0_0`。修正后的记账在内部车道被采样时沿用逐步入口/出口配对；仅对不长于一个最大速度步长
的 via，若相邻观测恰为其唯一编译外部车道对，则在同一时步原子记录 passage 开始和完成。较长
via 若跳过内部状态仍为技术失败。信号、车辆、路网、0.2 s 步长和四个服务边界均不改变。

旧分类器只把外部接收车道上的停止车辆识别为直接 leader。启用内部连接后，leader 可位于 A 或
B 的 via lane；若仍沿用旧判断，会把同一接收路径上的排队误判为未约束。因此新分类器把对应
via lane 与接收外部车道共同视为接收路径，K0/K1/K2 的五秒持续性定义和分析窗不变。

每个外部车道→内部 via lane→目标外部车道 passage 以车辆 ID 与车内序号配对。A 的入口归属按
每次 passage 从 `SOURCE_0` 或 `RETURN_IN_0` 重新判定，车辆离开 A 内部车道后立即清除；同一车辆
后续回流不会继承首次 SOURCE 归属。逐步观测和短 via 的原子外部车道对观测分别报告；入口重复、
错误出口、编译外部车道对歧义、较长 via 被跳过、内部 passage 中车辆消失或尾段后仍未闭合均为
技术失败。

## 执行与停止规则

四臂固定顺序为 `phi=0 LOWER/UPPER`、`phi=0.5 LOWER/UPPER`。每臂的科学分析窗仍为
0--1,200 s（6,000 步），基线窗为 `(400,600]`，分析窗为 `(600,1200]`。在 1,200 s 冻结当时
仍活跃的 passage 集合；若集合非空，只继续到这组右删失 passage 全部退出，最多 10 s。尾段中新
进入 A/B/C 等内部车道的 passage 只计数，不加入闭合目标，因其不属于固定分析时域，尾段停止也
不再依赖连续回流交通偶然出现“全网内部车道瞬时为空”。尾段不进入分类，PRIMARY 保持红灯；
若边界集合为空，则不执行尾段。

碰撞、teleport、车辆账本不闭合和 passage 不闭合在检测时终止当前臂；交通 warning、error 或
fatal 在 stderr 汇总后阻止下一臂。无 warning 的非 K0 是科学结果，仍完成其余臂。仅当四臂均
技术有效且 LOWER/UPPER 均为 K0，才允许设计下一阶段事件工况；本阶段本身不执行事件实验。

## 预算与主张边界

最大预算为 2 次网络编译、4 次交通运行、24,000 个分析步及最多 200 个 passage 闭合尾段步，
合计最多 24,200 个 SUMO 步和同数信号命令/回读。活跃车辆状态观测上限为 2,722,500；四臂
计划路线共含 A passage 600 次、C passage 600 次。实际步数、尾段、车辆状态观测、分析时域内
passage 起止数、边界待闭合数以及尾段忽略的新入口数分别报告。GPU2 只是数值执行环境，不是
统计重复。

永久输出仅为 `run.log`、紧凑 `run-summary.json` 与 `traffic-errors.log`。本阶段不支持事件传播
效应、控制或韧性收益、因果根因、现实城市推广、PINN 性能或投稿成熟度结论。
