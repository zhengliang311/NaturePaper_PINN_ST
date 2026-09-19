# SUMO 微观物理修复与黄灯后服务重标定设计

日期：2026-09-20
状态：`DEVELOPMENT_ONLY_PRE_RESULT / SERVER_ONLY`

## 研究问题

既有无事件服务余量诊断虽得到可重复的 K0，但原始 SUMO stderr 显示 C 处漏绿相位、红灯急停、
急制动以及 RETURN_IN 合流急制动。因此，原结果不能作为微观道路交通物理证据。本设计只修复
这两个已到达的失效：A 改为等可见距离的 zipper 合流，C 增加结果无关的黄灯换相；需求、车辆、
回流 roster、边长、无内部连接、仿真步长、分析窗与 K 分类均保持不变。

## 预冻结修复

C 的 linkIndex 顺序仍为 RETURN、PRIMARY，静态程序显式包含 `GG → Gy → Gr`，RETURN 始终为绿。
在水平坡度下采用 `y=t+v/(2a)`，其中反应时间 1 s、速度 5 m/s、设计减速度 3 m/s²，得到
1.833 s；向上对齐 0.2 s 仿真步长后冻结为 2.0 s。对任一 `g>0`，PRIMARY 在 `[0,g)` 为绿、
`[g,g+2)` 为黄，其后为红；`g=0` 整周期严格为红。A 为 zipper，SOURCE 与 RETURN_IN 两条
汇入 UPSTREAM lane 0 的连接均使用 50 m visibility。netconvert 必须以
`--no-internal-links true` 编译，并在交通运行前核对 A 类型、两条连接的 `Z` 状态和可见距离。

## 三段执行

第一段是 `phi=0.5`、`g=1.0 s` 的 200 s 技术见证，共 1,000 步。它必须实际记录 SOURCE 与
RETURN_IN 入边、两入口车辆同时进入 A 前 50 m 的步数，并对 `GG/Gy/Gr` 三态均完成命令和
回读。任一碰撞、teleport、账本残差、信号回读错误、道路交通物理 warning、未知 warning、
Error 或 Fatal 都在进入重标定前停止。

第二段重新测量 21 个 `g=0.2,0.4,...,4.2 s` 的黄灯后饱和服务点。每点包含 100 s 红灯暖机和
120 个 10 s 观测周期，共 6,500 步；旧 51 点观测不进入任何选择。`g=0` 只是解析严格零服务
锚点，不计作实测。对目标 0.625 与 1.25 veh/cycle，LOWER 取观测服务不大于目标的最大值，
并在同服务平台取最大 g；UPPER 取严格大于目标的最小值，并在平台取最小 g。缺失严格包络即停。

第三段按 `phi=0 LOWER`、`phi=0 UPPER`、`phi=0.5 LOWER`、`phi=0.5 UPPER` 顺序运行四个
1,200 s 无事件条件，各 6,000 步。无 warning 的非 K0 是科学结果，仍完成其余条件；技术失效或
任一道路交通物理/未知 warning 立即停止。最终区分两侧 K0 稳健、仅 LOWER 非 K0 的服务余量
敏感、UPPER 仍非 K0、以及非单调响应。四臂均只用于无事件根因判断，不授权事件臂。

## 证据与预算边界

`traffic-errors.log` 在任何 SUMO 进程前创建；wrapper 在 exec 前以 append 方式连接原始 stderr，
每个子运行结束后先分类再决定是否启动下一运行。环境或 XML validation 提示单列保留；其余未知
warning 按道路交通物理 warning 处理。永久输出仅为小型 run log、compact JSON summary 与 error
log，不生成轨迹 CSV 或 checkpoint。

最大预算严格为 `1×1,000 + 21×6,500 + 4×6,000 = 161,500` 个 SUMO 步、26 次运行；早停只
报告实际消耗，机器和条件不作为统计重复。本地 12 项测试只覆盖公式、XML、选择、预算、状态分支、
ack 顺序和 mock 编排，并封锁 SUMO、TraCI 与 netconvert。服务器结果无论为何均不直接授权
CTM--SUMO 事件传播迁移、韧性或控制收益、现实城市推广、PINN 性能或投稿成熟度。
