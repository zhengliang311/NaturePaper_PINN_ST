# CASCADE-PINN：极端扰动下城市路网回溢级联

## 当前首篇真实城市路线与入口（2026-11-11）

用户已要求以真实城市证据重新组织首篇，当前入口为[研究方案](docs/first_paper_real_city_research_plan_2026-11-10.md)与[执行管线](docs/first_paper_real_city_execution_pipeline_2026-11-10.md)。当前顺序是先取得公开原件，再核同一事件、同一有向路网与同一时间窗，最后选择城市和实验；不预定Portland/Pasadena，不默认联系机构。

最新[城市总盘点](docs/audits/real_city_asset_inventory_and_next_steps_2026-11-11.md)已汇合三路补充元数据：Darmstadt事故前进城绕行改变上游空间联结，静态信号点位仍缺检测方向；Melbourne4560单件未取得；Bangkok仅为人工观测专项，7月资料不与11月自动日志拼接，三包共同窗口未读。三份新摘要已保存，未本地分析交通响应。此前Portland、Nagoya、Toronto的用途判断保留，不重做。本轮无新服务器或调度任务；既有SSH安全拒绝未解除，不能据此称GPU2宕机。E0同事件独立传播链仍未闭合，E1–E5未运行，四片段上限不增，不启动全城仿真。

用户确认的当前重点是先形成同一真实事件的证据链，再确定核心城市。联结优先不等于主验证城市已选定，四片段只是E0开发上限而非正式样本规模。独立传播端点先于大规模建模，合法动作与完整方向需求依据并行准备；按用途取舍，不因单例缺失否定全城，也不为城市数量扩实验。下一交付是E0的事件级用途结论；有证据的模块可先推进，三问尚缺的连接如实保留。

主线仍为供给受损的传播边界、当时信息的识别边界和不转移方向伤害的服务重新分配。旧人工实验仅供内部方法借鉴，无论有无借鉴价值均不进入后续首篇主文、补充材料及其科学Source Data；原结果和旧稿保留为历史资产。PINN不必胜出，旧方法、400事件与教程准备不自动重开。真实经验、城市约束模型反事实与现场控制结论分别评价。下方历史入口和结果保留，不作为当前待办。

## 历史首篇范围与入口（2026-10-13）

主问题：局部供给损失在什么条件下由局部排队扩展为跨路口回溢；仅凭当时信息能否识别传播与恢复；合法信号调整能否减少完整需求的总体损失，而不把伤害转给其他方向？

当前任务只围绕传播边界、信息边界、干预边界推进。优先读取[研究方案顶部首篇范围修订](极端扰动下城市路网级联_机制-物理智能测量双核心科学研究方案_v2.2.md)、[SOP顶部首篇执行路径](极端扰动路网级联_机制-物理智能测量双轨统一执行管线SOP_v2.2.md)及[当前具体安排](docs/audits/research_refocus_and_next_step_2026-10-11.md)。PINN 不必胜出，原方法和旗舰目标尚未完成的仍未完成。

已有两信号物理参考、四封闭时长机制结果、观测等价与目标误差界、H/data 开发比较及完整尝试需求时间损失读出。[同输入传播记忆比较](docs/audits/t1_propagation_memory_result_2026-10-13.md)也已完成，区分出清障后 J1 受限所需的传播记忆。这些仍未构成三问的联合验证；下一项转向与决策相连的诚实不确定性，强 R 数值充分性、独立校准评价、合法竞争交通流与动作约束、现实同日联结仍有缺口。当前没有等待中的作业，不重启已完成研究。下文按时间保留历史背景、结果和当时建议，不作为当前待办列表。

## 历史总纲与开发记录

本仓库研究突发、局部、可定位的道路供给损失何时经有限存储、节点接收能力下降、排队回溢和行为改道演化为网络级运营崩塌，以及这种风险能否被事前测量并安全干预。

范围定义：本项目中的“网络”或“路网”仅指道路交通网络（路段、交通节点、转向关系、车辆流与信号控制），不涉及计算机网络、网络攻击、漏洞利用或渗透测试。文中的“反证”“压力测试”和“完整性核验”均指道路交通模型的科学反证与数值软件质量检查。

当前状态：`DRAFT / P0`。研究方向经审计判定为**有条件科学可行**，但现实数据、主终点、城市角色、统计功效和确认性阈值尚未冻结，因此任何 Gate 均不得视为已经通过，也不得作 Nature 级结论。

2026-09-13：规范化三路口 CTM 已完成道路回流、转向互阻与中点断环的匹配机制对照；独立 SUMO
ON/CUT 路线因无事件微观基准不能匹配而结束，同一闭合路网的固定入口计量试验则在两种车道
结构中都只形成 C 点停车暴露和局部延误、未形成 B--A 持续接收约束，故计量臂按事前规则未运行。
这把既有结果限定为小网络中回流拓扑与转向互阻的条件性交互，不支持城市路网级联或控制韧性
主张。详见[中点断环对照审计](docs/audits/m_core_recirculation_cut_pilot_2026-09-13.md)与
[SUMO 入口计量审计](docs/audits/m_core_recirculation_identity_metering_design_2026-09-13.md)。

同日的 USDOT CV Pilot 公开 schema 探针确认 Tampa BSM/TIM/SPaT 样本没有共同时间包络、共同
RSU 或公开 MAP-message 数据集，NYC EVENT 也不提供精确供给损失与恢复端点。公开样本可用于
接口和局部物理开发，但不能组成现实旗舰证据链；下一步优先申请同窗完整消息与独立运营事件
资料，并并行开展一次非自适应、无控制的 CTM--SUMO 传播易感性反证。项目工作方式见
[AGENTS.md](AGENTS.md)，数据结论见[公开样本探针](docs/audits/usdot_cvp_public_schema_probe_2026-09-13.md)。

该机制反证的 24 条 G2/G3 CTM 条件已在 GPU2 的单个 CPU 进程中完整执行。16 个事件—参考
对照全部技术有效，8 个物理事件条件中 1 个为 K1、7 个为 K2，且全部 G2/G3 定性判定一致。
相同 `psi` 可以产生不同传播深度，匹配 `chi` 也不能复原传播时刻与储存响应，说明单一服务
缺口或共享车道强迫坐标都不充分；这一结果不能归因为纯回流份额效应。由于事件后服务没有
消散裕度，本矩阵不评价恢复能力。SUMO 传播条件仍须等待独立绿时—实现服务映射成立后才能
执行。详见[事件传播易感性结果](docs/audits/m_core_event_propagation_susceptibility_result_2026-09-13.md)。

SUMO 迁移前的 51 点 PRIMARY 饱和放行表征已在 GPU2 完成，331,500 个仿真步和 51/51
个容量点均技术有效。实测容量呈离散台阶；`phi=0, delta=0.4` 的 200 辆/1200 s 基准目标
最近可构造为 202.5 辆，超过既定 2 辆容差，另一项 100 辆目标也不可用。因此关闭精确服务
匹配路线，不执行复合序列和连续路由传播矩阵。详见[SUMO 服务映射结果](docs/audits/m_core_event_propagation_sumo_service_mapping_result_2026-09-14.md)。

精确服务匹配失败后，新的结果前迁移反证改用该 51 点实测容量台阶构造每周期一侧的下、上
可实现服务包络。四条饱和复合序列必须先保持累计服务前缀方向，随后才允许运行两个无事件
基准和四个事件路网条件；任一组成下包络与上包络给出不同传播类别，即终止当前跨生成器
机制主张。GPU2 正式运行中四条饱和程序全部通过；`phi=0` 无事件臂为 K0，但 `phi=0.5`
无事件臂在分析窗出现六段持续 B 约束并成为 K1，故按规则停止且四条事件臂未运行。实际
执行 36,000 个 SUMO 步。该结果表明精确平均服务、零容量余量的离散脉冲基线本身不满足
无事件物理有效性，原 CTM 传播对照没有获得 SUMO 支持。随后两个逐周期最小上包络无事件臂
都恢复为 K0，但同源日志恢复显示分析窗内仍有红灯急停/急减速，且静态信号程序漏掉实际使用
连接的绿灯；回流入口也未实现冻结配置要求的等优先合流。因此 K0 只保留为可重复诊断，状态
为微观物理有效性未解决，CTM 迁移仍不授权。下一步必须引入物理黄灯和 zipper 等优先合流，
并在修复网络上重新标定饱和服务；旧无黄灯容量台阶不得复用。详见
[SUMO 服务包络迁移结果](docs/audits/m_core_event_propagation_sumo_service_envelope_result_2026-09-20.md)与
[无事件服务余量结果](docs/audits/m_core_event_propagation_sumo_baseline_service_margin_result_2026-09-20.md)。
物理修复与黄灯后服务重标定已经结果前固定：C 使用 `GG→Gy→Gr` 三态和按 0.2 s 步长向上
取整的 2.0 s 黄灯，A 改为两入口等 50 m 可见距离的 zipper 合流；先做 1,000 步技术见证，
再独立测量 21 个新服务点，最后运行四个无事件服务包络臂。总预算至多 26 次、161,500 个
SUMO 步，任一道路交通物理 warning 均停止后续阶段，且本轮不运行事件臂。详见
[SUMO 物理修复与重标定设计](docs/audits/m_core_event_propagation_sumo_physical_recalibration_design_2026-09-20.md)。

现实数据访问复核显示 Melbourne 和 TfNSW 的动态事件接口仍需要凭据，而 NDW 当前事件报告、
测点配置与分钟速度—流量提供匿名官方直链。因此下一项现实数据工作已收窄为一次 NDW 单快照、
单事件、结果中立候选联结探针：事件在查看测点覆盖和交通数值前固定，联结失败后不换事件，
原始压缩产品只在服务器临时处理。正式单次运行中，固定事故报告 3 km 内有 69 个具备分钟
`anyVehicle` 流量—速度配置的测点，最近仅 97.2 m，但 0 个站点具有可按冻结规则解析的方向，
因此结果为方向联结未建立；未读取交通结果，也未更换事件或放宽半径。该结果不证明事件真值、
道路方向拓扑、事件效应、传播或恢复。详见
[NDW 可联结性探针](docs/audits/ndw_current_event_linkability_probe_2026-09-20.md)。

为判定这个方向缺口是否存在官方、结果中立的解除路径，下一项工作已固定为旧版 NDW 测点表
元数据探针：只检查上一摘要保留的三个 exact ID 是否同时具有结构化 `measurementSide`、道路
引用和一致坐标，不读取交通数值，也不依据 `hrl/hrr` 等设备名推断方向。该探针即使成功也不能
回溯升级上一快照；只能支持在新快照前冻结全候选映射。详见
[NDW 方向映射设计](docs/audits/ndw_legacy_direction_mapping_probe_2026-09-20.md)。

该元数据探针的修复后正式运行已完成：三个固定 exact ID 全部唯一命中，显示坐标完全一致，
并分别取得 `westBound/eastBound/eastBound` 与 VILD 位置码 `8108/8107/8107`。这确认了官方
方向映射可用，但不会回溯改变旧快照；现实数据下一步只能是新快照前固定的全候选映射与选站。

新的结果中立快照设计已实现：先对当前 v3 配置中的全部合格站点完成 exact-ID 旧版元数据
映射，之后才读取当前测量时钟并最后取得事件产品。候选站点对必须共享完全相同的
`(specificLocation, measurementSide)`，按固定空间顺序选择一次，交通值无效时不换站；
`measurementSide` 不提供沿路里程，因此不定义上下游。当前只有 9 项本地合同测试，尚未运行
服务器快照。详见[NDW 全候选结构化联结设计](docs/audits/ndw_current_structured_linkability_probe_2026-09-20.md)。

该新快照已完成：20,531 个当前候选全部 exact-ID 命中且坐标一致，16,161 个具有可用结构化
方向。固定事件 3 km 内有 45 个可用映射站点，其中 3 个方向相容，但没有两个共享完全相同的
`(specificLocation, measurementSide)`，故交通值未读取。下一步不是重复快照碰运气，而是先引入
官方 VILD/OpenLR 有向连接，在结果前定义不同拓扑位置和站点顺序。详见
[NDW 全候选结构化联结结果](docs/audits/ndw_current_structured_linkability_result_2026-09-20.md)。

下一项 NDW 工作已经收窄为 metadata-only 有向拓扑序列：六个固定 UTC 快照跨 30 h，先选择
事件再按 episode 去重，不换次名事件，也不因首个阳性提前停止。站点与事件必须同属正式有效的
VILD `8/6.13/A`，只沿 `POS_OFF/NEG_OFF` successor 放置为不同拓扑位置；道路名称、编号和
坐标投影均不作替代。`affectedDirection=opposite/both` 在缺少官方反向位置转换时保留为明确
非联结结果。服务器端 VILD DBF 内容预检已确认 11,939 个唯一位置号，并依据官方手册从实际
25 种 P 类型中冻结 23 种链点、排除 `P3.7/P3.8` 浮动点位；正式解析得到 9,768 节点的闭合
有向图。单时点、调度器及既有 NDW 回归共 70 项通过，v0.3 完全没有交通值读取入口。正式六
时点序列尚未开始。详见
[NDW 有向拓扑序列设计](docs/audits/ndw_metadata_directed_linkability_sequence_design_2026-09-20.md)与
[VILD DBF 内容预检结果](docs/audits/ndw_vild_dbf_content_preflight_result_2026-09-20.md)。

计算环境被视为数值测量条件而非科学样本。CPU/GPU、操作系统、SUMO/TraCI、
Python/科学库和确定性策略的差异必须通过预先定义的成对机器敏感性设计、等价性区间
与单元级异质性检查；机器、设备和随机种子都不增加科学样本量。在正式机器证据与
等价性判据闭合前，禁止把不同机器输出当作同分布重复并直接汇总。

T0 的跨临界三角 LWR 稀疏波已在 CPU1 完成一次固定开发运行：50、100、200
单元网格的终时刻 L1 误差严格下降，最细/最粗误差比为 0.511，质量和逐步账本
残差保持在数值精度范围内。该结果补齐了单路段解析熵解的一个基础验证场景，
但尚无物理时间尺度、独立实现或道路网络证据，因此不改变 G3 及正式研究状态。
详见[T0 稀疏波数值结果](docs/audits/t0_rarefaction_development_result_2026-09-14.md)。

物理量纲三路段切片已在 GPU1 的 CPU 进程中完成独立累计曲线 LTM 与 50 m、
25 m Godunov-CTM 的 90 min 比较。质量守恒、硬约束、公共累计曲线、恢复尾段
和细网格逐指标不劣均成立；但 50 m CTM 的源端受限开始时刻相对 LTM 早 17 s，
超过固定的 12 s 容限，结果保留为开发 HOLD。解析激波时序及近一阶网格收敛
支持粗网格欠分辨解释。后续单独运行的 12.5 m、0.5 s 事件臂把解析时序误差从
25 m 的 8.714 s 降至 4.214 s，连续两级加密的观测阶约为 1.02 和 1.05；旧 HOLD
保持不变，该新结果也不支持放宽旧容限或升级 G3。
详见[T0 物理量纲 CTM--LTM 结果](docs/audits/t0_physical_ltm_ctm_vertical_slice_result_2026-09-19.md)。
网格加密结果见[12.5 m CTM 开发结果](docs/audits/t0_physical_ctm_refinement_result_2026-09-19.md)。

五路段 T1 合流—分流物理参考已完成独立累计曲线 LTM、50 m CTM 和 25 m CTM 的
无事件/事件六次服务器求解。全部 14 项预设判据成立；PRIMARY 与合流受限时刻相对解析值的
误差从 50 m 的 12.4/16.0 s 降至 25 m 的 5.4/7.0 s，最大公共曲线差从 2.0773 veh
降至 1.0173 veh。三个求解器也一致否定了“恢复可避免源边界受限”的辅助预期：局部激波
计算表明源路段拥堵前沿与恢复信息最早均在约 2340 s 到达相应上游位置。该反证已保留，
全网总超额存量不再被用作波前位置判据；结果仍只构成同一 LWR 假设下的合成开发证据。
详见[T1 合流—分流设计](docs/audits/t1_physical_merge_diverge_ltm_ctm_design_2026-09-19.md)与
[T1 合流—分流结果](docs/audits/t1_physical_merge_diverge_ltm_ctm_result_2026-09-19.md)。

基于该独立 LTM，下一项合成工作已固定为训练逆模型前的有限候选集合可辨识性反证：27 个
供给损失—恢复剖面、五个分钟质量流通道、一个固定 20% 稀疏异步掩码和全观测信息上界。
它只检验同模型离散候选库能否随可用信息收缩，不构成连续参数、现实缺失机制或 PINN 性能
证据；目前仅有八项本地合同测试，尚无交通演化结果。详见
[T1 稀疏异步有限集合设计](docs/audits/t1_sparse_async_finite_identifiability_design_2026-09-20.md)。

该设计的唯一正式 GPU1 运行已完成 27 个候选和 97,200 个求解步，全部候选物理有效。固定稀疏
兼容集合在 1500/2100/2700/3600 s 的大小为 `9/6/1/1`，与全观测信息上界相同；2700 s
起联合真值成为单例。结论只适用于同一 LTM、离散候选库和单一固定掩码，不证明连续、离格、
现实缺失或独立生成器下的可辨识性。详见
[T1 稀疏异步有限集合结果](docs/audits/t1_sparse_async_finite_identifiability_result_2026-09-20.md)。

为检验该单例是否依赖同一求解器自洽，下一项固定实验改由已核验的 25 m Godunov-CTM 生成一次
外部参考观测，仍由独立累计曲线 LTM 生成原 27 个候选。网络、需求、事件、五通道分钟计数、
固定稀疏异步掩码、issue time 与 `±0.5 veh` 包络均不改变；全观测终点为空、排除目标或非单例
时停止逆模型开发，不增补网格、候选、传感器或容限。当前 9 项本地测试只验证软件合同，尚未
推进服务器交通演化。详见
[T1 CTM→LTM 跨生成器设计](docs/audits/t1_ctm25_ltm_cross_generator_identifiability_design_2026-09-20.md)。

该跨生成器正式运行已完成一次 25 m CTM 和 27 个 LTM 候选，实际 100,800 个求解步与固定预算
完全一致，全部硬约束违例为零。稀疏与全观测兼容集合仍按 `9/6/1/1` 收缩并在 2700 s 起成为
在格真值单例，说明同模型结果不是单纯的同求解器自洽；但全观测终点最大残差为 `0.480769 veh`，
距固定 `0.5 veh` 包络仅 `0.019231 veh`。因此下一步转向未知需求混淆反证，不放宽包络，也不
直接训练逆模型。详见
[T1 CTM→LTM 跨生成器结果](docs/audits/t1_ctm25_ltm_cross_generator_identifiability_result_2026-09-20.md)。

下一项合成反证不使用任意需求倍率，而构造与供给损失具有相同准稳态下游通量的时变需求收缩。
固定候选库含 27 个供给损失剖面和 27 个流量等价需求剖面；先用解析恒等式、局部秩和既有稀疏
通道支持作零交通演化筛查，再以两个 LTM 目标行检验有限库内部结构。只有两个机制在全观测终点
均为各自目标单例，才允许运行两个外部 25 m CTM 参考。五通道、稀疏掩码、issue time 与
`±0.5 veh` 包络均不改变。当前 9 项本地公式与交通桩测试通过，尚无服务器交通结果。详见
[T1 供给—需求机制混淆设计](docs/audits/t1_supply_demand_mechanism_confusion_design_2026-09-20.md)。

该双机制实验的唯一正式 GPU1 运行已完成 54 个 LTM 候选和两个 25 m CTM 外部参考，实际
201,600 个求解步与固定预算一致，全部硬约束违例为零。两个参考臂的稀疏与全观测兼容集合
均按 `9/6/1/1` 收缩；从 1500 s 起只保留正确机制，2700 s 起为各自目标剖面单例。供给臂
全观测终点仍只余 `0.019231 veh` 的固定包络裕度，故结果只支持这个有限机制族在现有上下游
观测下的双向区分，不能外推到任意需求或仅有下游检测器的城市路网。详见
[T1 供给—需求机制混淆结果](docs/audits/t1_supply_demand_mechanism_confusion_result_2026-09-20.md)。

为直接检验这一结论对上游观测的依赖，新的结果前反证只保留 PRIMARY/BYPASS 出口和分流
PRIMARY movement 三个下游分钟计数，并精确切取原 seed `20260920` 掩码的对应三列，不重新
采样。全部 54 个 LTM 候选先检验两个目标行的下游信息结构；任一全观测终点不是各自目标
单例即停止且不运行 CTM，只有双目标单例才允许两个外部 25 m CTM 参考。最大预算仍为 56
次求解。正式运行中两个内部目标与两个外部 CTM 参考的稀疏/全观测集合仍全部按
`9/6/1/1` 收缩，最早时点即只保留正确机制，2700 s 起为目标剖面单例。因此该固定有限
问题不支持“必须有上游观测”的假设；这一结果不能外推到未知事件、连续参数或现实城市。
详见[T1 下游观测反证结果](docs/audits/t1_downstream_only_upstream_observation_necessity_counterexample_result_2026-09-20.md)。

下一个 T1 反证已把机制—恢复剖面移出原候选格点：两个机制共享一个 250 条轨迹的 LTM
响应张量，并用四个事前指定的离格剖面形成八个参考。每个参考、候选机制、信息设计和
issue time 都分别检查插值最优点与异参数单元竞争点；1500 s 只评价机制和严重度，恢复起点
与持续时间只在 3600 s 进入终点判据。超算 Stage A 完成 382 次唯一 LTM 求解后，64 个
评估行中 38 个失败；256 个提案有 17 个兼容分类翻转，其中 16 个是正确机制上的代理假接受，
精确—代理残差差最大为 3.56 veh。固定三线性张量因此终止作为科学判定器，CTM 运行数为零。
后续保持八个真值、观测和 0.5 veh 包络不变，只允许真值坐标不可知的确定性全局探索与精确
LTM 局部细化。新设计以每机制 256 个固定 Halton 点、两个主起点、两个空间分离竞争起点和
三层坐标 pattern refinement 构成有限预算搜索；全部兼容性与排序只读取 exact LTM。node001
正式运行的 64 行有 47 行通过、17 行失败，13 行把必然存在的同生成器真值误判为空集，另有
4 个需求收缩行找到相距较远但 residual 不超过 0.5 veh 的同机制替代解。错误机制搜索的最小
residual 为 2.043 veh，但正确机制假空集意味着当前算法尚不能部署。CTM 运行数为零。点真值
恢复主张因此终止；下一步改为机制族有限可行性与兼容参数集合跨度，并用不依赖 OG 坐标的新
holdout profiles 一次性验证。详见
[T1 离格响应张量挑战结果](docs/audits/t1_downstream_offgrid_tensor_trilinear_challenge_result_2026-09-20.md)与
[T1 exact-LTM 离格反演结果](docs/audits/t1_downstream_exact_ltm_offgrid_inversion_result_2026-09-20.md)，以及
[机制族可行性与参数集合设计](docs/audits/t1_downstream_mechanism_family_feasibility_extent_design_2026-09-20.md)。

机制族可行性实验随后在 node001 完成。32/32 个开发行全部只保留生成机制后，八个新剖面
组成的一次性留出集才被执行；64/64 个留出行同样只保留生成机制。留出集中错误机制有限搜索
的最小 residual 为 `2.043269 veh`，正确机制各行的最小 residual 最大为 `0.452667 veh`。
然而每行仍保留 48--983 个正确机制可行候选：1500 s 的归一化直径下界均为 1.0，3600 s
在 sparse/full 观测下的中位数分别为 `0.331720/0.096933`。实际完成 37,101 条唯一 LTM
轨迹，CTM 为零。结果因此只支持冻结有限搜索中的机制族分离和连续可行参数集合范围下界，
不支持连续域排除、参数唯一性、噪声或真实城市稳健性，也不构成 PINN 证据。详见
[机制族可行性与参数集合结果](docs/audits/t1_downstream_mechanism_family_feasibility_extent_result_2026-09-20.md)。

下一项结果前研究把同一固定有限集合估计器置于 16 条全新的 25 m Godunov-CTM 参考上，
比较 1500/3600 s 与 sparse/full 两种信息设计。八个 Latin-hypercube 剖面的恢复时刻和持续
时间已与 1 s CTM 网格严格对齐；两个机制各自只使用同一组 4,096 个 truth-blind Halton
候选，不做观测自适应局部搜索。完整运行必须闭合 16 条参考、64 个评估行、16 个事后同坐标
诊断和 128 条有限集合包含关系，并同时记录所有并存科学失败原因。设计尚未产生交通演化结果。
详见[T1 CTM--LTM 集合值序贯资格设计](docs/audits/t1_ctm25_ltm_set_valued_sequential_qualification_design_2026-09-20.md)。

该跨生成器研究已在 GPU2 完成全部 16 条 CTM 参考、8,208 条 exact-LTM 轨迹与 64 个
评估行，预算和物理条件均闭合。57 行仅保留正确机制，但供给损失的 3600 s 全信息终点有
7 行固定候选双空；事后同参数诊断将其区分为 5 行有限库遗漏和 2 行 CTM--LTM 同参数
残差超出固定包络，并发现 1 行稀疏信息的参数补偿。因此当前有限 Reference 估计器未取得
跨生成器序贯测量资格，不进入 R+ 或 Hybrid 的确认性比较。详见
[T1 CTM--LTM 集合值序贯结果](docs/audits/t1_ctm25_ltm_set_valued_sequential_qualification_result_2026-09-21.md)。
为区分 25 m CTM 离散误差与更持久的跨生成器差异，另在已消耗 XG01/XG06 失败病例及
XG02 对照上完成更细网格诊断。XG01/XG06 的全信息末时点同参数最大残差由
`0.586/0.608 veh` 随 25→12.5→6.25 m 网格细化降至 `0.147/0.153 veh`，
与 25 m CTM 离散误差贡献一致；这一已消耗病例的探索性结果不回写原资格。
见[T1 CTM 网格离散诊断结果](docs/audits/t1_ctm_ltm_grid_refinement_diagnostic_result_2026-09-21.md)。
针对另五个已消耗 XG 固定库遗漏病例，单起点六级 exact-LTM 局部搜索在 4/5 例
找回 `≤0.5 veh` 的可行候选，XG07 仍失败。这是已检视病例的算法开发，不改变原
跨生成器资格，也不把自适应搜索误作固定库序贯嵌套。见
[T1 局部搜索遗漏诊断结果](docs/audits/t1_consumed_xg_local_search_recovery_result_2026-09-21.md)。
随后只在已消耗 XG07 的旧搜索末端，固定四尺度三维邻域 104 点作补充开发诊断；
恰有一个点以 `0.499496 veh` 的极窄裕度进入 `0.5 veh` 包络。这不是统一方法的
新队列成功，原阴性资格不变。见
[T1 XG07 末端邻域结果](docs/audits/t1_xg07_terminal_neighborhood_diagnostic_result_2026-09-21.md)。
完整搜索随后在四个新 D4 剖面上完成 8 条 6.25 m CTM 参考、14,524 条唯一 LTM
轨迹和 32 个评估行。31 行只保留生成机制；D04 供给损失的稀疏异步 3600 s 行最小
残差为 `0.558183 veh`，但同参数事后残差仅 `0.035063 veh`，所以失败来自冻结搜索
覆盖不足而非前向不相容。D4 因此为阴性，V8 未生成参考也未运行；当前不进入概率 R+、
Hybrid 或 GP3。见
[T1 完整搜索 D4/V8 结果](docs/audits/t1_complete_search_d4_v8_cross_generator_result_2026-09-21.md)。

针对这一个已消耗的 D04 失败行，后续四起点诊断按搜索几何一次性选择四个分离起点，并为
每个起点完整执行原 36 次轴向与 104 次末端邻域请求。四条路径均未进入 `0.5 veh` 包络，
联合最小残差仍为 `0.558183 veh`；后置同参数 exact-LTM 残差仍为 `0.035063 veh`，且预算、
缓存与物理账本全部闭合。因此停止在 D04 上增加局部起点，不尝试 K=8/K=16；下一搜索结构
必须使用全新开发资料并转向连续或全局 exact-LTM 搜索。详见
[T1 D04 四起点诊断结果](docs/audits/t1_d04_four_start_search_diagnostic_result_2026-09-21.md)。

随后在全新的 G5/W8 剖面上以固定预算同步差分进化直接搜索连续参数域。开发矩阵 40/40 行
和一次性验证矩阵 64/64 行均只保留生成机制；正确机制最差最小残差为 `0.083725 veh`，
错误机制最接近容限的最小残差为 `2.043269 veh`，26 条事后同参数诊断均不超过
`0.5 veh`。完整运行闭合 26 条 CTM 参考、208 个搜索、851,968 次目标评价和
784,256 条实际 LTM 轨迹。该结果只支持在新样本上设计含噪声、缺失及概率同化比较器的
R+ 研究，不建立 Hybrid、GP3、现实交通信控韧性或投稿级结论。详见
[T1 差分进化 G5/W8 结果](docs/audits/t1_de_global_search_g5_w8_cross_generator_result_2026-09-21.md)。

首个 moving-shock PINN 开发切片已在 GPU1 完成 8 个固定场景的成对训练。弱控制体
加 Kružkov 熵候选与标准强形式 PINN 各在 4/8 个场景取得较低 L1 误差；其平均 L1
误差高 13.27%、全局质量残差高 34.54%，训练时间高 60.32%，没有形成一致优势。
随后唯一一次固定覆盖结构修订在新的 MS09--MS16 上把弱控制体增至 256，并等量增加
强形式物理求值；弱候选仅在 1/8 场景取得更低 L1、也仅在 1/8 场景取得更低的离网格
控制体质量残差，两项均值分别高 48.55% 和 32.68%。因此结束覆盖修复路线，不再追加
控制体、换种子、调权重或筛场景。两个阴性结果均不构成 GP1 判定。
详见[首轮 PINN 开发结果](docs/audits/pinn_moving_shock_vertical_slice_result_2026-09-14.md)与
[固定覆盖修订结果](docs/audits/pinn_moving_shock_coverage_revision_result_2026-09-19.md)。

在测试新的 Pure-PINN 方法前，现有四点 Gauss 控制体评价量先接受一次零训练解析反证：
MS01--MS16 的正确熵激波、交换左右态的反熵 Rankine--Hugoniot 间断和 400-cell Godunov
参考全部经过与既有训练结果相同的质量与 Kruzkov 熵诊断。若正确解析熵解被拒绝，后续训练
立即暂停并先修正评价定义。正式服务器 oracle 显示 16/16 个正确解析熵激波都被现有四点
面求积误拒，而反熵间断均被检出；分段精确积分进一步确认这是移动间断的求积混叠，不是
Rankine--Hugoniot 构造错误。因此停止当前弱控制体候选的第三轮训练，既有四点控制体质量与
熵指标不得进入论文主张；L1、冲击位置、全局质量和成本记录仍保留。详见
[moving-shock 评价量解析反证结果](docs/audits/pinn_moving_shock_exact_loss_oracle_result_2026-09-20.md)。

在恢复任何 Pure-PINN 训练前，新的零训练资格实验改用与表示相符的诊断：解析间断采用已知
界面交点的精确面分段，光滑场采用固定 GL8 复合求积及不可追加的收敛区间，有限体积解采用
原生 cell average、已保存 Godunov 通量和相容离散 Kružkov 通量。固定预算包括 16,946 个
解析面段、380,928 次光滑场值计算和 16,128,000 个有限体积 cell update。修复一次摘要
序列化技术失败后，GPU1 有效运行显示解析间断与光滑场路线均通过，但有限体积路线因三个
最细网格的 `10^-16` 量级熵超界和五个激波相位相关的三级 L1 非单调而拒绝。现有证据指向
舍入界漏项与网格对齐判据缺陷；GP1、继续训练和论文主张均不授权。详见
[moving-shock 表示特异诊断结果](docs/audits/pinn_moving_shock_diagnostic_qualification_result_2026-09-20.md)。
算术—相位证书的 18 次 Godunov 运行复现了全部 1/2/1 个 legacy-positive 控制体积，29 个
正候选都被逐步 binary64 更新残差包络覆盖；五个场景的误差尖峰又与 fractional cell phase
成对重合。因此旧正熵信号不能解释为已证实物理违例，固定四时刻的三级 mean-L1 非增也不再
作为有限体积拒绝判据。新的相位配对连续比较器统一覆盖 MS01--MS16、三网格和 16 个终端相位，
以 400--1600 网格的相位平均观测阶是否达到 0.5 为唯一主判据；预算为 768 次 Godunov 和
258,048,000 个单元更新。GPU1 正式运行的 16 个场景全部通过，观测阶范围为
`0.976902--1.000000`，计划与实际预算完全一致。该结果仍只判比较器资格，不直接通过 GP1
或授权训练；是否恢复表示特异诊断套件的后续方法评价用途，须与解析/光滑资格和算术证书
作一次明确综合。详见
[有限体积算术—相位证书结果](docs/audits/pinn_moving_shock_fv_arithmetic_phase_certificate_result_2026-09-20.md)与
[相位配对比较器设计](docs/audits/pinn_moving_shock_phase_matched_fv_continuum_comparator_design_2026-09-20.md)、
[相位配对比较器结果](docs/audits/pinn_moving_shock_phase_matched_fv_continuum_comparator_result_2026-09-20.md)。
三份既有摘要随后通过零求解综合：原生有限体积 48 个网格、4 个阳性控制体中的 29 个候选，
以及连续比较器的 768 个相位终端记录均被逐项覆盖。当前固定实现和 MS01--MS16 范围内的
表示特异诊断套件因此可用于后续前瞻性方法评价；旧 PINN 输出不可重评，既有阴性结论不变，
GP1、继续训练和论文主张仍未授权。详见
[诊断证据综合设计](docs/audits/pinn_moving_shock_diagnostic_evidence_synthesis_design_2026-09-20.md)与
[诊断证据综合结果](docs/audits/pinn_moving_shock_diagnostic_evidence_synthesis_result_2026-09-20.md)。

后续 Pure-PINN 开发不再沿用旧项目的 256 控制体实现，而把官方 WE-PINN 源码固定到
`f68c6f3`，只将标量通量、Kružkov 熵通量和密度值域替换为同质三角 LWR。六个新解析场景
覆盖移动激波、静止激波和跨临界稀疏波；WE-PINN、官方风格强形式 PINN 与 800-cell Godunov
参考采用分开的真实预算。固定官方 checkout 与模块来源先在 GPU2 通过有界运行时预检；随后六个
开发情景完成 12 次神经训练。WE-PINN 的解析解相对 L1 在六个开发情景均低于本次标准 PINN 配置，
但使用 27.8985 倍网络点评估和 2.4670 倍墙钟时间，A02 标准 PINN 塌缩为零场；800-cell Godunov
的解析解相对 L1 在 6/6 情景低于 WE-PINN。因此结果只保留为源适配器开发证据。A02 的
八种子诊断发现两次硬截断零场和全零分量梯度；同初始化 sigmoid 输出避免 8/8 零场，
却在 8/8 最佳状态均未检出激波，且在六个非塌缩配对中相对 L1 全部更高。sigmoid
只保留为未来独立设计中的有界强形式诊断比较器，不构成方法优越性、等计算量或 GP1
证据。固定事故界面的 15 个非退化 Riemann 初态在三网格上完成 45 次服务器
运行；唯一外向熵 trace、守恒、界面通量、稳态和激波位置检查通过，但非稳态的
36 个加密行仅 12 个达到事前固定的观测阶。因此资格结果为阴性，时变界面和
discontinuous-flux PINN 均不启动。固定/时变瓶颈和事故界面不能把同质 Kružkov 损失
直接外推。为独立判断动态失败是否可由线性接触波的网格相位与一阶数值扩散解释，项目另行
固定了两类同质三角 LWR 接触波、五级嵌套网格、完整相位观测以及 Godunov--二项闭式解--
连续单元平均三方比较。10 条轨迹的预算、守恒、相位覆盖及 Godunov--二项解舍入级一致性
均通过，但两类波的最细四级回归阶为 0.445386 和 0.442850，低于事前固定的 0.45 下限；
诊断因此保持阴性且停止该路线，不回溯改变上述固定界面结果。详见
[三角 LWR 的 WE-PINN 来源适配设计](docs/audits/pinn_lwr_wepinn_source_adapter_design_2026-09-20.md)与
[来源一致性预检结果](docs/audits/pinn_lwr_wepinn_source_parity_preflight_result_2026-09-20.md)、
[Stage-A 开发结果](docs/audits/pinn_lwr_wepinn_stage_a_development_result_2026-09-20.md)、
[A02 零场塌缩诊断设计](docs/audits/pinn_lwr_wepinn_a02_d0_d1_development_design_2026-09-20.md)、
[A02 诊断结果](docs/audits/pinn_lwr_wepinn_a02_d0_d1_development_result_2026-09-20.md)与
[固定事故界面资格设计](docs/audits/pinn_lwr_discontinuous_flux_germ_qualification_design_2026-09-20.md)与
[固定事故界面资格结果](docs/audits/pinn_lwr_discontinuous_flux_germ_qualification_result_2026-09-20.md)，以及
[接触波相位诊断设计](docs/audits/pinn_lwr_contact_phase_oracle_design_2026-09-20.md)与
[接触波相位诊断结果](docs/audits/pinn_lwr_contact_phase_oracle_result_2026-09-20.md)。

下一步只在已消耗的 A01--A06 开发场景上选择项目内强形式比较器：比较既有
4×64 sigmoid 强形式 PINN 与仅增加一个可学习全局人工黏性系数的匹配方法，
每个场景采用四个配对算法种子。48 次训练、正时刻误差、逐种子稳定性、激波检出、
质量误差和 800-cell Godunov--解析解一致性条件均在运行前固定。该实验不称为
最强当前 PINN 资格，也不使用未来留出场景；无论结果为何，都不直接授权 GP1、
城市尺度 Pure-PINN 或论文性能结论。详见
[项目内强形式比较器选择设计](docs/audits/pinn_lwr_strong_form_comparator_qualification_design_2026-09-20.md)。
GPU2 上的 48 次训练随后全部技术完成且预算闭合。学习全局人工黏性的方法在 16/16 个
激波配对和六情景聚合误差上均优于无黏性方法，但因 A01 的质量误差中位数和逐种子稳定性
失败而不合格；无黏性方法则因 A03 激波定位误差中位数略高于固定上限而不合格。项目因此
没有选出强形式比较器，不启动 B01--B06 双预算留出，当前同质三角 LWR Pure-PINN 来源
适配路线停止。详见
[项目内强形式比较器选择结果](docs/audits/pinn_lwr_strong_form_comparator_qualification_result_2026-09-20.md)。

SUMO 物理修正的首次有效见证在 1,000 步内复现了 `RETURN_IN_0` 紧急制动，因此没有启动
服务标定或无事件条件。随后一次只读即时背景探针显示，目标车的 leader 已在下游自由行驶，
而目标车与其实际净距约 0.93 m、zipper 连接同时关闭；结果前规则仍把该混合背景记为未解决。
提交 `68e5f75` 的一次 1,000 步 GPU2 见证随后只恢复全网默认 internal links；道路交通警告、
错误、碰撞、teleport、车辆账本残差和信号回读不符均为零，A 的 SOURCE 与 RETURN_IN 均实际
使用内部车道。该结果仅表明冻结见证达到技术可采信状态；全网表示变更不能把原因归于 A，
并且只允许设计一套全新的服务标定，不执行或复用既有 21 点标定。详见
[SUMO 物理修正见证结果](docs/audits/m_core_event_propagation_sumo_physical_recalibration_result_2026-09-20.md)与
[即时背景结果](docs/audits/m_core_event_propagation_sumo_witness_context_probe_result_2026-09-20.md)、
[internal-links 见证结果](docs/audits/m_core_event_propagation_sumo_internal_links_witness_result_2026-09-20.md)。
后续的一次 GPU2 执行在提交 `467a670` 上完成 21 个启用 internal links 的饱和服务点，
共 137,550 个 SUMO 步；非递减服务台阶为 `0.625` 和 `1.25 veh/cycle` 目标提供了
严格上下包络，且诊断、碰撞、teleport、账本与回读问题均为零。该结果只允许设计
内部连接条件下的无事件工况，不支持事件效应、控制或韧性、PINN 及投稿结论。详见
[内部连接服务标定结果](docs/audits/m_core_event_propagation_sumo_internal_links_service_calibration_result_2026-09-20.md)。
四个默认内部连接无事件条件随后在 GPU2 完成。两条 UPPER 均为无持续源端队列的 K0；
`phi=0` LOWER 虽为 K0，却形成延续至分析窗右端的源端插入队列，`phi=0.5` LOWER 则形成
15 段持续 B 约束并成为 K1。四臂技术账本均闭合，但无事件响应对离散服务边界敏感，因此不启动
事件臂，也不直接挑选 UPPER 恢复既有 CTM 分类迁移。详见
[内部连接无事件结果](docs/audits/m_core_event_propagation_sumo_internal_links_no_event_result_2026-09-20.md)。

## v2.2 的核心收窄

- 旗舰主线是“现实机制、事前预测、可干预性”，不是“提出一个更大的 PINN”。
- F-H1 的首要草案任务是：在首个合格位置记录的 `available_at` 加候选 `tau0` 所定义的
  prediction issue time（`tau0` 当前未冻结，须在查看锁定结果前冻结），对尚未按当时
  可用信息满足级联标准的供给损失事件进行回溢传播预后。issue-time landmark 状态必须
  保留为 `PRESENT`、`ABSENT` 或 `UNKNOWN` 三态；仅 `ABSENT` 在其他前瞻资格条件
  同时满足时进入主 prospective 风险集，landmark `UNKNOWN` 不得用事后记录或结局回填。
- F-H2 的草案测量任务是在同一 incident-aware 信息制度下估计交通状态、局部供给
  损失强度与恢复轨迹的边际预测分布。当前加权边际 CRPS 不支持联合后验依赖主张。
- 任何 F-H3/equal-safety 旗舰判定都是运营获益、软伤害非劣、五项硬安全零观测违例
  和目标运营分布风险上界低于冻结 `p_max` 的合取判定。冻结压力场景中的零硬违例只证明该 stress suite
  的覆盖检查通过，不估计目标运营分布的违例概率；该分布下的风险上界阈值、暴露分母
  和 cluster-aware 方法必须在查看结果前冻结。纯 stress-suite 报告可止于覆盖结论，
  但不得作 F-H3 运营效应或 equal-safety 主张。
- Pure PINN（P）是必须检验的科学分支；Hybrid（H）是默认工程候选；Reference（R）是独立强基线。
- weak/entropy PINN、图神经算子和可微 LTM 已有直接前沿工作，不能单独作为首创。
- 测试集失败后禁止反复调参“直到成功”；每个 Gate 最多两次预注册结构修订，且必须使用新的开发数据。
- 多城市现实数据、独立端点和可识别干预是旗舰路线的一票否决项。

## 目录

- 原始 v2.1 文档：项目根目录中的两份中文 Markdown，保持不变。
- v2.2 研究方案与 SOP：项目根目录中新版本文件。
- `configs/governance/`：冻结、统计、盲测、资源和 Gate 合同。
- `configs/observations/`：四时钟、任务隔离与稀疏异步观测合同。
- `src/cascade_pinn/`：参考物理、反演、机制与控制实现。
- `src/cascade_pinn/evaluation/`：冻结协议使用的 proper-score 基元。
- `tests/`：T0–T8 分层验证。
- `data/registry/`：仅保存元数据、许可证、哈希和污染台账；原始数据不入库。
- `docs/audits/`：科学、工程、新颖性和外部资产审计。

## 当前允许执行

1. P0 治理、资产登记和新颖性核查；
2. P1 城市/数据可行性外联；
3. T0 单路段 Godunov-CTM、T1 小型同步 DAG/环状网络、full-FIFO/priority 节点物理、
   有限存储回溢和局部供给冲击生成器；

单商品、固定转向、正优先级的一般 M×N full-FIFO 已实现，并在开发态确定性检查中由
公开算例和 1,000 个冻结状态的加权 leximin/HiGHS 不同算法路径交叉验证（含双向静态
直接依赖守卫与运行时源码绑定，但不冒充独立人员复现）。事件候选现按 binary64
所表示的精确有理比值排序；`-65/-63/-8/-1/0/+1/+8/+63/+65` ULP 分支区分严格先后
与真实并发，并保留一个量级为一的假并发/假阻塞反例。互限区间 partial-FIFO 另由
240/240 唯一冻结案例的精确 `Fraction` 路径交叉验证；Wright et al. (2017)
Example 1 Table 1 仅作为内部复现审计对象，不作为数值金标准，相关差异尚需外部
数学复核。

当前开发态检查还覆盖一个冻结配置的冲突安全 GREEN–YELLOW–ALL_RED golden
trajectory 和 8 个 fail-closed 状态/时间/结果完整性案例，以及 100 场同步环状网络
拓扑、目标支撑、因子传播和质量守恒 smoke/stress。反馈 movement 在 100/100 场为正
仅是描述性观察，不是冲击因果效应。冻结注册表与实现位于同一 source commit，只提供
版本控制审计锚点，不是外部预注册。正式 v7 双提交证据闭环完成前，这些结果不称为
版本化正式证据；它们也不是现实世界科学验证，更不表示已达到 Nature 水平。组件统一
网络接入、校准反证战役、级联方向反转、车道/改道行为和真实控制仍必须 fail closed。
详细数值边界见
[`T1 urban-junction audit supplement`](docs/audits/t1_urban_junction_audit_2026-08-26.md)。

4. 不进入正式主分析的 GP1 探索性原型。

在 G0/GP0 冻结前，禁止正式 GP1–GP5、盲城市解锁、城市级大训练、主图主表冻结和真实控制下发。
Pure-PINN 与快速算子是可证伪的可选分支；失败结果必须保留，但不得阻断 H/R 测量与机制路线。

## 快速验证

```powershell
$env:PYTHONPATH="src"; python -m pytest -q
python scripts/validate_pipeline_dag.py --strict
python scripts/validate_p0_scientific_semantics.py --strict
python scripts/verify_p0_readiness.py --strict
python -I -B -X utf8 scripts/verify_t0_t1_evidence.py --help
```

第三条只验证当前科学候选在传播方向、时钟、缺失结局、效应尺度、科学单位和硬安全
否决上的内部一致性，不构成 Gate、科学证据或实验授权。第四条
`verify_p0_readiness.py --strict` 在 G0/GP0 尚未冻结时应以非零状态退出；这正是
fail-closed 行为，不是软件失败。第五条 `--help` 只检查正式证据验证器的命令行接口，
正常返回零，不构成正式证据验证。正式 v7 生成、index 验证和 committed 验证必须遵循
[`reports/verification/README.md`](reports/verification/README.md) 的双提交协议。
所有论文结果最终必须从注册数据、冻结配置和唯一运行清单经 CLI 重建。Notebook 只能用于探索。

## 安全

远程凭据不得进入仓库、配置、命令行、日志或运行清单。已在聊天中披露的密码应轮换，并改用项目专用 SSH 密钥。研究系统不得绕过本地信号冲突、黄灯、全红和故障安全逻辑。
