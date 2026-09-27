# Dublin Urban 原始名义需求基线：有实际暴露，但安全性不合格

2026-09-27，GPU2 SUMO 1.18.0，随机种子 42。按[运行前记录](./t2_dublin_urban_nominal_baseline_pre_run_2026-09-27.md)完成 0–28,800 s、0.5 s 步长的 57,600 步无事件仿真；原始网络、感应式信号、路线和需求未改。07:00–08:00，目标边有 527 辆不同车辆，497 辆实际按顺序经过预选的三个路段和两个信号路口。两处信号程序均为 `Control`；因此候选走廊**确有模拟交通暴露**，不能只据计划路线的 658 辆判断。

但这**不是可用的干净事件对照**：全程 TraCI 记录 26 次碰撞车辆观测（不是 26 起独立碰撞），SUMO 日志有 13 条碰撞警告，其中 8 条在目标观察小时；12 条集中于远离候选走廊的 `401904746#0_0`。另有 380 条达到[SUMO 紧急制动警告阈值](https://sumo.dlr.de/userdoc/Car-Following-Models/)的记录、60 次瞬移开始；紧急停车车辆观测为 0。全程 545 条 SUMO 警告，`Error:` 和“no connection”均为 0。碰撞及紧急制动不能因发生在其他路段或因 SUMO 最终完成而忽略；本次不启动 Dublin 的配对事件臂，也不把原始名义场景称为安全有效的城市级验证。

服务器保留完整输入、分钟档及日志：`/home/erzhu419/NaturePaper_PINN_ST_runs/t2_dublin_nominal_20260927_stage/nominal_output/`；本地只存 3 KB 的 `artifacts/remote_evidence/t2_dublin_nominal_9d82f32_gpu2_r1/probe-summary.json`。脚本状态为 `DEVELOPMENT_NO_EVENT_BASELINE_SAFETY_EVENTS_RETAINED`，正式 T2 状态未改变。下一步使用另一原始城市输入先做同类无事件安全与实际走廊暴露核查；不能针对本次已见碰撞放宽安全解释或只修事件臂。
