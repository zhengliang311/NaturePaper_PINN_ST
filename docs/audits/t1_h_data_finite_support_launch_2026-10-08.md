# H有限范围诊断：源码已部署，实际运行未观察

固定源码 `08e0f6d7140450b4d5dd4416f306f93c4025bc40`，136702 byte增量上传GPU2新目录 `/home/erzhu419/NaturePaper_PINN_ST_runs/t1_support_08e0f6d_stage/source`；三Linux入口help退出0、源码干净。拟定输出 `/home/erzhu419/NaturePaper_PINN_ST_runs/t1_support_08e0f6d_r1`，原H/data与SMC没有重算。59人工检查只支持新接口，尚非56边际诊断结果。

第一次内联启动包装在Python语法解析阶段报引号错误，尚未进入Popen或输入读取。原因已定位并改为透明编码传输同一包装源；后一SSH报 `Connection closed by 198.18.0.22 port 23035`、本地退出1，未得到实际父退出、准入或完成原件。不能据本地SSH退出断言远程计算失败、成功或确未启动。小型观察保留于 `artifacts/remote_evidence/t1_support_08e0f6d_gpu2_r1/launch-observations.json`；不将技术故障写成交通效应。

当前 `REMOTE_START_OR_COMPLETION_NOT_OBSERVED`。没有新可用连接证据或可靠修复时不空重试；连接确可用后先只读一次stage/parent-exit.json、launch.log及本次输出的小preflight/host-completion/摘要，避免重复启动。若本次已完成先读实际退出和新独立摘要；若已失败保留、不扩预算补过；若确认从未启动，才按同一固定60 s／512 MiB设计执行。正式R+、RW／T2状态不变。

2026-10-09 更新：两次只读确认未启动后，经 GPU1 中转到同一 GPU2 按原固定源码执行一次；实际父/构造/独立退出均 0，完成原件与小拉取已取得。当前状态由 `t1_h_data_finite_support_result_2026-10-09.md` 取代；上面的失败与当时未知状态保留，不再等待或重复启动。
