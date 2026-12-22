# v10.1 六篇关键最近邻原文审读与新颖性定位

日期：2026-12-06。对象：提交 `a6dd1eb6b0237b97cd67920afce57fa09b324374` 的 `paper/manuscript_v10_nature_cities.md` 与 `paper/supplementary_information_v10.md`。本补充仅审 Taylor (2017)、Wu & Liu (2011)、Liu et al. (2009)、Han et al. (2014)、Han & Gayah (2015)、Boeing (2025)，不作全部 54 篇参考文献已核验的声明。不改原稿，不新增交通计算。

## 1. 总判断

现稿已经引用了正确的关键前人，但主文第 9 行用一句 “deterministic cycles or known inflows” 概括四篇信号与排队论文，压缩过度，弱化了它们已经解决的观测缺失、非周期回溢与相位—供给相互作用。建议改写，而不是仅添加一条自我保护性局限。

六篇原文支持的公平定位是：**基础波几何、事件数据队列估计、信号平均化的适用边界、拓扑路口合并均为已有成果；本稿拟增加的是把传播、信息与行动后果放在同事件、同目标、同时间基准下作可检验连接。** 此连接的价值取决于当前独立证据与比较设计，不能由引用前人“没有做我们的整套组合”自动推出重大新颖性。

以下分别标明实际阅读层级。出版社检索预览的摘要是原文摘要，但不等于读取了全文；作者网站中的 PDF 链接存在，也不等于 PDF 内容已取得。

## 2. Taylor et al. (2017)：双前缘与清障后的最大排队范围

**条目。** Taylor, N. B., Olstam, J., Bernhardsson, V. & Nitsche, P. *Modelling delay saving through pro-active incident management techniques*. European Transport Research Review 9, 48 (2017). DOI: `10.1007/s12544-017-0265-5`。

**实际来源与层级。** 已打开并阅读[出版社开放全文](https://link.springer.com/article/10.1007/s12544-017-0265-5)：§3.1 与 Fig. 4、容量调整、两种模型比较、§6 结论。不是只依据摘要。

**原文支持。** §3.1 明确说明清障后从队首产生向上游传播的释放波，最大排队范围由队尾波与释放波相遇决定；模型也允许分阶段事件与时变需求。因此现稿第 9、17–21 行将两前缘几何归功于 Taylor 是正确的。后清障排队继续影响上游不能作为本稿首次发现。

**定位修订。** 初始队长、正接触与零测度掠过的精确条件及其形式化整理，可以作为本稿对指定模型的分析表达；不能把代数重述或 Lean 证明本身写成新交通定律。建议贡献动词采用 “derive an operational criterion from classical two-front geometry”，并用真实端点证据检验该条件对应什么可观察量。

## 3. Wu & Liu (2011)：已经有信号干道多波前与现场回溢验证

**条目。** Wu, X. & Liu, H. X. *A shockwave profile model for traffic flow on congested urban arterials*. Transportation Research Part B 45(10), 1768–1786 (2011). DOI: `10.1016/j.trb.2011.07.013`。

**实际来源与层级。** 读取了[出版社页面](https://www.sciencedirect.com/science/article/pii/S0191261511001135)经检索工具返回的原始摘要、Highlights 与 Introduction 预览；直接打开全文失败。另打开[作者 Michigan 实验室论文表](https://sites.google.com/a/umich.edu/traffic/publications)并沿其链接打开[作者 PDF 入口](https://drive.google.com/file/d/1AAV3qfdBeUvxq9YIaCZCyHpQv0dnoioU/view?usp=drive_open)，但该入口只返回 Drive 页面，未读到 PDF 正文。**不声称读过方法、全部结果或限制段。**

**原文支持。** 摘要描述排队、释放、离开、压缩四类波前；引言明确讨论回溢破坏稳态周期模式，并以延长红灯或分解周期处理这种情形。原文还报告六个相邻实际信号路口的 SMART-SIGNAL 数据及持续多周期回溢验证。

**定位修订。** 不能把显式波前、相邻信号路口传播或现场验证本身当作空白；“deterministic cycles” 容易让读者误以为该文只处理稳定周期。可以准确说该文建立确定性的波前传播模型，而本稿检验的是**有误报与反馈缺失时，是否值得触发有限存储约束下的行动**。不据未取得的全文断言其绝无任何不确定性处理。

## 4. Liu et al. (2009)：当前到达不可测正是其研究问题

**条目。** Liu, H. X., Wu, X., Ma, W. & Hu, H. *Real-time queue length estimation for congested signalized intersections*. Transportation Research Part C 17(4), 412–427 (2009). DOI: `10.1016/j.trc.2009.02.003`。

**实际来源与层级。** 读取[出版社页面](https://www.sciencedirect.com/science/article/pii/S0968090X09000230)经检索返回的完整原始摘要与引言片段；直接全文打开失败。沿 Michigan 作者论文表打开[PDF 入口](https://drive.google.com/file/d/1SqPk9FyBKUMBNbnzM88KfIN6ZPv5MTlv/view?usp=sharing)，没有取得正文。阅读层级为**原始摘要及有限引言，不是全文**。

**原文支持。** 排队覆盖检测器后，当前周期到达计数不可获得，恰是该文针对的失效情形。作者用前一周期排队消散过程与高分辨事件记录区别放行流和上游到达，估计超出检测器位置的长队，并报告现场真值比较。

**定位修订。** 把这篇与 “known inflows” 连在一起是不公允的概括；虽主文用了 “or”，仍会遮蔽其真正贡献。它直接属于本稿“信息边界”的最近邻，不仅是一般物理模型背景。建议明确承认：**缺失当前到达时，过去放行过程能够提供状态信息；本稿进一步研究预测不确定性如何影响行动与反馈。** 新增的可识别性或误差界须具体说明超出这一既有结果的条件与对象。

## 5. Han et al. (2014)：平均绿信比失效及相位—回溢耦合已有理论

**条目。** Han, K., Gayah, V. V., Piccoli, B., Friesz, T. L. & Yao, T. *On the continuum approximation of the on-and-off signal control on dynamic traffic networks*. Transportation Research Part B 61, 73–97 (2014)。

**实际来源与层级。** 已打开[作者 arXiv 全文 PDF](https://arxiv.org/pdf/1309.3461)，阅读摘要、引言贡献条目、§4–6 的结论范围，重点 §6 与 Figs. 6–8（PDF 页 20–21）、§7 数值说明。PDF 页眉有将推荐引用年份写作 2015 的异常；不能用该页眉覆盖出版社卷 61 的 2014 发表年份。[出版社入口](https://www.sciencedirect.com/science/article/pii/S0191261514000022)。

**原文支持。** 作者研究连续平均信号近似与显式开关信号的收敛及误差条件。§6 给出周期内反复出现的瞬态回溢反例：相同绿信比分配因相位与接收能力相互作用产生不同通过量；即使周期变短，平均化也未必收敛。

**定位修订。** 不能把“平均服务掩盖短时传播/相位耦合”作为本稿独有理论突破。本稿 UDOT 五模型结果是特定数据、边界输入与观测映射下的经验比较，不自动升级为首次分离脉冲与传播。当前 20 条有限维 Lean 引理也不应暗示比该文连续守恒律的收敛/误差理论更一般。可以突出把这些已知适用边界转成**实测时间分辨率与行动决策的可检验后果**。

## 6. Han & Gayah (2015)：已处理 offset、spillback、复杂相位及误差界

**条目。** Han, K. & Gayah, V. V. *Continuum signalized junction model for dynamic traffic networks: offset, spillback, and multiple signal phases*. Transportation Research Part B 77, 213–239 (2015). DOI: `10.1016/j.trb.2015.03.005`。

**实际来源与层级。** 已打开[作者所在机构 Penn State 的正式成果页](https://pure.psu.edu/en/publications/continuum-signalized-junction-model-for-dynamic-traffic-networks-/)，阅读完整原始摘要与元数据；[出版社页](https://www.sciencedirect.com/science/article/pii/S019126151500048X)原摘要可检索，全文未取得。**未核验全文各定理条件或数值实验细节。**

**原文支持。** 摘要明确给出信号偏移、复杂回溢、复杂相位的连续模型扩展，在指定条件下有不随时间增长的有界近似误差，并讨论多进多出、全红和专用转向车道。

**定位修订。** 正确的分界不是“前人缺少信号或路口复杂性”，而是这些模型结果尚不等于本稿要检验的**带误报、延迟和行动删失的完整预测—行动系统**。此六篇定向阅读可支持该具体比较，却不能证明整个控制文献从未研究噪声警报；请删去无范围的全领域否定句。

## 7. Boeing (2025)：支持拓扑意识，不为本稿具体操作规则背书

**条目。** Boeing, G. *Topological graph simplification solutions to the street intersection miscount problem*. Transactions in GIS 29, e70037 (2025). DOI: `10.1111/tgis.70037`。

**实际来源与层级。** 已打开[出版社开放全文](https://onlinelibrary.wiley.com/doi/full/10.1111/tgis.70037)，阅读 §3.1、§3.2、Figs. 3–5 说明与方法解释。

**原文支持。** 边简化须保留真实端点及曲线几何；空间邻近不等于拓扑相连。作者的拓扑合并是在空间簇内诱导子图，再按弱连通分量拆分，并重建连边；这比只按欧氏距离合并更符合实际路口。

**定位修订。** 当前主文 84、126 行及 SI 440 行使用“25 m 空间簇 + 全图最短路径不超过 40 m”的自定义规则，并非原文所述簇内诱导子图算法。应写 **adapted from the topology-aware consolidation principle** 并说明差异，不能让“Following Boeing”替代方法交代。Boeing 不支持把拆分计数直接称作实际立交数量，也不支持由街区长度直接推出控制效益或 140/260 m 通用操作阈值。该部分是已有方法启发的形态描述，不是本稿新控制定律。

## 8. 可执行的最小文本修订

### 必须改

1. **主文第 9 行：** 删除笼统的 “analyze deterministic cycles or known inflows”。用具体已有贡献说明研究基座，随后提出本稿自己的问题，不贬低前人。
2. **主文第 11、21 行的贡献定位：** 以“形式化整理指定模型条件”和“连接物理—信息—行动证据”表述增量；不能用证明条数充当交通理论深度或新颖性量尺。
3. **主文第 84、126 行与 SI 第 438–440 行：** 区分 Boeing 原算法与本稿适配。删去未经实物分类验证的“911 overpasses”，不要把该引用当作形态—控制跨城外推的依据。

### 建议替代的引言骨架

以下是组织方案，不是已经验证完毕的新颖性宣言；正式合稿需与实际闭环证据同步。

> Classical wave theory explains why a queue can continue to threaten an upstream junction after a blockage clears [19]. Shockwave-profile and event-based queue-estimation models resolve arterial spillover and recover information when queues obscure arrival detectors [20,21]. Continuum junction theory establishes when averaged signal service approximates explicit phases and when transient spillback breaks that approximation [22,23]. Building on these results, we ask when an imperfect warning justifies upstream metering once the benefits, false-alarm costs, finite storage and action-dependent feedback are evaluated on a common event and clock.

这段的前三句分别有上述原文支撑。最后一句是本稿研究问题，不把“前人没做整套组合”宣称为已经证明的文献空白。后续应先用一个清晰结果回答它，再集中解释适用条件。

## 9. 对创新增量的公正结论与未核实范围

**正确之处：** Taylor 的经典先行归属已写入主文；Wu/Liu/Han/Boeing 均为与当前叙事直接相关的真实最近邻；当前不再把 H 的解析解码器冒称 PINN，整体方向比单纯方法胜负更有科学意义。

**尚需成立的真正增量：** 在共同信息、共同目标、共同时间基准下，准确预测何时有害/无益，拒识与广泛行动何时各自占优，行动删失如何破坏反馈校准，以及修正是否改善完整需求与分方向后果。这些是可以有价值的系统机制问题，但由本稿自身证据决定是否成立。

**不可从本次审读推出：** 最近邻已经穷尽；本稿所有数学命题均具新颖性；三座仿真城市形成普适操作律；40 城几何投影验证控制效果；存在主观作弊或故意遗漏。当前发现属于可证实的引用压缩与贡献定位偏差，不能据此推断作者意图。

访问边界：Taylor、Han (2014)、Boeing 阅读了相关原文全文段落；Wu (2011) 为出版社摘要与引言预览；Liu (2009) 为出版社摘要与有限引言；Han (2015) 为机构保存的完整原始摘要。无法访问的全文已明确标注，不以索引、标题或 PDF 链接存在代替全文审读。
