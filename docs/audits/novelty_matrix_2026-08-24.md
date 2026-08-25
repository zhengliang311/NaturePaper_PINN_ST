# 新颖性矩阵（冻结快照：2026-08-24）

本文件是 P0 审计快照，不替代同行评审。任何“首次/首创”措辞须在投稿前重新检索。

| 拟议贡献 | 最近直接先例 | 碰撞程度 | v2.2 处理 |
|---|---|---:|---|
| 城市拥堵传播/恢复 | [A simple contagion process describes spreading of traffic jams in urban networks](https://www.nature.com/articles/s41467-020-15353-2) | 高 | 不声称首次把拥堵作为传播过程 |
| 早期传播预测重拥堵 | [Spatiotemporal dynamics of traffic bottlenecks yields an early signal of heavy congestions](https://www.nature.com/articles/s41467-023-43591-7) | 高 | 必须在局部供给冲击、在线时钟和独立端点上给出增量 |
| weak PINN 逼近熵解 | [wPINNs, SIAM Journal on Numerical Analysis 2024](https://epubs.siam.org/doi/10.1137/22M1522504) | 高 | 作为强基线，不作为首创 |
| 控制体 weak + entropy + L1 理论 | [Weak and entropy PINNs, 2026](https://arxiv.org/abs/2603.24819) | 极高 | 不主张一般标量守恒律方法首创 |
| 高效 weak-entropy PINN | [Efficient Weak-Entropy PINN, 2026-08-11](https://arxiv.org/abs/2608.10389) | 极高 | 纳入同期强基线和复现 |
| 面向 LWR/ARZ 的图神经算子 | [HypNO, 2026](https://arxiv.org/abs/2607.20541) | 极高 | CEG-PINN-O 必须证明路网节点/事件/OOD 的额外贡献 |
| 结构保持图神经守恒求解器 | [A Structure-Preserving Graph Neural Solver, 2026](https://arxiv.org/abs/2604.15617) | 高 | 比较共享界面通量、滚动稳定和成本 |
| 可微 LTM + 节点 + 路径选择 | [End-to-end differentiable network traffic simulation, 2026](https://arxiv.org/abs/2604.11380) | 极高 | 作为控制梯度与反演强基线 |
| 稀疏交通状态物理信息重构 | [Physics-informed deep learning for traffic state estimation, 2023](https://doi.org/10.1016/j.inffus.2023.101971) | 高 | 聚焦“状态+事件+恢复后验”，而非普通状态 MAE |
| 稀疏观测交通神经算子 | [Physics-informed DeepONet for TSE, 2025](https://arxiv.org/abs/2508.12593) | 高 | 强制同信息、同预算、OOD 与成本比较 |

## 暂定可辩护的新颖性窗口

1. 对**突发局部供给损失**而非一般日常拥堵，建立事前冻结、有限幅度、尺度稳健的放大—反馈可生存联合边界；
2. 在事故不连续通量、路口 Riemann solver、信号切换和行为改道下给出理论适用域与反例；
3. 用独立运营端点、多城市锁定预测、经验/物理算子和现实扰动三角验证；
4. 证明稀疏异构观测下的状态—事件—恢复联合后验相对最强物理同化有实质增量；
5. 在等安全、等动作、等预算条件下，通过可识别设计检验靶向传播模式是否降低直接运营风险。

任何一项都必须由结果支持；组合新颖性不能用模块数量替代。
