# 四封闭时长机制先导

更新：本次已实际完成，父/构造/独立退出均 0；结果以 `t1_closure_duration_result_2026-10-11.md` 为准。下文保留派发时的观察，不再据其未知状态重复启动或轮询。

固定源码 `bef2bc2fa591d6529da7d1417dc46f9cc277130e`，科学设计为 `configs/physics/t1_closure_duration_development_design.json`。25 项人工测试通过（0.38 s），三个 Linux 入口 help 退出 0；未用人工测试替代交通证据。

2026-10-11 01:01:18 UTC 已通过本机密钥直连 GPU2，确认解释器与原无事件边界文件可用。准备时的 CRLF 命令问题和 bundle 的 HEAD 引用问题发生在新交通启动前，已按实际格式修正；没有重新生成源码包或改变科学输入。

新源码目录 `/home/erzhu419/NaturePaper_PINN_ST_runs/t1_duration_bef2bc2_stage/source`；新输出 `/home/erzhu419/NaturePaper_PINN_ST_runs/t1_duration_bef2bc2_r1`。派发 watcher **3503883**，远程派发退出 0；这只证明派发，不证明父进程准入、交通构造或独立读出已完成。实际父 start/exit 与 launch.log 位于同 stage。父入口自动依次执行构造及独立读出。

本批仅比较 60/180/300/420 s 封闭、统一立即恢复 C，固定其余条件；CPU23 单线程，每臂 60 s、构造共 240 s、独立共 120 s、各 512 MiB。4 个新连续参考与 4 个细 CTM，旧无事件不重算。小拉取上限 262144 byte；失败、无分界或简单判据足够均按原规则结束，不加时长、网格或预算。

下一次只读本次小摘要、实际父子退出及同 allocation 环境。正常运行不重复轮询；完成后只判本批传播范围和两个预定判据，原局部 P 不构成前置条件。当前未形成新论文结果。
