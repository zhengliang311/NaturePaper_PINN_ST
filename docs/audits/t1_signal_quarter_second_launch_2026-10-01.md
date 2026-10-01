# 四分之一秒信号化参考：新隔离运行已启动

源码 `b23d15c006add8968b46b6e3bb496c29912c7917` 已固定新设计、实现及独立读出，10 项本地零交通静态测试通过。首次本地源码打包因受限 Git 子进程 `Win32 error 5` 失败，29 byte 产物保留；经项目范围自动审查，在新打包目录成功生成 9,008,303 byte 源码包，未启动或重试任何交通实验。

GPU2 新暂存/源码为 `/home/erzhu419/NaturePaper_PINN_ST_runs/t1_quarter_b23d15c_stage/source`，新运行目录为 `/home/erzhu419/NaturePaper_PINN_ST_runs/t1_quarter_b23d15c_r1`。预运行实际读回 `admitted_for_this_t1_attempt=true`、`runtime_mismatch={}`、`dirty=false`，本次 CPU 23 / 单线程 Python 3.11.15、NumPy 2.4.4 与期望环境一致；不是旧完成记录。

2026-10-01T00:02:50.149034Z（北京时间 08:02:50）实际启动，run ID `t1-signal-ac74259962be43c4923e10d0cbf0ca37`，allocation `pinned-cpu-411c56ac2ec64341bf758a630855199e`。启动读回中父进程 **2909639**、交通子进程 **2909645** 在 CPU 23，子进程运行中。仅保存 [两个小记录](../../artifacts/remote_evidence/t1_quarter_b23d15c_gpu2_r1/)。

执行预定 `dt=0.25 s` 六组开发实验，最多 129,600 求解步和 25,920,000 CTM 单元更新；输入、相位和原流率容差不改。原半秒证据仅读作固定比较，不重新演化、不重算其已判定首受限定义或附加账本标记。原 1 s / 半秒及只读先导判读保持。

目前是 **已启动、尚未完成**，不能把环境匹配写成物理验证。完成后先读取同 allocation 实际退出、父子/前后环境和小型摘要；仅使用本次固定源码的独立分析器服务器重算新证据，输出新的 `independent-readout.json`，不得覆盖已有读出。正常运行不重复轮询，失败保留，不科学重跑补过；只拉日志/JSON，NPZ 留服务器。

本轮仍属于 v2.2 / SOP §0、§6、§9 的有界参考开发，没有扩网、正式 GP2 或 PINN 效果主张。正式 R+ 阴性、RW 未启用、T2 HOLD、不合格城市停止事件臂不变；真实事件联结缺口另记于同日 USDOT 字段审计，NDW 由另一跟进处理。
