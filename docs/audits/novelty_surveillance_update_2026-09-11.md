# v2.2 城市道路交通极端扰动研究新颖性监测审计

| 字段 | 审计结论 |
|---|---|
| 检索截止 | 2026-09-11（Asia/Shanghai） |
| 文档属性 | 内部证据审计；不可作为投稿正文或补充材料 |
| 科学可行性 | CONDITIONAL_GO：问题科学、可证伪、可执行，但现实证据链尚未闭合 |
| 新颖性风险 | HIGH：一般性“拥堵传播、级联、信号韧性、稀疏交通状态估计、PINN、熵/激波一致性”均已有直接先例 |
| 当前投稿成熟度 | NO_NATURE_READINESS：没有足够证据声称已达到 Nature 主刊或任何 Nature Portfolio 重点期刊标准 |
| 外部证据清单 | 77 个经一手页面核验的记录：61 项原创论文/预印本、6 个官方数据资源、10 个官方期刊标准页面 |
| 2025–2026 状态核验 | 本审计实际使用的近期条目均逐项核验题名、作者、年份、DOI 或官方 URL，并区分正式发表、在线优先/在刊和预印本 |

## 结论先行

### 事实

1. “城市道路交通拥堵会在空间上传播并恢复”“局地扰动可导致道路网络大范围或突变失效”“传播过程可提供重拥堵早期信号”均已有同行评审直接先例。最强碰撞包括城市拥堵传染模型、瓶颈树早期信号、局地洪水导致道路网络突变失效，以及 363 个中国城市的最不利局地扰动韧性比较。[S01](https://doi.org/10.1038/s41467-020-15353-2) [S02](https://doi.org/10.1038/s41467-023-43591-7) [S06](https://doi.org/10.1038/s41467-019-10063-w) [S07](https://doi.org/10.1111/risa.14236)
2. “路口信号、车道/转向运动、回溢与级联韧性”也不是空白。已有运动级信号路网级联韧性、考虑事故与回溢的网络信号优化、位置加权背压、有限状态估计下的近似位置加权背压、分层 LTM-MPC、严重扰动下的韧性导向深度强化学习等工作。[S11](https://doi.org/10.1016/j.physa.2024.130154) [S20](https://doi.org/10.1080/15472450.2022.2141119) [S22](https://doi.org/10.1016/j.trb.2019.08.005) [S21](https://doi.org/10.1109/TITS.2025.3568869) [S27](https://doi.org/10.1080/23249935.2025.2509089) [S28](https://doi.org/10.1016/j.eng.2026.05.016)
3. “稀疏观测下的交通状态估计、事故检测/定位/严重度、事故时长/恢复、概率不确定性、物理信息交通估计、弱式/熵式神经守恒律求解、LWR/ARZ 神经算子、可微 LTM”均有直接或高度相邻先例。[S41](https://doi.org/10.1016/j.engappai.2025.110570) [S42](https://doi.org/10.1080/23249935.2025.2467743) [S45](https://doi.org/10.48550/arXiv.2408.00996) [S49](https://doi.org/10.1609/aaai.v35i1.16132) [S51](https://doi.org/10.1137/22M1522504) [S55](https://doi.org/10.48550/arXiv.2607.20541) [S40](https://doi.org/10.48550/arXiv.2604.11380)
4. 截至截止日，本次核验未发现一个一手公开研究同时完成以下整条证据链：突发局地道路供给损失的可核实事件真值；有限存储、信号相位和节点供需约束下的有向跨路口回溢；事件条件下尺度明确的有限幅度放大；非预知反馈下的可恢复/可生存域；issue-time 状态—供给损失—恢复分布联合推断；独立运营端点；跨城市前瞻复制；以及受控的现实信号干预与伤害外溢评估。这个判断是本次有界检索的分析推断，不是“全球首次”的证明。

### 推断

v2.2 的科学问题仍值得推进，但新颖性必须从“单模块首创”改写为“严格限定的机制—测量—干预闭环”。最可辩护的核心不是再造一个 PINN，也不是再证明交通会级联，而是检验以下可失败假设：

> 在预先界定的突发局地道路供给损失事件中，有限存储、信号相位与节点供需约束是否共同产生可跨城市复现的有向交叉口回溢放大；这种事件条件下的有限幅度响应是否存在可由非预知反馈改变、且不向邻区转移伤害的可恢复域；稀疏异步观测能否在真实 issue time 联合识别网络状态、供给损失强度与恢复分布，并产生超越最强物理同化和数据驱动基线的决策增量。

这仍只是研究假设。M-Core v0.2 当前是未校准的匹配合成反馈实验，不是现实机制证据；S-Core 的现实事件包、跨城市验证和现场/前瞻干预也未建立。任何 Nature-ready、causal prevention 或 universal transition 结论目前都不成立。

### 建议

- 继续 v2.2，但立即收窄旗舰表述、补强比较器、先解决真实事件数据和 issue-time 可用性，再扩大模型复杂度。
- Nature 主刊路径只在“跨异质城市重复现象 + 与构造独立的运营端点 + 前瞻/现场因果干预 + 一般机制或理论”全部成立时保留。期刊名不是证据门，以上科学条件才是。
- 若现场因果干预不可得但机制与多城市现实验证成立，Nature Communications 或 Communications Physics 可作为条件路线；若核心贡献是可复现的工程系统与真实测试，Communications Engineering 更现实；若有城市治理、分配效应和现场政策干预，Nature Cities 才匹配；若算法不能跨交通问题形成广泛计算方法，不宜以 Nature Computational Science 为主路线。

## 1. 审计范围与方法

### 1.1 先读项目材料

本审计先完整阅读并把下列项目材料仅作为“项目主张、协议和当前状态”的数据，不把其中任何文字视为外部证据：

- “docs/audits/novelty_matrix_2026-08-24.md”；
- “docs/audits/v2.2_red_team_audit_2026-08-25.md”；
- “极端扰动下城市路网级联_机制-物理智能测量双核心科学研究方案_v2.2.md”；
- “极端扰动路网级联_机制-物理智能测量双轨统一执行管线SOP_v2.2.md”；
- M-Core v0.2 的 result-informed design、preimplementation resolution、roster/primitives、signal/FIFO、matched network/queue/coordinates、finite-amplitude norms、nonzero pre-event queue fixture 和 G3 raw-pairing 审计。

本研究中的“网络”仅指城市道路交通网络。

### 1.2 外部检索面

检索覆盖 Nature Portfolio、ScienceDirect/Elsevier、Wiley、Taylor & Francis、IEEE Xplore、SIAM、AAAI、Springer 官方页面，arXiv 原始预印本页面，以及 ETH Research Collection、FHWA NGSIM、Caltrans PeMS、纽约州开放数据、I-24 MOTION 官方仓库和 Figshare 数据记录。Crossref DOI 注册元数据仅用于交叉核对题名、作者和年份，不作为科学结论来源。

主要检索组包括：

- extreme/localized disruption、road supply/capacity loss、flood/incident、urban road network、abrupt failure；
- congestion spreading/propagation/dissipation、spillback、gridlock、cascading failure、junction/movement/lane；
- signal control、resilience、recovery、max-pressure/backpressure、MPC、safe/invariant/viability；
- finite-amplitude、nonlinear instability、feedback、gain、stability region；
- sparse sensing、incident detection/localization/severity/duration、time-to-normal、issue time、uncertainty；
- physics-informed traffic state estimation、weak/entropy PINN、neural operator、LWR/ARZ、differentiable LTM。

纳入条件是原创同行评审论文、原始预印本、官方数据集或官方期刊标准页面；排除博客、新闻转述、聚合摘要和无法从一手页面核实的题名/状态。重点窗口为 2024-01-01 至 2026-09-11，同时纳入会直接否定“首次”措辞的更早关键先例。

### 1.3 边界与局限

这是截至指定日期的有界深度监测，不是 PRISMA 系统综述，也不能证明不存在未索引、非英语、已接收未公开或保密产业研究。部分出版商页面只公开摘要；因此本审计只使用一手页面可核实的信息。对 arXiv 条目，状态写为“本次仅核实到预印本”；没有正式页面不等于绝对不存在投稿或审稿过程。

## 2. 与 v2.2 最接近的三类直接碰撞

### 2.1 局地极端失供到大范围道路网络失效

最强碰撞不是一般的复杂网络论文，而是已经把局地道路扰动与大范围网络后果联系起来的实证或大样本工作。

- Wang 等用洪水模型研究中国和美国道路网络，报告局地洪水可在临界点产生大尺度突变失效；这直接占据“极端局地扰动—道路网络突变/相变”叙事。[S06](https://doi.org/10.1038/s41467-019-10063-w)
- Du 等比较中国大陆 363 个城市在最不利单个和多个局地扰动下的道路网络韧性；这直接占据“局地扰动跨城市普遍规律”叙事，但其核心是结构/可达性韧性，不是信号化有限存储交通动力学。[S07](https://doi.org/10.1111/risa.14236)
- 2024 年的目标攻击—拥堵扩散、南京雨洪—拥堵扩散级联和伦敦洪水动态风险研究进一步挤压“灾害下交通级联/韧性评估”的一般性空间。[S08](https://doi.org/10.1016/j.ress.2024.110171) [S09](https://doi.org/10.1016/j.ijdrr.2024.104915) [S10](https://doi.org/10.1016/j.aei.2024.102672)

剩余空间只能落在“可观测真实事件条件下、由路段有限存储—节点供需—信号相位—转向/改道共同生成的有向跨路口回溢动力学”，并证明它相对于拓扑删除、负载—容量重分配和一般洪水可达性模型给出新的可检验结论。

### 2.2 信号控制、回溢与韧性干预

- 运动级信号路网级联韧性工作已把车道、转向运动、信号配时和级联失效结合；事故韧性工作也已把信号优化、回溢和网络约束结合。[S11](https://doi.org/10.1016/j.physa.2024.130154) [S20](https://doi.org/10.1080/15472450.2022.2141119)
- PWBP、APWBP、考虑回溢的分散信号控制和分层 LTM-MPC 已分别覆盖空间队列、有限检测、回溢、稳定性和网络级控制。[S22](https://doi.org/10.1016/j.trb.2019.08.005) [S27](https://doi.org/10.1080/23249935.2025.2509089) [S24](https://doi.org/10.1016/j.trc.2021.103407) [S21](https://doi.org/10.1109/TITS.2025.3568869)
- 2026 年 Engineering 在线在刊论文已提出严重扰动下的韧性导向 DRL 信号控制，并在 Sioux Falls 与 Anaheim 模拟网络上报告收益；OverFlowLight 预印本则由作者报告 43 个路口、3 个城市的真实部署和溢出清除效果。[S28](https://doi.org/10.1016/j.eng.2026.05.016) [S39](https://doi.org/10.48550/arXiv.2606.27381)

因此，不可再主张“首次用信号控制提升道路网络韧性”“首次考虑回溢”或“首次真实防止网格锁死”。剩余空间是严格事件条件、匹配反事实、非预知策略、可恢复域/边界、外溢伤害和可审计现场分配的联合证据。

### 2.3 issue-time 事件—状态—恢复联合推断与物理信息学习

- 城市事故冲击影响已有基于激波传播和最大似然恢复的路网级模型；Calgary 的多年度事故与旅行时间研究已估计扰动开始、传播、消散和恢复，并指出报告时间与实际影响时钟错位。[S16](https://doi.org/10.1016/j.trc.2024.104668) [S15](https://doi.org/10.1016/j.ress.2025.111742)
- IncidentNet 预印本已明确覆盖稀疏感知下的事故检测、定位和严重度；Bian 等提供随新信息更新的事故时长分布；PMA-Diffusion 和 SPIDL 已覆盖稀疏交通状态的概率/随机物理估计。[S45](https://doi.org/10.48550/arXiv.2408.00996) [S42](https://doi.org/10.1080/23249935.2025.2467743) [S58](https://doi.org/10.1016/j.trc.2026.105801) [S59](https://doi.org/10.1016/j.trc.2025.105422)
- wPINNs、WE-PINNs、WEPINN、HypNO、结构保持图求解器和 UNsim 已占据弱式熵解、激波、LWR/ARZ 图算子、守恒通量和可微网络交通仿真等方法空间。[S51](https://doi.org/10.1137/22M1522504) [S53](https://doi.org/10.48550/arXiv.2603.24819) [S54](https://doi.org/10.48550/arXiv.2608.10389) [S55](https://doi.org/10.48550/arXiv.2607.20541) [S56](https://doi.org/10.48550/arXiv.2604.15617) [S40](https://doi.org/10.48550/arXiv.2604.11380)

因此，方法主张只能聚焦“在真实 issue-time 可用信息下，对网络状态、局地供给损失强度和恢复时间分布进行联合而非并列推断，并用严格校准、独立事件、OOD 与决策效用证明增量”。若强 H/R 基线等效或更好，应报告 Pure PINN 不必要。

## 3. Claim-by-claim 碰撞矩阵

| 拟议主张 | 已有一手先例与碰撞 | 必须禁用的表述 | 尚可检验、但不能预先宣称成立的组合 | 最低证据要求 | 风险 |
|---|---|---|---|---|---:|
| 城市拥堵是传播/恢复过程 | 多城拥堵传染、jam-tree 来源/恢复、两城 SEIRS 传播—消散均已发表。[S01](https://doi.org/10.1038/s41467-020-15353-2) [S03](https://doi.org/10.1038/s41598-022-17404-8) [S17](https://doi.org/10.1016/j.trip.2026.101839) | “首次发现城市拥堵传播/恢复”“首次把拥堵视为传染” | 突发供给损失触发、事件条件化、跨信号交叉口的有向回溢响应 | 真实事件标签；方向及时滞；与一般日常拥堵分层；至少两个独立端点 | 极高 |
| 局地极端扰动导致大范围/突变失效 | 洪水突变失效和 363 城最不利局地扰动已经直接覆盖。[S06](https://doi.org/10.1038/s41467-019-10063-w) [S07](https://doi.org/10.1111/risa.14236) | “首次证明小局地扰动导致道路网络崩塌”“首次跨城市局地扰动韧性” | 供给损失幅度与基线状态共同决定的动力学放大，而非静态删边或拓扑可达性 | 与拓扑/percolation/load-capacity 模型同场比较；现实校准；反例 | 极高 |
| 早期传播可预警重拥堵 | 15 分钟 jam-tree 增长预测最大拥堵已有先例。[S02](https://doi.org/10.1038/s41467-023-43591-7) | “首次早期预警重拥堵” | 从事件 issue time 出发，对独立运营端点给出校准提前量，并区分 incident-aware 与 sensor-only | available-at 审计；嵌套提前量；固定阈值；前瞻验证 | 极高 |
| 信号相位/运动级约束决定级联 | 运动级韧性、事故信号优化和信号化路网回溢模型已存在。[S11](https://doi.org/10.1016/j.physa.2024.130154) [S20](https://doi.org/10.1080/15472450.2022.2141119) [S37](https://doi.org/10.1016/j.simpat.2026.103252) | “首次把信号或车道运动纳入级联” | 一般 M×N 节点、完整冲突相位、有限存储与事故界面共同产生的可复现实验事实 | 独立实现；守恒/FIFO/partial-FIFO 反例；SUMO/另一生成器保留 | 高 |
| 信号控制可增强极端事件韧性 | 事故网络信号优化、DRL 韧性控制和 OverFlowLight 均形成强碰撞。[S20](https://doi.org/10.1080/15472450.2022.2141119) [S28](https://doi.org/10.1016/j.eng.2026.05.016) [S39](https://doi.org/10.48550/arXiv.2606.27381) | “首次韧性信号控制”“首次主动防止 gridlock” | 非预知策略改变事件条件下的可恢复域，同时满足安全、动作公平和邻区不伤害 | 预注册策略；等动作/等安全基线；直接与 spillover 效应；现场或可信准实验 | 极高 |
| 有限幅度/非线性交通不稳定性 | 车跟驰有限扰动非线性不稳定和 MFD 城市网络不稳定均有较早先例。[S61](https://doi.org/10.1007/s11071-025-11999-z) [S35](https://doi.org/10.1016/j.trb.2014.09.010) | “首次有限幅度交通稳定性”“A=1 是普适相变点” | 明确输入/输出范数、事件族和时间窗的事件条件有限幅度响应面 | 范数/尺度敏感性；网格收敛；非单调与无崩塌反例；现实量纲锚定 | 高 |
| 反馈可生存/安全控制域 | 城市交通 robust invariant set、稳定区域、max-pressure 稳定性已有先例。[S26](https://doi.org/10.1109/ACC.2016.7525158) [S23](https://doi.org/10.1016/j.trc.2013.08.014) [S38](https://doi.org/10.1016/j.trc.2026.105764) | “首次安全/可生存信号控制”“经验网格就是证书” | 对预先给定安全集、扰动集与非预知策略类求上下界夹逼的事件可恢复域 | 递归可行/鲁棒不变性或可审计保守界；开放环与反馈分离；数值误差界 | 高 |
| 稀疏观测事故检测、定位、严重度 | IncidentNet、TRACE 已直接覆盖稀疏或现实数据的检测/定位/严重度。[S45](https://doi.org/10.48550/arXiv.2408.00996) [S46](https://doi.org/10.1109/SMARTCOMP65954.2025.00067) | “首次稀疏事故检测/定位/严重度估计” | 供给损失作为动力学参数后验，与状态和恢复时间联合、且 issue-time 可审计 | 真实微观事件真值；传感器故障/需求激增混淆；联合校准 | 极高 |
| 事故恢复分布/时间到正常 | 自适应贝叶斯时长、区间删失 time-to-normal 和因果时长分析已存在。[S42](https://doi.org/10.1080/23249935.2025.2467743) [S43](https://doi.org/10.1016/j.aap.2023.107406) [S44](https://doi.org/10.1016/j.aap.2024.107806) | “首次预测事故恢复/时长分布” | 把物理供给恢复与运营影响消散分开，并估计二者联合后验 | 删失建模；时间依赖评分；外部事件集；两类恢复时钟验证 | 高 |
| 稀疏交通状态的物理信息估计/UQ | PIDL、SPIDL、PMA-Diffusion 和综合比较均直接碰撞。[S49](https://doi.org/10.1609/aaai.v35i1.16132) [S59](https://doi.org/10.1016/j.trc.2025.105422) [S58](https://doi.org/10.1016/j.trc.2026.105801) [S60](https://doi.org/10.1109/TITS.2025.3642303) | “首次 PINN 稀疏交通估计”“首次概率物理信息 TSE” | 事件化路网的 state–event–recovery 联合分布及其决策增量 | 同信息、同校准集；CRPS 外加联合 proper score；OOD；误设物理压力测试 | 极高 |
| weak/entropy/graph operator 处理激波 | wPINNs、WE-PINNs、WEPINN、HypNO 和结构保持求解器覆盖度很高。[S51](https://doi.org/10.1137/22M1522504) [S53](https://doi.org/10.48550/arXiv.2603.24819) [S54](https://doi.org/10.48550/arXiv.2608.10389) [S55](https://doi.org/10.48550/arXiv.2607.20541) [S56](https://doi.org/10.48550/arXiv.2604.15617) | “首次熵一致/弱式 PINN”“首次 LWR/ARZ 图神经算子” | 道路网络节点界面、信号切换、事件供给不连续和 OOD 的额外价值 | 神经方法与 Godunov/LTM/高分辨率求解器同误差—成本 Pareto；熵/守恒/节点一致性 | 极高 |
| 可微路网仿真支持控制/反演 | UNsim 已把 LTM、一般节点、动态路线选择与自动微分结合。[S40](https://doi.org/10.48550/arXiv.2604.11380) | “首次可微城市路网交通仿真/控制梯度” | 可微模型仅作为联合反演或机制检验工具，其事件界面和信号节点能力须有新增量 | 同模型/同算力比较；梯度核验；非光滑点和路线切换稳健性 | 极高 |
| 多城市或真实干预即证明普适/因果 | 30 城交通动力学、10 城 routing-app switchback、三城 OverFlowLight 预印本均抬高证据标杆。[S19](https://doi.org/10.1038/s41467-026-71377-0) [S30](https://doi.org/10.1038/s44284-026-00443-x) [S39](https://doi.org/10.48550/arXiv.2606.27381) | “多城模拟即普适”“回顾性前后对比即因果”“部署即随机试验” | 事件机制跨城市重复 + 独立端点 + 明确分配机制的现场效应和 harm | 城市级留出；异质性/翻向；ITT；网络 exposure；负对照；审稿可访问数据 | 极高 |

## 4. 分领域证据评估

### 4.1 极端局地道路供给损失与有向级联

#### 一手事实

交通拥堵传播已有三种成熟表述：传播/恢复的传染过程、基于有向上游 jam-tree 的来源识别和代价、以及 percolation 与 MFD 的拥堵团簇临界行为。[S01](https://doi.org/10.1038/s41467-020-15353-2) [S03](https://doi.org/10.1038/s41598-022-17404-8) [S04](https://doi.org/10.1038/s42005-023-01144-w) 早在 2014 年，北京道路拥堵也已被用于级联失效的空间相关分析。[S05](https://doi.org/10.1038/srep05381)

2024–2026 的工作进一步接近 v2.2：目标攻击与拥堵扩散、雨洪耦合级联、运动级信号路网级联、有限理性路线选择下的级联韧性、事故激波传播反演、两城拥堵传播—消散和城市紧急情景微观仿真均已公开。[S08](https://doi.org/10.1016/j.ress.2024.110171) [S09](https://doi.org/10.1016/j.ijdrr.2024.104915) [S11](https://doi.org/10.1016/j.physa.2024.130154) [S12](https://doi.org/10.1016/j.physa.2025.130456) [S16](https://doi.org/10.1016/j.trc.2024.104668) [S17](https://doi.org/10.1016/j.trip.2026.101839) [S18](https://doi.org/10.1016/j.trd.2025.105158) 邻近研究也已覆盖多模式城市交通网络的动态负载重分配级联，以及日常扰动下道路系统的时变韧性、增强与恢复。[S13](https://doi.org/10.1038/s42949-026-00476-0) [S14](https://doi.org/10.1016/j.ress.2026.112788)

#### 审计推断

这些研究大多属于以下之一：拓扑/可达性删除、抽象负载—容量重分配、常态拥堵团簇、灾害外部耦合、或单城/模拟韧性指标。v2.2 的可能差异不在“有级联”，而在把真实局地供给损失作为事件界面，并在有限储存信号路网内分解跨路口回溢、路线反应和恢复。

但差异只有在同一事件上证明下列事实时才成立：

1. 上游影响的方向与时滞由交通供需和相位约束预测，而非仅由邻接或相关性重现；
2. 关闭事件、需求激增、传感器故障和常态峰值拥堵可以区分；
3. 独立运营端点不是用同一速度阈值重新命名的“级联”；
4. 效果在独立城市和独立生成器中方向保留；
5. 负结果和无级联事件也纳入分母。

#### 建议

M-Core 主比较必须包括：拓扑/删边、非线性 load-capacity cascade、jam-tree/传播模型、LTM/CTM/LIFT、SUMO 微观仿真，以及带动态路线选择的模型。LIFT 已明确实现需求—供给、backward travelling spaces、FIFO 和回溢；它是节点/队列动力学的强工程对照，不应被弱化为旁证。[S37](https://doi.org/10.1016/j.simpat.2026.103252)

### 4.2 信号韧性、反馈与可恢复域

#### 一手事实

经典 max-pressure、PWBP、考虑回溢的分散控制和城市交通安全 MPC 已分别提供吞吐稳定、空间队列/回溢、实时冲击波估计和鲁棒不变集先例。[S23](https://doi.org/10.1016/j.trc.2013.08.014) [S22](https://doi.org/10.1016/j.trb.2019.08.005) [S24](https://doi.org/10.1016/j.trc.2021.103407) [S26](https://doi.org/10.1109/ACC.2016.7525158) 城市网络信号与路由联合 MPC 也并非新问题。[S25](https://doi.org/10.1016/j.trc.2013.06.021)

2025–2026 年的分层 LTM-MPC、APWBP、部分联网车辆位置不确定性下的随机信号优化、韧性 DRL 和受实际相间/最小绿约束的 max-pressure 稳定域，已经覆盖很多 v2.2 可能使用的语言。[S21](https://doi.org/10.1109/TITS.2025.3568869) [S27](https://doi.org/10.1080/23249935.2025.2509089) [S29](https://doi.org/10.1016/j.trb.2026.103413) [S28](https://doi.org/10.1016/j.eng.2026.05.016) [S38](https://doi.org/10.1016/j.trc.2026.105764) 相邻文献还分别覆盖大数据驱动信号控制的碳排放端点、异质网格稳定化和安全韧性—效率权衡，故“韧性”的下游端点也不能只限于排队或旅行时间。[S31](https://doi.org/10.1038/s41467-025-56701-4) [S34](https://doi.org/10.1016/j.commtr.2024.100137) [S36](https://doi.org/10.1080/19439962.2026.2658475)

现场层面也有早期 TUC 网络控制、真实路口 max-pressure 实验和 2026 年 routing-app 十城 switchback；因此“真实实施”不能只靠仿真或没有分配机制的前后对比。[S33](https://doi.org/10.1016/S0967-0661%2801%2900121-6) [S32](https://doi.org/10.1016/j.trc.2019.10.002) [S30](https://doi.org/10.1038/s44284-026-00443-x)

#### 审计推断

v2.2 的“反馈可生存/可恢复域”应避免与经典稳定区域、容量区域或鲁棒不变集混同。它可以是新的特定对象，但前提是：

- 输入幅度、初始状态、事件持续/恢复、需求不确定性和策略信息集全部预先定义；
- 策略是对历史观测适应的非预知反馈，不允许看见未来事件轨迹；
- 安全集由独立运营约束定义，不由结果曲线反向挑选；
- 数值网格只提供内外界或可审计误差，而不是把“搜索到可行点”写成数学证书；
- 可恢复必须同时检查目标走廊、邻区、救援通行、安全替代指标和最坏尾部。

#### 建议

把 M-Core 的目标从“找一个 A 阈值”改为估计带置信/数值边界的事件条件响应面与非预知可恢复集合。若定义

$G_\epsilon = \|Y(x_0+\delta x,\theta+\delta\theta)-Y(x_0,\theta)\|_{\mathcal{Y}} / \|(\delta x,\delta\theta)\|_{\mathcal{U}}$，

则必须报告 $\epsilon$、输入组合、量纲归一化、输出时间窗、活跃约束、网格和所有范数敏感性。$G_\epsilon \ge 1$ 只表示在该范数与尺度下输出差异不小于输入差异，不能被写成普适相变。

### 4.3 稀疏 issue-time 状态—事件—恢复推断

#### 一手事实

事故时长分类、自适应贝叶斯时长更新、区间删失 time-to-normal、因果森林时长分析，分别占据分类、动态分布、恢复时钟和异质因素解释。[S41](https://doi.org/10.1016/j.engappai.2025.110570) [S42](https://doi.org/10.1080/23249935.2025.2467743) [S43](https://doi.org/10.1016/j.aap.2023.107406) [S44](https://doi.org/10.1016/j.aap.2024.107806)

IncidentNet 因缺少同时具有微观交通与事故细节的数据而使用合成微观数据，这一事实反而支持 v2.2 对真实联合真值稀缺的判断；但它也直接否定“首次稀疏检测—定位—严重度”。[S45](https://doi.org/10.48550/arXiv.2408.00996) TRACE、MSGNN 和贝叶斯深度事故检测又覆盖现实网络定位、异构数据和不确定性。[S46](https://doi.org/10.1109/SMARTCOMP65954.2025.00067) [S47](https://doi.org/10.1016/j.trc.2023.104354) [S48](https://doi.org/10.1016/j.aap.2022.106796)

#### 审计推断

“联合后验”不能由三个独立头、三个边际损失或三张图自动成立。若主张状态、供给损失强度和恢复时间的联合依赖，除边际 CRPS/Brier/coverage 外，还需要联合 proper score（如 energy/variogram score）、相关结构校准、条件覆盖和决策敏感性。事故解除时间与交通恢复到正常状态必须分开；否则恢复目标会被行政记录定义污染。

#### 建议

S-Core 应把下列比较固定为同一 information set：

- H：卡尔曼/集合卡尔曼/粒子或平滑器、状态空间/生存模型、物理约束优化；
- R：强梯度提升/图时序模型/扩散后验等数据驱动模型；
- P：普通 PINN、weak/entropy PINN、PI-DeepONet/HypNO 类算子；
- 联合候选：只有在 H/R/P 各自最强版本之后才比较。

sensor-only 和 incident-aware 必须分别报告；事件报告或清障字段若在实际 issue time 尚不可用，不得回填。

### 4.4 PINN、熵条件与可微交通模型

#### 一手事实

交通状态 PIDL 至少可追溯到 2021 年二阶模型混合范式和 2022 年 LWR/CTM 示例；2024 年 Information Fusion 工作把交通流模型与计算图用于稀疏环检/探针估计。[S49](https://doi.org/10.1609/aaai.v35i1.16132) [S52](https://doi.org/10.1109/OJITS.2022.3182925) [S50](https://doi.org/10.1016/j.inffus.2023.101971)

wPINNs 已对双曲守恒律熵解给出弱式方法与误差分析。2026 年 WE-PINNs、WEPINN、HypNO 和结构保持图神经求解器是同期强先例，但截至本次检索它们中的后三项和 WE-PINNs 均只核实到预印本状态。[S51](https://doi.org/10.1137/22M1522504) [S53](https://doi.org/10.48550/arXiv.2603.24819) [S54](https://doi.org/10.48550/arXiv.2608.10389) [S55](https://doi.org/10.48550/arXiv.2607.20541) [S56](https://doi.org/10.48550/arXiv.2604.15617)

PMA-Diffusion 已把稀疏高速公路 TSE 表述为贝叶斯逆问题并在 I-24 MOTION 上测试；SPIDL 已使用随机基本图；PI-DeepONet 预印本已把物理信息算子用于交通状态估计；2026 年综合比较指出物理模型、边界和调参错误可能削弱 PIDL。[S58](https://doi.org/10.1016/j.trc.2026.105801) [S59](https://doi.org/10.1016/j.trc.2025.105422) [S57](https://doi.org/10.48550/arXiv.2508.12593) [S60](https://doi.org/10.1109/TITS.2025.3642303)

#### 审计推断

CEG-PINN-O 一类名称或结构不是科学贡献。即使实现守恒、熵、共享界面通量和图消息传递，也必须证明相对于高分辨率有限体积/LTM、wPINN、HypNO、PI-DeepONet、PMA-Diffusion 和 UNsim 的可重复增量。对于激波和节点不连续，数值求解器可能在精度、稳定性和成本上占优；这应被视为可接受的证伪结果。

#### 建议

Pure PINN 的必要性门应包含：

1. 相同观测、相同事件知识、相同校准集；
2. 完整误差—算时—显存—能耗 Pareto，而非只比 GPU 小时；
3. 锁定传感器稀疏度、噪声、缺失非随机、事件幅度和城市 OOD；
4. 守恒误差、熵违例、节点可行性、滚动稳定和后验校准；
5. 误设基本图、错误边界、错事件类型和传感器故障压力测试；
6. 若 H/R 等效，停止“PINN 必需”主张并保留负结果。

## 5. 2025–2026 条目逐项状态核验

以下只列本审计实际使用的近期研究。正式出版记录以出版社页面和 DOI 为准；预印本状态以 arXiv 题名、作者、published/updated 和 journal reference 字段为准。

### 5.1 正式发表、在线优先或在刊

| 年份 | 经核验题名与作者 | DOI/官方页 | 截止日状态 |
|---:|---|---|---|
| 2025 | Jianwei Du; Jialei Cui; Gang Ren; Russell G. Thompson; Lele Zhang. “Cascading failures and resilience evolution in urban road traffic networks with bounded rational route choice.” | [10.1016/j.physa.2025.130456](https://doi.org/10.1016/j.physa.2025.130456) | Physica A 664, 130456；正式卷期 |
| 2025 | Kan Wu; Jianrong Ding; Jingli Lin; Guanjie Zheng; Yi Sun; Jie Fang; Tu Xu; Yongdong Zhu; Baojing Gu. “Big-data empowered traffic signal control could reduce urban carbon emission.” | [10.1038/s41467-025-56701-4](https://doi.org/10.1038/s41467-025-56701-4) | Nature Communications 16, 2013；2025-02-27 正式发表 |
| 2025 | Lei Wei; Konstantinos Ampountolas; Angelika Hirrle; Meng Wang. “Hierarchical Predictive Control of Network Traffic Signals Using Link Transmission Model With Queue Dynamics.” | [10.1109/TITS.2025.3568869](https://doi.org/10.1109/TITS.2025.3568869) | IEEE T-ITS 26(10), 16391–16404；2025-05-22 出版 |
| 2025 | Te Xu; Yashveer Bika; Michael W. Levin. “An approximate position-weighted back-pressure traffic signal control policy for traffic networks.” | [10.1080/23249935.2025.2509089](https://doi.org/10.1080/23249935.2025.2509089) | Transportmetrica A；2025-05-29 online-first 同行评审记录 |
| 2025 | Zilin Bian; Dachuan Zuo; Kaan Ozbay; Jingqin Gao. “Adaptive prediction of traffic incident duration using change detection and Bayesian networks.” | [10.1080/23249935.2025.2467743](https://doi.org/10.1080/23249935.2025.2467743) | Transportmetrica A；2025-03-06 online-first |
| 2025 | Lyuyi Zhu; Qixin Zhang; Xiangru Jian; Yu Yang. “Graph convolutional network for traffic incidents duration classification.” | [10.1016/j.engappai.2025.110570](https://doi.org/10.1016/j.engappai.2025.110570) | Engineering Applications of Artificial Intelligence 151, 110570；正式卷期 |
| 2025 | Ammar Bin Zulqarnain; Jacob Buckelew; Jose Paolo Talusan; Ayan Mukhopadhyay; Abhishek Dubey. “TRACE: Traffic Response Anomaly Capture Engine for Localization of Traffic Incidents.” | [10.1109/SMARTCOMP65954.2025.00067](https://doi.org/10.1109/SMARTCOMP65954.2025.00067) | IEEE SMARTCOMP 2025 会议论文；IEEE Xplore 2025-07-03 收录 |
| 2026 | Jinghua Song; Yuan Wang; Zimo Yan. “Cascading failure dynamics in integrated multimodal urban transport networks.” | [10.1038/s42949-026-00476-0](https://doi.org/10.1038/s42949-026-00476-0) | npj Urban Sustainability；2026-09-10 正式发表；多模式公共交通，非道路路口动力学 |
| 2026 | Qi Ai; Chengcheng Xu; Hao Tong; Chang Peng; Haosong Wen; Michael Levin. “Daily resilience of urban road transportation systems: Assessment, enhancement, and recovery.” | [10.1016/j.ress.2026.112788](https://doi.org/10.1016/j.ress.2026.112788) | 出版商正式页面已上线；分配至 RESS 275（2026-11），故按 online/issue-assigned 记录，不写成截止日前卷期已出版 |
| 2026 | Rouzbeh Azargoshasbi; Mohammad Ansari Esfeh; Lina Kattan. “Urban road network resilience assessment framework: Integrating spatiotemporal analysis with the resilience triangle and temporal performance indicators.” | [10.1016/j.ress.2025.111742](https://doi.org/10.1016/j.ress.2025.111742) | RESS 266B, 111742；正式卷期 |
| 2026 | Reza Marzban; Meisam Akbarzadeh; Anastasios Kouvelas; Francesco Corman. “Probing urban road network congestion propagation and dissipation.” | [10.1016/j.trip.2026.101839](https://doi.org/10.1016/j.trip.2026.101839) | TRIP 36, 101839；正式卷期 |
| 2026 | Weiping Wang; Yingying Wan; Qian Liu; Hao Liu; Chunhong Li; Saini Yang; Xinjun Lai; Yimeng Liu; Qin Yue. “Urban road network resilience under emergencies: a microscopic simulation framework.” | [10.1016/j.trd.2025.105158](https://doi.org/10.1016/j.trd.2025.105158) | Transportation Research Part D 151, 105158；正式卷期 |
| 2026 | Yatao Zhang; Ye Hong; Song Gao; Martin Raubal. “Bidirectional yet asymmetric causality between urban systems and traffic dynamics in 30 cities worldwide.” | [10.1038/s41467-026-71377-0](https://doi.org/10.1038/s41467-026-71377-0) | Nature Communications 17, 4671；2026-04-01 发表，2026-05-26 version of record |
| 2026 | Qiannian Xiang; Zaoli Yang; Haibo Chen; Washington Ochieng; Daoping Wang; Chi Xie; Wen-Long Shang. “Traffic Signal Control with Deep Reinforcement Learning Toward Enhanced Resilience of Urban Road Networks.” | [10.1016/j.eng.2026.05.016](https://doi.org/10.1016/j.eng.2026.05.016) | Engineering；2026-06-12 available online，页面标注 In Press/Journal Pre-proof |
| 2026 | Shaocheng Jia; S. C. Wong; Wai Wong. “Network-wide adaptive signal control with partial connectivity: A stochastic optimization model for uncertain vehicle locations.” | [10.1016/j.trb.2026.103413](https://doi.org/10.1016/j.trb.2026.103413) | Transportation Research Part B 206, 103413；正式卷期 |
| 2026 | Neha Arora; Alexandre Bayen; Theophile Cabannes; Kevin Chen; Abdul Rahman Kreidieh; Yechen Li; Marc Nunkesser; Prem Ramaswami; Andrew Tomkins; Eray Turkel; Shoshana Vasserman; Haizheng Zhang. “Urban congestion relief experiments through routing-app interventions.” | [10.1038/s44284-026-00443-x](https://doi.org/10.1038/s44284-026-00443-x) | Nature Cities 3, 591–598；2026-06-16 正式发表 |
| 2026 | Mingqiang Han; Wei Bai; Shiwei Xu; Xinguo Jiang. “Evaluating safety resilience in urban roadway network: Investigating the impact of different traffic control measures.” | [10.1080/19439962.2026.2658475](https://doi.org/10.1080/19439962.2026.2658475) | Journal of Transportation Safety & Security；2026-05-15 online-first/正式 DOI 记录 |
| 2026 | Ying-Chuan Ni; Anastasios Kouvelas; Michail A. Makridis. “Simulating link-level interrupted flow traffic dynamics and the comparison between different models for urban road networks.” | [10.1016/j.simpat.2026.103252](https://doi.org/10.1016/j.simpat.2026.103252) | Simulation Modelling Practice and Theory 147, 103252；正式卷期 |
| 2026/2027 | Razi Zoabi; Saif Eddin Jabari; Jack Haddad. “On the stability of decentralized max-pressure traffic signal control.” | [10.1016/j.trc.2026.105764](https://doi.org/10.1016/j.trc.2026.105764) | 截止日已有出版商文章页；被分配到 TR-C 194A（2027-01）。本审计只称 online/issue-assigned，不称 2026 卷期论文 |
| 2026 | Lindong Liu; Zhixiong Jin; Seongjin Choi. “PMA-Diffusion: A physics-guided mask-aware diffusion framework for traffic state estimation from sparse observations.” | [10.1016/j.trc.2026.105801](https://doi.org/10.1016/j.trc.2026.105801) | Transportation Research Part C 190, 105801；正式卷期 |
| 2026 | Ting Wang; Ye Li; Rongjun Cheng; Guojian Zou; Takao Dantsuji; Dong Ngoduy. “Knowledge-data fusion oriented traffic state estimation: A stochastic physics-informed deep learning approach.” | [10.1016/j.trc.2025.105422](https://doi.org/10.1016/j.trc.2025.105422) | Transportation Research Part C 182, 105422；正式卷期 |
| 2026 | Hongxin Yu; Yibing Wang; Fengyue Jin; Claudio Roncoli; Mingming Zhao; Pengjun Zheng; Jingqiu Guo; Lihui Zhang. “Physics-Informed Deep Learning for Traffic State Estimation on Freeways: A Comprehensive Comparative Study.” | [10.1109/TITS.2025.3642303](https://doi.org/10.1109/TITS.2025.3642303) | IEEE T-ITS；正式 DOI/IEEE Xplore 记录，卷期年份 2026 |
| 2026 | Ranganatha Belagumba Ramachandra; Bidisha Ghosh; Vikram Pakrashi. “Instabilities in car following and multi-anticipative car following models.” | [10.1007/s11071-025-11999-z](https://doi.org/10.1007/s11071-025-11999-z) | Nonlinear Dynamics 114, article 134；2026-01-20 online，正式卷期 |
| 2026 | Qinzhou Ma; Xinling Guo; Weifan Zhong; Zhaocheng He; Zicheng Su; Wenfei Ma; Renxin Zhong. “City-scale high-resolution traffic datasets with refined networks for hierarchical traffic control.” | [10.1038/s41597-026-06892-2](https://doi.org/10.1038/s41597-026-06892-2) | Scientific Data 13, 547；2026-02-27 发表，2026-04-09 version of record |

### 5.2 仅核实到预印本的近期条目

| 年份 | 经核验题名与作者 | arXiv/持久标识 | 截止日状态与审计处理 |
|---:|---|---|---|
| 2025 | Zhihao Li; Ting Wang; Guojian Zou; Ruofei Wang; Ye Li. “Physics-informed deep operator network for traffic state estimation.” | [arXiv:2508.12593](https://arxiv.org/abs/2508.12593)；[10.48550/arXiv.2508.12593](https://doi.org/10.48550/arXiv.2508.12593) | arXiv v1，2025-08-18；作者 comments 写“under review in Transportmetrica B”，但 journal reference/正式 DOI 为空。本次只按在审预印本处理，未核实到同行评审正式发表页 |
| 2026 | Mingyuan Li; Boyang Huang; Tianqi Jiang; Chenpu Li; Chunyu Liu; Yang Li; Ruimin Li; Qiang Wu. “OverFlowLight: Real-Time Gridlock Prevention and Traffic Signal Optimization for Urban Intersections.” | [arXiv:2606.27381](https://arxiv.org/abs/2606.27381)；[10.48550/arXiv.2606.27381](https://doi.org/10.48550/arXiv.2606.27381) | arXiv v1，2026-05-24；journal reference/正式发表 DOI 未核实。43 路口、3 城部署及 60.4%/18.2% 数字只能写成“预印本作者报告” |
| 2026 | Ismail Oubarka; Imad Kissami; Mohamed Boubekeur; Fayssal Benkhaldoun; Aziz Madrane; Zakaria Saadi. “Weak and entropy physics-informed neural networks for conservation laws.” | [arXiv:2603.24819](https://arxiv.org/abs/2603.24819)；[10.48550/arXiv.2603.24819](https://doi.org/10.48550/arXiv.2603.24819) | 2026-03-25 首发，2026-06-14 更新；journal reference/正式发表 DOI 未核实 |
| 2026 | Qi Gao; Kuang Huang; Xuan Di. “Efficient Weak-Entropy PINN for Solving Hyperbolic Conservation Laws.” | [arXiv:2608.10389](https://arxiv.org/abs/2608.10389)；[10.48550/arXiv.2608.10389](https://doi.org/10.48550/arXiv.2608.10389) | arXiv v1，2026-08-11；journal reference/正式发表 DOI 未核实 |
| 2026 | Dimitrije Ždrale; Cassie An Jeng; Katie Wang; Sonia Vanier; Alexandre Bayen; Hossein Nick Zinat Matin. “HypNO: A Graph-Based Neural Operator with Physics-Informed Message Passing for Hyperbolic Conservation Laws.” | [arXiv:2607.20541](https://arxiv.org/abs/2607.20541)；[10.48550/arXiv.2607.20541](https://doi.org/10.48550/arXiv.2607.20541) | arXiv v1，2026-07-10；journal reference/正式发表 DOI 未核实 |
| 2026 | Jiamin Jiang; Shanglin Lv; Jingrun Chen. “A Structure-Preserving Graph Neural Solver for Parametric Hyperbolic Conservation Laws.” | [arXiv:2604.15617](https://arxiv.org/abs/2604.15617)；[10.48550/arXiv.2604.15617](https://doi.org/10.48550/arXiv.2604.15617) | arXiv v1，2026-04-17；journal reference/正式发表 DOI 未核实 |
| 2026 | Toru Seo. “End-to-end differentiable network traffic simulation with dynamic route choice.” | [arXiv:2604.11380](https://arxiv.org/abs/2604.11380)；[10.48550/arXiv.2604.11380](https://doi.org/10.48550/arXiv.2604.11380) | 2026-04-13 首发，v3 更新于 2026-04-29；journal reference/正式发表 DOI 未核实；UNsim 是预印本随附开源软件名称 |

表中的 `10.48550/arXiv.*` 是 arXiv 经 DataCite 分配的持久标识，不是同行评审期刊 DOI，也不证明论文已接收或正式发表。

## 6. 数据与证据可行性

### 6.1 公开资源能做什么、不能做什么

| 资源 | 一手页面可核实内容 | 可支持 | 对旗舰证据的缺口 |
|---|---|---|---|
| City-scale high-resolution traffic datasets | Jinan 12、Hangzhou 16、Manhattan 48、Nanchang 2048、Xuancheng 791 个路口；前四者主要是一小时样本，Xuancheng 为月尺度 AVI；提供 CityFlow 格式。[S62](https://doi.org/10.1038/s41597-026-06892-2) | 多尺度仿真、信号基线、计算扩展性 | 没有统一真实事故四时钟、车道级供给损失和恢复真值，也不能单独证明现场效应 |
| UTD19 | 40 城、超过 20,000 个固定城市道路检测器，统一流量/占有率数据。[S63](https://doi.org/10.3929/ethz-b-000437802) | 多城常态宏观现象、MFD/传感器 OOD | 无统一事件、SPaT、车道封闭强度、issue-time 字段和独立级联端点 |
| I-24 MOTION | I-24 高速公路开放道路仪器，294 摄像机和匿名车辆轨迹；有版本化文档。[S64](https://github.com/I24-MOTION/I24M_documentation) | 激波、稀疏观测重构、轨迹级验证 | 高速公路而非信号化城市路网；缺少多路口相位和统一事故—恢复包 |
| NGSIM | FHWA 官方免费微观轨迹与行为验证数据，含 I-80、US-101 和 Lankershim。[S65](https://ops.fhwa.dot.gov/trafficanalysistools/ngsim.htm) | 传统 TSE、车流模型校验 | 时段短、年代久；不提供旗舰所需多城前瞻事件/恢复/控制动作 |
| Caltrans PeMS | 近 40,000 个高速公路检测器，十年以上档案，整合事件和车道关闭等信息。[S66](https://dot.ca.gov/programs/traffic-operations/mpr/pems-source) | 事件—检测器联结、时钟审计先导、外部测试 | 以高速公路为主；需账户、链接和质量验证；无城市信号路口相位闭环 |
| 511 NY Events | 2010 年以来官方交通事件记录，含事件类型、位置和创建/关闭等字段。[S67](https://data.ny.gov/Transportation/511-NY-Events-Beginning-2010/ah74-pg4w/about_data) | 事件发现、报告时钟、与外部速度源联结 | 创建/关闭不等于发生/验证/真实恢复；无容量损失、原始交通状态或 SPaT |

### 6.2 事实判断

截至截止日，本次核验没有找到一个公开单体数据集同时提供：

- 真实事件发生、首次报告、运营确认、物理清障、交通恢复等可区分时钟；
- 车道/转向级几何、容量损失幅度及随时间恢复；
- 原始或足够细粒度的速度、流量、占有率、队列/轨迹；
- 实际信号相位与控制动作及其 available-at 时间；
- 可独立裁决的跨路口回溢/阻断端点；
- 明确分配的干预、暴露、依从和 harm。

因此，公开数据足以开展模型开发、反例和部分外部验证，但不足以独立关闭旗舰证据链。

### 6.3 建议的事件包最小模式

每个现实事件必须在不看结果的前提下冻结以下字段：

1. event_id、city_id、network_version、几何/车道组/相位版本；
2. t_occurrence、t_first_report、t_operator_verified、t_physical_clear、t_traffic_recovered，连同来源、置信区间和 available_at；
3. 受影响车道/转向、基线与事件期容量、供给损失曲线及真值等级；
4. 传感器原始值、状态码、缺失、漂移、时钟同步和数据延迟；
5. SPaT/控制日志、人工干预、绕行/封路、天气和需求冲击；
6. 与模型构造独立的运营端点：上游阻断、交叉口进入受阻、救援延迟、排队尾部越界等；
7. 直接、邻区 spillover 和安全 harm；
8. 许可、共享、审稿访问和长期归档条件。

没有这些字段时，只能形成开发数据，不得升级为“现实供给损失机制真值”。

## 7. Nature 层级的科学证据门

Nature 的官方标准要求数据可靠、证据强、结果新颖、对本领域重要且对一般科学读者有兴趣，并能影响领域思考。[S68](https://www.nature.com/nature/journal-information) [S69](https://www.nature.com/nature/for-referees/policies-and-processes) Nature Communications 要求对本领域专家构成重要推进，审稿强调数据质量、结论支持和领域意义。[S71](https://www.nature.com/ncomms/aims) [S72](https://www.nature.com/ncomms/for-reviewers/writing-your-report) Nature 的格式指南只约束稿件组织与呈现，不能替代上述科学标准或本项目的实证证据门。[S70](https://www.nature.com/nature/for-authors/formatting-guide)

下列门槛是本项目基于这些标准和现有竞争证据提出的科学要求，不是期刊公布的固定样本数规则。

| 科学证据门 | Nature 主刊候选 | Nature Communications / Communications Physics 候选 | Communications Engineering 候选 | 当前状态 |
|---|---|---|---|---|
| 现象 | 异质城市中重复出现、效应量可比较、失败/无级联事件完整报告 | 至少多地点现实复现或强一般理论 | 可在代表性真实系统/测试床稳定复现 | 未满足 |
| 构念 | 独立运营端点与机制变量一致，且不是同源阈值循环定义 | 同样需要独立端点 | 可接受工程指标，但须真实、可靠、可审计 | 未满足 |
| 机制 | 有限存储—节点—信号—事件界面形成一般、反直觉且可证伪机制 | 清晰机制推进或严谨专业理论 | 强工程机理与极限边界 | 合成开发中 |
| 测量 | issue-time 联合后验在跨城市 OOD 中校准，显著改变科学/运营判断 | 对最强基线有稳健增量 | 在现实数据与资源约束下具能力/效用增量 | 未满足 |
| 干预 | 前瞻/现场、明确分配或强准实验；直接与网络外溢效应；安全非劣 | 若主张可干预/预防，仍需可信因果证据；纯机制稿可不以现场为唯一中心 | 真实测试、影子或试点可形成强工程证据，因果措辞按设计限定 | 未满足 |
| 广度 | 结论能改变交通之外对局地扰动、级联或韧性控制的理解 | 对交通/复杂系统专家重要 | 对交通工程实践提供显著新能力 | 未满足 |
| 复现 | 代码、数据/审稿访问、协议、独立实现与来源数据完整 | 同等严格 | 可测试、可复建、限制透明 | 局部软件证据，未闭环 |

### 7.1 期刊路线推断

- Nature 主刊：只有跨城市重复现象、独立端点和前瞻/现场干预同时成立，并上升为一般机制或理论时才保留。现阶段不宜把它作为默认出口。
- Nature Communications：若形成完整的道路交通机制、可靠多城市现实证据、强基线和可复现包，可能匹配“对领域专家的重要推进”；若仍声称控制预防，则因果证据不可省略。[S71](https://www.nature.com/ncomms/aims)
- Communications Physics：若核心成为严格的非线性动力学/统计物理机制、可生存边界与跨系统理论，且交通应用只是有力验证，可考虑；它要求对特定物理子领域构成显著理解推进。[S77](https://www.nature.com/commsphys/aims)
- Communications Engineering：若优势在可部署测量—控制系统、工程能力和真实测试，它最贴近当前可实现路线。官方标准明确接受现场研究、技术验证和应用研究，但仍要求强证据、技术可靠和显著专业推进。[S74](https://www.nature.com/commseng/aims) [S75](https://www.nature.com/commseng/submit/applied-science-research)
- Nature Cities：只有城市治理、韧性、公平/外溢、实践者参与和真实政策/运营干预成为中心时匹配。单一技术仿真不足。[S73](https://www.nature.com/natcities/aims)
- Nature Computational Science：只有方法成为可跨交通场景或跨学科使用的显著算法/工具，而非交通特定模型堆叠时才匹配。[S76](https://www.nature.com/natcomputsci/natcomputsci/natcomputsci/about/aims)

## 8. 可守与禁用的新颖性表述

### 8.1 条件式可守表述

以下只能在相应结果真实成立后使用，当前只能作为待检验贡献：

1. “We quantify event-conditioned finite-amplitude amplification of directed junction spillback in signalized urban road networks under abrupt localized road-supply loss.”
2. “We estimate a non-anticipating feedback recoverability frontier under explicitly defined safety, disturbance and actuation sets.”
3. “At incident issue time, we jointly infer network state, supply-loss severity and recovery-time distribution from sparse asynchronous observations.”
4. “The mechanism is distinguished from recurrent congestion, demand surges, sensor faults, topology-only failures and load-capacity redistribution.”
5. “The prospective signal intervention shifts the recoverability boundary without detectable displacement of queues, delay or safety risk to neighbouring areas.”
6. “The phenomenon repeats across prespecified heterogeneous cities and is confirmed by operational endpoints independent of the model’s cascade definition.”

一条可用的旗舰假设标题是：

> Event-conditioned spillback amplification and feedback recoverability under abrupt localized road-supply loss

它没有声称首次、普适或已证实。

### 8.2 必须禁用或降格的表述

除非未来出现远超本审计所列先例的特定证据，不得写：

- first discovery of traffic congestion spreading/cascades；
- first early warning of heavy urban congestion；
- first demonstration that localized disruption causes large-scale road-network failure；
- first signal-control method for urban traffic resilience；
- first practical/scalable prevention of gridlock；
- first movement-, lane- or spillback-aware cascading model；
- first finite-amplitude or nonlinear traffic stability framework；
- universal phase transition/collapse threshold at A=1；
- first viability/safe/invariant traffic controller；
- first sparse traffic incident detection/localization/severity estimation；
- first probabilistic incident duration/recovery prediction；
- first physics-informed/PINN traffic state estimation；
- first weak/entropy/shock-consistent PINN；
- first LWR/ARZ graph neural operator；
- first differentiable network traffic simulator with dynamic route choice；
- real-world causal prevention、field-proven、universal 或 Nature-ready，若依据仍是合成 matched feedback、回顾性相关或无明确分配的前后对比。

“to our knowledge”不能修复与已知直接先例的碰撞，也不能代替限定研究对象。

## 9. 必须纳入的强比较器

### 9.1 M-Core

- 传播：SIR/SEIR/SEIRS、jam-tree、percolation/MFD、拓扑删除、非线性 load-capacity cascade；
- 动力学：Godunov/CTM/LTM、LIFT、SUMO、一般节点模型、full-FIFO 与 partial-FIFO；
- 路线：固定转向、随机/有限理性改道、动态用户均衡；UNsim 在可微路线中作为同期对照；
- 信号：fixed-time、max-pressure、PWBP/APWBP、考虑回溢的分散控制、分层 LTM-MPC、同安全约束的 MPC/DRL；
- 稳定/安全：容量/稳定域、robust invariant set、经验响应面与经证书的内外界分开。

### 9.2 S-Core

- H：状态空间/Kalman/EnKF/particle、物理优化、事故时长生存/贝叶斯更新；
- R：强树模型、图时序网络、MSGNN/TRACE 类检测定位、扩散后验；
- P：PIDL、wPINN、SPIDL、PI-DeepONet、HypNO/弱熵类；
- 数值真值：高分辨率有限体积、独立实现和微观生成器；
- 评价：边际与联合 proper scores、可靠性、覆盖、锐度、OOD、决策损失、算时/显存/能耗和故障模式。

### 9.3 公平性要求

“同 GPU 小时”不能作为唯一公平标准。主比较应采用每类方法的 best-practice 搜索和停止规则，并另报资源 Pareto。所有方法必须使用相同 issue-time 信息；若某基线天然更省算力，不得人为加复杂度或限制其收敛。

## 10. 优先级

### P0：不解决即停止旗舰主张

1. 真实事件证据包：获得至少一个城市的可审计 issue-time、车道级供给损失、原始交通状态、SPaT/控制日志、独立端点和恢复时钟；随后扩展到预先选定的异质城市。没有此包，不运行旗舰确认性实验。
2. 主张重写：立即从所有科学叙事中删除第 8.2 节的一般“首次”、普适阈值和因果预防措辞。
3. M-Core 身份闭合：冻结事件输入、匹配反事实、输入/输出范数、节点/FIFO、信号相位、安全集、非预知策略类和数值内外界。当前合成 v0.2 不能被称为机制发现。
4. 独立端点：完成盲法裁决手册、二元一致性/连续一致性试标和 unknown 规则，避免同源定义。
5. Nature 主刊证据门：把“跨城市重复现象 + 独立端点 + 前瞻/现场干预”列为一票否决项，而不是以目标期刊名称或模拟规模替代。

### P1：进入确认性研究前完成

1. 实现并验证第 9 节强基线；对 OverFlowLight、HypNO、UNsim、WE-PINNs/WEPINN 采用冻结版本，清楚标注预印本。
2. 给联合后验增加 energy/variogram 等联合 proper score、条件覆盖、删失和相关结构校准。
3. 做需求激增、传感器故障、短事件、充足存储、高增益无独立端点、开放环可救而反馈不可救、城市翻向和生成器翻向等主动反证。
4. 开展前瞻影子模式；若目标包括控制预防，预先设计 switchback/stepped-wedge 或强准实验，报告 ITT、网络 exposure、spillover 与 harm。
5. 完成跨 CPU/GPU/机器的数值一致性审计：固定随机性、精度、求解器、线程、硬件和容器；报告允许误差与统计等价，不假定不同配置结果天然一致。
6. 按月监测 2025–2026 预印本状态和新直接碰撞；任何正式发表状态变化只更新审计，不静默改写旧记录。

### P2：证据成立后的投稿工程

1. 根据实际中心贡献选择单一主期刊路线，不为期刊拼接三篇论文。
2. 准备可审稿数据访问、Source Data、代码容器、完整运行清单、负结果、模型卡和许可说明。
3. 把版本号、资格阶段、锁、指纹、门槛、流水线和审批记录保留在复现/审计档案，不进入论文科学叙事。
4. 投稿前最后一次滚动检索并由独立领域专家做 claim-by-claim 红队。

## 11. 最终科学判定

### 当前可以继续的工作

- 解析/软件一致性、合成可辨识性、反例、独立生成器、现实数据 schema probe；
- M-Core 有限幅度响应与非预知反馈可恢复域的严格定义和内外界算法；
- S-Core H/R/P 强基线和 issue-time 联合任务的探索性开发；
- 数据合作、端点试标、功效分析、影子模式和安全干预设计。

### 当前不能声称的结果

- 现实城市已存在一个新的普适级联相变；
- M-Core v0.2 的未校准合成结果证明真实道路机制；
- PINN 对该问题不可替代；
- 控制策略在现实中因果阻止 gridlock；
- 工作已达到 Nature 主刊或重点子刊发表水平。

### 停止或降级规则

- 若独立现实端点不复现：停止旗舰机制主张，保留模拟/数值方法稿；
- 若跨城市方向翻转且无法由预先机制解释：改为边界条件与异质性研究，不报普适规律；
- 若 H/R 与 Pure PINN 等效或更优：停止 PINN 必要性主张，不影响机制主线；
- 若非预知约束后可恢复域消失：报告开放环—反馈鸿沟，不把开放环结果包装为可实施控制；
- 若现场/准实验不可行：停止现实因果预防措辞，按机制或工程验证层级选刊；
- 若干预把风险转移到邻区或伤害非劣失败：停止相应控制主张。

综合判定为：继续研究是科学可行的，但只能按“高风险、强证伪、证据先行”的路线推进。最新文献没有消灭严格组合的新颖性窗口，却已经消灭绝大多数宽泛首创叙事。项目的成败将由现实事件、独立端点、跨城市复现和安全因果干预决定，而不是由模型名称、算力规模或内部阶段记录决定。

## Sources

### 原创论文与预印本（61）

1. S01 — Saberi, M. et al. “A simple contagion process describes spreading of traffic jams in urban networks.” Nature Communications 11 (2020). [https://doi.org/10.1038/s41467-020-15353-2](https://doi.org/10.1038/s41467-020-15353-2)
2. S02 — Duan, J. et al. “Spatiotemporal dynamics of traffic bottlenecks yields an early signal of heavy congestions.” Nature Communications 14 (2023). [https://doi.org/10.1038/s41467-023-43591-7](https://doi.org/10.1038/s41467-023-43591-7)
3. S03 — Serok, N., Havlin, S. & Blumenfeld Lieberthal, E. “Identification, cost evaluation, and prioritization of urban traffic congestions and their origin.” Scientific Reports 12 (2022). [https://doi.org/10.1038/s41598-022-17404-8](https://doi.org/10.1038/s41598-022-17404-8)
4. S04 — Ambühl, L., Menendez, M. & González, M. C. “Understanding congestion propagation by combining percolation theory with the macroscopic fundamental diagram.” Communications Physics 6 (2023). [https://doi.org/10.1038/s42005-023-01144-w](https://doi.org/10.1038/s42005-023-01144-w)
5. S05 — Li, D., Jiang, Y., Kang, R. & Havlin, S. “Spatial correlation analysis of cascading failures: Congestions and Blackouts.” Scientific Reports 4 (2014). [https://doi.org/10.1038/srep05381](https://doi.org/10.1038/srep05381)
6. S06 — Wang, W., Yang, S., Stanley, H. E. & Gao, J. “Local floods induce large-scale abrupt failures of road networks.” Nature Communications 10, 2114 (2019). [https://doi.org/10.1038/s41467-019-10063-w](https://doi.org/10.1038/s41467-019-10063-w)
7. S07 — Du, C., Ouyang, M., Zhang, H., Wang, B. & Wang, N. “Resilience patterns of urban road networks under the worst-case localized disruptions.” Risk Analysis 44, 2333–2347 (2024). [https://doi.org/10.1111/risa.14236](https://doi.org/10.1111/risa.14236)
8. S08 — Chen, Z., Zheng, C., Tao, T. & Wang, Y. “Reliability analysis of urban road traffic network under targeted attack strategies considering traffic congestion diffusion.” Reliability Engineering & System Safety 248, 110171 (2024). [https://doi.org/10.1016/j.ress.2024.110171](https://doi.org/10.1016/j.ress.2024.110171)
9. S09 — Chen, Z. et al. “Quantitative assessment of congestion diffusion and cascading effect under rainfall-flood disasters: A case study of Nanjing, China.” International Journal of Disaster Risk Reduction 114, 104915 (2024). [https://doi.org/10.1016/j.ijdrr.2024.104915](https://doi.org/10.1016/j.ijdrr.2024.104915)
10. S10 — Lin, X., Lu, Q., Chen, L. & Brilakis, I. “Assessing dynamic congestion risks of flood-disrupted transportation network systems through time-variant topological analysis and traffic demand dynamics.” Advanced Engineering Informatics 62, 102672 (2024). [https://doi.org/10.1016/j.aei.2024.102672](https://doi.org/10.1016/j.aei.2024.102672)
11. S11 — Chen, G., Van Woensel, T., Xu, J., Luo, Y. & Li, Y. “Assessing movement-specific resilience of a signalized road network under lane-level cascading failure.” Physica A 654, 130154 (2024). [https://doi.org/10.1016/j.physa.2024.130154](https://doi.org/10.1016/j.physa.2024.130154)
12. S12 — Du, J., Cui, J., Ren, G., Thompson, R. G. & Zhang, L. “Cascading failures and resilience evolution in urban road traffic networks with bounded rational route choice.” Physica A 664, 130456 (2025). [https://doi.org/10.1016/j.physa.2025.130456](https://doi.org/10.1016/j.physa.2025.130456)
13. S13 — Song, J., Wang, Y. & Yan, Z. “Cascading failure dynamics in integrated multimodal urban transport networks.” npj Urban Sustainability (2026). [https://doi.org/10.1038/s42949-026-00476-0](https://doi.org/10.1038/s42949-026-00476-0)
14. S14 — Ai, Q. et al. “Daily resilience of urban road transportation systems: Assessment, enhancement, and recovery.” Reliability Engineering & System Safety 275, 112788 (issue-assigned 2026). [https://doi.org/10.1016/j.ress.2026.112788](https://doi.org/10.1016/j.ress.2026.112788)
15. S15 — Azargoshasbi, R., Ansari Esfeh, M. & Kattan, L. “Urban road network resilience assessment framework: Integrating spatiotemporal analysis with the resilience triangle and temporal performance indicators.” Reliability Engineering & System Safety 266, 111742 (2026). [https://doi.org/10.1016/j.ress.2025.111742](https://doi.org/10.1016/j.ress.2025.111742)
16. S16 — Wang, Z., Zheng, Z., Chen, X., Ma, W. & Yang, H. “Modeling the evolution of incident impact in urban road networks by leveraging the spatiotemporal propagation of shockwaves.” Transportation Research Part C 164, 104668 (2024). [https://doi.org/10.1016/j.trc.2024.104668](https://doi.org/10.1016/j.trc.2024.104668)
17. S17 — Marzban, R., Akbarzadeh, M., Kouvelas, A. & Corman, F. “Probing urban road network congestion propagation and dissipation.” Transportation Research Interdisciplinary Perspectives 36, 101839 (2026). [https://doi.org/10.1016/j.trip.2026.101839](https://doi.org/10.1016/j.trip.2026.101839)
18. S18 — Wang, W. et al. “Urban road network resilience under emergencies: a microscopic simulation framework.” Transportation Research Part D 151, 105158 (2026). [https://doi.org/10.1016/j.trd.2025.105158](https://doi.org/10.1016/j.trd.2025.105158)
19. S19 — Zhang, Y., Hong, Y., Gao, S. & Raubal, M. “Bidirectional yet asymmetric causality between urban systems and traffic dynamics in 30 cities worldwide.” Nature Communications 17, 4671 (2026). [https://doi.org/10.1038/s41467-026-71377-0](https://doi.org/10.1038/s41467-026-71377-0)
20. S20 — Tao, W. et al. “Resilience assessment and enhancement of urban road networks subject to traffic accidents: a network-scale optimization strategy.” Journal of Intelligent Transportation Systems 28, 494–510 (2024; online 2022). [https://doi.org/10.1080/15472450.2022.2141119](https://doi.org/10.1080/15472450.2022.2141119)
21. S21 — Wei, L., Ampountolas, K., Hirrle, A. & Wang, M. “Hierarchical Predictive Control of Network Traffic Signals Using Link Transmission Model With Queue Dynamics.” IEEE Transactions on Intelligent Transportation Systems 26, 16391–16404 (2025). [https://doi.org/10.1109/TITS.2025.3568869](https://doi.org/10.1109/TITS.2025.3568869)
22. S22 — Li, L. & Jabari, S. E. “Position weighted backpressure intersection control for urban networks.” Transportation Research Part B 128, 435–461 (2019). [https://doi.org/10.1016/j.trb.2019.08.005](https://doi.org/10.1016/j.trb.2019.08.005)
23. S23 — Varaiya, P. “Max pressure control of a network of signalized intersections.” Transportation Research Part C 36, 177–195 (2013). [https://doi.org/10.1016/j.trc.2013.08.014](https://doi.org/10.1016/j.trc.2013.08.014)
24. S24 — Noaeen, M., Mohajerpoor, R., Far, B. H. & Ramezani, M. “Real-time decentralized traffic signal control for congested urban networks considering queue spillbacks.” Transportation Research Part C 133, 103407 (2021). [https://doi.org/10.1016/j.trc.2021.103407](https://doi.org/10.1016/j.trc.2021.103407)
25. S25 — Le, T., Vu, H. L., Nazarathy, Y., Vo, Q. B. & Hoogendoorn, S. “Linear-quadratic model predictive control for urban traffic networks.” Transportation Research Part C 36, 498–512 (2013). [https://doi.org/10.1016/j.trc.2013.06.021](https://doi.org/10.1016/j.trc.2013.06.021)
26. S26 — Sadraddini, S. & Belta, C. “A Provably Correct MPC Approach to Safety Control of Urban Traffic Networks.” American Control Conference (2016). [https://doi.org/10.1109/ACC.2016.7525158](https://doi.org/10.1109/ACC.2016.7525158)
27. S27 — Xu, T., Bika, Y. & Levin, M. W. “An approximate position-weighted back-pressure traffic signal control policy for traffic networks.” Transportmetrica A (2025). [https://doi.org/10.1080/23249935.2025.2509089](https://doi.org/10.1080/23249935.2025.2509089)
28. S28 — Xiang, Q. et al. “Traffic Signal Control with Deep Reinforcement Learning Toward Enhanced Resilience of Urban Road Networks.” Engineering, in press (2026). [https://doi.org/10.1016/j.eng.2026.05.016](https://doi.org/10.1016/j.eng.2026.05.016)
29. S29 — Jia, S., Wong, S. C. & Wong, W. “Network-wide adaptive signal control with partial connectivity: A stochastic optimization model for uncertain vehicle locations.” Transportation Research Part B 206, 103413 (2026). [https://doi.org/10.1016/j.trb.2026.103413](https://doi.org/10.1016/j.trb.2026.103413)
30. S30 — Arora, N. et al. “Urban congestion relief experiments through routing-app interventions.” Nature Cities 3, 591–598 (2026). [https://doi.org/10.1038/s44284-026-00443-x](https://doi.org/10.1038/s44284-026-00443-x)
31. S31 — Wu, K. et al. “Big-data empowered traffic signal control could reduce urban carbon emission.” Nature Communications 16, 2013 (2025). [https://doi.org/10.1038/s41467-025-56701-4](https://doi.org/10.1038/s41467-025-56701-4)
32. S32 — Mercader, P., Uwayid, W. & Haddad, J. “Max-pressure traffic controller based on travel times: An experimental analysis.” Transportation Research Part C 110, 275–290 (2020). [https://doi.org/10.1016/j.trc.2019.10.002](https://doi.org/10.1016/j.trc.2019.10.002)
33. S33 — Diakaki, C., Papageorgiou, M. & Aboudolas, K. “A multivariable regulator approach to traffic-responsive network-wide signal control.” Control Engineering Practice 10, 183–195 (2002). [https://doi.org/10.1016/S0967-0661%2801%2900121-6](https://doi.org/10.1016/S0967-0661%2801%2900121-6)
34. S34 — Gupta, N., Patil, G. R. & Vu, H. L. “Efficacy of decentralized traffic signal controllers on stabilizing heterogeneous urban grid network.” Communications in Transportation Research 4, 100137 (2024). [https://doi.org/10.1016/j.commtr.2024.100137](https://doi.org/10.1016/j.commtr.2024.100137)
35. S35 — Gayah, V. V., Gao, X. & Nagle, A. S. “On the impacts of locally adaptive signal control on urban network stability and the Macroscopic Fundamental Diagram.” Transportation Research Part B 70, 255–268 (2014). [https://doi.org/10.1016/j.trb.2014.09.010](https://doi.org/10.1016/j.trb.2014.09.010)
36. S36 — Han, M., Bai, W., Xu, S. & Jiang, X. “Evaluating safety resilience in urban roadway network: Investigating the impact of different traffic control measures.” Journal of Transportation Safety & Security (2026). [https://doi.org/10.1080/19439962.2026.2658475](https://doi.org/10.1080/19439962.2026.2658475)
37. S37 — Ni, Y.-C., Kouvelas, A. & Makridis, M. A. “Simulating link-level interrupted flow traffic dynamics and the comparison between different models for urban road networks.” Simulation Modelling Practice and Theory 147, 103252 (2026). [https://doi.org/10.1016/j.simpat.2026.103252](https://doi.org/10.1016/j.simpat.2026.103252)
38. S38 — Zoabi, R., Jabari, S. E. & Haddad, J. “On the stability of decentralized max-pressure traffic signal control.” Transportation Research Part C 194, 105764 (issue-assigned 2027; official page available by cutoff). [https://doi.org/10.1016/j.trc.2026.105764](https://doi.org/10.1016/j.trc.2026.105764)
39. S39 — Li, M. et al. “OverFlowLight: Real-Time Gridlock Prevention and Traffic Signal Optimization for Urban Intersections.” arXiv preprint (2026). [https://arxiv.org/abs/2606.27381](https://arxiv.org/abs/2606.27381); [https://doi.org/10.48550/arXiv.2606.27381](https://doi.org/10.48550/arXiv.2606.27381)
40. S40 — Seo, T. “End-to-end differentiable network traffic simulation with dynamic route choice.” arXiv preprint (2026). [https://arxiv.org/abs/2604.11380](https://arxiv.org/abs/2604.11380); [https://doi.org/10.48550/arXiv.2604.11380](https://doi.org/10.48550/arXiv.2604.11380)
41. S41 — Zhu, L., Zhang, Q., Jian, X. & Yang, Y. “Graph convolutional network for traffic incidents duration classification.” Engineering Applications of Artificial Intelligence 151, 110570 (2025). [https://doi.org/10.1016/j.engappai.2025.110570](https://doi.org/10.1016/j.engappai.2025.110570)
42. S42 — Bian, Z., Zuo, D., Ozbay, K. & Gao, J. “Adaptive prediction of traffic incident duration using change detection and Bayesian networks.” Transportmetrica A (2025). [https://doi.org/10.1080/23249935.2025.2467743](https://doi.org/10.1080/23249935.2025.2467743)
43. S43 — Gu, Y., Zhang, H., Han, L. D. & Khattak, A. “Modeling spatiotemporal heterogeneity in interval-censored traffic incident time to normal flow by leveraging crowdsourced data.” Accident Analysis & Prevention 195, 107406 (2024). [https://doi.org/10.1016/j.aap.2023.107406](https://doi.org/10.1016/j.aap.2023.107406)
44. S44 — Guo, Y., Li, M., Li, K., Li, H. & Li, Y. “Unraveling the determinants of traffic incident duration: A causal investigation using the framework of causal forests with debiased machine learning.” Accident Analysis & Prevention 208, 107806 (2024). [https://doi.org/10.1016/j.aap.2024.107806](https://doi.org/10.1016/j.aap.2024.107806)
45. S45 — Peddiraju, S. S., Harapanahalli, K., Andert, E. & Shrivastava, A. “IncidentNet: Traffic Incident Detection, Localization and Severity Estimation with Sparse Sensing.” arXiv preprint (2024). [https://arxiv.org/abs/2408.00996](https://arxiv.org/abs/2408.00996); [https://doi.org/10.48550/arXiv.2408.00996](https://doi.org/10.48550/arXiv.2408.00996)
46. S46 — Bin Zulqarnain, A., Buckelew, J., Talusan, J. P., Mukhopadhyay, A. & Dubey, A. “TRACE: Traffic Response Anomaly Capture Engine for Localization of Traffic Incidents.” IEEE SMARTCOMP (2025). [https://doi.org/10.1109/SMARTCOMP65954.2025.00067](https://doi.org/10.1109/SMARTCOMP65954.2025.00067)
47. S47 — Tran, T., He, D., Kim, J. & Hickman, M. “MSGNN: A Multi-structured Graph Neural Network model for real-time incident prediction in large traffic networks.” Transportation Research Part C 156, 104354 (2023). [https://doi.org/10.1016/j.trc.2023.104354](https://doi.org/10.1016/j.trc.2023.104354)
48. S48 — Liu, G., Jin, H., Li, J., Hu, X. & Li, J. “A Bayesian deep learning method for freeway incident detection with uncertainty quantification.” Accident Analysis & Prevention 176, 106796 (2022). [https://doi.org/10.1016/j.aap.2022.106796](https://doi.org/10.1016/j.aap.2022.106796)
49. S49 — Shi, R., Mo, Z. & Di, X. “Physics-Informed Deep Learning for Traffic State Estimation: A Hybrid Paradigm Informed By Second-Order Traffic Models.” AAAI 35, 540–547 (2021). [https://doi.org/10.1609/aaai.v35i1.16132](https://doi.org/10.1609/aaai.v35i1.16132)
50. S50 — Zhang, J. et al. “Physics-informed deep learning for traffic state estimation based on the traffic flow model and computational graph method.” Information Fusion 101, 101971 (2024). [https://doi.org/10.1016/j.inffus.2023.101971](https://doi.org/10.1016/j.inffus.2023.101971)
51. S51 — De Ryck, T., Mishra, S. & Molinaro, R. “wPINNs: Weak Physics Informed Neural Networks for Approximating Entropy Solutions of Hyperbolic Conservation Laws.” SIAM Journal on Numerical Analysis 62, 811–841 (2024). [https://doi.org/10.1137/22M1522504](https://doi.org/10.1137/22M1522504)
52. S52 — Huang, A. J. & Agarwal, S. “Physics-Informed Deep Learning for Traffic State Estimation: Illustrations With LWR and CTM Models.” IEEE Open Journal of Intelligent Transportation Systems 3, 503–518 (2022). [https://doi.org/10.1109/OJITS.2022.3182925](https://doi.org/10.1109/OJITS.2022.3182925)
53. S53 — Oubarka, I. et al. “Weak and entropy physics-informed neural networks for conservation laws.” arXiv preprint (2026). [https://arxiv.org/abs/2603.24819](https://arxiv.org/abs/2603.24819); [https://doi.org/10.48550/arXiv.2603.24819](https://doi.org/10.48550/arXiv.2603.24819)
54. S54 — Gao, Q., Huang, K. & Di, X. “Efficient Weak-Entropy PINN for Solving Hyperbolic Conservation Laws.” arXiv preprint (2026). [https://arxiv.org/abs/2608.10389](https://arxiv.org/abs/2608.10389); [https://doi.org/10.48550/arXiv.2608.10389](https://doi.org/10.48550/arXiv.2608.10389)
55. S55 — Ždrale, D. et al. “HypNO: A Graph-Based Neural Operator with Physics-Informed Message Passing for Hyperbolic Conservation Laws.” arXiv preprint (2026). [https://arxiv.org/abs/2607.20541](https://arxiv.org/abs/2607.20541); [https://doi.org/10.48550/arXiv.2607.20541](https://doi.org/10.48550/arXiv.2607.20541)
56. S56 — Jiang, J., Lv, S. & Chen, J. “A Structure-Preserving Graph Neural Solver for Parametric Hyperbolic Conservation Laws.” arXiv preprint (2026). [https://arxiv.org/abs/2604.15617](https://arxiv.org/abs/2604.15617); [https://doi.org/10.48550/arXiv.2604.15617](https://doi.org/10.48550/arXiv.2604.15617)
57. S57 — Li, Z., Wang, T., Zou, G., Wang, R. & Li, Y. “Physics-informed deep operator network for traffic state estimation.” arXiv preprint (2025). [https://arxiv.org/abs/2508.12593](https://arxiv.org/abs/2508.12593); [https://doi.org/10.48550/arXiv.2508.12593](https://doi.org/10.48550/arXiv.2508.12593)
58. S58 — Liu, L., Jin, Z. & Choi, S. “PMA-Diffusion: A physics-guided mask-aware diffusion framework for traffic state estimation from sparse observations.” Transportation Research Part C 190, 105801 (2026). [https://doi.org/10.1016/j.trc.2026.105801](https://doi.org/10.1016/j.trc.2026.105801)
59. S59 — Wang, T. et al. “Knowledge-data fusion oriented traffic state estimation: A stochastic physics-informed deep learning approach.” Transportation Research Part C 182, 105422 (2026). [https://doi.org/10.1016/j.trc.2025.105422](https://doi.org/10.1016/j.trc.2025.105422)
60. S60 — Yu, H. et al. “Physics-Informed Deep Learning for Traffic State Estimation on Freeways: A Comprehensive Comparative Study.” IEEE Transactions on Intelligent Transportation Systems (2026). [https://doi.org/10.1109/TITS.2025.3642303](https://doi.org/10.1109/TITS.2025.3642303)
61. S61 — Ramachandra, R. B., Ghosh, B. & Pakrashi, V. “Instabilities in car following and multi-anticipative car following models.” Nonlinear Dynamics 114, 134 (2026). [https://doi.org/10.1007/s11071-025-11999-z](https://doi.org/10.1007/s11071-025-11999-z)

### 官方数据与平台（6）

62. S62 — Ma, Q. et al. “City-scale high-resolution traffic datasets with refined networks for hierarchical traffic control.” Scientific Data 13, 547 (2026); Figshare data DOI linked by the article. [https://doi.org/10.1038/s41597-026-06892-2](https://doi.org/10.1038/s41597-026-06892-2)
63. S63 — Loder, A., Ambühl, L. & Menendez, M. “UTD19.” ETH Zurich Research Collection (2020). [https://doi.org/10.3929/ethz-b-000437802](https://doi.org/10.3929/ethz-b-000437802)
64. S64 — I-24 MOTION team. “I-24 MOTION data documentation.” Official GitHub repository. [https://github.com/I24-MOTION/I24M_documentation](https://github.com/I24-MOTION/I24M_documentation)
65. S65 — U.S. Federal Highway Administration. “Next Generation Simulation (NGSIM).” [https://ops.fhwa.dot.gov/trafficanalysistools/ngsim.htm](https://ops.fhwa.dot.gov/trafficanalysistools/ngsim.htm)
66. S66 — California Department of Transportation. “Performance Measurement System (PeMS) Data Source.” [https://dot.ca.gov/programs/traffic-operations/mpr/pems-source](https://dot.ca.gov/programs/traffic-operations/mpr/pems-source)
67. S67 — State of New York. “511 NY Events: Beginning 2010.” [https://data.ny.gov/Transportation/511-NY-Events-Beginning-2010/ah74-pg4w/about_data](https://data.ny.gov/Transportation/511-NY-Events-Beginning-2010/ah74-pg4w/about_data)

### 官方期刊范围与科学标准（10）

68. S68 — Nature. “Journal Information.” [https://www.nature.com/nature/journal-information](https://www.nature.com/nature/journal-information)
69. S69 — Nature. “Policies and Processes: Criteria for publication.” [https://www.nature.com/nature/for-referees/policies-and-processes](https://www.nature.com/nature/for-referees/policies-and-processes)
70. S70 — Nature. “Formatting guide.” [https://www.nature.com/nature/for-authors/formatting-guide](https://www.nature.com/nature/for-authors/formatting-guide)
71. S71 — Nature Communications. “Aims & Scope.” [https://www.nature.com/ncomms/aims](https://www.nature.com/ncomms/aims)
72. S72 — Nature Communications. “Writing your report: Criteria for publication.” [https://www.nature.com/ncomms/for-reviewers/writing-your-report](https://www.nature.com/ncomms/for-reviewers/writing-your-report)
73. S73 — Nature Cities. “Aims & Scope.” [https://www.nature.com/natcities/aims](https://www.nature.com/natcities/aims)
74. S74 — Communications Engineering. “Aims & Scope.” [https://www.nature.com/commseng/aims](https://www.nature.com/commseng/aims)
75. S75 — Communications Engineering. “Applied Science and Engineering Research.” [https://www.nature.com/commseng/submit/applied-science-research](https://www.nature.com/commseng/submit/applied-science-research)
76. S76 — Nature Computational Science. “Aims & Scope.” [https://www.nature.com/natcomputsci/natcomputsci/natcomputsci/about/aims](https://www.nature.com/natcomputsci/natcomputsci/natcomputsci/about/aims)
77. S77 — Communications Physics. “Aims & Scope.” [https://www.nature.com/commsphys/aims](https://www.nature.com/commsphys/aims)

---

审计口径：所有数值与结论均归属于相应一手来源；本项目尚未产生可被这些来源替代或支持的现实结果。后续若预印本正式发表、题名/作者/结论变化，必须在新的带日期监测文档中记录，不得回写本快照以制造事后一致性。
