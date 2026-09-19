# SUMO 无事件服务余量诊断结果

日期：2026-09-20
源修订：`19c01e32d10fb29ab1fe133b2ed8df57d8867477`

## 正式运行

GPU2 使用 Python 3.11.15、SUMO 1.25.0 和 netconvert 1.25.0 完成两个冻结无事件条件。`PHI000_D030_NO_EVENT` 使用 4.2 s PRIMARY 绿灯，`PHI050_D030_NO_EVENT` 使用 1.0 s PRIMARY 绿灯；两者的事前窗和分析窗均为 K0，且没有持续源端待插入队列。碰撞数、teleport 数、信号回读失配数和车辆账本残差均为零。

实际预算为 2 次运行和 12,000 个 SUMO 步，与计划完全一致。首轮程序状态为 `ZERO_MARGIN_BASELINE_FAILURE_MECHANISM_SUPPORTED`，说明在这个固定微观网络中，逐周期可实现的服务余量消除了先前零余量脉冲基线中的持续接收约束。该结果从未授权 CTM--SUMO 传播迁移。

## 日志恢复与物理有效性

首轮 stderr 没有持久化。随后以同一源、配置、二进制和执行环境进行一次仅用于恢复日志的技术重放，不计作科学重复。两轮 `run.log` 完全相同；去除运行时长和二进制路径后，所有科学摘要字段完全一致。

恢复的 80 行 stderr 全部得到分类：

- `DOWNSTREAM` 有 36 次 emergency braking 和 36 次红灯 emergency stop，其中各 18 次位于 600--1,200 s 分析窗；
- `RETURN_IN` 有 4 次 emergency braking，其中 3 次位于分析窗；
- 两次 missing-green-phase 警告均指向信号 `C` 的 link index 1，即所有计划路线实际使用的 `DOWNSTREAM -> PRIMARY_EXIT` 连接；
- 两次 `SUMO_HOME` XML 验证提示不改变道路交通状态，但也被保留。

按技术重放前已声明的判断规则，两个 K0 条件均记为 `MICROSCOPIC_VALIDITY_UNRESOLVED`。K0 分类可重复，但当前急制动、红灯急停和漏绿连接使其不能成为论文级微观物理证据。

代码与时序复核把三个警告定位到可达的建模原因。静态 `baseline` 程序只含 `Gr`，因此实际使用的 PRIMARY 连接从未在静态程序出现绿灯；运行时又从 `GG` 直接切换为 `Gr`，没有黄灯。`phi=0` 的报警车辆每 40 s 到达一次，恰好落在 4.2 s 绿灯终点，并由同一车辆同时触发急制动和红灯急停。回流入口四次报警均对应 A 节点的同时到达冲突；A 当前是普通 `priority`，不满足冻结配置要求的两输入等优先合流语义。

## 决定

- 保留“零服务余量是先前 K1 的候选机制”作为内部诊断解释，不升级为已验证的交通机理结论。
- `ctm_transfer_authorized=false`；不得启动事件臂，不得据此声称传播分类、控制收益、韧性提升、现实城市推广或投稿成熟度。
- 下一步只允许把 C 改为含 2.0 s 黄灯的 `GG -> Gy -> Gr` 物理过渡，并把 A 改为两入口相同可见距离的 zipper 合流；边长、需求、车辆 roster、车辆参数和分类判据保持不变。因为黄灯会改变实际放行，旧 51 点无黄灯容量台阶不得复用，必须先在修复网络上重新做饱和服务标定。新的运行必须为每个子运行预先持久化 SUMO stderr，任何道路交通物理警告均停止后续阶段。

小型证据位于 `artifacts/remote_evidence/sumo_margin_19c01e3_gpu2/`。没有从服务器拉取轨迹、CSV 或 checkpoint。
