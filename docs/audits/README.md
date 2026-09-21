# 审计目录

- `t2_runtime_schema_probe_diagnosis_2026-08-28.md`: three-role diagnosis of
  the failed cached-grammar probe and the validated local-only XSD correction;
  no traffic process or simulation step was run.
- `t2_server_runtime_attestation_result_2026-08-28.md`: sanitized authoritative
  server receipt result for sequences 4--6, including SV01--SV05 status, exact
  receipt identities, traffic-safety observations, and exclusion of a
  non-authoritative reset-ledger attempt.

本目录保存版本化、可追踪的只读审计结论。审计记录不等于 Gate 通过；
Gate 只有在机器可读输入、结果、QC、失败记录和独立签字齐全后才成立。

- `scientific_feasibility_audit_v2.1.md`：科学可行性、执行成熟度和阻断项。
- `novelty_matrix_2026-08-24.md`：截至日期的直接前沿碰撞与可辩护窗口。
- `novelty_surveillance_update_2026-09-11.md`：截至 2026-09-11 的深度新颖性监测；逐项核验 77 个一手记录和 31 个 2025--2026 高风险条目，给出逐主张碰撞矩阵、预印本状态、强比较器、真实数据缺口及条件式 Nature 层级证据路线。当前判定为 `CONDITIONAL_GO / NO_NATURE_READINESS`。
- `nature_signalcontrol_asset_audit_v1.md`：已完成的外部项目资产、许可、污染和受控导入审计；当前结论为全部阻断导入。
- `real_data_feasibility_v1.md`：公开现实数据的证据链适配、缺口和零结果导向可行性筛查。
- `m_core_event_propagation_susceptibility_result_2026-09-13.md`：固定 24 条 CTM 条件的技术有效性、二维传播易感性证据、非判别性观测量与无恢复裕度边界。
- `m_core_event_propagation_sumo_service_mapping_design_2026-09-13.md`：SUMO 1.25 上 51 点全 PRIMARY 饱和放行表征、名义服务目标映射与复合序列直接验证边界。
- `m_core_event_propagation_sumo_service_mapping_result_2026-09-14.md`：51 点 GPU2 实测容量曲线、两次首步前修正、连续 CTM 目标的离散可实现性及精确服务迁移路线关闭决定。
- `m_core_event_propagation_sumo_service_envelope_design_2026-09-20.md`：以既有 51 点实测容量台阶构造逐周期上下服务包络，先做四条饱和复合序列验证，再检验唯一 CTM K2/K1 对照能否迁移到六个 SUMO 路网条件。
- `m_core_event_propagation_sumo_service_envelope_result_2026-09-20.md`：四条饱和复合程序全部通过，但 `phi=0.5` 无事件基线形成周期性 K1，故在 36,000 步后停止且未启动事件臂；原 CTM 对照未获得 SUMO 迁移支持。
- `m_core_event_propagation_sumo_baseline_service_margin_design_2026-09-20.md`：只用冻结容量台阶的逐周期最小上包络运行两个无事件条件，检验零服务余量是否导致微观基线失败；任何结果均不直接恢复 CTM 迁移。
- `m_core_event_propagation_sumo_baseline_service_margin_result_2026-09-20.md`：两个无事件臂均恢复 K0，但持久化 stderr 复现分析窗急制动/红灯急停和实际使用连接漏绿，故微观物理有效性未解决且 CTM 迁移仍不授权。
- `m_core_event_propagation_sumo_physical_recalibration_design_2026-09-20.md`：只修复已观测到的黄灯换相与等优先合流失效，随后用 21 个新饱和服务点和四个无事件包络臂重新检验微观基线；服务器运行尚未开始。
- `m_core_event_propagation_sumo_physical_recalibration_result_2026-09-20.md`：修正网络的单次技术见证准确执行 1,000 步，但在 164.20 s 复现一条回流入口紧急制动警告，故 21 点服务标定和无事件条件均未启动。
- `m_core_event_propagation_sumo_witness_context_probe_design_2026-09-20.md`：冻结失败见证的交通演化，只在 158--168 s 记录目标车、邻车、leader gap 与即时 zipper 连接状态，用于选择唯一下一技术调查。
- `m_core_event_propagation_sumo_witness_context_probe_result_2026-09-20.md`：单次 1,000 步探针显示目标车的 leader 已在自由流下游路段，目标车实际净距约 0.93 m 且 zipper 连接关闭；结果保持未解决并只选择 internal-link 单因素前瞻见证。
- `m_core_event_propagation_sumo_internal_links_witness_design_2026-09-20.md`：只恢复全网默认 internal links 的一次 1,000 步前瞻见证，其余交通与信号合同保持冻结。
- `m_core_event_propagation_sumo_internal_links_witness_result_2026-09-20.md`：单次见证无道路交通诊断、碰撞、teleport、账本或回读异常，A 两个入口均使用内部车道；结果只允许设计全新服务标定，不能归因于 A。
- `m_core_event_propagation_sumo_internal_links_service_calibration_design_2026-09-20.md`：启用默认内部连接后的 21 点全 PRIMARY 饱和服务标定、内部车道通过计数与结果前停止规则。
- `m_core_event_propagation_sumo_internal_links_service_calibration_result_2026-09-20.md`：一次 GPU2 执行完成 137,550 步和非递减服务台阶，两个预定目标均取得严格包络；只授权设计内部连接条件下的无事件工况。
- `m_core_event_propagation_sumo_internal_links_no_event_design_2026-09-20.md`：在四个实测服务上下边界检验默认内部连接路网的无事件基线，并对短 via 使用唯一编译外部车道对的原子 passage 观测。
- `m_core_event_propagation_sumo_internal_links_no_event_result_2026-09-20.md`：四臂均技术有效，但两个 LOWER 分别产生持续源端队列和 K1，而两个 UPPER 为 K0；无事件响应具有服务边界敏感性，当前固定 CTM--SUMO 事件迁移路线停止。
- `real_data_candidate_linkability_recheck_2026-09-13.md`：Melbourne、Amsterdam 与 Sydney 的事件—路网—信号—交通状态可联结性复核及单事件最小探针决定。
- `ndw_current_event_linkability_probe_2026-09-20.md`：NDW 当前事件报告、测点配置与分钟速度—流量的单快照、单事件结果；固定事件 3 km 内有 69 个目标测点，但 0 个具有可解析的方向语义，故候选有向走廊联结未建立。
- `ndw_legacy_direction_mapping_probe_2026-09-20.md`：旧版 NDW 官方测点表对三个固定 ID 的正式映射结果；3/3 唯一命中且坐标一致，并取得结构化方向与 VILD 位置码，但不回溯升级旧快照。
- `ndw_current_structured_linkability_probe_2026-09-20.md`：新 NDW 当前快照的全候选 exact-ID 方向映射、结构化道路方向配对、结果中立获取顺序与单快照解释边界；服务器运行尚未开始。
- `ndw_current_structured_linkability_result_2026-09-20.md`：20,531 个当前候选的完整 exact-ID 映射与新快照结果；固定事件附近有方向相容站点但无共享结构化道路方向键的站点对，交通值未读取。
- `ndw_metadata_directed_linkability_sequence_design_2026-09-20.md`：六个前瞻快照上的 VILD/Alert-C metadata-only 有向联结设计；先完成服务器 DBF schema 预检，正式序列全程禁止读取交通值。
- `ndw_vild_dbf_content_preflight_result_2026-09-20.md`：VILD 6.13.A 主 DBF 的真实内容预检、23 类正式链点与两类浮动点冻结、9,768 节点闭合图验证；未读取动态交通值。
- `t0_rarefaction_development_result_2026-09-14.md`：三角 LWR 跨临界稀疏波解析熵解、三网格 CPU1 开发运行和当前证据边界。
- `t0_physical_ltm_ctm_vertical_slice_design_2026-09-14.md`：物理量纲三路段 CTM--独立累计曲线 LTM 的固定 90 min 双臂开发设计、真实预算与证据边界。
- `t0_physical_ltm_ctm_vertical_slice_result_2026-09-19.md`：六次服务器求解、粗网格时序容限失败、解析激波时序及近一阶网格收敛解释。
- `t0_physical_ctm_refinement_design_2026-09-19.md`：不重跑冻结旧结果的 12.5 m CTM 单事件臂网格加密设计与解析时序判据。
- `t0_physical_ctm_refinement_result_2026-09-19.md`：12.5 m 服务器运行、固定预算与连续三级近一阶激波到达收敛结果。
- `t1_physical_merge_diverge_ltm_ctm_design_2026-09-19.md`：物理量纲五路段等优先合流、完全 FIFO 分流、PRIMARY 外部供给事件及独立 LTM--双网格 CTM 的结果前设计。
- `t1_physical_merge_diverge_ltm_ctm_result_2026-09-19.md`：六次服务器求解、节点传播时序与曲线网格一致性，以及源边界辅助预期反证的局部激波解释。
- `t1_sparse_async_finite_identifiability_design_2026-09-20.md`：在固定 T1 独立 LTM 上用 27 个供给—恢复候选、五通道分钟计数和单一稀疏异步掩码检验有限兼容集合收缩的结果前设计。
- `t1_sparse_async_finite_identifiability_result_2026-09-20.md`：27 个独立 LTM 候选的完整服务器结果；固定稀疏兼容集合按 `9/6/1/1` 收缩并在 2700 s 成为真值单例，解释限于同模型有限候选库。
- `t1_ctm25_ltm_cross_generator_identifiability_design_2026-09-20.md`：以一次 25 m Godunov-CTM 外部参考检验原 27 个独立 LTM 候选的跨数值生成器有限集合稳健性；服务器交通演化尚未开始。
- `t1_ctm25_ltm_cross_generator_identifiability_result_2026-09-20.md`：一次 25 m CTM 与 27 个独立 LTM 候选的完整服务器结果；稀疏与全观测集合均成为在格真值单例，但终点到固定兼容包络的裕度很窄。
- `t1_supply_demand_mechanism_confusion_design_2026-09-20.md`：供给损失与流量等价需求收缩的 54 候选双机制反证；解析筛查和 LTM 内部结构诊断先于两个外部 25 m CTM 参考。
- `t1_supply_demand_mechanism_confusion_result_2026-09-20.md`：54 个 LTM 与两个外部 25 m CTM 的完整结果；两个机制均在固定稀疏设计下成为各自目标单例，同时保留供给臂狭窄数值裕度。
- `t1_downstream_only_upstream_observation_necessity_counterexample_design_2026-09-20.md`：只保留下游三个计数通道并精确切取原稀疏掩码，检验双机制可分性是否依赖上游观测；54 个 LTM 的内部结构判定先于任何 CTM 运行。
- `t1_downstream_only_upstream_observation_necessity_counterexample_result_2026-09-20.md`：下游三通道的 LTM 内部目标与外部 CTM 参考均按 `9/6/1/1` 收缩；该固定有限问题中的上游观测必要性被反证。
- `t1_downstream_offgrid_tensor_trilinear_challenge_design_2026-09-20.md`：用 250 条公共 LTM 响应张量、八个预声明离格参考和逐 issue-time 精确提案检查，检验下游双机制恢复是否超出在格有限库。
- `t1_downstream_offgrid_tensor_trilinear_challenge_result_2026-09-20.md`：Stage A 的 64 行中 38 行失败，三线性代理出现系统性假接受和排序翻转，故停止其科学判定角色且未运行 CTM。
- `t1_downstream_exact_ltm_offgrid_inversion_design_2026-09-20.md`：在原八个真值和观测合同上，用 truth-不可知 Halton 全局点、空间分离多起点和 exact-LTM pattern refinement 替代三线性判定；解释严格限于冻结有限搜索预算。
- `t1_downstream_exact_ltm_offgrid_inversion_result_2026-09-20.md`：64 行有 47 行通过；13 个正确机制假空集暴露有限搜索可达性不足，4 个 exact-LTM 分离可行替代解证明声明容差下的集合值参数恢复，CTM 未运行。
- `t1_downstream_mechanism_family_feasibility_extent_design_2026-09-20.md`：以共享 shifted-Halton exact-LTM 候选、有限机制可行集和参数跨度替代点真值恢复；OG01--OG04 只开发算法，八个确定性 Latin-hypercube 新剖面只作一次 holdout 验证。
- `t1_downstream_mechanism_family_feasibility_extent_result_2026-09-20.md`：32/32 开发行通过后的一次性 holdout 为 64/64 有限机制族分离；正确机制仍保留集合值参数范围，CTM 未运行，机器不作为科学重复。
- `t1_ctm25_ltm_set_valued_sequential_qualification_design_2026-09-20.md`：以 16 条新 25 m CTM 参考、固定 truth-blind exact-LTM 候选宇宙和两个嵌套信息时点检验跨生成器机制族分离与有限集合序贯包含；完整矩阵、精确预算和并存失败原因均在结果前冻结。
- `t1_ctm25_ltm_set_valued_sequential_qualification_result_2026-09-21.md`：16 条 CTM 与 8,208 条 LTM 的完整服务器结果；57/64 行正确机制分离、7 行供给损失全信息空集，并区分有限搜索遗漏、同参数跨生成器不相容与参数补偿；当前估计器资格阴性。
- `t1_ctm_ltm_grid_refinement_diagnostic_design_2026-09-21.md`：在已消耗 XG01/XG06 病例及 XG02 对照上，以固定 Courant 数比较 25/12.5/6.25 m CTM 和同坐标 exact-LTM；只定位数值差异，不重判资格。
- `t1_ctm_ltm_grid_refinement_diagnostic_result_2026-09-21.md`：GPU2 完成 6 次细网格 CTM、3 次同参数 LTM 与 24 行残差；两个原超包络病例的全信息末时点差异随网格加密约减半，原估计器阴性资格不变。
- `t1_consumed_xg_local_search_recovery_design_2026-09-21.md`：在五个已消耗的固定库遗漏病例上，用各自旧库最优点和六级轴向局部搜索作小预算开发诊断；不重判原资格。
- `t1_consumed_xg_local_search_recovery_result_2026-09-21.md`：五例 GPU2 完整运行，单起点局部搜索在 4/5 例补回可行点，XG07 仍失败；185 次 exact-LTM 求解与全部预算、物理诊断闭合。
- `t1_xg07_terminal_neighborhood_diagnostic_design_2026-09-21.md`：在已消耗 XG07 的单起点搜索末端，固定四尺度、104 个三维方向邻点检验局部联动扰动；不重判原资格。
- `t1_xg07_terminal_neighborhood_diagnostic_result_2026-09-21.md`：104 点中仅一个以 `0.499496 veh` 的窄裕度可行，计算和物理预算闭合；是已知单例开发阳性，不是独立验证。
- `pinn_moving_shock_vertical_slice_design_2026-09-14.md`：标准强形式与弱控制体加 Kružkov 熵候选的单路段 moving-shock 固定开发设计。
- `pinn_moving_shock_vertical_slice_result_2026-09-14.md`：8 个固定 moving-shock 场景的 GPU1 成对训练结果、真实计算预算与混合/阴性解释。
- `pinn_moving_shock_coverage_revision_design_2026-09-19.md`：新 8 场景上四倍固定控制体覆盖、方法间等物理求值预算及结果解释规则。
- `pinn_moving_shock_coverage_revision_result_2026-09-19.md`：MS09--MS16 的完整服务器运行、预设双指标规则失败及覆盖修复路线终止决定。
- `pinn_moving_shock_exact_loss_oracle_design_2026-09-20.md`：用 MS01--MS16 的解析熵激波、反熵 Rankine--Hugoniot 间断与 400-cell Godunov 参考检验现有四点控制体质量/熵评价量本身的判别有效性。
- `pinn_moving_shock_exact_loss_oracle_result_2026-09-20.md`：16/16 个正确解析熵激波被现有四点面求积误拒；反熵解仍被检出，故 Pure-PINN 后续训练暂停并先修正评价定义。
- `pinn_moving_shock_diagnostic_qualification_design_2026-09-20.md`：以解析界面精确分段、光滑场固定复合求积和有限体积原生离散熵三条表示特异路线，重新检验 moving-shock 质量与熵诊断的使用资格。
- `pinn_moving_shock_diagnostic_qualification_result_2026-09-20.md`：解析与光滑路线通过，有限体积路线因舍入界未闭合及带容差 L1 非增判据的激波相位敏感性保持拒绝；训练与论文主张仍暂停。
- `pinn_moving_shock_fv_arithmetic_phase_certificate_design_2026-09-20.md`：对全部既有 legacy-positive 熵候选做 exact binary64 Fraction 复算和逐步守恒更新残差包络，并显式记录五个网格判据反例的激波相位；不改变原资格状态。
- `pinn_moving_shock_fv_arithmetic_phase_certificate_result_2026-09-20.md`：29 个 legacy-positive 候选均与累计 binary64 更新残差相容，且旧三级 L1 判据的误差尖峰与网格—激波相位重合；原资格拒绝保持。
- `pinn_moving_shock_phase_matched_fv_continuum_comparator_design_2026-09-20.md`：统一 MS01--MS16 的 16 相位、三网格比较，以 400--1600 网格相位平均观测阶替代固定时刻逐段单调性；只判连续比较器资格。
- `pinn_moving_shock_phase_matched_fv_continuum_comparator_result_2026-09-20.md`：16 个场景的相位平均观测阶均为 `0.976902--1.000000`，有限体积连续比较器取得资格；GP1、继续训练和论文主张仍待独立证据综合。
- `pinn_moving_shock_diagnostic_evidence_synthesis_design_2026-09-20.md`：零求解读取三份既有摘要，逐项约束原生有限体积异常、嵌套算术包络和三网格十六相位覆盖；成功也只授权后续前瞻性方法评价。
- `pinn_moving_shock_diagnostic_evidence_synthesis_result_2026-09-20.md`：两轮独立反例审查修复 fail-open 后，固定实现与 MS01--MS16 范围内的表示特异诊断套件取得前瞻评价资格；旧 PINN 结论、GP1、训练与论文状态不变。
- `pinn_lwr_wepinn_source_adapter_design_2026-09-20.md`：把官方 WE-PINN 固定源码适配到同质三角 LWR 的六场景开发设计；来源提交、网络/损失/优化配置、Godunov 参考及独立计算预算均在训练前固定，尚无训练结果。
- `pinn_lwr_wepinn_source_parity_preflight_design_2026-09-20.md`：在任何六场景开发训练前，以 A01 和每种方法一次更新核验固定官方源码、模块来源、三角 LWR 适配及精确网络点评估预算。
- `pinn_lwr_wepinn_source_parity_preflight_result_2026-09-20.md`：GPU2 有界预检通过；两种方法共两次更新、126,440 个网络点评估，未运行验证、有限体积或 L-BFGS，仅支持继续设计前瞻六场景开发运行。
- `pinn_lwr_wepinn_stage_a_development_result_2026-09-20.md`：六个齐次三角 LWR 开发情景的单次 GPU2 结果；WE-PINN 的解析解相对 L1 在 6/6 情景低于当前标准 PINN 配置，但使用 27.8985 倍网络点评估，Godunov 的解析解相对 L1 在 6/6 情景又低于 WE-PINN，故只保留开发性实现证据。
- `pinn_lwr_wepinn_a02_d0_d1_development_design_2026-09-20.md`：在已消耗的 A02 开发情景上，以八个配对算法种子比较原硬截断与匹配的可微有界强形式 PINN，并区分终端状态、完整最佳状态、分量梯度和激活分布；不作为独立留出或方法优越性证据。
- `pinn_lwr_wepinn_a02_d0_d1_development_result_2026-09-20.md`：八种子中硬截断两次陷入零场与全零分量梯度；sigmoid 映射避免 8/8 零场却未在任一最佳状态检出激波，只可作为未来独立设计的诊断比较器。
- `pinn_lwr_strong_form_comparator_qualification_design_2026-09-20.md`：在已消耗的 A01--A06 开发场景上，以四个配对算法种子比较项目内 sigmoid 强形式 PINN 及其可学习全局人工黏性扩展；固定逐方法技术资格、正时刻误差、激波检出、质量误差、实际改善和数值参考一致性条件，不作为最强当前 PINN、独立留出或 GP1 证据。
- `pinn_lwr_strong_form_comparator_qualification_result_2026-09-20.md`：48 次训练和全部预算技术闭合；全局人工黏性虽降低聚合误差并赢得 16/16 个激波配对，但因 A01 质量/逐种子条件不合格，无黏性方法又因 A03 定位条件不合格，故没有选择比较器且不启动 B01--B06。
- `pinn_lwr_discontinuous_flux_germ_qualification_design_2026-09-20.md`：用 15 个非退化固定事故界面 Riemann 初态和三个网格检验唯一外向熵 trace pair、守恒、界面通量与收敛；45 条服务器轨迹尚未执行。
- `pinn_lwr_discontinuous_flux_germ_qualification_result_2026-09-20.md`：45/45 条轨迹技术完成且唯一 trace、守恒、值域、界面通量、稳态和激波位置检查通过，但 36 个动态加密行仅 12 个通过，故总体资格为阴性且不启动时变界面或 PINN。
- `pinn_lwr_contact_phase_oracle_design_2026-09-20.md`：以两个同质三角 LWR 线性接触波、五级嵌套网格和完整相位周期比较 Godunov、二项闭式离散解与连续单元平均；仅诊断有限网格相位和一阶表示机制。
- `pinn_lwr_contact_phase_oracle_result_2026-09-20.md`：10/10 条轨迹的预算、守恒、相位覆盖及 Godunov--二项闭式解一致性通过，但两类接触波的最细四级回归阶均低于固定的 0.45 下限，故诊断保持阴性并停止该路线。
- `v2.2_red_team_audit_2026-08-25.md`：v2.2 的反证、剩余一票否决项和证据升级路线。
- `m_core_v02_g3_bound_attempt_raw_pairing_2026-09-11.md`：M-Core v0.2 的 G3 同网格参考闭合、两段道路交通仿真绑定、失败保真尝试记录、原始响应配对和同环境约束；正式研究执行仍保持阻断。
- `m_core_v02_finite_amplitude_input_norms_2026-09-11.md`：M-Core v0.2 容量损失与初始交通状态的结果中立有限幅值输入范数、183,123 槽完整输入证据流、原子会话复用、严格批验证、物理/无量纲视图区分、不可独立识别扰动族和替换攻击复核；正式研究执行仍保持阻断。
- `m_core_v02_nonzero_pre_event_queue_fixture_2026-09-11.md`：M-Core v0.2 事件前外部源排队形成、跨阶段非零队列与交通状态精确交接、共享排队路网适配器、逐前缀累计流及终端边界干运行复核；仅属软件验证夹具。
- `m_core_v02_pre_result_attempt_identity_2026-09-11.md`：M-Core v0.2 尝试身份的 PRE_RESULT 因果次序修正；准入收据进入身份，主机/运行时完成收据移至结果后证据层，并闭合原始响应同准入配对、57 组依赖摘要和 215 项相关回归；正式研究执行仍保持阻断。
- `m_core_v02_result_blind_dispatch_2026-09-11.md`：M-Core v0.2 的 26,757 个结果盲道路交通语义执行、585 个不可拆分父配对块、8 个主机中立分片、每目标 G3/全轴跨运行时哨兵和精确参考闭合；独立复核重建 43,902 个目标—语义坐标且 P0/P1/P2 为零，正式研究执行仍保持阻断。
- `m_core_v02_attempt_artifact_codec_2026-09-11.md`：M-Core v0.2 成功/失败尝试记录的闭合类型图与无损 `<f8` 制品编解码、任意字节日志、严格失败追踪及工作端清单；最终独立复核通过完整测试并拒绝 33 类精确整数、布尔替代与字节序变异，P0/P1/P2 为零。本地持久化仍仅属非权威软件夹具，正式研究执行保持阻断。
- `m_core_v02_execution_lifecycle_2026-09-11.md`：M-Core v0.2 从计划到接收完成的严格有向生命周期、模型失败与外层未决失败分界、结果前准入次序、接收完成无环证据及默认关闭的自动重试；两组独立构造/变异复核共覆盖 65 项并确认 P0/P1/P2 为零，正式研究执行仍保持阻断。
- `nature_source_data_template_field_coverage_2026-09-11.md`：Nature 结果中立图表架构的 25 面板、129 个唯一最低字段与 139 列空 Source Data 联合模板闭合；四个信息时钟分列，五个模板字节身份及结果声明反例测试已冻结，未填入任何科学结果。
- `nature_submission_format_recheck_2026-09-11.md`：对 Nature 当前初投、终稿、主图、Extended Data、SI 与 AI 使用政策的官方页面复核；现有机器约束仍适用，精确主图尺寸保持 89/183 mm，旧目标期刊优先级由当日新颖性证据更新所取代。
- `t2_sumo_asset_role_freeze_2026-08-27.md`：原创双走廊 SUMO 结构活动的外部资产隔离、内部开发冻结、硬门与停止规则；当前活动未运行。
- `t2_adapter_contract_redteam_2026-08-27.md`：T2 schema 0.3.0 的执行前反证、拒绝依据与 0.4.0 修正规则。
- `t2_demand_behaviour_freeze_gap_2026-08-27.md`：T2 v0.4 需求生成、OD 路线与 B1/B2 行为语义的执行前缺口和 v0.5 必需冻结项。
- `t2_demand_behaviour_contract_redteam_2026-08-27.md`：v0.5 初稿反例、修正后的规范级 P0 闭包与仍未运行的执行门。
- `t2_route_xml_redteam_2026-08-27.md`：v0.5 路线 XML 原始字节边界的软件闭包、固定摘要与仍未运行的 DB-SV01。
- `t2_v05_launch_evidence_gap_2026-08-27.md`：v0.4 manifest 不能直接授权 v0.5 成对首步的集成缺口和伴随证据要求。
- `t2_initial_state_evidence_redteam_2026-08-27.md`：v0.5 初态取证首稿的可执行反例、拒绝决定与成对首步修正要求。
- `t2_paired_authority_redteam_2026-08-27.md`：v0.5 成对首步权威首稿的可执行绕过、拒绝决定与独立双臂证据修正要求。
- `t2_server_only_execution_amendment_2026-08-27.md`：所有会推进 SUMO 交通时间的微门、烟雾与正式实验仅在授权服务器执行的约束。
- `t2_remote_environment_probe_2026-08-27.md`：四台远端节点的无密码密钥探测、
  GPU2 SUMO 1.18 候选兼容性及 netconvert 原始字节非确定性反证。
- `t2_server_runtime_lock_redteam_2026-08-27.md`：T2 服务器运行时锁首稿的原始字节消费边界、环境闭包缺口与五个未运行服务器门。
- `../endpoint_adjudication_pilot_protocol_v1.md`：G2 前独立运营端点的试标、盲法与冻结规则。
