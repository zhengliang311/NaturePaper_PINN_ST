# v8/v9 信息边界、形式化极值与预测—控制衔接独立审查

审查基准：本地 HEAD `3c0960c`（`ee28e29 → 40b2cf1 → 3c0960c`）；日期 2026-12-05。本文为独立审查附件，不是投稿稿件。

## 一、总判断

**v8 确实修复了几个有科学意义的具体错误；但不能据此宣布信息边界全部闭合。v9 增加了连续微观交通运行，却没有实现声称的端到端预测—控制闭环。**

正确的增量包括：真正的缺失标签 AUROC 秩和极值算法；已经观测到的阳性不再被随后缺测撤销；前期有效拥堵不再因另一个缺测点被覆盖；零速度和 NaN 使用一致有效掩码；训练、校准月份准确固定；所有发出预测与有标签样本的分母分开；延迟 ACI 明确按实证适用范围解释。

需要先处理的结论级问题是：

1. 固定模型、固定评分的缺失标签区间，仍被写成信息本身或任意预测器的性能上限。
2. 最终事件目录、结束时刻与未来事件合并仍决定进入样本的对象；当前只证明固定目录条件下的特征前缀可见性，未证明现场可发出的报警流。
3. 阴性标签允许 25% 的后窗缺测，却被写成完全干净、完全可核验的负类；月末“全部解决”也排除了永久删失样本。
4. California 的目标“已有事故后是否出现上游阈值拥堵”被换成 SLC 的“是否存在物理封堵”；10 min 后可取得的报警，被换成 30 s 后动作；模型及 ACI 没有在 SLC 执行。
5. Lean 新增证明的正式命题远窄于完整 sharpness 或算法正确性。人工检验支持算法正确，但不是 Lean 已证明整个算法。

未发现足以认定作者有主观造假意图的材料；以上是可直接定位的实现—语义—主张错配。初轮不利结果、失败更正及宽区间被留存是正确行为，不能因为留存这些内容就免除结论审查。

## 二、实际阅读与运行范围

- 阅读：当前 AGENTS v9/v8 段；完整 `docs/first_paper_v8_scientific_closure_and_transfer_plan_2026-12-05.md`；v9 主文与 SI 的理论、信息、动态运行、Methods 及局限段；v7→v8 报告相关条目与 `paper1_9eb025e_to_v9_comprehensive_traceability_and_comparison_report_20261205.md`；v8 CA 生产脚本；v9 dynamic worker、相关 launcher、merge 入口；v8/v9 契约测试；Lean 新增 theorem_5a–5c；小型 CA 汇总 JSON。
- 本轮未通读 50 篇文献、未重新运行 Lean、未访问服务器、未读取/重算真实交通数组、未训练新模型、未执行 SUMO。
- 实际人工测试命令：

```powershell
& D:/miniconda3/python.exe -m pytest -q tests/test_v8_scientific_contracts.py -k 'sharp_auroc or stopping_time_aci or pre_issue_missingness' -p no:cacheprovider
```

实际退出 0，`3 passed, 5 deselected in 1.60s`。三个测试直接导入生产函数，含旧 AUROC 反例、含 ties 的穷举、未来 NaN 不变性及前期缺测/零速度掩码。**未运行包含真实 Barcelona SUMO 的第八项测试。**

- 另实际运行三个小型人工夹具；代码与输出列于末节。所有操作只读取代码及小摘要，未改原稿/原程序/原实验。

## 三、已经正确修复的内容

### C01：AUROC 缺失标签极值算法正确，先前全 0/全 1 冒充界的问题已解决

`scripts/remote/v8_audit/run_v8_r2_ca_stopping_time_and_sharp_bounds.py:82–150` 先对所有分数求 mid-rank，再对未知项秩排序；固定未知阳性数 k 后，把最小/最大 k 个未知秩加入已知阳性秩和，遍历 k。正负样本数只依赖 k，故这是有限固定分数集上所有二元补全的准确极值，ties 处理也正确，复杂度为 O(N log N + M)。

人工回归得到旧反例的真界 `[0.25,1.00]`，全 0/1 仅为 `[0.6667,0.6667]`；与穷举一致。这里不应继续说“算法仍非 sharp”。

实际 JSON `artifacts/remote_evidence/v8_audit_20261205/v8_r2_ca_stopping_sharp_summary.json:1434–1463` 支持 Info-2 观测 AUROC 0.7484、未知标签真界 `[0.7451,0.7495]`。观测子集 AUROC 不必位于补全全集区间之内，不过这一次确实在内；两者分母不同。

### C02：固定事件目录条件下，已出现阳性的未来缺测撤销错误已修复

同脚本 `381–440` 先找首个有效拥堵命中，若存在即返回阳性及 `t_hit+1`，不再要求随后整个窗口完整。`635–740` 的 heap 在后续 issue 时仅弹出 `t_avail <= t_issue` 的先前结果，误覆盖判断使用当时已经发出的集合，不重算旧集合。人工 future-NaN 夹具前后完全一致，且下一次 issue 前真实发生一次更新。

这是一项具体修复；其正确性以既定 ts、tc、母事件对象和传感器时间可用假设为条件，不等于最终目录已变成实时目录。

### C03：前期缺测和零速度掩码修复正确

`315–377` 对每个有效早期点独立识别拥堵；有效拥堵+另一个 NaN 仍为已拥堵并排除出新发预警风险集。`287–312` 的 `dv_masked` 与拥堵检测共用 `ok`，无效 0.0 不再凭最大速度差制造清障后峰值。人工反例通过。小摘要记录 364 个早期拥堵排除、9 个部分早期缺测保留；不能将这 9 个称作已经确认无早期拥堵，它们只是未观测到早期拥堵。

### C04：固定训练切分、分母及 ACI 保证范围已有改进

`1091–1188` 实际固定 2023-05 训练、2023-10 校准，2024-05/10/11 评价，与主文 `124` 行相符。标准化只在训练特征 fit。未见直接把未来标签放入 Info-2 特征或模型拟合。

`544–631,746–765` 分别汇报所有 issued 集合大小和 observable 标签覆盖率，避免旧分母混用。2024-11：13,969 issued，13,940 observable，29 censored；Info-2 observable singleton+ 为 1,727，而全 issued 为 1,730；PPV 26.69% 是前者的比值。all-issued 弃权为 56.95%，observable 为 56.90%。这些差异在代码和 JSON 中保留是正确的。

ACI `650–654` 与主文 `47` 行明确说 clipped/delayed/Mondrian 结果是实证效果，并不调用原即时反馈保证。没有必要为了本论文再次强行证明新通用 ACI 定理；保持准确归属即可。

## 四、必须整改的发现

### I9-01｜结论级：AUROC“cap”将固定模型识别区间误写成信息极限

**位置**：主文 `5` 行“capping ... AUROC at 0.7484”；`41`、`50` 行标题“predictability/prospective bounds”；`102` 行“Unobserved duration and severity cap ... near 0.75”；生产算法 `82–150`，模型 `1145–1178`。

算法只改变 29 个未观测标签，不改变分数或学习算法，因此 sharp 指的是**这个已训练 HGB 在这个保留评分向量上的标签不确定性**。它不是给所有使用相同信息的学习器的 Bayes AUROC 上界，亦不能把“全事件事后时长/严重度模型更好”推出差额全由不可辨识信息引起。固定分数区间不包含样本抽样误差、跨事件依赖、模型选择不确定性，也不覆盖已标负但未观测到的丢失拥堵。

**最小修改**：写成“the detector-only model achieved AUROC 0.7484; missing-label completions gave [0.7451,0.7495]”。“cap/information ceiling/irreducible”撤去或降为研究假说。理论不可区分见证若另有严格证明可单独保留，不能让这个 AUROC 区间充当该证明。

### I9-02｜结论级：实时预警对象仍由最终目录与未来母事件合并决定

**位置**：CA 脚本 `179–224`、`835–869`；主文 `45,122,124`，SI `53`；traceability 说 F06 完整闭合的段落。

生产路径从最终 `duration` 筛选 10–240 min，使用最终 `t_clear` 排除月尾事件，再用完整月目录按时间邻近和里程合并，重写 ts、tc 和 duration。人工例子：现有 `[50,60]` 事件在 issue52 时长度50min；加入未来 `[63,75]` 事件便合并为125min。最后记录的类别 `type` 也未附首次 `available_at`。传感器的采样时刻不是生产端交付时刻。

因此“eligibility depends solely on past detector availability”并不成立于完整路径。固定目录后，特征使用过去是对的；现场报警流、母事件身份及事件类型实时可得则未证。采样时刻按5分钟向下取整（851行），所以精确“事故开始后10min”本身也只是五分钟网格约定。

**最小修改**：将整条实验称为“time-restricted forecasting replay within a retrospectively defined incident cohort”；Methods 一处列清最终目录、结束时刻合并、无真实交付日志、5min网格。Info-3 保持 archived type。没有新合法 first-seen 原件就不以空适配器假补实时性。

若要更强在线结论：必须有不可变事件发布时钟；按 issue 可见版本建 cohort，并保留后续 merge 为评价映射而非更改先前报警。其余真实数据无需为改措辞而重跑。

### I9-03｜重要：阴性“complete/clean”与 75% 有效窗冲突，未知标签区间覆盖范围过窄

**位置**：CA `426–433`；SI `55`；主文 `45,124`。

无拥堵命中时，代码只要求 `mean(ok_win) >= 0.75` 即判负，返回理由却叫 `negative_window_closed_complete`。人工22格后窗中5格NaN，17/22有效，仍返回已成熟 y=0。这不能排除5格里发生未观测拥堵。若目标是“有效观测上是否超过预定义阈值”，该负类可作为约定；若目标是“实际有没有跨口传播”，则还未完全识别。

**最小修改**：明确阈值是“没有观测到阈值触发，且≥75%窗口有效”，不得说 fully clean/no unrecovered missingness。sharp 区间仅针对代码判 censored 的29条，不涵盖所有可能物理误标。选择更严格无缺测负类会改变标签和分母，须作为明确新协议的有界敏感性，而非悄悄替换既有结果；本轮没有重算这个影响。

### I9-04｜重要：月末 pending=0 不表示所有报警已核验，月尾删失被预先排除

**位置**：CA `212`、`856–861`、`405–406`、`730–756`；SI `62`。

代码月末 pending 只数 heap 中未来会解析且 t_av 超月末的记录。29个 censored 从不入 heap，因而 SI“0 remaining unresolved at month end”与同页29未知相矛盾。更早还有 `tc + max(12,ds)+2 < n_t` 的全窗排除，故当前 admitted cohort 里面月末 pending=0 很大程度由筛选保证，不是在线系统处理完所有月尾报警的实证。

额外人工夹具：长度70格数据，在55已出现阳性、最终t_close74的事件，函数直接返回 `horizon_or_empty`，不会先保留已确认阳性。当前生产在更早一步删掉这种事件，故不能从现有数值推断影响数量，但不能对所有公开函数输入宣称“首次阳性永久保留”。

**最小修改**：SI 改“16 resolved-label callbacks remained pending after the last issue; none of these were scheduled beyond month-end; 29 alerts remained censored”。披露月尾全窗排除。真正全报警在线流程应先扫描已有观测保存阳性、未结束阴性保留 pending/censored；如果后续实施需独立计入额外月尾母事件，不能只改队列统计。

### I9-05｜结论级：v9 不是执行 CA 模型的端到端闭环

**位置**：v9 worker `49–95,166–185,266–314`；主文 `5,11,52,78,130`，SI `226–228`。

`sample_shift_episodes` 用六格频数随机产生 `(Y,set)`。worker 不装载训练模型、校准分位数、CA样本顺序、SLC观测特征或标签反馈；Conformal策略只是读预先采样的字符串 `S1`。SLC占用率在 directional controller 中反馈到信号，队列也真实跨警报连续演化，这种**控制层闭环**是真实的；但其报警层是外生随机过程，没有预测→干预→观测分布改变→延迟校准的闭环。

因此“directly sampling confusion counts”准确，“verbatim stream/verified end-to-end delayed conformal deployment”不准确。各报警之间分类结果独立采样，丢失真实CA日期/事件/条件误差相关性，且总体混淆矩阵作为SLC规律是未经验证的跨域假设。

**最小修改**：统一称“dynamic multi-event traffic stress test under an empirically parameterized exogenous alert process”。保留连续队列和有限需求成本结果；不把它作为预测器迁移、在线 ACI 稳定性或完整运营闭环已完成的依据。若坚持真正端到端：预先固定本地可实现的同含义特征与目标，以SLC当前可见观测实际运行已冻结预测器/校准器，记录动作依赖反馈与真实成熟时刻；这是一个有新必要证据的实验，而非多加随机shards即可完成。

### I9-06｜结论级：桥接时更换了标签、时间和风险群体

**位置**：CA `392–404,414–433,812–869,1040–1063`；v9 worker `51–80,167,170–185,272–278`；主文 `130`。

CA 全部来自已经登记的事故母事件；y=0 表示其后没有检测到预定上游阈值。v9 却把 y=0 设为零物理封堵，并称“正常无事故日”；y=1 设为300/360/420/480s封堵。这把“事故传播预测”的 PPV 换成“是否存在事故”的 PPV，并把未传播事故的干预后果替换成纯正常交通干预成本。固定 Y 阳性也不是从该 SLC 后果中独立测得；单元测试只断言时长>250s，没有测每个场景在固定基线下是否出现相同定义传播。

时间同样不同：CA Info-2 的可见特征用事件后的两格5min，issue在10min；v9施加报警在封堵起点后30s，原模型所需数据尚不存在。300–480s封堵均短于600s。若原模型要到起点后10min方出结果，新封堵那时已结束，干预问题完全不同。ACI阳性20min/阴性60min的反馈延迟也未在SUMO更新报警过程。

**最小修改**：明确这是跨域风险率的合成假设，不声称CA模型即时性已赋予SLC。下一真实桥接至少固定：同目标（已登记事故是否传播）、同issue与采样交付时钟、y=0含非传播事故而非强制正常天、动作关闭消息的可得时钟；先验证这些再算控制收益。不得通过仅放大事件时长来使先前收益重现。

### I9-07｜重要：动作退出和旁路收到额外真值，两个模式不是只改旁路

**位置**：worker `72–79,170–185,266–290`。

动作持续时间由 Y=1 的真实封堵长度精确生成，随后缓冲30s；y=0假报警统一持续360s。旁路窗口也直接根据真正事故起止，且即使报警被漏掉的策略也获得相同的真事件旁路。它可以解释成独立准确 incident-status feed，但这比孤立的 `{1}` 集合多了一个信息源，需要明确，不能说控制只由CA预警集驱动。该相同外生旁路安排在各策略内保持公平，**公平不等于信息已在现场可见**。

20%旁路使用 FixedHold，0%旁路使用 directional SA-WH，因此两种模式同时更换路径和控制策略。不能从它们的尾部差别独立识别“空间旁路不可或缺”；有限两类控制也不能证明所有无旁路策略都无效。主文78行“multi-hour”还超出90min观察窗。

**最小修改**：给出“准确起止状态经30s交付＋外生真事件旁路”的合成假设；结论为“两套指定模式下的差异”，删“proving indispensable/multi-hour resilience”。进一步分离旁路因果作用需预定同控制器的路径因子，不在本轮自动扩实验。

### I9-08｜重要：低误报率收益不是共形校准特有贡献，未验证端到端总体收益

**位置**：worker `84–95`；主文 `76,78,102`；SI `233–250`。

基线为始终动作、含所有模糊集动作及从不动作；没有与相同动作率/相同效用阈值的概率评分策略比较。因此正常班次91%误报成本下降确实是该稀疏动作规则相对始终动作的结果，但不能据此证明需要共形集而不能使用冻结效用阈值或其他选择器。

实际模拟流为每模式300个unique episode、21阳性；singleton仅32次、6TP/26FP，PPV18.75%，不是26.69%。SI披露了这一点是对的。1,000 runs和3,000 episode-executions 是同100shift×3episode在5策略×2模式复用，不能作3,000独立报警。20%旁路 vs Fixed 的mean gain区间跨0；0%旁路 singleton vs Fixed反而均值增害（SI240行）。26.69%大于静态 break-even 不足以证明动态总体收益，已见的动态异质成本恰说明二类固定收益近似有边界。

**最小修改**：突出“在假设报警过程中减少不必要动作，保留平均与尾部代价”；不说总体效益已证明、不把median胜率换成mean需求成本降低。是否需要等动作率基线由论文是否声称共形独有贡献决定：若不声称，可仅收缩文字，避免再开方法竞赛。

### I9-09｜重要：新增 Lean 命题范围被扩大，且存在一个精确数值误写

**位置**：`formal_proofs/CascadeWaveTheorems.lean:463–474`；SI `35,45–49`；主文 `112`。

Lean `theorem_5a` 只有整数的 `r_lo < r_hi → R_base+r_lo < R_base+r_hi`。没有AUROC函数、mid-rank、固定k子集、全体赋值集合、rank-sum公式或全局极值量词。因此可以说证明了一个秩交换使用的整数代数引理，不能说机器证明了 O(N log N) 算法和 exact sharpness。注释里的“uniquely”在分数ties存在时也不成立；生产算法正确使用mid-rank，不受这条注释影响。

同理5b只证缩放整数恒等式/不等式（490–496），5c只证在已假定额外绿时cap前提下的算术上界（507–512）；它们不是完整策略状态机的机器验证。其他agent负责原版Grégoire公式与控制器行为，不在本附件重复。

**最小修改**：将Lean覆盖表限定为实际形式化命题；AUROC全局极值保留可读数学证明＋生产穷举回归，不必为当前论文造大量形式化工具。若要宣称完整形式化，必须直接定义秩、赋值、tie缩放和极值算法，不能靠注释替代。

**明确数值错配**：SI49行说Info-2极值在k=13/16；JSON1459–1460是min k=17、max k=12。13/16来自另一阶梯，不应混用。uniform全0=0.7482、全1=0.7465；如果按数字排序写区间可保留，但“all0/1”表头应说明顺序。

### I9-10｜重要：固定训练是正确的，但重复使用11月不能继续当全新独立确认

**位置**：CA `1107,1190–1219,1230–1242`；主文 `34,122` held-out2024-11；v7→v8修订、v9混淆矩阵和traceability。

2024-11已在v7读取，再依据审稿修改标签、选择风险群体、算分和共形统计，v9又用其混淆矩阵设计/参数化新仿真。没有证据显示训练权重直接使用11月标签，也不能因此说它对整个研究过程仍是未曝光确认集。固定模型再审计可正当保留为 chronologically held-out replay，但不得升级为一次新的 prospective confirmation，不能用每个版本都未训练11月来抹掉研究决策层面的曝光。

**最小修改**：明确这是经审计更正的保留时间段评价；如需完全独立性能确认，待目标、cohort、时钟、拒识与桥接规则真正固定后才开启新数据，保留旧结果。不为增加“一次性”字样而立刻打开更多月份。

## 五、最小可执行收口顺序

1. **先修主张，不重算**：纠正AUROC cap、end-to-end、实时目录、月末全解决、clean-negative、Lean全算法证明、极值k错位、3000独立样本暗示、multi-hour/indispensable等。一次同步main/SI/traceability及figure标题。
2. **固定现有结果的准确证据身份**：CA是最终事件目录条件下的时序约束预测回放；v9是采用实证频数参数化报警的连续微观情景试验。保留其真实积极结果与不利结果，不将它们拼接为已实施现场闭环。
3. **只选择一个会改变主张的缺口**：若首篇必须证明信息→干预可实施性，则优先统一目标与issue/feedback时钟，再预先固定一个有界完整链试验；若不要求该强主张，则结束额外方法扩张，用现有证据支撑有限机制论文。不能以更多城市图或更多独立随机种子替代这项桥接。
4. **如重新评价，保留旧评价身份和全部结果**：必要的新端点/缺失规则形成新的科学修订，不把旧队列成本或旧性能静默覆盖。结果分析只在服务器进行，返回紧凑摘要。

## 六、本轮人工夹具的完整命令与实际输出

目的：判别“完全负类”“月末阳性不可撤销”“完整路径issue可见性”是否由当前代码支持；若不支持，应改结论或明确新验证协议，而不是重做已正确的秩和算法。

```powershell
@'
import json,sys
sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0,'scripts/remote/v8_audit')
import run_v8_r2_ca_stopping_time_and_sharp_bounds as r
import numpy as np
arr=np.zeros((3,400,3),dtype=np.float32)
arr[:,:,0]=350;arr[:,:,1]=.07;arr[:,:,2]=65
vm=np.full((2,288),65,dtype=np.float32)
kp=np.full((2,288),.12,dtype=np.float32)
b={i:(vm,kp,1.8,29.,5.) for i in range(3)}
missing=arr.copy();missing[1,52:57,2]=np.nan
neg=r.evaluate_stopping_time_online_label(missing,b,1,50,62,0,2)
end=arr[:,:70,:].copy();end[1,55,2]=25;end[1,55,1]=.35
pos_end=r.evaluate_stopping_time_online_label(end,b,1,50,62,0,2)
a={'fwy':'1','dir':'N','t_start':50,'t_clear':60,'pm':1.,'dur_min':50,'type':'A'}
c={'fwy':'1','dir':'N','t_start':63,'t_clear':75,'pm':1.,'dur_min':60,'type':'B'}
old=r.union_find_cluster_incidents([a],2024,11,400)
new=r.union_find_cluster_incidents([a,c],2024,11,400)
print(json.dumps({'five_missing_of_22_negative':neg,
 'positive_before_month_end_horizon_extends':pos_end,
 'future_catalog_merge_duration':[old[0]['dur_min'],new[0]['dur_min']]},indent=2))
'@ | & D:/miniconda3/python.exe -
```

实际退出0：

```json
{
  "five_missing_of_22_negative": {
    "obs_online": true, "y_online": 0, "t_avail_online": 74,
    "onset_after_issue_slots": null,
    "reason": "negative_window_closed_complete"
  },
  "positive_before_month_end_horizon_extends": {
    "obs_online": false, "y_online": -1, "t_avail_online": -1,
    "reason": "horizon_or_empty"
  },
  "future_catalog_merge_duration": [50.0, 125.0]
}
```

这些是接口/数学语义夹具，不是新真实交通结果，也未估计真实数据里误标或月尾排除的数量。

## 七、文献继承范围

文本检查：v8、v9主文均50条参考文献，编号及完整条目逐条相同（`changed=[]`）。当前门禁 `scripts/paper_v9/verify_v9_scientific_integrity.py:34` 实际读取 `paper/v8_verified_bibliography.json`。这只能确认继承一致，不能作为“本轮重新对照50篇原文”的证据。本附件不重复主审的文献任务；尤其 Manski/ACI 的引用须受 I9-01/C04 的真实适用范围约束。
