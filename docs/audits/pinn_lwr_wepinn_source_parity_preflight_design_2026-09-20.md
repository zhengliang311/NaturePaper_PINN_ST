# 三角 LWR 的 WE-PINN 来源一致性服务器预检设计

日期：2026-09-20  
状态：`IMPLEMENTED / NOT_DEPLOYED / NOT_EXECUTED`

预检只接受 Linux 服务器上的显式执行确认。它在读取配置、创建输出目录或导入 PyTorch 与
WE-PINNs 之前拒绝其他执行环境。`--upstream-root` 必须是实际 Git checkout 的顶层目录；其
`HEAD` 必须为固定官方提交 `f68c6f3a13465cd29e0b045e61e178e01ae62ec8`，且 tracked
worktree 不得有修改。网络、准随机控制体、边界点、Gauss--Legendre 求积、弱形式与强形式
损失、运行归一化和增广拉格朗日对象均直接从该 checkout 导入，并核对模块文件来源。

本项目代码只提供同质三角 LWR 问题对象及一次更新的编排。对象包含三角基本图、其分支导数、
Kružkov 熵通量、分段常数初值、WE-PINN 的 sigmoid expert 与 hard initial condition、两种网络
共同的最终密度截断、零法向导数边界、outflow 有限体积边界、精确 demand--supply Godunov
通量和最大特征波速。固定使用 `LWR-SF-A01` 做技术预检。

WE-PINN 和标准 PINN 各执行恰好一个 Adam 更新，不执行验证、有限体积演化或 L-BFGS，也不保存
模型和场轨迹。网络点评估上限分别为 121,920 和 4,520；运行时用模型 forward hook 记录实际
点评估与密度范围，不增加额外前向调用。只有损失、梯度和更新后参数均有限，至少一个参数发生
更新，所有观测密度位于 `[0,1]`，实际点评估严格等于合同值，才可返回
`SOURCE_PARITY_PREFLIGHT_PASSED`。该状态不授权六场景开发训练、GP1 判断、城市级 PINN 或论文
结论。输出限定为 `run.log` 和 `run-summary.json`。
