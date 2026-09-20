# SUMO 见证事件即时背景结果

日期：2026-09-20
源码提交：`0df0700`
结论：`CONTEXT_UNRESOLVED`

第一次部署因最小包漏带 `cascade_pinn.sumo` 的直接导入依赖而在 runner 启动前停止，消耗为
0 次运行和 0 个 SUMO 步。第二次只补齐包依赖，在全新目录中执行原冻结见证；交通配置、
参数和一次性预算均未改变。实际执行 1 次运行和 1,000 步，158.0--168.0 s 的 51 个后步
快照完整，164.20 s 的唯一紧急制动准确复现。error/fatal、碰撞、teleport、车辆账本残差和
信号回读差均为零，`GG/Gy/Gr` 仍为 `100/200/700` 步。

在 164.20 s，`source_0006` 位于 `RETURN_IN_0`，距 A 停止线约 0.830 m，速度
3.015 m/s、加速度 -4.5 m/s²。其 leader `source_0010` 已在 `UPSTREAM_0` 上以 5.0 m/s
自由行驶，且该 leader 自身前方记录为 68 m；因此没有观察到下游排队。目标车的 TraCI leader
gap 为 -6.070 m。按 SUMO `getLeader` 的定义，该距离从目标车前端加自身 `minGap` 量到
leader 后端；本设计 `minGap=7.0 m`，对应的实际车身净距约为 0.930 m。与此同时，目标车的
下一 A 连接为 `Z`，报告 `has_approaching_foe=true`、`is_open=false`。

结果前分类规则把跨 A leader 与 zipper 冲突并存的情形保留为未解决，故原摘要没有事后改判，
也不授权修改 `minGap`、可见距离、需求或警告阈值。结果后的技术解释是：当前证据更符合简化
路口跨越后的合流间距不足，而不是下游队列传播。SUMO 官方文档说明，关闭 internal links 时
车辆通过停止线后会瞬时出现在路口另一侧；因此下一次前瞻见证只启用默认 internal links，
其余交通条件全部冻结。该解释仍不是因果根因证明，也不构成微观物理有效性、事件传播或控制
效果证据。

参考：SUMO [`getLeader`](https://sumo.dlr.de/daily/pydoc/traci/_vehicle.html) 距离定义与
[`Intersections`](https://sumo.dlr.de/docs/Simulation/Intersections.html) 的 internal-link 行为。
