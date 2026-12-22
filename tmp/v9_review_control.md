# v8/v9 控制、仿真与 H2→H3 联结独立审查

审阅基点：`3c0960c`（2026-12-05），对照 `11698ca/9eb025e` 的既有问题。范围：当前 AGENTS、v8 方案、v9 主文与 SI、v8/v9 worker/merger/launcher、小型 master summary 与任务台账、相关图表生成代码、必要原始论文。没有访问远程服务器、重跑交通、读取大型原始曲线或修改任何原稿。唯一执行为 AST 抽取生产纯函数/状态机的人工夹具；退出 0，见本目录 `v9_control_artificial_fixture.py` 和 `v9_control_artificial_fixture_observed.json`。其目的是确认旧最大绿错误是否真正修复，以及文中公式和实际函数是否等价，不是新科学实验。

## 总判断

v8 对旧问题有真实且重要的修复，尤其最大连续绿、独立车数对账、准确清单并集、Grégoire 的压力函数、对向/横向下游观测，以及公开不利结果。不能继续照搬 v7 的全部批评。

但“原版压力算法忠实实现”“精确 PPV 盈亏边界”“独立第三城操作定律验证”“端到端动态闭环”“双稳态与旁路不可或缺”几项核心表述仍超出当前证据。v9 新代码还削弱了 v8 已经补好的结果对账与来源链。因此现状不宜判为所有科学问题已关闭，也不能仅凭 `TOTAL_ERRORS=0` 判定投稿级完整正确。没有证据支持指认故意作弊；这里报告的是可定位的公式偏差、试验解释混用、证据不足和流程回退。

## 一、应明确认可的修复与实际完成证据

1. **最大绿旧错误已修复。** `scripts/remote/v8_audit/run_v8_r3_faithful_sumo_worker.py:745–877` 独立累计受影响/对向/横向与逐 link 的连续绿；旧“60 s MAIN 后切 affected”人工夹具现在最大对向绿为 **86 s，等于上限 86 s，违规 0**，不再是旧 134 s。当前 v8 master 为 900 条结果、0 最大绿违规；v9 master 记录最大 78 s、0 最大绿违规。状态机和监测均是实改，不只是改文案。
2. **Grégoire Eq. (5) 标量函数已修正。** v8 worker:88–109 与作者原稿 Eq. (5) 一致，`m=2`，均匀参考容量按控制区最大容量计算（1062–1075）；旧 `up_inc_coupling` 不再出现在该基线，主向/对向的正部截断不再相互抵消。不能把旧自定义有理式的问题继续判给这个新函数。完整控制算法是否原样忠实，见问题 C01。
3. **不再只观察受影响方向的下游。** v8 worker:1132–1159 已把对向与横向下游引入快照。旧“所有横街/对向默认空 sink”的判断不再成立；但仍是聚合压力而非原文完整 movement queue，见 C01。
4. **v8 做了实质独立输出对账。** worker:1302–1375 必须同时存在 tripinfo 与 SUMO summary；核对 loaded、inserted、ended、running、waiting 与实际车辆分类，缺文件直接失败。merger:71–164 核对 expected/observed 精确集合、拒绝重复/多余/缺失、拒绝非零退出和安全违规。这一旧问题在 v8 确实关闭；v9 回退另列 C08。
5. **密度原值不再被静默截断掩盖。** worker:65–85 同时返回 capped/raw/clip flag，master 的 `manifest_integrity_audit` 明确记录 `global_max_raw_rho_observed=1.052818`、`global_n_rho_clipped_total=79481`。这不是严格物理密度域的无条件证明，但日志已真实暴露而非仅报 capped=1。当前文本未再声称所有原密度都≤1。
6. **v8 的数量闭合有依据。** `v8_r3_faithful_sumo_master_summary.json`：35 shards，expected=observed=900，missing=unexpected=duplicate=0，35 条 shard provenance 都有 task ID，exit_code=0；遥测 0 teleports、0 signal/max-green violations，collision vehicle-step 汇总为 **2**，不能改称 0 collisions。主文/SI 当前只对 900 次声称前几项为零，没有误写成全零碰撞，这一点应认可。
7. **v9 的 40 jobs 并非 40 个最终结果分片。** `.../v9_elevation_20261205/manifests/v9_scheduleurm_job_ledger.json:1–8` 区分首轮 20 jobs `t44473–t44492` 与终轮 20 jobs `t44494–t44513`；台账 40/40 done、exit_code=0。首轮因错误 12 s 截流和缺 lag/local 协同而作废；最终 master 确为20 shard、1000 rows、1000 unique keys、0 duplicates。**最终可引用 1000 次；实际两轮计算共 2000 次，不是 2000 独立科学重复。** 当前追溯报告透明保留了这两轮，不能据有重跑就指控挑选。来源不可完全复核的部分见 C09。
8. **当前优劣结果没有全被删掉。** v9 主文:56–58、78 与 SI:128–162、232–252 保留所有城市无旁路净害、Barcelona wave-hold 未获益、方向控制 CI 跨零、动态无旁路均值更差等。SLC 5/6 类别改善、diverted CI 跨零、0 未进入与仍有未完成车辆已区分，不再无条件说“所有人 Pareto”或“zero gridlock”。
9. **同 mode 内配对需求是有实质设计的。** v9 worker:98–145 把需求与改道 RNG 分开，五策略同 seed 使用同一外生 episode 列表与相同 diversion windows；master 报需求一致。比较单位是100 paired shifts，未把所有1000运行或3000重复 episode 执行当1000/3000独立样本。应明确实际仅有300个独立生成的 slot 实现（21 个阳性），重复施于五策略两模式。
10. **撤回单一“存储因果阈值/时延悬崖”是正确收缩。** 主文:80 明确指出改 link 长度会同时改变协调相位，offset 重匹配会翻转收益；九点时延非单调。没有继续把旧 Suite A 全部当作只改变存储的纯因果实验。但这与新增 Table 1 普适长度操作律仍冲突，见 C04。

## 二、必须先处理的科学结论问题

### C01｜高：标量压力修正正确，但“exact original Varaiya/Grégoire algorithms”仍不成立

**证据与差异**

- 主文:54、56、128 与 SI:84–93 都声称原版忠实/精确等价。v8 worker:131–144 将 Varaiya 权重定义为 `max(0,x_a−Σr*x_p)`，且 `x_a<=0` 强制零；生产调用1189–1198全部 `positive_truncate=True`。
- Varaiya (2013) 原文 §3.2 Eq. (21) 为 **movement-specific** `w(l,m)=x(l,m)−Σ_p r(m,p)x(m,p)`，Eq. (22)–(23) 为加权阶段压力与 argmax；并非本项目引用的 Eq. (16)–(18)，也没有生产代码这种逐 movement 正部化。原文作者存档搜索可直接读到 Eq. (21)；另作者 Berkeley 原稿也给出相同 signed 权重。此差异会改变决策：人工可达队列状态 main 两项 −30,+20、cross +5，signed 选 CROSS，当前截断后 main=20 选 MAIN，夹具已记录。这里只证明非等价，不声称该人工状态就是某一服务器时点。
- 生产 `ev_now` 是 `getLastStepVehicleNumber` 的整段所有车辆计数（1125），不是按转向分开的队列 `x(l,m)`；`mov_sat_lanes` 是 max lane count（1077–1081），不是从 movement 的实际可服务车道、共享转向和饱和率逐项生成的 `c(l,m)`。这是可定义的 occupancy-based 聚合近似，不能称原版逐 movement 精确实现。
- Grégoire 标量 Eq. (5) 修好了，但 cross 分支1210–1220先混合下游压力再做一次正部截断：`max(Pin−[(1−tf)Pthrough+tf*Paff],0)`。原文 Algorithm 1 按每个 a,b 的 presence `d_ab` 与正部权重求和；一般不等于该聚合。这里 presence 仅 `n_in>0`，没有转向队列是否非空。原文 work-conservation 的 tie 条件要求优先可执行 movement；本项目147–155仅保持当前相位，没有可执行性 tie-breaking。原文定理不能原样继承。
- SI:88 还称 incident-aware Varaiya 令阻塞 movement 权重=0；代码1188只是把下游数替换成 `max(n_dn,c_dn)`，若上游数>该容量，1189仍返回正权重。文字与实现确定不一致。

**影响**：三城中这些实现比 fixed 差的结果可以保留，但不能升级为“标准原版 MP/CA-BP 在三城失效”或证明 proposed 优于最近邻的最终证据。

**修订**：先忠实标记当前为聚合 occupancy/positive-part 压力变体，写明 turn/shared-lane 近似。若原版基线是关键创新判据，仅做一次有界真正 movement-level 基线修订；先用共同两相位人工夹具确认权重/turn/presence/saturation/tie/incident disabling，再固定源码、同输入和同动作安全空间执行。不要仅更换函数名而保留上述近似。

原始来源读取范围：

- Grégoire 作者稿 `https://arxiv.org/pdf/1309.6484`，实读 Algorithm 1、Eq. (5)、Theorem 2 tie 条件（PDF pp.3,5–6）。
- Varaiya 作者 PDF 搜索正文 `https://www.researchgate.net/profile/Pravin-Varaiya-2/publication/259138901_Max_pressure_control_of_a_network_of_signalized_intersections/links/606642dba6fdccad3f664404/Max-pressure-control-of-a-network-of-signalized-intersections.pdf#page=8` 直接显示 Eq. (21)。SEU 原刊镜像直接打开失败，不冒称完整PDF通读；已读取 Berkeley 作者主源 `https://connected-corridors.berkeley.edu/sites/default/files/Control%20Experiments%20for%20Signalized%20Intersections%20using%20Q%20Simulator.pdf` 的控制公式以交叉确认。

### C02｜高：8.7%/13.4%“精确盈亏 PPV”混用了不同策略/参数的代价

`scripts/paper_v8/generate_nature_v8_figures.py:1032–1051` 是确定性来源：

- `cost_fa_sym` 取无事故 **SA_WH** 成本6.57（1033），但 `save_tp_byp` 取20%旁路 **Upstream_FixedHold** 收益68.65（1035）。SA_WH 的 headroom 和 hold_scale=0.75 与 FixedHold 不同；不是同一动作的 FP/TP 两种条件成本。
- `cost_fa_dir` 取 frozen **SA_WH_Dir** 成本7.10（1034），`save_tp_dir` 取 **DEV-calibrated** Dir 收益45.88（1037–1038；rho_hi=.80、hold_scale=1，而 frozen .65/.75）。也不是同参数策略。
- launcher:135–139 的正常日误报实验没有 Upstream_FixedHold 臂，也没有 calibrated Dir 的正常日误报臂；所有正常日默认为 bypass=0。主文:72–76、Abstract:5、Table1:66 却把两数作为同一策略“required threshold”，v9仍继承。

**修订**：删去“精确”与当前数值操作规则，或明确它只是混合条件的示意计算，不能用于批准动作。若保留临界PPV这个核心贡献，只补齐**完全同控制器/同参数/同改道语义**的 FP/TP 两分支成本，报告收益异质性与不确定区间；更重要的是使用正确的 Y=0 事件而非无事故（C03）。v9多事件试验不能反向使这两个旧混配数变成正确阈值。

### C03｜高：California 的“未发生上游拥堵”被映射为“没有物理事故”；动态部分不是已验证在线预测—控制联结

**确定代码**：v9 worker:49–81 把 California联合计数硬编码；独立抽取 `(Y,Cset)`，随后 **Y=1→300/360/420/480秒阻塞，Y=0→0秒阻塞**。SI:54定义原Y=1是 issue后首次确认上游拥堵，原Y=0是完整观察窗未拥堵，并不等于没有真实事故。worker:84–94只查分类字符，不调用预测模型、ACI更新或反馈标签成熟。所有“概率输出”事前随机生成，与本次 SUMO 实际观测没有测量算子联结。

同样，300s>硬编码`t_cascade=250`不能把每个Y=1先验视作本次网络实际实现的传播真值：传播仍依赖初始队列、到达相位、改道和策略。没有对每个episode重新独立读取实际传播端点，episode标签是设定，不是物理验证结果。

**影响**：这是“由既有分类频率参数化的合成触发压力测试”，可以研究某种触发流对队列残留的后果；不是把 California 性能无偏迁移到 SLC 的端到端闭环，也未验证本次政策介入后的校准。82个“incident-free”班次是这个映射产生的研究设计结果，不能称真实数据的82个正常班次；26.7%原PPV也不能说本次复现，本次实际6/32=18.75%。SI表已诚实列了18.8%，应让主文定位一致。

**修订**：最小文字修正为“经验分类频率驱动的合成多事件触发实验”，删除“verbatim stream”“end-to-end validation”的过强含义。若必须把H2→H3做成核心实证闭环，需一套固定且明确的跨域情景映射：Y=0至少包含真实但不传播的供给事件；预测器只读本次模拟截至issue的观测，实际传播/恢复由独立端点确定，不能拿设定标签替代实际结果。该方案属于有界新验证，不能靠再抽几个 seed 修补。

### C04｜高：Barcelona 预定 wave-hold 预测未成功，当前三模态长度“操作定律”属于结果后重构

v8 方案:31–34 明确 P-BCN-2 预言20%旁路或方向配时将解锁 **storage-gated wave-hold 相对fixed收益**；88计划含 Barcelona directional。实际 master仅 BCN main 与 div_b1_20，无 directional。结果（主文:58、SI:157–162）是 **SA_WH +0.93% CI[-0.25,+2.35]；FixedHold +0.74% CI[+0.08,+1.44]**。所以预定wave-hold收益没有验证；不是“自动得到第三模式定律”。唯一获益的是 NoHold −0.73%，本来也是比较候选之一，不能偷偷让它替代原先预测对象。

当前 Table1:60–67 再将140/260m分为三类并推荐NoHold/FullHold，已在3城市结果上选机制；主文:80同时承认长短街区收益与offset混杂且变号。城际还改变需求、车道、配时、转向和旁路容量。因此这些长度不能作为独立验证的普适因果临界点；40城市几何统计也不增加这个控制效果的独立验证样本。

正面应保留：Barcelona真实OSM、与旧seed分开、统一参数、所有候选结果均披露，是有价值的新形态开发测试；没有观察到通过删掉坏点制造收益。**“zero parameter tuning”不等于“预先预测已通过”。**

修订：明确判 P-BCN-1的总体不胜fixed部分成立、P-BCN-2 wave-hold增益部分未证实/方向臂未执行；将Table1改为“本次三走廊情景的候选策略图谱”，不再称operating law。若首篇确需可迁移规则，先冻结修订规则并预定独立场景，选择能区分长度与周期/offset/需求作用的小矩阵；不是继续扫长度找正值。

**Fig. 5a 定向核查（回应图面疑问）**：`scripts/paper_v9/generate_nature_v9_figures.py:140–155` 的 Paris、Barcelona、SLC 三城市数据确实全部来自20%旁路，不存在所怀疑的Paris 0%点混入；应明确认可。真正需要修正的是 SA_WH 同一连线在 Paris/BCN 用 frozen 参数、SLC 改用 `div_b1_20_devcal`（148），且用无CI连线呈现三个异质城市（158–160）。应标清不同参数与城市条件、补不确定性，不能让连线暗示固定算法下的连续长度响应。

### C05｜高：重尾/双稳态/旁路不可或缺的结论并未被试验识别

v9 两模式在worker:166、230–314同时改变 **bypass20+FixedHold** 与 **bypass0+directional adaptive SA_WH**。不是固定控制器单独开关旁路，不能从差值独归因空间分流。`Oracle_PerfectForesight`（84–94）只是知道哪个人工episode为Y1后执行同一固定规则；不是对所有合法时序/动作最优的oracle，所以它表现差不能证明所有无旁路控制不可能。

主文:78、SI:252 把`总延误>500veh-h`叫“catastrophic gridlock-tipping/bistable”，但代码与小摘要仅累计延误、终点未进入/未完成、一个cross-lockup汇总；没有双吸引域、持续零吞吐、恢复/滞回轨线或其他双稳态判据。高累计延误不等于格网锁死。所有运行5400s=90min，不支持“multi-hour resilience”。给定均值CI跨零，也不能将仅5vs6或5vs8高延误次数解释为确立的尾风险降低。

修订：当前可表述“少数高延误班次对均值影响显著，典型班次与均值收益方向可不同；两种固定配置后果不同”。删掉proof/vital/indispensable/bistability。若保留物理双稳态或旁路必要性，必须有同控制器同输入的旁路因子对照与明确轨线端点，而不是换阈值或追加常规seed。该工作不是投稿前格式问题，应由核心贡献是否需要决定。

### C06｜高：现有总体收益基准与统计单位被叙事混合，且一个CI实写错了单位

正确读取最终 master：

- bypass20的conformal相对fixed：**−11.3778 veh-h/shift，95%CI[−71.1649,+43.2437]，P=0.7519**；per-alert才是−3.7926、CI[−23.7216,+14.4146]。主文:78/追溯报告把−11.4/shift与后一per-alertCI拼在一起。且该CI来自percentile bootstrap，并非“parametric CI”。
- nobypass的conformal相对fixed：**+42.4592 veh-h/shift，CI[+2.4552,+111.3348]**，不是总体净益；conformal相对always平均还差 **+5.06**，尽管典型班次/90%胜率更好。主文强调对always/noabstain的median与Wilcoxon、SI完整列均值，这种并列本身可成立，但摘要不能只由高win/低常规误报得出整体可部署收益。
- worker/merge只有bootstrap均值与signflip；“exact two-sided”错误：merger:28–31是10000次Monte Carlo，最小可报P=1/10001；不是枚举2^100的exact检验。需要标明假设；signed-rank/符号翻转在强调非对称重尾时不能自动当成均值/median的无条件检验。
- `scripts/paper_v9/build_si_v9.py:101–123` 又在本地稿件构建阶段新算Wilcoxon/median CI；`generate_nature_v9_figures.py:197–202`同样新算median和>500计数。它们是新统计读出而非单纯格式，未作为服务器独立读出及最终master固定字段；违反此项目“服务器分析、本地格式”的分工，也增加版本数值漂移风险。

修订：更正CI单位；主分析清晰指定总完整需求平均损失与fixed对照，典型/分位数作为不同估计对象，二者不可互相替代。在服务器对现有紧凑结果一次性导出同一份最终统计表，包括median/mean/CI/高延误计数和测试方法，本地只渲染。无需交通重算。

## 三、结果完整性与可复现边界

### C07｜中高：Common-OD公式仍与实际正部实现不一致，且不等于全部伤害账本

worker v8:158–169为`max(0,occ_time−min(base_ff,H−depart))`，主文Methods:128写未截断的线性总和，SI:34又概括为Common-OD conservation。人工fixture给occ=10,ff=20时实现0、线性差−10，说明不是代数同一物。真实compact结果也有差异：Barcelona NoHold mean positive=98.434、mean signed=98.431 veh-h；不应把该小差异夸大为推翻收益，但公式必须精确。

正确事项：参考free-flow按base OD而非绕路后的route计算、未进入者按固定H计入、短晚发车辆reference截断，这些改进成立。修订主文公式加正部和有限H参照，明确另报signed excess与总系统时间；Lean线性恒等只适用于signed账。v9仅保留全网络总量和unentered/unfinished，没有每方向/群体账本；它不能完成“不把伤害转移给其他方向”的动态证明，尽管v8静态分组已经有价值。

### C08｜高：v9 回退了 v8 的独立车辆对账；“conservation checked”尚无代码支持

v9 worker:329–336只检查summary存在且末时间≥5398；不核loaded/inserted/ended/running/waiting。340允许trip文件缺失，354–365会将所有未见ID当未进入并给H成本；route free-flow查不到默认0（355）。结果仍可summary_verified=true。这正是v8:1302–1375已修复的错误分类通路，属于本项目实际结果格式缺失/不一致时可达，不是安全防御式角落。

v9输出未记录arrived或独立summary各计数，母merge无法补对账。worker:399总在finally删除含trip/summary的临时目录，这削弱一次性结果再审能力。当前1000统计/0duplicate是真实已有summary记录；**没有证据说实际发生丢文件，但当前程序无法支撑SI:228“conservation checks confirmed”。**

修订：恢复v8既有同一组mandatory文件与独立SUMO字段对账，不另造框架。先看服务器是否另存原始小输出，可验证则只分析不重跑；若已删除则如实保留该局限。未经授权/固定方案不要为补证据直接全量再跑。

### C09｜中高：v9 合并数量快照匹配，但尚非精确来源/退出/预定任务闭合

当前master的20/1000/1000/0与台账最终20 jobs rc0一致，因此不能说本轮没跑完。但merger:56–91只glob并count，不与预期1000 key集合相等比较；重复被计数后仍在dict赋值覆盖，违规、hash不一或summary false也不使merger退出失败。它不检查5个policy齐全、seed9001..9100及episode一致。worker:452–458不存task_id/source/exitcode/参数，launcher:51–58上传动态worker/merge至复用v8 stage，但没有重新冻结所import的v8 worker。因此记录属于“统计集合与scheduler完成摘要匹配”，不能夸大为实际生产源码、依赖和逐run exit已完整认证。

v8有进步但来源仍有限：35个provenance的`git_commit`全部为**11698ca（v7）**，因为launcher:34–38只读当时HEAD并作为字符串传给新未提交worker；这不是新v8源码已在该commit里的证明。参数字段在worker写出，但merger的provenance抽取92–105没有保存params，也没比较指定固定源码。

修订：在原有键上恢复v8严格集合比对；用最终ledger把20个任务ID与20结果文件逐一联结，保留原始退出与实际运行入口路径；归档**实际部署文件**及修复前后差异/时间，避免把传入旧commit标签当文件身份。无需新无用途hash体系。明确首轮修复的理由是发现具体代码不匹配，而不是oracle分数不好；首轮保留不作确认。

## 四、特别需要收口的解释与治理

1. **并非真正全部“预注册一次性”已经成立。** v8计划虽然文字写预先固定，但与执行/新源码是在一个后提交版本里；v9首轮结果已暴露后修复重跑，合法代码纠错可做，科学角色应称修复后评估，不再当从未曝光独立确认。Barcelona原先预测应逐条保留结果，而非只展示新整理的中间长度模式。
2. **安全边界要专业化。** 当前最大绿与主横相位互斥已实改，不能泛化为完整现实NEMA合法性/行人/最小绿/冲突矩阵全覆盖；此处是给定 masks 下的模型信号约束。没有必要再挖与本项目输入无关的极端状态。v8存在2个collision-vehicle-step、v9记录0，不能混池写全场景零碰撞。
3. **误报收益应与同信息强对照分开。** 五个v9 trigger策略同mode控制器相同，公平比较“是否触发”的价值基本成立；Oracle明确额外真值信息作上界参照。但是没有调用MP/CA-BP，不能据v9“5策略”说同时证明相对强控制算法优势；AlwaysMeter是特定always触发基准，不是任何合理未校准概率模型。
4. **局部空间分布不是普适可执行机制的充分证据。** 40城形态是很有价值的描述数据；它不提供40城供需、安全相位、绕行容量、控制效果或转移伤害验证。三城图谱不能直接成为面向六大洲的收益承诺。

## 五、可执行修订顺序与停止条件

### 第一步：本轮可完成的文稿事实修正（不新计算）

- 更正C06 CI/单位/Monte Carlo名称，保留不利均值与分布差异。
- 更正Common-OD公式、Varaiya incident-aware描述；把原版等价改为当前实际聚合变体，保留正确Grégoire标量公式。
- 把v9定位成经验触发频率驱动的合成多事件控制压力测试；“高延误班次”替代双稳态/必需旁路/多小时证明。
- 报Barcelona预定wave-hold收益未证实、directional未运行；Table1降为情景性结果整理，别反写成独立验证定律。
- 删除混策略PPV阈值的实际决策授权含义。

停止条件：每个数值对应当前唯一summary字段、每个claim写清被验证对象、公式与实现一致，不以新文字模拟缺失实验。

### 第二步：只在服务器读取既有小结果，补齐报告和合并证据

- 20个final shard与40job双批次ledger一次性对齐，核预期1000键、5策略/100seed/2mode、需求episode配对与原退出。
- 若尚保留SUMO独立summary/trip小字段，补对账；若没有则明示未独立复核，不用summary末时刻冒充守恒。
- 将所有mean/median/CI/比较对象/分组伤害由一个服务器分析产物输出，本地不再重复统计。

停止条件：确认的是“本次可追溯完整度”，不扩散为重复旧交通重算。

### 第三步：只选择一个真正改变核心论文判断的科学验证

优先级建议：若论文最强主张依赖“相比原版控制器的可迁移收益”，先闭合C01真正movement-level公平基线；若最强主张改为“信息不充分时可靠弃权”，先闭合C03同情景真实观测→预测→动作→独立端点。两者不能都以当前结果后挑出的城市长度模式代替。需要新增实验时先固定方法和终点，小规模人工契约、服务器独立运行，保留失败，不因资源多就堆seed/城市。

本审阅没有授权或启动上述科学试验，没有重写研究方向。建议由主报告综合其它分支评审后，仅选最能修复中心证据链的一项。

## 六、可保留的最强正向陈述

- 原版 Grégoire 压力形状与实际可行信号时序的实现差异值得明确；新最大绿修复正确，建立了可检查的连续绿约束。
- 固定模拟条件下，SLC全保持+旁路获得明显总完整需求收益；Barcelona NoHold的小幅收益和WaveHold未获益显示保持时序存在适用条件，而不是“更多保持一定好”。
- 冻结的配对触发实验中，弃权相对always触发显著减少普通班次不必要干预；该典型收益和少数高延误班次均值风险可以共存。这是可保留的重要机制，不需要“证明旁路不可或缺”来包装。
- 三城市与40城几何资产可以帮助产生下一份可迁移机制假设；尚未形成普适收益定律或现实无害保证。

以上意见只指证据与论断，不判断研究者动机，不以过去错误推定本轮错误，不把网络/计算失败说成交通效果。
