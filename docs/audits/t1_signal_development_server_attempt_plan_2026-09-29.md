# T1 信号参考六格：服务器开发运行前瞻记录

当前状态：原六格已于 2026-09-30 完成，结果及后续精度诊断见 [结果记录](t1_signal_reference_six_cell_result_2026-09-30.md)。下文保留历次运行前判断；不追认旧城市运行，不改变 T2 正式 `HOLD`。

科学输入固定在提交 `bb5cb41ee09c141aa2a73cf637492c696000ee32` 的 `scripts/run_t1_physical_signal_merge_diverge_ltm_ctm_v01.py`、其基础 runner、`src/cascade_pinn/physics/`、由基础 runner 直接加载的 `src/cascade_pinn/reference/independent_merge_diverge_ltm.py` 和两份 `configs/physics/t1_physical_*merge_diverge_ltm_ctm_v0.1.json`。若执行记录器另成后续提交，实际部署提交必须干净、完整记录，且上述科学文件与 `bb5cb41` 相同。六格是无事件/事件 × LTM/50 m CTM/25 m CTM；每格 1 s、5400 s，仅在 Linux 服务器演化交通。

当前缺口是经准入的 **T1 开发专用** 运行时记录，而非 T2/PINN 正式准入。GPU2 曾只读见到可导入的 Python 3.11.15/NumPy 2.4.4，但这既不是当前作业 allocation 的读回，也不是运行时准入。`scripts/remote/read_only_preflight.py` 只给探索性诊断；现有 T1 runner 自报 `run-summary.json` 和 `run.log`，不记录外层实际子进程退出码。因此此时不部署、不运行。

后续一次 GPU2 只读目录核查在 SSH banner 阶段超时；自动审查拒绝重试，未绕行。因此本轮没有确认远端源码目录或交通作业状态；这是传输/权限观察障碍，不是交通结果。

准入后的一次 attempt 只需下列闭环，不复制正式 v0.3 launcher：

1. 在同一服务器 allocation 中，执行前核对干净且完整的部署 commit、上述科学文件及两份不可变配置；给新 attempt 一个唯一 run ID 和仓库外、尚不存在的输出目录。记录配置和环境摘要；合成数据全部来自配置，外部数据记 `NA` 及原因。
2. 用将执行求解器的同一个 Python 解释器读取 Linux/主机、Python 与 NumPy 实际导入版本、调度 ID 和 CPU affinity；与事先批准的 T1-only 开发运行时记录逐项核对。不一致即在任何交通步前停止。此 CPU NumPy 参考作业不要求 SUMO、PyTorch 或 GPU 计算；GPU UUID 和 checkpoint 按 SOP §9.3 记 `NA` 及原因。
3. 外层进程启动原 runner，原样传入固定配置、真实部署 commit 和 `ACK_SERVER_ONLY_T1_PHYSICAL_SIGNAL_V01`；分别捕获 stdout/stderr，等待子进程结束后记录其**实际进程退出码**、UTC、资源和同 allocation 的完成读回。记录所有实际输出的 SHA-256；失败/部分输出照实保留，不据 runner 内部的 `DEVELOPMENT_COMPLETED` 文本推断进程成功。
4. 即使六格开发判据通过，结论也只属于合成 T1 参考物理开发结果，不转为 T2 正式证据或现实交通验证。

外层退出记录可复用 `scripts/run_m_core_host_roster_v01.py` 的 `_process_evidence`：其通用参数支持 T1 命令，保留 stdout/stderr、实际 returncode、UTC 和启动异常；不是运行环境准入工具。已有 `tests/scripts/test_run_m_core_host_roster_v01.py` 覆盖非零退出码 7 的保留，本轮不重复运行该已覆盖情形，也不新增 launcher。

下一动作：先对一台服务器（优先 GPU2）确定并批准窄范围 T1-only Python/NumPy 运行时记录，再用现有记录函数绑定 T1 命令并补同 allocation 环境与完成读回。未完成前，SOP §9.3 的“经准入裸机 runtime-lock 与同 allocation host-completion receipt”尚不成立。

2026-09-30 补充：SOP §0 与用户既有自主推进授权足以选择 T1 开发的窄范围候选环境，无须重新请求研究决策审批；候选为单台 Linux x86-64、CPython 3.11.15、NumPy 2.4.4、float64 与单线程 CPU。它仍须由当前服务器同 allocation 的执行前后读回确认，不能把旧诊断追认为准入。GPU2 重试的自动审查拒绝尚未解除，本轮未连接远端、未运行交通。新增的 `docs/theory/signalized_merge_finite_storage_bounds.md` 推导连续模型的无事件周期流与 1680/1980 s 接收受限存在上界，已独立核算；未改科学配置或数值验收容差。

2026-09-30 后续执行前更新：已核实旧自动审查拒绝针对超时后的重复空连接检查，并非永久访问禁令。本次明确目标的 GPU2 密钥只读检查成功，当前解释器/NumPy 为 3.11.15/2.4.4，Linux x86-64、CPU affinity 0–23；固定候选为 CPU 23 与单线程，运行前须按 `configs/environments/t1_signal_reference_cpu_runtime.json` 在实际 allocation 再读回。原记录缺少独立逐步核算所需的边界流量和密度；开跑前仅补结果观测与子进程环境字段，并增加复用 `_process_evidence` 的小型作业入口，补齐当前环境、真实退出与同 allocation 完成记录。求解器更新、需求、相位、两份科学配置、5400 s 时域、10 s 公共曲线采样和七项信号设计判据均不变；旧 `bb5cb41` 保留，新实际提交须在首个交通步前固定。无信号配置中的时刻/时长判据不移入本设计，1680/1980 s 解析界限仅作连续模型解释。仍不读取 RW、运行城市事件臂或据此形成现实/PINN 主张。
