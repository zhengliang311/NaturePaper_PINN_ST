# v7：50条参考文献与引文支持关系完整附录

本附录日期：2026-12-05。使用当前 `paper/manuscript_v7_audit_revision_20261205.md`（M）与 `paper/supplementary_information_v7_audit_revision_20261205.md`（S）的引用落点，书目取自 `paper/v7_verified_bibliography.json`，本轮外部元数据取自 `tmp/v7_bibliography_metadata.json`。行号为本次读取时快照，后续编辑可能移动；正文中的数学区间、零一边界与代码数字不作引文。

## 核验范围与结论

- 本轮50条中，**39条API返回成功**（含Crossref与DataCite；不代表每个字段完整或每处语义已核准），**5条HTTP429**（1、3、5、22、35），**6条按原始非DOI网址处理**（21、23、33、38、41、42）。39条API完整响应保留在上述JSON，原始作者数组没有省略。
- 这不是“本轮通读50篇全文”的声明。正文支持主要复用2026-12-04前轮三份专项阅读记录：`tmp/v6_citation_support_1_14.md`、`tmp/v6_citation_support_15_31.md`、`tmp/v6_citation_support_32_48.md`。旧1–23与新1–23对应；新24为Nie；新25–49对应旧24–48；新50为Samandar数据集。每条明确摘要、索引片段、相关全文、未取得全文的层级。
- 本子审本轮实际再次读取了41的官方PDF之设定/Eq2/§4.1，及33的NeurIPS官方摘要（9作者及新DOI）；未把这些局部阅读冒称逐页全文审查。其他条目当前访问层级来自缓存或前轮记录，不伪装成本轮重读。
- 50个编号均在当前主文至少出现一次，未发现未定义/失联编号；SI大部分不单独用数字引文，不能把其数值区间当参考文献。书目真实性与引用支持是两个层次；没有大面积虚构书目的证据，但方法文章/具体数据出处、旧机制/新增贡献、原算法/项目变体仍须严格区分。
- **必须保留的人工判断**：43的Diakaki不能按Crossref错字段改回Kiakaki；49的复姓Alvarez Lopez按DLR；30的直升机副标题按原件；36出版年2017；33补官方DOI `10.52202/085713-2796`。17的原文语义核验仍未闭合；总审随后取得24的Wiley原文相关章节，更新见该条。35仅是ATSPM方法，50才是本项目数据出处；37仅是Bluetooth方法，Austin资料须由市政数据ID/链接负责。

## 逐条书目、用途与支持程度

### 1. Daganzo, C. F. Urban gridlock: macroscopic modeling and mitigation approaches. *Transp. Res. Part B* **41**, 49–62 (2007).

- **DOI／原始入口**：[10.1016/j.trb.2006.03.001](https://doi.org/10.1016/j.trb.2006.03.001)。
- **当前引用落点**：M 9；S 无独立数字引用。
- **本轮书目状态**：本轮API 429，未取得该次元数据；不是文献不存在，不计入39条成功。
- **原文阅读层级**：前轮仅出版社索引的摘要/引言片段；本轮API 429，未得全文。 [对应一手来源](https://www.sciencedirect.com/science/article/pii/S0191261506000282)。
- **用途与支持**：M9宏观锁死背景及有限街区核算。支持积累—产出与抑制网格锁死；不单独证明清障后首次跨口阻断。
- **必要修订／未决项**：保留宏观背景引用；明确具体事故波命题的直接来源为18。

### 2. Geroliminis, N. & Daganzo, C. F. Existence of urban-scale macroscopic fundamental diagrams: some experimental findings. *Transp. Res. Part B* **42**, 759–770 (2008).

- **DOI／原始入口**：[10.1016/j.trb.2008.02.002](https://doi.org/10.1016/j.trb.2008.02.002)。
- **当前引用落点**：M 9；S 无独立数字引用。
- **本轮书目状态**：本轮API元数据返回成功；未发现题名/正式年份/卷页的新增确定性错配（以下例外字段另列）。
- **原文阅读层级**：前轮作者工作稿相关正文（非2008排印版逐页复核）；本轮元数据成功。 [对应一手来源](https://escholarship.org/content/qt2rq792j1/qt2rq792j1.pdf)。
- **用途与支持**：城市尺度MFD实证基础。横滨检测器/GPS支持积累—产出关系，不证明本项目事故时码或新控制收益。
- **必要修订／未决项**：2007工作稿与2008期刊年份区分，当前2008正确。

### 3. Helbing, D. Traffic and related self-driven many-particle systems. *Rev. Mod. Phys.* **73**, 1067–1141 (2001).

- **DOI／原始入口**：[10.1103/RevModPhys.73.1067](https://doi.org/10.1103/RevModPhys.73.1067)。
- **当前引用落点**：M 9；S 无独立数字引用。
- **本轮书目状态**：本轮API 429，未取得该次元数据；不是文献不存在，不计入39条成功。
- **原文阅读层级**：前轮APS摘要；本轮API 429；未取得整篇正文。 [对应一手来源](https://journals.aps.org/rmp/abstract/10.1103/RevModPhys.73.1067)。
- **用途与支持**：交通动力学、停走波与微—宏观模型综述，适合一般背景。
- **必要修订／未决项**：不能据摘要把特定清障首达链认定为既有实证或本项目已验证。

### 4. Mahmassani, H. S., Saberi, M. & Zockaie, A. Urban network gridlock: theory, characteristics, and dynamics. *Transp. Res. Part C* **36**, 480–497 (2013).

- **DOI／原始入口**：[10.1016/j.trc.2013.07.002](https://doi.org/10.1016/j.trc.2013.07.002)。
- **当前引用落点**：M 9；S 无独立数字引用。
- **本轮书目状态**：本轮API元数据返回成功；未发现题名/正式年份/卷页的新增确定性错配（以下例外字段另列）。
- **原文阅读层级**：前轮出版社摘要/Highlights索引；本轮元数据成功，未通读全文。 [对应一手来源](https://www.sciencedirect.com/science/article/pii/S0968090X13001551)。
- **用途与支持**：网络gridlock、异质性与迟滞背景。
- **必要修订／未决项**：保持网络尺度定位，不把平均密度的锁死模型等同于本稿单路口首次到达。

### 5. Loder, A., Ambühl, L., Menendez, M. & Axhausen, K. W. Understanding traffic capacity of urban networks. *Sci. Rep.* **9**, 16283 (2019).

- **DOI／原始入口**：[10.1038/s41598-019-51539-5](https://doi.org/10.1038/s41598-019-51539-5)。
- **当前引用落点**：M 9；S 无独立数字引用。
- **本轮书目状态**：本轮API 429，未取得该次元数据；不是文献不存在，不计入39条成功。
- **原文阅读层级**：前轮作者机构摘要及出版社/PMC索引的相关正文；本轮API 429。 [对应一手来源](https://pmc.ncbi.nlm.nih.gov/articles/PMC6841661/)。
- **用途与支持**：城市网络容量和临界积累的拓扑差异，适合MFD容量背景。
- **必要修订／未决项**：不将网络容量关系当作事件级传播、信号或事故时钟的直接验证；没有本轮全文通读。

### 6. Ambühl, L., Loder, A., Bliemer, M. C. J., Menendez, M. & Axhausen, K. W. A functional form with a physical meaning for the macroscopic fundamental diagram. *Transp. Res. Part B* **137**, 119–132 (2020).

- **DOI／原始入口**：[10.1016/j.trb.2018.10.013](https://doi.org/10.1016/j.trb.2018.10.013)。
- **当前引用落点**：M 9；S 无独立数字引用。
- **本轮书目状态**：本轮API元数据返回成功；未发现题名/正式年份/卷页的新增确定性错配（以下例外字段另列）。 2020卷期与DOI中2018不同不构成误写。
- **原文阅读层级**：前轮作者工作稿摘要/引言；本轮元数据成功。 [对应一手来源](https://www.research-collection.ethz.ch/server/api/core/bitstreams/13fd3a74-d283-4da4-999b-ee432accc35a/content)。
- **用途与支持**：有物理含义的MFD形式与容量参数化。
- **必要修订／未决项**：2020为正式卷期年，DOI包含2018不构成错误；稳态近似不直接给有限事故波规律。

### 7. Saberi, M. et al. A simple contagion process describes spreading of traffic jams in urban networks. *Nat. Commun.* **11**, 1616 (2020).

- **DOI／原始入口**：[10.1038/s41467-020-15353-2](https://doi.org/10.1038/s41467-020-15353-2)。
- **当前引用落点**：M 9；S 无独立数字引用。
- **本轮书目状态**：本轮API元数据返回成功；未发现题名/正式年份/卷页的新增确定性错配（以下例外字段另列）。
- **原文阅读层级**：前轮PMC相关正文；本轮元数据成功。 [对应一手来源](https://pmc.ncbi.nlm.nih.gov/articles/PMC7138808/)。
- **用途与支持**：拥堵簇的传播/消散和网络尺度规律，支持引言分线定位。
- **必要修订／未决项**：现场速度关联与模型拟合不是事故信号干预的现场随机因果验证。

### 8. Duan, J. et al. Spatiotemporal dynamics of traffic bottlenecks yields an early signal of heavy congestions. *Nat. Commun.* **14**, 8002 (2023).

- **DOI／原始入口**：[10.1038/s41467-023-43591-7](https://doi.org/10.1038/s41467-023-43591-7)。
- **当前引用落点**：M 9；S 无独立数字引用。
- **本轮书目状态**：本轮API元数据返回成功；未发现题名/正式年份/卷页的新增确定性错配（以下例外字段另列）。
- **原文阅读层级**：前轮出版社/PMC索引的摘要及相关Results/Methods；本轮元数据成功。 [对应一手来源](https://pmc.ncbi.nlm.nih.gov/articles/PMC10695996/)。
- **用途与支持**：已研究利用最初5/10/15分钟增长预测后续大拥堵，是信息边界近邻。
- **必要修订／未决项**：新颖性不可写成首次早期预警；应区别网络簇增长与本项目事故归档时钟及拒识。

### 9. Zhang, L. et al. Scale-free resilience of real traffic jams. *Proc. Natl Acad. Sci. USA* **116**, 8673–8678 (2019).

- **DOI／原始入口**：[10.1073/pnas.1814982116](https://doi.org/10.1073/pnas.1814982116)。
- **当前引用落点**：M 9；S 无独立数字引用。
- **本轮书目状态**：本轮API元数据返回成功；未发现题名/正式年份/卷页的新增确定性错配（以下例外字段另列）。
- **原文阅读层级**：前轮作者摘要与PMC索引相关正文；本轮元数据成功。 [对应一手来源](https://arxiv.org/abs/1804.11047)。
- **用途与支持**：拥堵簇尺度、恢复及韧性统计关系。
- **必要修订／未决项**：不等同于事故清障后逐方向无害或局部波理论的直接证据。

### 10. Boeing, G. Urban spatial order: street network orientation, configuration, and entropy. *Appl. Netw. Sci.* **4**, 67 (2019).

- **DOI／原始入口**：[10.1007/s41109-019-0189-1](https://doi.org/10.1007/s41109-019-0189-1)。
- **当前引用落点**：M 9；S 无独立数字引用。
- **本轮书目状态**：本轮API元数据返回成功；未发现题名/正式年份/卷页的新增确定性错配（以下例外字段另列）。
- **原文阅读层级**：前轮作者摘要及出版社索引Methods/Results；本轮元数据成功。 [对应一手来源](https://arxiv.org/abs/1808.00600)。
- **用途与支持**：街网方向、配置、熵及形态异质性。修订稿已移到urban-form句，匹配改善。
- **必要修订／未决项**：不再把它列为事件动态传播/恢复机制文献。

### 11. Louf, R. & Barthélemy, M. How congestion shapes cities: from mobility patterns to scaling. *Sci. Rep.* **4**, 5561 (2014).

- **DOI／原始入口**：[10.1038/srep05561](https://doi.org/10.1038/srep05561)。
- **当前引用落点**：M 9；S 无独立数字引用。
- **本轮书目状态**：本轮API元数据返回成功；未发现题名/正式年份/卷页的新增确定性错配（以下例外字段另列）。
- **原文阅读层级**：前轮作者摘要/出版社索引；本轮元数据成功。 [对应一手来源](https://arxiv.org/abs/1401.8200)。
- **用途与支持**：拥堵与城市增长、出行及延误的尺度关系。
- **必要修订／未决项**：适合城市意义，不能直接支持清障后路口首达。

### 12. Wang, L., Saiz, A. & Li, W. Natural fragmentation increases urban density but impedes transportation and city growth worldwide. *Nat. Cities* **1**, 642–653 (2024).

- **DOI／原始入口**：[10.1038/s44284-024-00118-5](https://doi.org/10.1038/s44284-024-00118-5)。
- **当前引用落点**：M 9；S 无独立数字引用。
- **本轮书目状态**：本轮API元数据返回成功；未发现题名/正式年份/卷页的新增确定性错配（以下例外字段另列）。
- **原文阅读层级**：前轮Nature Cities出版社摘要、图题及元数据索引；付费正文未通读。本轮API成功。 [对应一手来源](https://www.nature.com/articles/s44284-024-00118-5)。
- **用途与支持**：自然地理破碎化与绕行、密度及增长关联，作为城市尺度意义参照。
- **必要修订／未决项**：自然地理障碍不是人为街网碎片化，也不是本项目事故供给冲击因果验证。

### 13. Fang, D. et al. Stress-testing the cascading economic impacts of urban flooding across 306 Chinese cities. *Nat. Cities* **3**, 89–101 (2026).

- **DOI／原始入口**：[10.1038/s44284-025-00372-1](https://doi.org/10.1038/s44284-025-00372-1)。
- **当前引用落点**：M 9；S 无独立数字引用。
- **本轮书目状态**：本轮API元数据返回成功；未发现题名/正式年份/卷页的新增确定性错配（以下例外字段另列）。
- **原文阅读层级**：前轮Nature Cities摘要、图题与实验室介绍；付费正文未通读。本轮API成功。 [对应一手来源](https://www.nature.com/articles/s44284-025-00372-1)。
- **用途与支持**：306城洪水经济级联和损失外溢，支持跨初始受损位置核算的重要性。
- **必要修订／未决项**：并非道路队尾、信号干预或本项目事故数据来源；题名及2026卷期保留。

### 14. Arora, N. et al. Urban congestion relief experiments through routing-app interventions. *Nat. Cities* **3**, 591–598 (2026).

- **DOI／原始入口**：[10.1038/s44284-026-00443-x](https://doi.org/10.1038/s44284-026-00443-x)。
- **当前引用落点**：M 9；S 无独立数字引用。
- **本轮书目状态**：本轮API元数据返回成功；未发现题名/正式年份/卷页的新增确定性错配（以下例外字段另列）。
- **原文阅读层级**：前轮Nature Cities摘要、索引PDF相关方法页；不是全篇逐页阅读。本轮API成功。 [对应一手来源](https://www.nature.com/articles/s44284-026-00443-x)。
- **用途与支持**：现场导航分流实验与完整受影响行程核算，是第三问方法学参照。
- **必要修订／未决项**：不得把其现场证据转借为本项目仿真现场有效性；处理安排不无依据写成完全随机试验。

### 15. Lighthill, M. J. & Whitham, G. B. On kinematic waves II. A theory of traffic flow on long crowded roads. *Proc. R. Soc. Lond. A* **229**, 317–345 (1955).

- **DOI／原始入口**：[10.1098/rspa.1955.0089](https://doi.org/10.1098/rspa.1955.0089)。
- **当前引用落点**：M 9、19、60；S 无独立数字引用。
- **本轮书目状态**：本轮API元数据返回成功；未发现题名/正式年份/卷页的新增确定性错配（以下例外字段另列）。
- **原文阅读层级**：前轮TRB原论文重印首页/摘要索引；本轮元数据成功；未完整通读。 [对应一手来源](https://onlinepubs.trb.org/Onlinepubs/sr/sr79/79-002.pdf)。
- **用途与支持**：运动波、守恒与激波的基础来源。
- **必要修订／未决项**：两波最大延展精确归属另引18；普通基础引文不证明新参数化或实证端点。

### 16. Richards, P. I. Shock waves on the highway. *Oper. Res.* **4**, 42–51 (1956).

- **DOI／原始入口**：[10.1287/opre.4.1.42](https://doi.org/10.1287/opre.4.1.42)。
- **当前引用落点**：M 9、19、60；S 无独立数字引用。
- **本轮书目状态**：本轮API元数据返回成功；未发现题名/正式年份/卷页的新增确定性错配（以下例外字段另列）。
- **原文阅读层级**：前轮INFORMS原刊摘要/书目；本轮元数据成功。 [对应一手来源](https://pubsonline.informs.org/doi/10.1287/opre.4.1.42)。
- **用途与支持**：LWR激波与密度—速度理论基础。
- **必要修订／未决项**：当前用途合理，具体推广仍由本稿证明和直接近邻负责。

### 17. Newell, G. F. A simplified theory of kinematic waves in highway traffic, part I: general theory. *Transp. Res. Part B* **27**, 281–287 (1993).

- **DOI／原始入口**：[10.1016/0191-2615(93)90038-C](https://doi.org/10.1016/0191-2615(93)90038-C)。
- **当前引用落点**：M 9、19、25、60；S 无独立数字引用。
- **本轮书目状态**：本轮API元数据返回成功；未发现题名/正式年份/卷页的新增确定性错配（以下例外字段另列）。
- **原文阅读层级**：前轮原刊与Elsevier正文接口均不可用；本轮元数据成功；原文语义核验仍未完成。 [对应一手来源](https://www.sciencedirect.com/science/article/pii/019126159390038C)。
- **用途与支持**：Newell累计流运动波方法源头，引用方向合理。
- **必要修订／未决项**：如声称精确实现/公式继承，需取得合法全文核对；不能将题录核验标为逐论述全文通过。

### 18. Taylor, N. B., Olstam, J., Bernhardsson, V. & Nitsche, P. Modelling delay saving through pro-active incident management techniques. *Eur. Transp. Res. Rev.* **9**, 48 (2017).

- **DOI／原始入口**：[10.1007/s12544-017-0265-5](https://doi.org/10.1007/s12544-017-0265-5)。
- **当前引用落点**：M 9、11、13、19、60、72、114；S 无独立数字引用。
- **本轮书目状态**：本轮API元数据返回成功；未发现题名/正式年份/卷页的新增确定性错配（以下例外字段另列）。
- **原文阅读层级**：前轮Springer原文§3.1–3.5及Eqs6/9–14；本轮元数据成功。 [对应一手来源](https://link.springer.com/article/10.1007/s12544-017-0265-5)。
- **用途与支持**：直接给事故解除后两波相遇与最大延展几何，Eq10是本稿近邻核心。
- **必要修订／未决项**：已明确归功是正确修复；新增x0/正时长接触应证明相容初始条件，不把旧公式整体包装为原创。

### 19. Daganzo, C. F. The cell transmission model: a dynamic representation of highway traffic consistent with the hydrodynamic theory. *Transp. Res. Part B* **28**, 269–287 (1994).

- **DOI／原始入口**：[10.1016/0191-2615(94)90002-7](https://doi.org/10.1016/0191-2615(94)90002-7)。
- **当前引用落点**：M 9、25；S 无独立数字引用。
- **本轮书目状态**：本轮API元数据返回成功；未发现题名/正式年份/卷页的新增确定性错配（以下例外字段另列）。
- **原文阅读层级**：前轮Berkeley作者机构原刊摘要；本轮元数据成功，全文未读。 [对应一手来源](https://its.berkeley.edu/node/4777)。
- **用途与支持**：CTM与水动力交通理论一致、排队传播/消散。
- **必要修订／未决项**：支持方法来源，不背书项目观测算子或RMSE因果归因。

### 20. Daganzo, C. F. The cell transmission model, part II: network traffic. *Transp. Res. Part B* **29**, 79–93 (1995).

- **DOI／原始入口**：[10.1016/0191-2615(94)00022-R](https://doi.org/10.1016/0191-2615(94)00022-R)。
- **当前引用落点**：M 9、25；S 无独立数字引用。
- **本轮书目状态**：本轮API元数据返回成功；未发现题名/正式年份/卷页的新增确定性错配（以下例外字段另列）。
- **原文阅读层级**：前轮Berkeley工作论文摘要；本轮元数据成功；未通读正式1995版。 [对应一手来源](https://its.berkeley.edu/publications/cell-transmission-model-network-traffic)。
- **用途与支持**：网络CTM、节点与多商品动态交通。
- **必要修订／未决项**：工作稿1994不应误改正式期刊1995；实景输入仍需本项目校准。

### 21. Yperman, I. *The Link Transmission Model for Dynamic Network Loading*. PhD thesis, KU Leuven (2007).

- **DOI／原始入口**：[https://www.mech.kuleuven.be/cib/verkeer/dwn/pub/P2007A.pdf](https://www.mech.kuleuven.be/cib/verkeer/dwn/pub/P2007A.pdf)。
- **当前引用落点**：M 9、25；S 无独立数字引用。
- **本轮书目状态**：本轮批量按原始非DOI网址处理，不计入39条API成功；阅读/核实范围见下。
- **原文阅读层级**：前轮KU Leuven178页论文题名/summary/目录和LTM定位；本轮未重读。 [对应一手来源](https://www.mech.kuleuven.be/cib/verkeer/dwn/pub/P2007A.pdf)。
- **用途与支持**：LTM动态网络加载的原始博士论文来源。
- **必要修订／未决项**：不是逐页全文审查；具体实现精度不由论文存在自动成立。

### 22. Gentile, G. The general link transmission model for dynamic network loading and a comparison with the DUE algorithm. In *New Developments in Transport Planning* (eds Tampere, C. M. J., Viti, F. & Immers, L. H.) 153–178 (Edward Elgar, 2010).

- **DOI／原始入口**：[10.4337/9781781000809.00015](https://doi.org/10.4337/9781781000809.00015)。
- **当前引用落点**：M 9、25；S 无独立数字引用。
- **本轮书目状态**：本轮API 429，未取得该次元数据；不是文献不存在，不计入39条成功。
- **原文阅读层级**：前轮原作者稿索引摘要；本轮API429；章节全文未取得。 [对应一手来源](https://www.elgaronline.com/edcollchap/book/9781781000809/book-part-9781781000809-15.xml)。
- **用途与支持**：GLTM的回溢与节点加载，支持link-transmission背景。
- **必要修订／未决项**：保留DOI末尾.00015；不能写空间离散化是LTM必需条件。

### 23. Godunov, S. K. A difference method for numerical calculation of discontinuous solutions of the equations of hydrodynamics. *Mat. Sb.* **47**(89), 271–306 (1959).

- **DOI／原始入口**：[https://www.mathnet.ru/eng/sm4873](https://www.mathnet.ru/eng/sm4873)。
- **当前引用落点**：M 9、25；S 无独立数字引用。
- **本轮书目状态**：本轮批量按原始非DOI网址处理，不计入39条API成功；阅读/核实范围见下。
- **原文阅读层级**：前轮MathNet题录与俄文PDF数值方法定位；未逐定理阅读全文。本轮未重读。 [对应一手来源](https://www.mathnet.ru/eng/sm4873)。
- **用途与支持**：Godunov不连续解数值格式的历史来源。
- **必要修订／未决项**：保留47(89),no3,271–306；不把格式来源当本项目熵解收敛证明。

### 24. Nie, Y. (Marco), Ma, J. & Zhang, H. M. A polymorphic dynamic network loading model. *Comput.-Aided Civ. Infrastruct. Eng.* **23**, 86–103 (2008).

- **DOI／原始入口**：[10.1111/j.1467-8667.2007.00525.x](https://doi.org/10.1111/j.1467-8667.2007.00525.x)。
- **当前引用落点**：M 9；S 无独立数字引用。
- **本轮书目状态**：本轮API元数据返回成功；未发现题名/正式年份/卷页的新增确定性错配（以下例外字段另列）。 数据库姓名拆分为“Nie Yu (Marco)”；按作者实际姓Nie处理，不机械反转。
- **原文阅读层级**：总审本轮实际打开Wiley原文，读取摘要、引言、§2.1–2.3、§3及§4.1–4.2相关文字；公式以图片嵌入，未声称逐式重推。 [对应一手来源](https://onlinelibrary.wiley.com/doi/10.1111/j.1467-8667.2007.00525.x)。
- **用途与支持**：支持节点—路段统一接口、点队列/空间队列/水动力模型的比较及受控竞争节点。尤其原文已区别无回溢点队列与有限存储空间队列，适合说明本稿模型比较的前人基础。
- **必要修订／未决项**：当前背景引用合理；不替本项目承担模型数值验证。作者为Yu(Marco)Nie，不机械按数据库given/family位置误换姓名。

### 25. Wu, X. & Liu, H. X. A shockwave profile model for traffic flow on congested urban arterials. *Transp. Res. Part B* **45**, 1768–1786 (2011).

- **DOI／原始入口**：[10.1016/j.trb.2011.07.013](https://doi.org/10.1016/j.trb.2011.07.013)。
- **当前引用落点**：M 9、11；S 无独立数字引用。
- **本轮书目状态**：本轮API元数据返回成功；未发现题名/正式年份/卷页的新增确定性错配（以下例外字段另列）。
- **原文阅读层级**：前轮作者原刊存档的摘要、引言及信号回溢段落；本轮元数据成功。 [对应一手来源](https://www.academia.edu/11536765/A_shockwave_profile_model_for_traffic_flow_on_congested_urban_arterials)。
- **用途与支持**：拥堵城市干道的四类波、相邻口回溢与相位，是直接近邻。
- **必要修订／未决项**：已有相位/回溢机制应明确承接；不直接证明本项目周期平均割线式。

### 26. Liu, H. X., Wu, X., Ma, W. & Hu, H. Real-time queue length estimation for congested signalized intersections. *Transp. Res. Part C* **17**, 412–427 (2009).

- **DOI／原始入口**：[10.1016/j.trc.2009.02.003](https://doi.org/10.1016/j.trc.2009.02.003)。
- **当前引用落点**：M 9、11；S 无独立数字引用。
- **本轮书目状态**：本轮API元数据返回成功；未发现题名/正式年份/卷页的新增确定性错配（以下例外字段另列）。
- **原文阅读层级**：前轮作者原刊存档pp414–420队列观测/重建相关正文；本轮元数据成功。 [对应一手来源](https://www.academia.edu/11536736/Real_time_queue_length_estimation_for_congested_signalized_intersections)。
- **用途与支持**：开绿后队尾继续增长、单点检测盲区和粗聚合损失，是贡献定位关键近邻。
- **必要修订／未决项**：这些现象本身不是首创；新贡献需落到新端点量化与条件机制。

### 27. Han, K., Gayah, V. V., Piccoli, B., Friesz, T. L. & Yao, T. On the continuum approximation of the on-and-off signal control on dynamic traffic networks. *Transp. Res. Part B* **61**, 73–97 (2014).

- **DOI／原始入口**：[10.1016/j.trb.2014.01.001](https://doi.org/10.1016/j.trb.2014.01.001)。
- **当前引用落点**：M 9；S 无独立数字引用。
- **本轮书目状态**：本轮API元数据返回成功；未发现题名/正式年份/卷页的新增确定性错配（以下例外字段另列）。
- **原文阅读层级**：前轮作者arXiv摘要，非全篇证明核读；本轮元数据成功。 [对应一手来源](https://arxiv.org/abs/1309.3461)。
- **用途与支持**：信号开关连续化、周期趋零及有限周期误差。
- **必要修订／未决项**：支持有条件近似，不证明本稿割线式等于任意周期信号实际波速。

### 28. Han, K. & Gayah, V. V. Continuum signalized junction model for dynamic traffic networks: offset, spillback, and multiple signal phases. *Transp. Res. Part B* **77**, 213–239 (2015).

- **DOI／原始入口**：[10.1016/j.trb.2015.03.005](https://doi.org/10.1016/j.trb.2015.03.005)。
- **当前引用落点**：M 9；S 无独立数字引用。
- **本轮书目状态**：本轮API元数据返回成功；未发现题名/正式年份/卷页的新增确定性错配（以下例外字段另列）。
- **原文阅读层级**：前轮作者预印本摘要/引言/连续化设定；本轮元数据成功。 [对应一手来源](https://www.academia.edu/12563842/Continuum_signalized_junction_model_for_dynamic_traffic_networks_Offset_spillback_and_multiple_signal_phases)。
- **用途与支持**：显式处理offset、spillback、多相位与误差，直接限制“首次相位感知”的定位。
- **必要修订／未决项**：应具体比较新增条件，不仅把近邻塞入大包引文。

### 29. Skabardonis, A., Varaiya, P. & Petty, K. F. Measuring recurrent and nonrecurrent traffic congestion. *Transp. Res. Rec.* **1856**, 118–124 (2003).

- **DOI／原始入口**：[10.3141/1856-12](https://doi.org/10.3141/1856-12)。
- **当前引用落点**：M 11；S 无独立数字引用。
- **本轮书目状态**：本轮API元数据返回成功；未发现题名/正式年份/卷页的新增确定性错配（以下例外字段另列）。
- **原文阅读层级**：前轮SAGE原刊摘要及书目；本轮元数据成功，全文未得。 [对应一手来源](https://journals.sagepub.com/doi/10.3141/1856-12)。
- **用途与支持**：经常/非经常拥堵与线圈延误测量。
- **必要修订／未决项**：支持档案测量背景，不能替代连续物理队尾与清障时钟。

### 30. Knoop, V. L., Hoogendoorn, S. P. & van Zuylen, H. J. Capacity reduction at incidents: empirical data collected from a helicopter. *Transp. Res. Rec.* **2071**, 19–25 (2008).

- **DOI／原始入口**：[10.3141/2071-03](https://doi.org/10.3141/2071-03)。
- **当前引用落点**：M 11；S 无独立数字引用。
- **本轮书目状态**：本轮API元数据返回成功；未发现题名/正式年份/卷页的新增确定性错配（以下例外字段另列）。 API title未含副标题；前轮原刊确认副标题，不删。
- **原文阅读层级**：前轮SAGE原刊摘要/副标题；本轮元数据成功，全文未得。 [对应一手来源](https://journals.sagepub.com/doi/10.3141/2071-03)。
- **用途与支持**：事故剩余容量和橡皮颈效应的直升机观测。
- **必要修订／未决项**：副标题Empirical Data Collected from a Helicopter有原件依据；API title省略不能据此删副标题。

### 31. Chung, Y. & Recker, W. W. A methodological approach for estimating temporal and spatial extent of delays caused by freeway accidents. *IEEE Trans. Intell. Transp. Syst.* **13**, 1454–1461 (2012).

- **DOI／原始入口**：[10.1109/TITS.2012.2190282](https://doi.org/10.1109/TITS.2012.2190282)。
- **当前引用落点**：M 11；S 无独立数字引用。
- **本轮书目状态**：本轮API元数据返回成功；未发现题名/正式年份/卷页的新增确定性错配（以下例外字段另列）。
- **原文阅读层级**：前轮作者原刊存档摘要/引言及方法目的；本轮元数据成功。 [对应一手来源](https://www.academia.edu/89992787/A_Methodological_Approach_for_Estimating_Temporal_and_Spatial_Extent_of_Delays_Caused_by_Freeway_Accidents)。
- **用途与支持**：用速度资料估计事故时空延误影响范围，支持已有事故档案分析。
- **必要修订／未决项**：估计区域并非独立队尾；不把同作者另一篇文章代替本条。

### 32. Barmpounakis, E. & Geroliminis, N. On the new era of urban traffic monitoring with massive drone data: the pNEUMA large-scale field experiment. *Transp. Res. Part C* **111**, 50–71 (2020).

- **DOI／原始入口**：[10.1016/j.trc.2019.11.023](https://doi.org/10.1016/j.trc.2019.11.023)。
- **当前引用落点**：M 11、23；S 无独立数字引用。
- **本轮书目状态**：本轮API元数据返回成功；未发现题名/正式年份/卷页的新增确定性错配（以下例外字段另列）。
- **原文阅读层级**：前轮EPFL机构原论文摘要；本轮元数据成功，全文未得。 [对应一手来源](https://graphsearch.epfl.ch/en/publication/f23bf8a3-dfba-4982-bc24-05895906dc13)。
- **用途与支持**：pNEUMA多无人机网络观测背景。
- **必要修订／未决项**：不是Songdo/NGSIM的具体数据来源，不拼接城市案例作为同一事件链。

### 33. Gou, X. et al. TraffiDent: a dataset for understanding the interplay between traffic dynamics and incidents. *Adv. Neural Inf. Process. Syst.* **38** (2025).

- **DOI／原始入口**：[https://proceedings.neurips.cc/paper_files/paper/2025/hash/7813e19a86fd73d40f7e811ab15f6d5f-Abstract-Datasets_and_Benchmarks_Track.html](https://proceedings.neurips.cc/paper_files/paper/2025/hash/7813e19a86fd73d40f7e811ab15f6d5f-Abstract-Datasets_and_Benchmarks_Track.html)；新增正式DOI：[10.52202/085713-2796](https://doi.org/10.52202/085713-2796)。
- **当前引用落点**：M 11、27、80、94；S 261。
- **本轮书目状态**：本轮批量按原始非DOI网址处理，不计入39条API成功；阅读/核实范围见下。 本轮批量按原非DOI链接分组；本轮官方页另确认DOI 10.52202/085713-2796。不能因此改写批量API成功数量。
- **原文阅读层级**：本轮实际重开NeurIPS官方摘要，确认9作者与DOI；前轮读过官方PDF数据构造/附录A.8相关段，不等于本轮通读。 [对应一手来源](https://proceedings.neurips.cc/paper_files/paper/2025/hash/7813e19a86fd73d40f7e811ab15f6d5f-Abstract-Datasets_and_Benchmarks_Track.html)。
- **用途与支持**：California事故—交通数据的具体来源，16,972站点和时空对齐。
- **必要修订／未决项**：补官方DOI10.52202/085713-2796；数据匹配不等于拥有真实available_at或物理清障时刻。

### 34. Fonod, R., Cho, H., Yeo, H. & Geroliminis, N. Advanced computer vision for extracting georeferenced vehicle trajectories from drone imagery. *Transp. Res. Part C* **178**, 105205 (2025).

- **DOI／原始入口**：[10.1016/j.trc.2025.105205](https://doi.org/10.1016/j.trc.2025.105205)。
- **当前引用落点**：M 11、23、94；S 无独立数字引用。
- **本轮书目状态**：本轮API元数据返回成功；未发现题名/正式年份/卷页的新增确定性错配（以下例外字段另列）。
- **原文阅读层级**：前轮作者接受稿摘要、跟踪/ID切换和Data availability；本轮元数据成功。 [对应一手来源](https://arxiv.org/html/2411.02136v3)。
- **用途与支持**：地理参考轨迹提取及Songdo方法来源。
- **必要修订／未决项**：同时列实际v2数据doi10.5281/zenodo.17924857；论文方法不能担保跨hover连续ID或真实事故跨口链。

### 35. Smaglik, E. J., Sharma, A., Bullock, D. M., Sturdevant, J. R. & Duncan, G. Event-based data collection for generating actuated controller performance measures. *Transp. Res. Rec.* **2035**, 97–106 (2007).

- **DOI／原始入口**：[10.3141/2035-11](https://doi.org/10.3141/2035-11)。
- **当前引用落点**：M 11、13、25、78；S 无独立数字引用。
- **本轮书目状态**：本轮API 429，未取得该次元数据；不是文献不存在，不计入39条成功。
- **原文阅读层级**：前轮出版商索引摘要；本轮API429，全文未得。 [对应一手来源](https://journals.sagepub.com/doi/10.3141/2035-11)。
- **用途与支持**：事件式控制器与检测器性能测量方法。
- **必要修订／未决项**：不是本项目2018年采集的UDOT原始数据；当前新增50承担数据来源是正确修复。

### 36. U.S. Department of Transportation Federal Highway Administration. *Next Generation Simulation (NGSIM) Vehicle Trajectories and Supporting Data*. Dataset (2017). https://doi.org/10.21949/1504477

- **DOI／原始入口**：[10.21949/1504477](https://doi.org/10.21949/1504477)。
- **当前引用落点**：M 11、13、23、76、94；S 无独立数字引用。
- **本轮书目状态**：本轮API元数据返回成功；未发现题名/正式年份/卷页的新增确定性错配（以下例外字段另列）。 DataCite出版年2017正确；不是现场采集年份。
- **原文阅读层级**：本轮DataCite元数据成功；前轮FHWA原始说明Description/Benefits，未重算轨迹。 [对应一手来源](https://api.datacite.org/dois/10.21949/1504477)。
- **用途与支持**：NGSIM轨迹与配套信号/几何数据的实际来源。
- **必要修订／未决项**：2017出版年正确，现场采集年独列；Peachtree独立日志与Lankershim运动推断须区分。

### 37. Haghani, A., Hamedi, M., Sadabadi, K. F., Young, S. & Tarnoff, P. Data collection of freeway travel time ground truth with Bluetooth sensors. *Transp. Res. Rec.* **2160**, 60–68 (2010).

- **DOI／原始入口**：[10.3141/2160-07](https://doi.org/10.3141/2160-07)。
- **当前引用落点**：M 11；S 无独立数字引用。
- **本轮书目状态**：本轮API元数据返回成功；未发现题名/正式年份/卷页的新增确定性错配（以下例外字段另列）。
- **原文阅读层级**：前轮SAGE摘要/书目；本轮元数据成功，订阅全文未得。 [对应一手来源](https://journals.sagepub.com/doi/10.3141/2160-07)。
- **用途与支持**：Bluetooth行程时间测量方法背景。
- **必要修订／未决项**：不是Austin市政三数据集；修订稿已撤掉把37贴在具体Austin原件后的位置，Data Availability需保留市政数据ID。

### 38. Guo, C., Pleiss, G., Sun, Y. & Weinberger, K. Q. On calibration of modern neural networks. In *Proc. 34th International Conference on Machine Learning* (PMLR 70) 1321–1330 (2017).

- **DOI／原始入口**：[https://proceedings.mlr.press/v70/guo17a.html](https://proceedings.mlr.press/v70/guo17a.html)。
- **当前引用落点**：M 13；S 无独立数字引用。
- **本轮书目状态**：本轮批量按原始非DOI网址处理，不计入39条API成功；阅读/核实范围见下。
- **原文阅读层级**：前轮PMLR官方摘要与ECE定义相关全文；本轮不重新下载。 [对应一手来源](https://proceedings.mlr.press/v70/guo17a.html)。
- **用途与支持**：概率校准、ECE及神经网络校准背景。
- **必要修订／未决项**：低ECE不证明阳性覆盖/漂移可靠性；本项目未用temperature scaling时不可暗示复制其程序。

### 39. Vovk, V., Gammerman, A. & Shafer, G. *Algorithmic Learning in a Random World* (Springer, 2005).

- **DOI／原始入口**：[10.1007/b106715](https://doi.org/10.1007/b106715)。
- **当前引用落点**：M 13、39；S 无独立数字引用。
- **本轮书目状态**：本轮API元数据返回成功；未发现题名/正式年份/卷页的新增确定性错配（以下例外字段另列）。 API作者字段缺失；全部三作者保留前轮出版社记录，不能声称本轮API核准了作者。
- **原文阅读层级**：前轮Springer书目/说明/目录；本轮API成功但author字段空，未取得整书正文。 [对应一手来源](https://link.springer.com/book/10.1007/b106715)。
- **用途与支持**：共形预测基础。
- **必要修订／未决项**：全三作者由出版社记录保留，不从空API字段删除作者；具体保证需要交换性等条件。

### 40. Angelopoulos, A. N. & Bates, S. Conformal prediction: a gentle introduction. *Found. Trends Mach. Learn.* **16**, 494–591 (2023).

- **DOI／原始入口**：[10.1561/2200000101](https://doi.org/10.1561/2200000101)。
- **当前引用落点**：M 13、39；S 无独立数字引用。
- **本轮书目状态**：本轮API元数据返回成功；未发现题名/正式年份/卷页的新增确定性错配（以下例外字段另列）。
- **原文阅读层级**：前轮作者预印本§1、§4.1–4.2相关正文；本轮元数据成功，未重读。 [对应一手来源](https://arxiv.org/pdf/2107.07511)。
- **用途与支持**：普通和类别条件共形、边际覆盖与小类误差的区别。
- **必要修订／未决项**：跨年资料不是自动交换；阳性覆盖不是单警报PPV，必须并列集合规模和拒识。

### 41. Gibbs, I. & Candès, E. Adaptive conformal inference under distribution shift. *Adv. Neural Inf. Process. Syst.* **34**, 1660–1672 (2021).

- **DOI／原始入口**：[https://proceedings.neurips.cc/paper_files/paper/2021/file/0d441de75945e5acbc865406fc9a2559-Paper.pdf](https://proceedings.neurips.cc/paper_files/paper/2021/file/0d441de75945e5acbc865406fc9a2559-Paper.pdf)。
- **当前引用落点**：M 13、39、84；S 无独立数字引用。
- **本轮书目状态**：本轮批量按原始非DOI网址处理，不计入39条API成功；阅读/核实范围见下。
- **原文阅读层级**：本轮实际阅读官方PDF setup、Eq2、§4.1及Proposition4.1；前轮亦有记录，不声称逐页全文通读。 [对应一手来源](https://proceedings.neurips.cc/paper_files/paper/2021/file/0d441de75945e5acbc865406fc9a2559-Paper.pdf)。
- **用途与支持**：反馈式自适应共形的来源。
- **必要修订／未决项**：当前clip+延迟+删失扩展不自动继承原未投影算法长期保证；目前只能报告有条件经验覆盖。

### 42. Geifman, Y. & El-Yaniv, R. Selective classification for deep neural networks. *Adv. Neural Inf. Process. Syst.* **30** (2017).

- **DOI／原始入口**：[https://proceedings.neurips.cc/paper_files/paper/2017/hash/4a8423d5e91fda00bb7e46540e2b0cf1-Abstract.html](https://proceedings.neurips.cc/paper_files/paper/2017/hash/4a8423d5e91fda00bb7e46540e2b0cf1-Abstract.html)。
- **当前引用落点**：M 13；S 无独立数字引用。
- **本轮书目状态**：本轮批量按原始非DOI网址处理，不计入39条API成功；阅读/核实范围见下。
- **原文阅读层级**：前轮官方PDF §2/3及SGR Algorithm1；本轮不重读。 [对应一手来源](https://proceedings.neurips.cc/paper_files/paper/2017/hash/4a8423d5e91fda00bb7e46540e2b0cf1-Abstract.html)。
- **用途与支持**：风险—覆盖权衡和选择性预测背景。
- **必要修订／未决项**：项目集合双标签拒识不是原SGR算法复现，iid风险界不能自动移植到漂移档案。

### 43. Papageorgiou, M., Diakaki, C., Dinopoulou, V., Kotsialos, A. & Wang, Y. Review of road traffic control strategies. *Proc. IEEE* **91**, 2043–2067 (2003).

- **DOI／原始入口**：[10.1109/JPROC.2003.819610](https://doi.org/10.1109/JPROC.2003.819610)。
- **当前引用落点**：M 9、11；S 无独立数字引用。
- **本轮书目状态**：本轮API元数据返回成功；未发现题名/正式年份/卷页的新增确定性错配（以下例外字段另列）。 Crossref误写Kiakaki；按作者机构与原件保留Diakaki。末作者“Yibing Wang”一体字段按Wang,Y.规范著录。
- **原文阅读层级**：前轮作者机构Monash/Durham摘要书目；本轮API成功但含已知姓氏错误。 [对应一手来源](https://research.monash.edu/en/publications/review-of-road-traffic-control-strategies/)。
- **用途与支持**：交通控制/路由策略综述背景。
- **必要修订／未决项**：必须保留Diakaki,C.，不可把Crossref的Kiakaki抄回。本文不是具体SUMO算法或城市数据出处。

### 44. Varaiya, P. Max pressure control of a network of signalized intersections. *Transp. Res. Part C* **36**, 177–195 (2013).

- **DOI／原始入口**：[10.1016/j.trc.2013.08.014](https://doi.org/10.1016/j.trc.2013.08.014)。
- **当前引用落点**：M 9、11、47、64、90；S 无独立数字引用。
- **本轮书目状态**：本轮API元数据返回成功；未发现题名/正式年份/卷页的新增确定性错配（以下例外字段另列）。
- **原文阅读层级**：前轮大学托管原刊PDF模型及Eqs21–23/30；本轮元数据成功。 [对应一手来源](https://xnfz.seu.edu.cn/file/up_document/2023/05/KMzl6Rq6h9c04Q6X.pdf)。
- **用途与支持**：max-pressure定义、argmax与约束条件，直接算法近邻。
- **必要修订／未决项**：本轮代码审查仍需区分受约束variant与原定理假设；等动作空间或同名不证明完整复现/继承稳定性。

### 45. Grégoire, J., Qian, X., Frazzoli, E., de La Fortelle, A. & Wongpiromsarn, T. Capacity-aware backpressure traffic signal control. *IEEE Trans. Control Netw. Syst.* **2**, 164–173 (2015).

- **DOI／原始入口**：[10.1109/TCNS.2014.2378871](https://doi.org/10.1109/TCNS.2014.2378871)。
- **当前引用落点**：M 9、11、47、64、90；S 无独立数字引用。
- **本轮书目状态**：本轮API元数据返回成功；未发现题名/正式年份/卷页的新增确定性错配（以下例外字段另列）。
- **原文阅读层级**：前轮作者全文Algorithm1/§IV/Eq5/Theorem2及实现段；本轮API成功。 [对应一手来源](https://arxiv.org/pdf/1309.6484)。
- **用途与支持**：有限容量backpressure、压力归一化与工作保持的直接来源。
- **必要修订／未决项**：原文压力差与本项目更换曲线/阶段权重须逐项对应；论文引文不替代算法身份核查。

### 46. Kouvelas, A., Saeedmanesh, M. & Geroliminis, N. Enhancing model-based feedback perimeter control with data-driven online adaptive optimization. *Transp. Res. Part B* **96**, 26–45 (2017).

- **DOI／原始入口**：[10.1016/j.trb.2016.10.011](https://doi.org/10.1016/j.trb.2016.10.011)。
- **当前引用落点**：M 9、11、64；S 无独立数字引用。
- **本轮书目状态**：本轮API元数据返回成功；未发现题名/正式年份/卷页的新增确定性错配（以下例外字段另列）。
- **原文阅读层级**：前轮EPFL摘要和出版商索引引言/贡献段；本轮元数据成功，未阅读全文。 [对应一手来源](https://graphsearch.epfl.ch/en/publication/71684f8e-58d0-419f-b443-fc26e3c7f981)。
- **用途与支持**：周界控制及对其他交通流/上游排队后果，属于不可省略的近邻。
- **必要修订／未决项**：排队转移并非新发现；应突出本稿恢复波与信息条件下的增量，未实现本MPC则不列为实跑基准。

### 47. Geroliminis, N., Haddad, J. & Ramezani, M. Optimal perimeter control for two urban regions with macroscopic fundamental diagrams: a model predictive approach. *IEEE Trans. Intell. Transp. Syst.* **14**, 348–359 (2013).

- **DOI／原始入口**：[10.1109/TITS.2012.2216877](https://doi.org/10.1109/TITS.2012.2216877)。
- **当前引用落点**：M 9、11、64；S 无独立数字引用。
- **本轮书目状态**：本轮API元数据返回成功；未发现题名/正式年份/卷页的新增确定性错配（以下例外字段另列）。
- **原文阅读层级**：前轮EPFL机构摘要；本轮元数据成功，方程/证明全文未核。 [对应一手来源](https://graphsearch.epfl.ch/en/publication/686f60ce-3329-462e-a676-4642805de247)。
- **用途与支持**：两区域MFD模型预测控制，支持已有服务重新分配研究。
- **必要修订／未决项**：不证明单路口方向无害，也不为城市需求真实性背书。

### 48. Wu, K. et al. Big-data empowered traffic signal control could reduce urban carbon emission. *Nat. Commun.* **16**, 2013 (2025).

- **DOI／原始入口**：[10.1038/s41467-025-56701-4](https://doi.org/10.1038/s41467-025-56701-4)。
- **当前引用落点**：M 9、11、64；S 无独立数字引用。
- **本轮书目状态**：本轮API元数据返回成功；未发现题名/正式年份/卷页的新增确定性错配（以下例外字段另列）。
- **原文阅读层级**：前轮PMC正式全文摘要、Results设计、Methods需求与MOVES段；本轮API成功。 [对应一手来源](https://pmc.ncbi.nlm.nih.gov/articles/PMC11868367/)。
- **用途与支持**：100城信号仿真和排放核算的城市意义参照。
- **必要修订／未决项**：这是OSM+合成需求仿真，不是100城现场干预；本项目未算排放不可直接宣称碳收益。

### 49. Alvarez Lopez, P. et al. Microscopic traffic simulation using SUMO. In *Proc. 21st IEEE International Conference on Intelligent Transportation Systems* 2575–2582 (IEEE, 2018).

- **DOI／原始入口**：[10.1109/ITSC.2018.8569938](https://doi.org/10.1109/ITSC.2018.8569938)。
- **当前引用落点**：M 13、43、88；S 无独立数字引用。
- **本轮书目状态**：本轮API元数据返回成功；未发现题名/正式年份/卷页的新增确定性错配（以下例外字段另列）。 Crossref把复姓拆成given=Pablo Alvarez/family=Lopez；按DLR原件保留Alvarez Lopez,P.，不要机械改姓。
- **原文阅读层级**：前轮DLR官方书目/摘要及少量PDF索引段；本轮元数据成功；整篇模型章节未通读。 [对应一手来源](https://elib.dlr.de/127994/)。
- **用途与支持**：SUMO软件和微观仿真平台来源。
- **必要修订／未决项**：按DLR保留Alvarez Lopez,P.复姓；通用软件论文不能替代本项目信控、需求与事故设定核验。

### 50. Samandar, S. *Data Fusion for Signalized Arterial Performance Measurement - ATSPM Dataset*. Zenodo (2023). https://doi.org/10.5281/zenodo.8229485

- **DOI／原始入口**：[10.5281/zenodo.8229485](https://doi.org/10.5281/zenodo.8229485)。
- **当前引用落点**：M 13、25、78、94；S 无独立数字引用。
- **本轮书目状态**：本轮API元数据返回成功；未发现题名/正式年份/卷页的新增确定性错配（以下例外字段另列）。 DataCite给出Shoaib Samandar，2023，数据集题名与DOI对应。
- **原文阅读层级**：本轮DataCite元数据成功；本附录未逐文件打开数据集或数据全文说明。 [对应一手来源](https://doi.org/10.5281/zenodo.8229485)。
- **用途与支持**：UDOT ATSPM实际数据集出处，新增后修复了方法文充当数据来源的问题。
- **必要修订／未决项**：作者Shoaib Samandar、Zenodo2023正确；采集时段/通道/版本仍以实际包和项目解析记录支持。

## 结构化全作者索引（不以et al截断）

以下JSON保留每条的全部作者顺序，允许给定名为文献原有首字母，不编造未核全名。API返回完整结构（含原始given/family/ORCID及书目日期）保存在 `tmp/v7_bibliography_metadata.json`；其作者字段为空、姓名分拆错误或429的情况已逐条标明。本索引的规范姓名纠正不覆盖原始缓存。

```json
[
  {
    "reference": 1,
    "authors": [
      "C. F. Daganzo"
    ],
    "author_source": "前轮一手书目/当前完整著录，未由本轮API独立核全",
    "doi": "10.1016/j.trb.2006.03.001"
  },
  {
    "reference": 2,
    "authors": [
      "Nikolas Geroliminis",
      "Carlos F. Daganzo"
    ],
    "author_source": "本轮API原始作者数组（姓名按返回顺序）",
    "doi": "10.1016/j.trb.2008.02.002"
  },
  {
    "reference": 3,
    "authors": [
      "D. Helbing"
    ],
    "author_source": "前轮一手书目/当前完整著录，未由本轮API独立核全",
    "doi": "10.1103/RevModPhys.73.1067"
  },
  {
    "reference": 4,
    "authors": [
      "Hani S. Mahmassani",
      "Meead Saberi",
      "Ali Zockaie"
    ],
    "author_source": "本轮API原始作者数组（姓名按返回顺序）",
    "doi": "10.1016/j.trc.2013.07.002"
  },
  {
    "reference": 5,
    "authors": [
      "A. Loder",
      "L. Ambühl",
      "M. Menendez",
      "K. W. Axhausen"
    ],
    "author_source": "前轮一手书目/当前完整著录，未由本轮API独立核全",
    "doi": "10.1038/s41598-019-51539-5"
  },
  {
    "reference": 6,
    "authors": [
      "Lukas Ambühl",
      "Allister Loder",
      "Michiel C.J. Bliemer",
      "Monica Menendez",
      "Kay W. Axhausen"
    ],
    "author_source": "本轮API原始作者数组（姓名按返回顺序）",
    "doi": "10.1016/j.trb.2018.10.013"
  },
  {
    "reference": 7,
    "authors": [
      "Meead Saberi",
      "Homayoun Hamedmoghadam",
      "Mudabber Ashfaq",
      "Seyed Amir Hosseini",
      "Ziyuan Gu",
      "Sajjad Shafiei",
      "Divya J. Nair",
      "Vinayak Dixit",
      "Lauren Gardner",
      "S. Travis Waller",
      "Marta C. González"
    ],
    "author_source": "本轮API原始作者数组（姓名按返回顺序）",
    "doi": "10.1038/s41467-020-15353-2"
  },
  {
    "reference": 8,
    "authors": [
      "Jinxiao Duan",
      "Guanwen Zeng",
      "Nimrod Serok",
      "Daqing Li",
      "Efrat Blumenfeld Lieberthal",
      "Hai-Jun Huang",
      "Shlomo Havlin"
    ],
    "author_source": "本轮API原始作者数组（姓名按返回顺序）",
    "doi": "10.1038/s41467-023-43591-7"
  },
  {
    "reference": 9,
    "authors": [
      "Limiao Zhang",
      "Guanwen Zeng",
      "Daqing Li",
      "Hai-Jun Huang",
      "H. Eugene Stanley",
      "Shlomo Havlin"
    ],
    "author_source": "本轮API原始作者数组（姓名按返回顺序）",
    "doi": "10.1073/pnas.1814982116"
  },
  {
    "reference": 10,
    "authors": [
      "Geoff Boeing"
    ],
    "author_source": "本轮API原始作者数组（姓名按返回顺序）",
    "doi": "10.1007/s41109-019-0189-1"
  },
  {
    "reference": 11,
    "authors": [
      "Rémi Louf",
      "Marc Barthelemy"
    ],
    "author_source": "本轮API原始作者数组（姓名按返回顺序）",
    "doi": "10.1038/srep05561"
  },
  {
    "reference": 12,
    "authors": [
      "Luyao Wang",
      "Albert Saiz",
      "Weipeng Li"
    ],
    "author_source": "本轮API原始作者数组（姓名按返回顺序）",
    "doi": "10.1038/s44284-024-00118-5"
  },
  {
    "reference": 13,
    "authors": [
      "Delin Fang",
      "Fei Xu",
      "Xuanyi Jin",
      "Changqing Song",
      "Peichao Gao",
      "Laixiang Sun",
      "Daoping Wang",
      "Kuishuang Feng"
    ],
    "author_source": "本轮API原始作者数组（姓名按返回顺序）",
    "doi": "10.1038/s44284-025-00372-1"
  },
  {
    "reference": 14,
    "authors": [
      "Neha Arora",
      "Alexandre Bayen",
      "Theophile Cabannes",
      "Kevin Chen",
      "Abdul Rahman Kreidieh",
      "Yechen Li",
      "Marc Nunkesser",
      "Prem Ramaswami",
      "Andrew Tomkins",
      "Eray Turkel",
      "Shoshana Vasserman",
      "Haizheng Zhang"
    ],
    "author_source": "本轮API原始作者数组（姓名按返回顺序）",
    "doi": "10.1038/s44284-026-00443-x"
  },
  {
    "reference": 15,
    "authors": [
      "Michael James Lighthill",
      "Gerald Beresford Whitham"
    ],
    "author_source": "本轮API原始作者数组（姓名按返回顺序）",
    "doi": "10.1098/rspa.1955.0089"
  },
  {
    "reference": 16,
    "authors": [
      "Paul I. Richards"
    ],
    "author_source": "本轮API原始作者数组（姓名按返回顺序）",
    "doi": "10.1287/opre.4.1.42"
  },
  {
    "reference": 17,
    "authors": [
      "G.F. Newell"
    ],
    "author_source": "本轮API原始作者数组（姓名按返回顺序）",
    "doi": "10.1016/0191-2615(93)90038-C"
  },
  {
    "reference": 18,
    "authors": [
      "Nicholas B. Taylor",
      "Johan Olstam",
      "Viktor Bernhardsson",
      "Philippe Nitsche"
    ],
    "author_source": "本轮API原始作者数组（姓名按返回顺序）",
    "doi": "10.1007/s12544-017-0265-5"
  },
  {
    "reference": 19,
    "authors": [
      "Carlos F. Daganzo"
    ],
    "author_source": "本轮API原始作者数组（姓名按返回顺序）",
    "doi": "10.1016/0191-2615(94)90002-7"
  },
  {
    "reference": 20,
    "authors": [
      "Carlos F. Daganzo"
    ],
    "author_source": "本轮API原始作者数组（姓名按返回顺序）",
    "doi": "10.1016/0191-2615(94)00022-R"
  },
  {
    "reference": 21,
    "authors": [
      "I. Yperman"
    ],
    "author_source": "前轮一手书目/当前完整著录，未由本轮API独立核全",
    "doi": "https://www.mech.kuleuven.be/cib/verkeer/dwn/pub/P2007A.pdf"
  },
  {
    "reference": 22,
    "authors": [
      "G. Gentile"
    ],
    "author_source": "前轮一手书目/当前完整著录，未由本轮API独立核全",
    "doi": "10.4337/9781781000809.00015"
  },
  {
    "reference": 23,
    "authors": [
      "S. K. Godunov"
    ],
    "author_source": "前轮一手书目/当前完整著录，未由本轮API独立核全",
    "doi": "https://www.mathnet.ru/eng/sm4873"
  },
  {
    "reference": 24,
    "authors": [
      "Nie Yu (Marco)",
      "Jingtao Ma",
      "H. Michael Zhang"
    ],
    "author_source": "本轮API原始作者数组（姓名按返回顺序）",
    "doi": "10.1111/j.1467-8667.2007.00525.x"
  },
  {
    "reference": 25,
    "authors": [
      "Xinkai Wu",
      "Henry X. Liu"
    ],
    "author_source": "本轮API原始作者数组（姓名按返回顺序）",
    "doi": "10.1016/j.trb.2011.07.013"
  },
  {
    "reference": 26,
    "authors": [
      "Henry X. Liu",
      "Xinkai Wu",
      "Wenteng Ma",
      "Heng Hu"
    ],
    "author_source": "本轮API原始作者数组（姓名按返回顺序）",
    "doi": "10.1016/j.trc.2009.02.003"
  },
  {
    "reference": 27,
    "authors": [
      "Ke Han",
      "Vikash V. Gayah",
      "Benedetto Piccoli",
      "Terry L. Friesz",
      "Tao Yao"
    ],
    "author_source": "本轮API原始作者数组（姓名按返回顺序）",
    "doi": "10.1016/j.trb.2014.01.001"
  },
  {
    "reference": 28,
    "authors": [
      "Ke Han",
      "Vikash V. Gayah"
    ],
    "author_source": "本轮API原始作者数组（姓名按返回顺序）",
    "doi": "10.1016/j.trb.2015.03.005"
  },
  {
    "reference": 29,
    "authors": [
      "Alexander Skabardonis",
      "Pravin Varaiya",
      "Karl F. Petty"
    ],
    "author_source": "本轮API原始作者数组（姓名按返回顺序）",
    "doi": "10.3141/1856-12"
  },
  {
    "reference": 30,
    "authors": [
      "Victor L. Knoop",
      "Serge P. Hoogendoorn",
      "Henk J. van Zuylen"
    ],
    "author_source": "本轮API原始作者数组（姓名按返回顺序）",
    "doi": "10.3141/2071-03"
  },
  {
    "reference": 31,
    "authors": [
      "Younshik Chung",
      "Wilfred W. Recker"
    ],
    "author_source": "本轮API原始作者数组（姓名按返回顺序）",
    "doi": "10.1109/TITS.2012.2190282"
  },
  {
    "reference": 32,
    "authors": [
      "Emmanouil Barmpounakis",
      "Nikolas Geroliminis"
    ],
    "author_source": "本轮API原始作者数组（姓名按返回顺序）",
    "doi": "10.1016/j.trc.2019.11.023"
  },
  {
    "reference": 33,
    "authors": [
      "Xiaochuan Gou",
      "Ziyue Li",
      "Tian Lan",
      "Junpeng Lin",
      "Zhishuai Li",
      "Bingyu Zhao",
      "Chen Zhang",
      "Di Wang",
      "Xiangliang Zhang"
    ],
    "author_source": "本轮NeurIPS官方摘要完整作者顺序",
    "doi": "10.52202/085713-2796"
  },
  {
    "reference": 34,
    "authors": [
      "Robert Fonod",
      "Haechan Cho",
      "Hwasoo Yeo",
      "Nikolas Geroliminis"
    ],
    "author_source": "本轮API原始作者数组（姓名按返回顺序）",
    "doi": "10.1016/j.trc.2025.105205"
  },
  {
    "reference": 35,
    "authors": [
      "E. J. Smaglik",
      "A. Sharma",
      "D. M. Bullock",
      "J. R. Sturdevant",
      "G. Duncan"
    ],
    "author_source": "前轮一手书目/当前完整著录，未由本轮API独立核全",
    "doi": "10.3141/2035-11"
  },
  {
    "reference": 36,
    "authors": [
      "U.S. Department Of Transportation Federal Highway Administration"
    ],
    "author_source": "本轮API原始作者数组（姓名按返回顺序）",
    "doi": "10.21949/1504477"
  },
  {
    "reference": 37,
    "authors": [
      "Ali Haghani",
      "Masoud Hamedi",
      "Kaveh Farokhi Sadabadi",
      "Stanley Young",
      "Philip Tarnoff"
    ],
    "author_source": "本轮API原始作者数组（姓名按返回顺序）",
    "doi": "10.3141/2160-07"
  },
  {
    "reference": 38,
    "authors": [
      "C. Guo",
      "G. Pleiss",
      "Y. Sun",
      "K. Q. Weinberger"
    ],
    "author_source": "前轮一手书目/当前完整著录，未由本轮API独立核全",
    "doi": "https://proceedings.mlr.press/v70/guo17a.html"
  },
  {
    "reference": 39,
    "authors": [
      "V. Vovk",
      "A. Gammerman",
      "G. Shafer"
    ],
    "author_source": "前轮一手书目/当前完整著录，未由本轮API独立核全",
    "doi": "10.1007/b106715"
  },
  {
    "reference": 40,
    "authors": [
      "Anastasios N. Angelopoulos",
      "Stephen Bates"
    ],
    "author_source": "本轮API原始作者数组（姓名按返回顺序）",
    "doi": "10.1561/2200000101"
  },
  {
    "reference": 41,
    "authors": [
      "I. Gibbs",
      "E. Candès"
    ],
    "author_source": "前轮一手书目/当前完整著录，未由本轮API独立核全",
    "doi": "https://proceedings.neurips.cc/paper_files/paper/2021/file/0d441de75945e5acbc865406fc9a2559-Paper.pdf"
  },
  {
    "reference": 42,
    "authors": [
      "Y. Geifman",
      "R. El-Yaniv"
    ],
    "author_source": "前轮一手书目/当前完整著录，未由本轮API独立核全",
    "doi": "https://proceedings.neurips.cc/paper_files/paper/2017/hash/4a8423d5e91fda00bb7e46540e2b0cf1-Abstract.html"
  },
  {
    "reference": 43,
    "authors": [
      "M. Papageorgiou",
      "C. Diakaki",
      "V. Dinopoulou",
      "A. Kotsialos",
      "Yibing Wang"
    ],
    "author_source": "本轮API原始作者数组（姓名按返回顺序）；Diakaki按前轮作者机构纠正，原始错误仍保留在metadata缓存",
    "doi": "10.1109/JPROC.2003.819610"
  },
  {
    "reference": 44,
    "authors": [
      "Pravin Varaiya"
    ],
    "author_source": "本轮API原始作者数组（姓名按返回顺序）",
    "doi": "10.1016/j.trc.2013.08.014"
  },
  {
    "reference": 45,
    "authors": [
      "Jean Gregoire",
      "Xiangjun Qian",
      "Emilio Frazzoli",
      "Arnaud de La Fortelle",
      "Tichakorn Wongpiromsarn"
    ],
    "author_source": "本轮API原始作者数组（姓名按返回顺序）",
    "doi": "10.1109/TCNS.2014.2378871"
  },
  {
    "reference": 46,
    "authors": [
      "Anastasios Kouvelas",
      "Mohammadreza Saeedmanesh",
      "Nikolas Geroliminis"
    ],
    "author_source": "本轮API原始作者数组（姓名按返回顺序）",
    "doi": "10.1016/j.trb.2016.10.011"
  },
  {
    "reference": 47,
    "authors": [
      "Nikolas Geroliminis",
      "Jack Haddad",
      "Mohsen Ramezani"
    ],
    "author_source": "本轮API原始作者数组（姓名按返回顺序）",
    "doi": "10.1109/TITS.2012.2216877"
  },
  {
    "reference": 48,
    "authors": [
      "Kan Wu",
      "Jianrong Ding",
      "Jingli Lin",
      "Guanjie Zheng",
      "Yi Sun",
      "Jie Fang",
      "Tu Xu",
      "Yongdong Zhu",
      "Baojing Gu"
    ],
    "author_source": "本轮API原始作者数组（姓名按返回顺序）",
    "doi": "10.1038/s41467-025-56701-4"
  },
  {
    "reference": 49,
    "authors": [
      "Pablo Alvarez Lopez",
      "Evamarie Wiessner",
      "Michael Behrisch",
      "Laura Bieker-Walz",
      "Jakob Erdmann",
      "Yun-Pang Flotterod",
      "Robert Hilbrich",
      "Leonhard Lucken",
      "Johannes Rummel",
      "Peter Wagner"
    ],
    "author_source": "本轮API原始作者数组（姓名按返回顺序）；规范引文姓氏按DLR为Alvarez Lopez",
    "doi": "10.1109/ITSC.2018.8569938"
  },
  {
    "reference": 50,
    "authors": [
      "Samandar, Shoaib"
    ],
    "author_source": "本轮API原始作者数组（姓名按返回顺序）",
    "doi": "10.5281/zenodo.8229485"
  }
]
```

## 投稿前有限收口任务

1. 将33官方DOI、36数据年份、43正确姓氏及49复姓统一到MD/TeX/参考文献导出；不要机械覆写为API错误字段。
2. 17取得合法全文后只核本稿实际所用累计流解法；24取得原文摘要/相关网络加载段后核新增引用。其余仅摘要支持的条目若仍只作一般背景，可如实维持该阅读层级；若承担精确公式或独创性主张，则补读对应段，不宣称自动完成。
3. 保留50的具体UDOT数据引文；Austin市政v7zg-5jg9/dx9v-zd7x/p53x-x73x和Songdo v2 DOI作为实际数据来源，35/37分别仅承担测量方法背景。
4. 引言明确18、25、26、27、28、44、45、46为直接近邻。已知开绿后增长、单点观测限制、有限存储和伤害转移不能当首次发现；项目新增必须由自己的端点、条件化规律与可复核比较承担。
5. ACI与MP/CA-BP引用不传递原保证给修改算法。若正文保留“标准/忠实/严格复制/保证”，须与原文算法条件和本轮代码审查逐项一致；否则使用准确的“变体/经验表现”。
6. 本附录是不可投稿的审查记录。书目核验状态、API429、文件版本与内部脚本不进入论文叙事；保留科学范围所必需的一段集中局限，不把每处引文写成防御说明。

