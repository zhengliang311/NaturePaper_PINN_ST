# v7 控制、仿真与结果合并独立审查

审查对象：本地提交 `9eb025e` / `11698ca`，2026-12-05。范围限 R3 控制实现、仿真设计、Common-OD 账本、群体结果和作业证据；不重跑交通、不启动服务器任务、不修改原稿。读取当前 AGENTS、v7 方案、主文/SI、生产 worker/launcher/merger、紧凑 master/calibration/preflight JSON、预期清单和 63 项作业台账。只执行了一个纯人工状态机夹具。下列行号指本次文件状态。

## 结论

v7 对 v6 的修复是真实而重要的：改成真正的两相权重 argmax、分离需求/改道随机流、共同 OD 有限视域计时、严格拒绝重复/缺失键、同种子完整配对，以及公开 Paris 与 SLC 对称控制的不利结果，均应明确认可。不能再把 v6 已消除的问题原样宣判一次。

但 R3 尚未达到“忠实教科书公平比较、纯存储因果隔离、安全/完整性全部闭合”的报告标准。最重要的新/残留问题是：**Grégoire 对照并非所引原算法；Varaiya 仍缺必要 movement/downstream 构造；directional 状态机可以超出自己的最大绿约束且安全计数仍为零；纯车道存储试验改变放行能力，预检也没达到事前阈值；六群体显著 Pareto 结论与自己的 SI 区间冲突；54 个结果与实际任务的回执映射仍缺一项。**这些问题影响核心对照和机制归因，不是排版或过度防御问题。当前证据未显示故意造假；不能据此断言不存在偏差或声称整改全部到位。

## 1. 已修复、可以保留的工作

1. `run_v7_r3_fair_sumo_worker.py:92–101,1008–1034,681–733` 实际执行相权比较和允许切换时的 argmax，不再是 v6 把压力代入名义配时比例的实现。**这是实质修复，但 argmax 外壳不等于原论文完整算法。**
2. 同文件 `767–810` 独立 `demand_rng(seed*7919+17)` / `route_rng(seed*104729+31)`；每辆车固定抽取路线随机数，改道比例不会消耗需求随机流。`tests/test_v7_scientific_contracts.py` 的合成例同时比对出发时间与原始 OD 路线，方向正确。不是科学重复，但确实修复原耦合 bug。
3. 同文件 `104–119,1110–1201` 用计划出发到到达/视域末端的时间减共同 OD 参照；进入前等待和绕行耗时进入主指标，不再依赖事故限速后的 SUMO `timeLoss`。保留旧指标作诊断是合理的。总体与分组统一核算，未进入车辆未被删掉。
4. `run_v7_r3_merge_and_verify.py:71–148,151–218` 现对预期键重复、结果重复、缺失、多余与种子集合不相等硬失败，而不是静默跳过/取交集。根据已存 master，54 文件、2,820 个测试键、零重复/缺失/多余。由断言后写入零计数是正确的，不能再指责为 v6 式“无检查硬编码”。
5. 固定网格 DEV 计数可由源码直接解释：每城 10 baseline + 9×10 CA + 12×10 SA = 220；双城 440。与测试 501–530 种子分离。负结果完整列出，不因 Paris 无收益而删去；SLC 40% diversion 不显著也保留。
6. 配对 bootstrap 以相同种子为单元，对两策略总量之比重新计算；不是错误地把不同 seed 当独立交通事件。给定场景下的蒙特卡洛区间可用，不可解释为跨城市/真实事件总体置信区间。
7. Suite A1 固定几何、需求、offset 改变封闭持续时间，和 A2 同一长度比较 fixed/matched offsets，确实比 v6 单一长度扫描更可解释。尤其保留反转和区间跨零，支持“长度不能单独决定控制收益”，但不支持下述过强因果语言。

## 2. 必须修正的核心问题

### C7-01｜高：所谓忠实 Grégoire 实现仍不忠实，且改变了决定性性质

**代码/稿件**：worker `82–89,1016–1034`；主文 `47,56,64,90`；SI `176–177,189–190`；溯源报告 `56,68`。

v7 使用自定义有理函数

\[
\widetilde\psi_\beta(\rho)=\frac{(1-\beta)\rho}{1-\beta\rho},\quad
w_{aff}=\widetilde\psi(\rho_{aff})-\widetilde\psi(\rho_{dn}),
\]

并把可能为负的 `w_aff` 与 opposing 权重相加；没有原算法的 `d_ab` movement 是否存在车辆的指示，也没有逐 movement 的正部截取；opposing/cross 下游压力均当零。

已实际打开作者论文 [Grégoire et al., author manuscript](https://arxiv.org/pdf/1309.6484)（v3；Algorithm 1、Section IV A–C、Eq. 4–5；相应正式文章 DOI [10.1109/TCNS.2014.2378871](https://doi.org/10.1109/TCNS.2014.2378871)）。原算法用 `d_ab max(P_a−P_b,0)`，存在不同的压力函数，并要求低密度时各节点对**车辆数**的导数一致。原论文还允许满足条件的其他规范化压力，但 v7 函数对车辆数在零处的导数为 `(1−beta)/C_a`，不同容量节点不同；不能只凭“单调、有界、端点正确”即称忠实原实现或继承其性质。

这是具体算法差异，不是是否逐字照抄某个例函数的小争论。例如 affected movement 压力为负时，v7 会扣减同相 opposing movement 的正服务权重；原算法对该负 movement 的贡献为零。两个实现可以选择不同相位。Paris 的额外 `gregoire_up_inc_coupling=0.85` 还是项目自设的非局部 incident 耦合，而不是所引原公式。

**影响**：当前可以说“所实现的规范化压力启发式在这些场景表现较差”，不能说“忠实 Grégoire 算法显著造成净害”或“已排除经典 capacity-aware 控制解释”。Lean 对自定义函数的代数证明，不证明其文献归属或与原算法等价。

**最小修正**：立即在修订副本中将算法准确命名为本研究的 pressure-based adaptation，撤下“faithful/textbook standard Grégoire”与推广性优越结论；如首篇贡献必须依赖战胜该基线，须一次性冻结真正原算法的 movement weights、nonnegative terms、presence/tie rule、capacity pressure 与相同信息/动作接口，用有限已预定主矩阵重评，原结果保留，不能继续通过新 beta/耦合搜索追分。

### C7-02｜高：Varaiya 是真实 argmax，但仍不是所声称的 movement-level 标准控制

**代码**：worker `172–260,261–351` 的 `tls_mp_edges`；`916–929,971–984,1008–1015`。**稿件**：主文 `47,64,90`；SI `176`。

标准 MP 原论文明确使用各转向 movement 队列、下游转向比例与饱和流率。实际读取 [Varaiya 2013 publisher abstract](https://www.sciencedirect.com/science/article/pii/S0968090X13001782)，并以原作者论文检索出的 Eq. 16–18 公式核对；大学 PDF 直开失败，故不宣称通读全文。正文标准权重为 movement queue 减按转向比例加权的下游 movement queues。

v7 实际只计算 `s_aff*(n_aff-n_dn)+s_opp*n_opp` 对 `s_cr*n_cr`。仅 affected 有 downstream；cross/opposing 被视为出口，即使路网中它们还经过后续路口。所有车辆数（含移动车辆）是边级总量，不是转向队列；转向流在生成器中确实存在。饱和权重取 affected/opposing 最大车道数，cross 则两方向入口车道数相加再乘 0.5，不是逐 movement 饱和服务能力。主文通式 `sum s_ij(q_i−q_j)` 和 SI 具体式之间仍有语义缺口。

**结论**：argmax 机制已修好，但正确说法应为聚合压力近似，而非忠实 Varaiya 比较。需要的修正与 C7-01 共用同一 bounded comparator contract；不需要重复做旧 physics 审计，也不应将两套偏离原定义的对照同时失败作为“经典控制不足”的决定性机制证据。

### C7-03｜高：directional 安全状态机违反自己声明的最大绿约束，计数器不能检出

**代码**：worker `623,681–746`，尤其 `685–687,708–712`；测试 `test_v7_faithful_argmax_nema_controller_and_safety` 只覆盖 MAIN→CROSS 的初始 25 秒。主文 `43,90`、SI `188` 称零 signal-safety violations。

纯人工夹具直接抽取生产 `FairNEMAControllerV7` 类（没有 SUMO、交通数据或新的科学计算）：使用 SLC 参数 `C=108,g_main=62,g_cross=36,y=3,allred=2,g_min=12`，连续 MAIN 60 秒后触发 `cut_aff_now=True`，随后保持 desired MAIN。输出：

```text
g_max = 86
max_continuous_opposing_green = 134
safety_violations_counter = 0
```

可复现人工夹具：`tmp/v7_directional_green_fixture.py`；本轮实际运行退出0，其标准输出逐字保存于 `tmp/v7_directional_green_fixture_observed.json`。它抽取 `9eb025e` worker 所定义的类（归档提交 `11698ca`），没有 SUMO、服务器或交通证据计算。

原因是 OPP_ONLY 的上限固定为 `g_max - g_min - yellow`，没有扣除本轮实际已经持续的 MAIN 绿时。实际 controller 会在 incident flag/pressure 改变后任意时刻 cut，此分支属于支持的运行路径，不是想象的异常输入。计数器仅检查 `G/g → r`，不能证明最大绿、最小绿、相位冲突或完整清空约束。

此外 `parse_tls_masks:584–602` 将 OPP_ONLY 的 opposing 左转从 permissive `g` 升为 `G`，而 `AFF_Y_OPP_G:641–643` 在 affected 黄灯期间立即使用同一 protected opposing mask；是否与实际交叉口冲突/清空矩阵兼容，未在现有日志证明。此处只报告需要核验，**未断言发生事故**。`exec_tls_stats` 仅总绿秒数和开关次数，没有逐段持续时间，不能事后从该摘要补证。

**修正**：按 movement 连续绿累计状态扣减剩余 max green；以真实 connection conflict/phase 定义测试 directional 过渡，不只测试颜色 G→r。保留现有 Dir 数字为旧控制器的结果，不能凭 unit-test pass 宣称安全合格或无代价放宽；如修复改变实际动作，需有限、明确的新比较。无须重跑不受影响的所有城市数据分析。

### C7-04｜高：Suite A2 没有隔离纯存储，预检结论还违背冻结阈值

**方案** `docs/first_paper_v7_post_audit_scientific_closure_plan_2026-12-04.md:90–92` 要求 fixed L=350，纯 mid-block storage lane count 变化，且**无事故基线差 <1% 后才执行**。**代码** worker `362,387–430` 实际将三个相邻主向路段的全长车道数从 2 改为 3，并改变路口连接/汇入；`925–926` 同时改变压力服务权重。它不是停车线服务能力不变的中段储存袋设计。

**实际回执/文本**：`calib/preflight_equiv_n2.json` / `n3.json` 各 10 条结果；SI `191` 和溯源报告 `83` 自报系统时间 `151.77 vs150.20 veh-h`，差 `−1.03%`，却写“confirming clean baseline matching”。这不满足 `<1%`，即使超出仅 0.03 百分点，也不能事后自动宣布通过。回执没有 `inc_enabled` 或调用 argv，所以仅凭输出中的 `inc_dur_s=360` 既不能证明发生事故，也不能独立确认传入了 `--inc-enabled 0`；需要原调用记录，而不是猜测。

**影响**：主文 Fig.5 caption `122` 的“pure lane-storage contrast”、SI `244`、报告 `57,83` 的因果纯化应撤回。即便无事故均值完全一致，也不代表在拥堵下车道增加不改变 discharge/merging capacity。

**最小修正**：将现有 A2 解释为“车道配置与信号偏移的敏感性研究”，保留实际反转发现；不为得到通过而把 1% 改成 2%。若纯存储是不可缺的主结论，独立设计保持停止线 lane/service/turning 和路径时长不变的中段储存变化，预检结束条件重新事前固定，且只做这项，不无限补矩阵。

### C7-05｜高：六群体平均改善被升级为六群体统计显著/所有用户无害

**主文** `49` 说两种 relief mechanism 都实现“statistically significant reductions across every road user group”；`51,64,120` 使用 unanimous/Pareto/zero gridlock。**SI** `226–231` 明确显示 SLC20% bypass 的 `bypass_diverted` 区间 `−8.3% [−27.7,+7.3]`，跨零。其余五组区间严格负，可认可。Directional 五组区间也均严格负，可认可。

六组都是**机动车路线/起点类别**，不是所有 road-user modes（没有独立公交乘客、行人、自行车福利）。聚合分组均值改善不代表每一辆车、每一个方向细分类、每个种子无害。它也不是用户原先逐相容历程/逐方向严格无害条件的验证。不能靠“Pareto”一词悄悄降低对象粒度。

`0 unentered` 是零边界未接纳，在 worker/merger 中 `deadlock_rate_unent_gt0` 只是该事件指示；未完成车辆仍可能很多。零未进入不等于无路内停滞/全部服务完成，更不能称已“eliminated gridlock”。

**修正**：主文准确写“six subgroup mean estimates decreased; five intervals excluded zero”，directional 写“all five represented vehicle-group mean delays decreased with paired intervals below zero”。`zero gridlock` 改为“no scheduled vehicles remained unentered at the horizon”，另报 unfinished/末端库存以界定。集中说明群体均值对象即可，不用反复防御。若要建立逐事件无害规则，须事先指定对应端点/可行集和独立测试，不能从均值 CI 直接推导。

### C7-06｜中高：密度奇点确实消除，但“无域外输入”断言是截断后的恒真命题

**代码** worker `58–89,971–984,1157`；merger `107–108`；测试 `test_v7_paris_020m_fragment_density_and_gregoire_psi_bounds`。`rho = min(1,raw ratio)` 后才记录 max，并在所有分片断言 max≤1。测试明确把100辆/约31.5辆容量的人工超载截为1。

**正确处**：长度合并、jam-spacing一致和有界函数消除了 v6 `1.1-r` 负分母/奇点，不能继续说存在该奇点。

**未证明之处**：没有保存 raw ratio、clip 次数或最大超量；因此 `global_max_rho_observed=1` 只证明传给控制器的指标被饱和，不能证明每条 physical block 始终物理密度≤1，或所有拓扑聚合都正确。若这种 saturation 是设计，可诚实称“capped storage-utilization signal”；无需不必要地增加全量监控。下一次真正需要计算时只保留一项 clip count/max raw ratio 即能判定有无实质影响。当前不应因该缺口额外重跑交通。

### C7-07｜中高：作业结果集合已大幅加固，但 54 结果到实际退出的关联少一条

**可证事实**：`v7_r3_fair_sumo_master_summary.json:4–20` 给54文件、2820测试、440DEV、`total_all_runs_verified=3260`。外加两预检JSON各10次，故**3280合计是算术正确的**。`expected_manifest.jsonl` 实际为400 A1 +860 A2 +1560 B。launcher 文首误写2860/3320，是注释错误，不能把它当实际多40或少40实验。

**回执差异**：`manifests/v7_scheduleurm_job_ledger.json` 63条全部 `done/exit_code=0`，但其中57条R3=4条DEV/预检+**53条测试任务**；6条属R1/R2。由 launcher `146–158` 的两城×两policy组×三seed片段设计，**`b_main_slc_g2_s1` 对应实际任务行缺失**（未见 `t44228`，但不应猜测它必是该ID）。`submitted_shards.json` 当前只保存尾批13项，不是全54映射。故不能将“63个done”直接说成全部54测试分片来源闭合；也不能反向说计算没做，master确有完整键集合记录。

merger `71–148` 校验科学键和报表字段，没有读取 job exit、source revision、runtime/parameters；worker `1184–1216` 也没把这些身份写到分片。DEV只保存网格聚合，全部440逐run账本未在本地摘要。正常的小拉取限制应保留，不需拉全量轨迹；只需补**这一缺失任务原始记录、最终54项映射与必要的调用参数/源码环境记录**，并明确3260/3280统计口径。原失败/取消→替代ID也应在执行档案保留；现“done-only”台账不能证明所有尝试次数恰等3280。

### C7-08｜中：Common-OD 定义基本正确，但“完整真实延误/独立守恒证明”仍超出实现

**正确**：worker `104–119,1110–1201` 对所有计划车辆的有限视域占用/超额时间计入未进入和绕行，直接解决 v6 的核心账本缺陷；主文 `90` 与代码公式现一致。固定 OD 同 seed 对策略比较有科学意义。

**范围**：`parse_net_graph:507–526` 排除 internal edges，`route_free_flow_time_s:529–530` 为外部边长/道路限速和，不是实际无事故车辆速度偏好、加减速、路口内部长度的完整旅行时间。该参照应称“固定网络自由流参照”。逐车正部截断是明确给定的指标，不是保存 signed difference 的恒等式；如果有人比参照更快，`total_sys_time - reference_sum` 与 `sum max(0,...)` 不相等。不能仅凭 Lean 对三个类别和式的代数证明，声称实际 parser 的全部物理账本经独立验证。

每条 tripinfo 缺失时代码把未见ID计为未进入；这在正常成功 SUMO且文件完整时合理，但代码只用 `if trip_path.exists()`，即使文件完全缺失也会得到“全部未进入+车辆守恒成立”。这是本任务输出正确性检查有意义的地方：读出必须要求 tripinfo 存在、解析正常，并与独立 SUMO loaded/departed/arrived/remnant 计数对上，不能把恒等分组视为独立流量闭合。当前无证据显示文件实际缺失，不指控已有数字错误。

特别确认：`compute_common_od_excess_time` 的 `exc_t=max(0.0, occ_t-ref_ff)` 不是未截断的线性超额。若 Lean 4d 的结论是系统时间 = 参照时间 + signed excess，那么要对应代码必须再加负差截断修正项，或证明每车 `occ_t >= ref_ff`。例如纯算术 `occ=90,ref=100` 时代码超额0，`100+0 !=90`；这是定义差别，不说明实际样本已有该反例，也不否定正部损失作为另一个合理指标。

**修正**：维持 Common-OD 主指标，明确 finite horizon；若读取已有远程小日志能校验 departed/arrived/ending count则只补小表。不要恢复 v6 timeLoss，更不要为了追求更漂亮百分比更换参照。`finally:1219` 删除临时 tripinfo/routes，需在今后新必要运行中保留可独立核对的紧凑计数/参照总和，而非全轨迹。

### C7-09｜中：因果/普适语言与现有矩阵信息量不匹配

主文 `56` 将420–540秒所有区间跨零说成“exhaust upstream storage”后的控制无杠杆。这些结果支持“在这两个剂量未检测到确定改善”，不是对容量耗尽原因的独立测量，也不能排除其他策略。`64` 的“corridor timing alone cannot beat fixed timing and citywide routing or demand management is required”超出有限候选比较：没有求全合法动作的最优值/不可行证明。应改为“none of the tested corridor policies showed a benefit under the tested dense-network settings”。主文 `49` “exact physical mechanism”也应由观测/干预区分，不能仅将加旁路或改变相位后的收益唯一归因于一个 holding penalty。

9点 latency 全报与承认非单调正确；只能否定**这两场景出现一个普适单阈值的证据**，不能用两场景证明所有系统都不存在阈值。名为 matched 的 offsets 是 `累积路长/13 m/s mod cycle`（worker443–448），不是求解“re-optimized offset”的最优配时，不应混用。

## 3. 信息、参数与选择性报告判断

- 所有活跃控制器通过同一 `buf` 读取延迟车辆数，incident-aware对照和SA共享同一延迟事件起止标志（worker931–1034）；此项比v6公平。普通MP故意不用incident消息可作为信息消融，但最强equal-info比较必须用正确实现的incident-aware baseline。
- `IncAware` 接收到的是准确、无误的模拟事件发生/恢复状态，仅加固定delay，不是来源不确定的现实事件消息；diversion admission窗口还由真实 `inc_end+180` 决定（worker793）。作为外生固定fraction情景合理，不是在线清障预测或闭环导航政策。
- DEV 201–210与TEST501–530不重叠，固定9/12网格可认可。现有ledger显示DEV完成早于测试启动。但本地Git新代码/计划一次提交发生在运行后，test分片不记录实际参数，因此“prospective immutable freeze”还依赖原始dispatch/参数文件时间记录，不能由提交日期反推。没有证据支持指控其偷偷换seed/删点；也没有足够证据证明每次重派均完全同源码同参数。
- SuiteA2不给 `--params-json`，使用代码defaults；B/A1使用各城DEV参数（launcher139–144；worker1412–1418）。因此“all controllers calibrated solely on disjoint seeds”过宽，应明确受控A2使用固定参数而非城市DEV选择值。不能把A2默认参数变化解释成同一已校准模型的纯空间迁移。
- 预定矩阵全部结果保留，故当前没有直接证据显示删了不利情形。SLC bypass20与directional是预定附录中显示收益的两个条件，允许作为条件性发现，但不应同时扩大为确认过的部署规则。bootstrap区间仅seed不确定性，不覆盖网络/需求模型误差、合成事故设定和外生routing。

## 4. 如何收口，避免再陷入全面重跑

1. **先文本纠错，不计算**：撤下忠实标准算法、六组全显著/所有用户无害、zero gridlock、pure lane storage、全部安全证明等不成立表述；保留真正改善和完整不利结果。将代码别名、manifest/verification/Lean占位等内部措辞移出论文，SI用公式与场景定义即可。
2. **一次静态算法/安全契约完成**：对原两基线逐movement权重、presence/nonnegative/tie、合法phase集合、directional累计绿/清空过渡写下明确数学对应；人工小例应产生与原公式一致的相位选择，并覆盖本报告134>86夹具。结束条件是这些具体问题不再存在，不是再加一个宣称全通过的脚本。
3. **只补缺失的执行小回执**：54项run-to-task完整映射，缺失main_slc_g2_s1、预检`inc_enabled=0`和实际参数文件/源码记录；不重跑已完成交通来补管理记录。
4. **再决定是否值得一个有界对照修订**：若首篇主结论要求“机制控制优于最强经典控制”，正确的标准基线与安全directional是必需；只对改变决策的预先指定主比较/条件重评，保留旧结果、不无限优化SA。如果不再依赖该优势，则保留现有SA-vs-fixed条件发现，并诚实把旧pressure结果定为实现相关。
5. **纯存储问题可以降级而非再开支线**：当前A2可保留为车道配置×offset敏感性反证；只有首篇必须提出纯storage定律时才追加不改service的最小新设计。不要以面积很小的阈值偏差为借口倒改准则。

这些修订不抹去已取得的有用控制结果。它们把“一个实现的数值输出”与“可迁移、守法、可信最强对照下的机制规则”区分开；后者是用户要求的首篇核心贡献，还不能由3,280次计算和门禁零错误替代。

## 5. 本轮证据范围

- 已读本地源码/稿件/紧凑汇总与原始小型预检记录；未读取全部服务器shard/route/tripinfo，未重新核算交通端点，未刷新remote scheduler状态。
- 63项ledger只作本地归档时点的任务退出证据，不冒充当前live状态；54键完整性是已存merger结果及其逻辑审查，不冒充本轮从完整原分片重合并。
- Grégoire作者手稿实际读到Algorithm1、Eq4–5及相关假设；Varaiya出版摘要可读，原文检索可见标准权重公式，大学PDF直开失败。完整书目核查由总审稿另行汇总。
- 人工状态机夹具是明确本轮实际运行的唯一新执行，不能当城市交通性能结果。
