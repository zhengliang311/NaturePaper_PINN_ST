# T2 固定时制开发试验的零步启动失败

GPU2 源提交 `b41c83a` 的独立试验在首格 `NO_EVENT/OFFSET_0` 的首次 `simulationStep()` 之前停止：`steps=0`、完成格数 0，其他三格未启动。小型 `probe-failure.json`、`run-failure.json` 和 `launcher.log` 保存于 `artifacts/remote_evidence/t2_offset_probe_b41c83a_gpu2_initial_tls_failed/`；远端原目录保持不变。这是技术失败，不是道路交通或信控效果结果。

独立零步 TraCI 复核：仿真时间 0 的四个信号机均运行 `OFFSET_STAGGERED`，但首格预期均为 `OFFSET_0`。源 TLS 输入虽已把所选程序放在最后，`netconvert` 输出却再次把 `OFFSET_STAGGERED` 放在最后。项目已有 `selected_program_compiled_network_bytes()` 可在编译后的网络上仅调整信号程序块顺序；该函数对本次实际 15,449 B 网络的纯字节处理成功。修订后的仿真初态仍须由新运行确认。后续源修订在编译后调用该既有函数，并在新的结果目录重试，不改需求、事件、时点、预算或原失败记录。
