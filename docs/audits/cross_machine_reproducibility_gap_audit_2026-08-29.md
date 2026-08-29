# 跨机器结果可复现性与当前缺口审计（2026-08-29）

> 内部复现档案，不是论文正文或电子补充材料。本文不包含服务器地址、账号、
> 凭据或私有物理节点标识。

## 审计结论

不同计算机配置可能改变本研究的数值结果，影响程度依次取决于工作负载：PINN
训练最敏感，SUMO 在二进制、输入、命令和随机过程未完全一致时也可能分叉，统计
推断通常只受末位浮点与临界阈值影响，但临界判定仍不能忽略。当前仓库已正确保持
全链 fail-closed，也明确禁止把机器或随机种子当作独立科学样本；然而，逐物理节点
的生产级身份、执行与数值策略证据尚未实现。因此，目前不能启动正式跨机科学运行，
不能把不同机器的输出朴素汇总，也不能声称硬件无关性。

## 可能改变结果的机制

| 工作负载 | 主要配置因素 | 允许的解释 |
|---|---|---|
| SUMO 城市道路交通仿真 | SUMO/TraCI 精确构建、路由与车辆随机数、`--seed`/`--random`、线程、输入字节、浮点与事件排序 | 只有精确运行时、输入、命令和随机过程均绑定后，才能检验同机复现；跨机构建或随机过程差异必须作为计算环境差异保留 |
| PINN/混合模型 | GPU 型号与驱动、CUDA/cuDNN、确定性内核、归约顺序、AMP/TF32、默认 dtype、线程、编译图、checkpoint 和 RNG 应用 | 即使源代码和名义种子相同，优化轨迹也可能不同；跨机结果只能进入预先规定的敏感性分析 |
| 统计分析 | Python、NumPy、SciPy/BLAS、线程与归约顺序、随机化/重采样实现 | 通常影响较小，但靠近最小重要效应、非劣界或风险上界时必须报告数值稳定性并按预设容差 fail-closed |

## 阻断级缺口

1. `docs/reproducibility/t2_machine_binding_admission_v0.4.md` 和
   `configs/environments/t2_machine_binding_admission_contract_v0.4.json`
   当前仍是规格，不具备生产 verifier、冻结的 schema/issuer/physical-instance
   registries 或逐角色完成凭证。现有 GPU 诊断记录不能替代这些证据，CPU 角色及
   超算各物理节点也尚未完成适用角色映射。最小闭合路径是实现 verifier，并为每个
   物理节点和 allocation 绑定 PRE—workload—POST、cpuset/NUMA、选定 GPU、
   scheduler、launcher、完整进程链和 portable-runtime 完成凭证。
2. `scripts/remote/verify_compute_environment_v03.py` 当前验证数值策略记录的结构与
   类型，却不强制本研究预期的严格工作负载值，例如确定性算法启用、
   `warn_only=false`、`cudnn_benchmark=false`、AMP/TF32 关闭、float64 策略及
   规定线程数。严格值必须成为可执行 contract，并配置正例、逐字段负例和实际
   workload readback，而不能只靠清单存在。
3. `configs/environments/compute_environment_identity_contract_v0.3.json` 仍将
   checkpoint replay、RNG seed 应用、科学输入消费、PyTorch compile 路径、
   workload 执行与可信 scheduler allocation 列为未实现 hard blockers。这些缺口
   在任何科学工作负载开始前都必须保持授权为 false。

## 高优先级缺口

1. `src/cascade_pinn/sumo/runtime_options.py` 的冻结主运行参数尚未显式绑定 SUMO
   `--seed`、禁止 `--random` 以及线程随机过程策略；baseline replay 中多类 seed
   字段也尚未与中央 seed registry 的命名域形成单一可重放映射。
2. portable runtime 候选尚未 staged/probed/admitted；其静态检查尚未逐 wheel
   重放带 environment marker 的 `Requires-Dist` 语义。
3. 最终统计推断尚无独立冻结的 Python/NumPy/SciPy/BLAS 分析运行时、命令与输出
   receipt。TOST 等价/非劣界、最小母事件簇数及临界数值容差仍待结果前确定。
4. PINN scientific-workload adapter 尚未把输入、seed、dtype、compile 状态、
   checkpoint、原始预测和结束状态连成一个可重放证据对象。
5. CPU1/CPU2 若使用 Windows，不能直接复用当前 Linux lock；它们需要独立的
   Windows runtime 与 processor-group aware 采集证据，或可验证的 Linux
   虚拟化边界。超算 node001--node006 必须逐物理节点建立角色，node007 每个
   GPU UUID 必须独立绑定；在分布式训练合同实现前，只能运行独立单卡 job，不能
   把四卡 DDP 当作已受控的正式工作负载。

## 并行计算的当前规则

- 只在正式角色、运行时、数值策略和 allocation 证据闭合后，把预先注册且相互
  独立的城市道路交通科学单元并行分配到服务器。
- 每个科学单元内的候选方法和比较器必须在同一计算环境、相同固定工作预算与相同
  输入/seed roster 下成对执行；不能把候选放到更快 GPU、比较器放到 CPU 后直接比较。
- 跨机器重复是计算环境敏感性证据，不增加城市、母事件簇、走廊或区域的科学样本量。
- 在证明所声明的单轴对比或运行时等价性之前，各机器结果分层保存；不得先合并再
  检验差异。任何机器替换都产生新的物理实例记录与对比规格。
- 同机重复性 canary、跨机配对对比、绝对方法漂移、方法差异的跨机漂移及临界阈值
  翻转应分别报告。若主要结论随可接受环境改变，只能报告环境敏感性并撤回硬件不变
  主张。
- 没有 governor、turbo、功耗、温度、ECC/MIG、PCIe 与 co-tenancy 证据时，
  可以评估固定工作量的科学输出，但不得作跨机器 wall-clock 性能优越性主张。

## 建议闭合顺序

1. 先把严格数值策略和 SUMO seed/线程策略变成可执行 contract，并用负例测试证明
   任一漂移会拒绝运行。
2. 实现 PINN 工作负载、checkpoint、RNG 和科学输入消费绑定；同时冻结统计分析
   runtime 与输出 receipt。
3. 完成 portable runtime 的 typed `Requires-Dist` replay 和逐主机 completion。
4. 实现 machine-binding production verifier，再逐节点建立角色与 allocation 证据。
5. 仅在上述步骤与科学方案本身均闭合后，先运行小型同机/跨机 canary；通过后才
   扩展至多服务器并行城市交通实验。

本审计不授权 SUMO 交通时间步、TraCI 控制连接、PINN 训练、确认性推断或结果解锁。
