# 不同机器配置对结果的影响与机器绑定 v0.5 successor 设计审查

> **用途限制：仅供内部复现审计，不可投稿，不得作为论文正文或补充材料。**
> 审查日期：2026-08-30
> 当前状态：`DESIGN_ONLY / NOT_RUN / NON_AUTHORIZING`
> 本文件不授权 SUMO/TraCI 交通仿真、PINN 训练、远程科学任务、统计推断或跨机器结果汇总。

## 1. 直接回答

**会影响。** 不同 CPU、GPU、操作系统、编译器、SUMO/Python/科学计算库、
数值精度和并行调度配置，既可能只改变运行时间，也可能改变 SUMO 微观交通轨迹、
PINN 优化路径、预测值末位、统计量以及临界阈值附近的最终判定。

“硬件型号相同”“软件版本号相同”或“由同一个主机别名访问”均不足以证明两个环境
可互换。正式证据必须绑定具体物理实例、具体资源分配、精确运行时字节、科学输入、
命令、随机过程、数值策略和输出身份。

当前项目对这一风险的总体原则是正确的：机器和随机种子是测量条件，不是新的城市
交通科学重复；环境不同的结果可用于稳健性或敏感性分析，但不得直接增加科学样本量，
也不得朴素合并。

## 2. 必须区分的三个问题

| 问题 | 本项目中的含义 | 允许的结论 |
|---|---|---|
| 可比较性 | 候选方法与对照是否具有相同科学输入、固定工作量和受控计算环境，或差异是否被预先声明为唯一对比轴 | 只有配对条件和环境差异被完整绑定后，才能计算方法差异或环境交互 |
| 可复现性 | 相同物理/运行时条件下，精确输入、命令和随机过程的重复执行是否达到预先规定的一致性界限 | 可报告同机重复、跨机稳健性或不稳定性；不能因 nominal 配置相同便宣称逐位一致 |
| 科学效应 | 城市道路交通网络、极端事件与交通信号控制方法对交通系统韧性指标的影响 | 计算机器不能成为隐性处理因素；机器差异不能冒充交通信控方法效应 |

计算环境敏感性本身是工程稳健性问题。只有在预先设计的
`method × compute environment` 分析中，它才可作为可解释的环境交互；它不是道路交通
网络中的干预效应，也不是额外城市、路网、事件或交通需求重复。

## 3. 各配置因素怎样影响结果

### 3.1 SUMO 城市交通仿真

| 因素 | 可能影响 | 审计要求 |
|---|---|---|
| SUMO/TraCI 精确构建与依赖库 | 车辆更新、路由、碰撞、插入、信号时序和浮点计算语义 | 绑定版本完整输出、二进制 hash、TraCI/sumolib tree 和动态库身份 |
| 操作系统、编译器、C/C++ runtime、libm | 浮点求值、事件排序及跨平台特殊路径 | 名义相同版本不能替代精确 build/runtime 证据 |
| `--seed`、`--random` 与加载状态 | 改变仿真随机过程；加载的状态可能带入未由启动 seed 表示的 RNG 状态 | 精确 seed 域、拒绝 time-randomized 启动和 baseline fresh-process 中的 `--load-state`，并要求配置解析或启动后回读 |
| simulation/rerouting threads 与 RNG streams | 并行事件排序、归约顺序、rerouting 非确定性 | 主分析固定单仿真线程、禁用并行 rerouting、固定 RNG stream 数；逐项读回 |
| 随机路径权重和动态随机化 | 路径选择与拥堵传播轨迹改变 | 固定 `weights.random-factor=1`、dynamic=false，并验证最终生效值 |
| 输入文件顺序和精确字节 | 车辆、route、vType、信号与事件加载语义改变 | 绑定 road network、demand、route、event、signal 和配置文件原始字节 |

在精确 SUMO 构建、输入、argv、配置和随机状态全部相同时，应以预注册界限检验结果
一致性。跨操作系统、构建、库或并行策略时，即使输入 seed 相同，微观车辆轨迹、队列
回溢、拥堵级联、恢复时间和有限时域系统时间指标仍可能分叉。

### 3.2 PINN 训练与预测

PINN 对机器异质性最敏感。相同 seed 不保证跨 CPU/GPU、跨驱动或跨软件版本产生相同
优化轨迹。主要影响源包括：

- CPU/GPU 型号、微码、GPU UUID、VBIOS、驱动、CUDA 和 cuDNN；
- float32/float64、TF32、AMP、确定性算法和 cuDNN benchmark；
- PyTorch compile 模式、kernel 选择和非确定性算子；
- BLAS、OpenMP、线程池、DataLoader worker 和并行归约顺序；
- 显存限制导致的 batch、梯度累积、checkpoint 或 fallback 变化；
- Python、NumPy、PyTorch 的多个 RNG，以及隐式 `numpy.random.Generator`；
- checkpoint、源代码、输入张量、归一化和预测输出的实际消费身份。

这些差异可改变损失下降路径、收敛点、预测分布和最终交通状态/供给损失/恢复量估计。
因此，正式比较必须固定严格数值策略，并由运行时 readback 证明策略实际作用于目标
workload。跨机器训练结果应保留为环境分层，不得平均成更多科学重复。

### 3.3 Python、NumPy、SciPy 与统计推断

统计后处理通常比 PINN 训练稳定，但仍可能受到 Python patch、NumPy/SciPy、BLAS、
libm、CPU 指令集和线程归约的末位浮点差异影响。大多数情况下这些差异不会改变结论；
但当置信区间、非劣界、等效界或显著性结果靠近阈值时，末位漂移可能改变最终判定。

最终推断必须使用一个冻结的分析环境，绑定 Python/NumPy/SciPy/BLAS、分析源码、输入
和输出字节。独立环境复算只用于 decision-stability 检查，不得平均估计量、置信区间或
p 值。

### 3.4 资源分配与性能

CPU set、NUMA/memory node、GPU UUID、显存、cgroup 限制、调度共租、频率、功耗、温度
和后台负载可能改变运行时间、OOM 风险及动态算法路径。固定工作量科学结果与 wall-clock
性能必须分开：

- 科学输出可在绑定的固定工作量下进行配对或敏感性比较；
- 未冻结 governor/turbo/clock/power/thermal/co-tenancy 时，不得作跨机器运行时间优越性
  主张；
- 更快的机器不能自动获得更多优化步、更多调参机会或不同失败重试策略。

## 4. HPC 节点、GPU 和 alias 的身份规则

1. **每个 HPC 计算节点是独立物理实例。** 相同 CPU 型号、同一集群分区或同一个运行时
   镜像不能将多个节点注册为一个节点池身份。
2. 调度每迁移到另一个计算节点，必须生成新的物理实例绑定和新的角色配对记录。
3. 多 GPU 节点上的每张被选 GPU 必须由稳定的 GPU UUID/硬件承诺独立标识。没有冻结
   分布式训练合同前，只允许把多张卡作为相互独立的单卡任务资源，不能擅自启用 DDP。
4. 登录节点、跳转角色、账号、hostname、主机别名和硬件型号均不能单独证明计算实例
   身份。
5. alias 只能存在于非权威 deployment map 中，用于 preflight 和调度解析。它不得进入
   科学证据，不得决定物理身份，也不得把多个节点解析成一个 role。
6. alias 未配置、映射歧义、解析到节点池或解析到登录节点时，必须在任何任务启动前
   返回 `NOT_RUN`。

本文件故意不记录任何访问地址、用户名、口令或其他连接凭据。

## 5. 允许和禁止的跨机器使用方式

### 允许

- 在不同、已注册机器上并行运行不同的、预先登记的独立设计单元；
- 在同一绑定环境/同一 allocation 内完成候选—对照配对；
- 将不同机器结果作为明确标注的计算环境稳健性或敏感性层；
- 预注册环境交互、等效界与异质性判定后，检验方法效应是否对环境稳定；
- 在没有科学执行权限时运行纯本地合同测试和不推进交通仿真的合成 canary。

### 禁止

- 把机器、GPU、算法 seed 或重复启动当作新的道路交通科学样本；
- 在候选与对照之间改变机器、SUMO build、随机过程、线程策略或固定工作量；
- 将不同机器上的估计量、运行次数或 p 值朴素合并；
- 用硬件型号、alias 或环境变量字符串替代物理实例和运行时原始字节证据；
- 在资源策略未闭合时比较 wall-clock；
- 因 machine-binding 通过便推断 SUMO、PINN 或科学分析已获准执行。

## 6. v0.5 successor 的职责边界

建议的 v0.5 是对现有 machine-binding v0.4.x 的独立 successor，不原地修改历史合同，
也不把 v0.3 的 formal 状态改写为 true。

- v0.3 继续负责 PRE/workload/POST 原始字节重放、七轴环境身份、资源暴露和数值环境
  记录；
- v0.5 新增外部物理实例身份、信任根、签名发行者、同时间窗分配、launcher 观察、
  完整进程生命周期、调度证明、运行时 registry、事件日志和结果释放绑定；
- v0.5 machine-binding 即使最终为 true，也只说明狭义机器证据完整；SUMO 执行、TraCI
  连接、PINN 训练、统计推断和科学使用授权仍必须保持 false，直至各自独立条件闭合。

### 6.1 计划的全局证据

- 外部 bootstrap 与只读信任根；
- 冻结的 wire-schema registry，递归禁止未知字段；
- 独立 issuer/key-purpose registry；
- 每个物理实例一条记录的 physical-instance registry；
- role-neutral pair spec，结果访问前固定 `REFERENCE`/`TARGET`；
- server runtime 与 portable runtime registry；
- 外部签名、append-only 的 attempt/event journal；
- locked-result identity manifest；
- verifier source manifest。

### 6.2 每角色计划证据

- v0.3 PRE、workload receipt、POST 精确原始字节；
- scientific workload、scientific input 和 canonical argv manifest；
- same-window server-runtime attestation 与 portable host-completion receipt；
- 独立签名的 launcher observation；
- 从 launcher 前到 workload 退出后的完整 process-lifecycle stream；
- scheduler/dedicated-allocation proof，包括节点、CPU set、NUMA、memory 和 GPU 选择；
- v0.3 legacy anchor 与 v0.5 domain commitment 的显式 bridge。

### 6.3 派生对象

计划采用单向无环关系：

```text
exact leaf evidence
        |
        v
core replay report
        |
        v
external release pin
        |
        v
final machine-binding envelope
```

core report 不嵌入自身 hash 或 formal admission；release pin 不反向绑定 final envelope；
final envelope 的 machine-binding 值只能由 verifier 推导，API 不接受调用方提供的
“已通过”布尔值。缺少任一叶证据、信任记录、时间窗或 attempt 状态时均 fail closed。

## 7. v0.5 的最小安全语义

### 7.1 原始字节与 canonical 解析

- 先限长、读取和计算 SHA-256，再解析；
- 拒绝 BOM、CR、重复 JSON key、float、NaN/Infinity、非 NFC、额外换行和未知字段；
- canonical re-encode 必须与输入逐字节相同；
- 不接受预解析对象、调用方提供的 digest、调用方公钥或 `already_passed=true`；
- 文件读取必须防 symlink、非普通文件、读取期间替换和超限 tree。

### 7.2 签名、时间与重放

- 生产签名与现有 `TEST_ONLY` 工件使用不同 domain、状态和 API；
- key purpose 至少区分 registry、实例、allocation、launcher、lifecycle、runtime 和
  release；
- 同机顺序依赖 boot identity 与 monotonic clock；跨机只比较带不确定区间的签名
  UTC/TAI 时间；
- attempt 必须在外部 append-only ledger 中经历不可复用状态转移；重试使用新的
  attempt 和 pair spec；
- ledger 不可达、journal 丢失/fork、process event loss 或时间区间重叠时不得降级。

### 7.3 对比分类

对比必须预先声明并由 verifier 从证据派生，例如：

- 同一物理实例、同一运行时的重复；
- 不同物理实例、相同冻结运行时的跨机稳健性；
- 同机 SUMO build/version 敏感性；
- 同机数值策略敏感性；
- 单一硬件/软件/资源轴对比；
- 多轴差异的探索性诊断。

未满足“除声明轴外其余条件完全相同”的记录不能被解释为单轴因果效应。

## 8. 分阶段落地

### 阶段 A：冻结 successor 设计

- 新建 v0.5 合同和 schema registry；
- 保留所有当前状态为 `NOT_RUN`，所有执行/科学授权为 false；
- 冻结各物理实例、运行时和 role-pair wire semantics；
- 先实现纯本地 negative/positive synthetic tests。

### 阶段 B：实现生产 verifier

- 实现 bounded raw reader、canonical parser、签名和外部 trust bootstrap；
- 接入 v0.3 PRE/workload/POST 新鲜重放，不信任调用方 pair report；
- 实现实例解析、allocation、launcher、lifecycle、runtime、anchor bridge、contrast
  classifier 和 DAG 派生；
- 穷举测试 alias、节点池、跨节点错配、签名/时间/重放、bool/int alias、缺失/附加证据
  等 fail-closed 分支。

### 阶段 C：逐物理实例诊断注册

- 每个 CPU/GPU/HPC 计算节点分别建立实例记录；
- 每个节点单独完成 runtime lock、host-completion 和零科学工作量鉴证；
- 只验证身份、资源和运行时，不运行 SUMO 交通步或 PINN 训练；
- 缺失、歧义或不适用平台继续保留 `NOT_RUN`。

### 阶段 D：同窗口合成 canary

- 在同一 allocation 内生成 PRE → synthetic workload → POST；
- 验证 CPU set、NUMA、GPU UUID、进程树、运行时和时间窗；
- 进行同机重复与跨机 deterministic canary；
- canary 只检验工程证据，不产生道路交通科学结论。

### 阶段 E：狭义 machine-binding 准入

- 仅当完整 leaf evidence、外部 journal、release pin 和 final envelope 均通过时，才可
  推导 machine-binding true；
- 此时 SUMO、TraCI、PINN、统计和科学授权仍为 false；
- 继续关闭 RNG 实际应用、科学输入消费、checkpoint、compile、SUMO 配置/readback、
  统计规则和分析运行时等独立阻断。

### 阶段 F：未来正式科学运行

- 所有独立科学与运行时阻断关闭后，才能在已绑定节点上分发预注册设计单元；
- 候选—对照在同一环境和 allocation 中完成；
- 跨机器只并行不同 cell 或运行预注册环境敏感性；
- 结果按科学单位聚合，机器和 seed 不贡献样本量；
- wall-clock 性能需要单独资源控制协议。

## 9. 当前状态与明确限制

截至本审查日期：

- v0.5 successor 仍是设计建议，production wire schema、trust registry、verifier、事件
  ledger、release pin 和 final envelope 均未实现；
- 没有 HPC 节点完成正式独立实例注册；
- portable runtime、各 host-completion receipt 和 same-window machine receipts 尚未完成
  正式准入；
- SUMO 注册 seed→argv companion 只能验证 argv 启动意图，不能证明 `.sumocfg` 未启用
  `--random`，也没有受信启动后 option readback；
- PINN 严格数值策略仍不能替代正式训练 workload、RNG application、checkpoint、compile
  和预测输出绑定；
- 最终统计分析环境与确认性阈值仍需独立冻结；
- 当前没有跨机器正式科学结果可汇总，也没有 wall-clock 可比性。

因此当前允许的是本地合同开发、只读环境清点和明确标注的合成诊断；不允许远程科学
workload、SUMO 交通仿真、PINN 训练、正式统计推断、跨机器 pooling 或论文科学主张。

## 10. fail-closed 决策表

| 条件 | 当前/未来动作 |
|---|---|
| alias 未配置、歧义或指向节点池 | `NOT_RUN`，不得连接或提交任务 |
| 调度节点与冻结物理实例不同 | 拒绝该 attempt；新节点需要新 pair spec |
| runtime、PRE/workload/POST 或 allocation receipt 缺失 | machine-binding false |
| SUMO argv 合规但配置/readback 缺失 | 仅 `ARGV_INTENT_ONLY`，执行授权 false |
| PINN 数值字段合规但 workload/RNG/checkpoint 未绑定 | 仅数值策略诊断，训练授权 false |
| machine-binding envelope 通过 | 仅机器证据完整；全部科学执行授权继续 false |
| 环境不同但无预注册 environment contrast | 分层保留，不汇总、不解释为单轴效应 |
| wall-clock 资源策略未闭合 | 不作性能比较 |

## 11. 现有依据

本审查综合下列不可投稿复现材料：

- `docs/reproducibility/t2_machine_binding_admission_v0.4.md`；
- `configs/environments/t2_machine_binding_admission_contract_v0.4.json`；
- `docs/reproducibility/compute_environment_and_cross_machine_sensitivity_v0.1.md`；
- `docs/reproducibility/urban_traffic_resilience_machine_estimand_v0.1.md`；
- `docs/reproducibility/paired_cluster_inference_v0.1.md`；
- `docs/audits/compute_environment_diagnostic_inventory_2026-08-29.md`；
- `docs/audits/machine_access_and_dispatch_recheck_2026-08-29.md`；
- `docs/reproducibility/t2_baseline_registered_seed_argv_binding_v0.1.md`；
- `scripts/remote/verify_compute_environment_v03.py`。

## 12. 投稿叙事隔离

本文件中的版本、准入状态、锁、指纹、门槛、内部 pipeline、签名记录、release pin、
alias preflight 和审批式术语仅属于复现审计。它们不得进入 Nature 主文、Methods 或
Supplementary Information 的科技叙事。投稿材料只应使用城市道路交通网络、交通信号
控制、极端事件下交通系统韧性、交通仿真、物理约束学习、统计设计和计算可复现性等
学科表达，并仅陈述实际完成且具有证据支持的实验与结论。
