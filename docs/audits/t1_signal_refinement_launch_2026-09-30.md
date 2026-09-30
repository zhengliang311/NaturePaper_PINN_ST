# 半秒信号化参考诊断：实际启动

GPU2 连接恢复后的只读核对确认暂存目录为空、预定运行目录不存在；原上传未留下半文件。固定提交 `393e4d32d7d421d1ebe9d16ea2013151d4db5649` 的源码包随后完整上传并在原暂存目录建立干净克隆。

2026-09-30T08:33:50.439410Z，本次入口在 `/home/erzhu419/NaturePaper_PINN_ST_runs/t1_refinement_393e4d3_r1` 实际启动，父进程 2436432，run ID `t1-signal-c2ba2ed986b04c478da3615d9d6d2110`。`preflight.json` 记载 `admitted_for_this_t1_attempt=true`、`runtime_mismatch={}` 和 `dirty=false`；CPU 23、单线程、Python 3.11.15、NumPy 2.4.4 与已登记环境匹配。这是本次读回，不复用旧完成记录。

按已登记半秒六组设计执行：LTM、25 m CTM、12.5 m CTM，各含无事件与供给损失恢复两臂；交通演化只在服务器，原输入和结果不改。完成以实际子进程退出、同一 allocation 的完成记录和独立核算为准，不能把启动或环境匹配写成实验已验证。仅小拉取日志与摘要。正式 R+ 阴性不变，RW 未启用，T2 HOLD。
