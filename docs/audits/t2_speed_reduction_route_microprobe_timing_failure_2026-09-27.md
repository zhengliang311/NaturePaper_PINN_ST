# T2 单车限速微测：首次技术停止

源提交 `3d98da1`，GPU2 目录 `t2_speed_micro_3d98da1_r1`。预检时先误把 SUMO 安装的上一层包装目录当作 `SUMO_HOME`；改用既有运行环境实际的 `.../sumo-1.25-pytarget/sumo` 后，SUMO 与 netconvert 均报告 1.25.0。此前未运行交通步。

首次运行的 `NO_EVENT` 臂从 1499.5 s 到 1501.5 s 运行四步后停止，SUMO 日志为 `Inserted: 0 (Loaded: 1)`，错误日志为空；`EVENT` 未启动。脚本过早在到达 1501.5 s 时查询 `getDepartedIDList()`。该接口报告刚完成的仿真步内插入的车辆；计划于 1501.5 s 出发的车应在执行 1501.5–1502.0 s 步后检查。参见 [SUMO TraCI 仿真值文档](https://sumo.dlr.de/docs/TraCI/Simulation_Value_Retrieval.html) 与 [步进命令文档](https://sumo.dlr.de/docs/TraCI/Control-related_commands.html)。这不是路线可达性的阴性结果。

本地只保留三份小日志：`artifacts/remote_evidence/t2_speed_micro_3d98da1_gpu2_timing_failed/`；服务器原目录保持原样。下一次在新目录用相同五步设计，只修正观察时点到 1502.0 s，若仍未插入则停止并判明原因。正式 T2 仍为 `HOLD/NOT_RUN`。
