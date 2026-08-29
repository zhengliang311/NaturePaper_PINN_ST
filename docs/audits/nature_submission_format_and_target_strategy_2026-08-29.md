# Nature 投稿形态与目标期刊策略（2026-08-29）

> 内部策划与复现档案，不是论文正文或电子补充材料。本文记录投稿形态、期刊适配与
> 尚缺证据；版本、阶段、准入、锁定和内部审核术语不得复制到投稿叙事。

## 结论

当前研究应保留 **Nature 主刊为高风险上限目标**，同时把 **Nature Computational
Science** 作为现阶段最贴合的重点子刊路线，把 **Nature Machine Intelligence** 和
**Nature Cities** 作为取决于最终证据重心的并行适配路线。不得仅凭目标期刊倒推或
夸大科学结论；最终选择须由锁定结果的贡献结构决定。

- **Nature**：只有在跨城市真实事件证据、可迁移机制、前瞻预测、严格比较器、极端
  事件交通信控韧性以及安全约束下的可干预性共同形成广泛且直接影响时才适配。
- **Nature Computational Science**：目前最自然的重点子刊路线。官方范围明确包括
  计算方法、数学模型、复杂现实问题、应用数学与 urban science；该刊同时关注
  physics-informed machine learning。若最终贡献是可推广的物理智能测量、守恒/节点
  约束方法和可信计算证据，这是首选子刊。
- **Nature Machine Intelligence**：只有当 PINN/混合模型在方法上超越城市交通单一
  应用、形成对安全可持续城市和交通具有普遍意义的机器智能贡献时适配。单纯把现有
  模型用于 SUMO 或一个城市不足以支持该路线。
- **Nature Cities**：若最终核心是多城市极端事件、城市交通信控系统韧性、运营机制
  与城市治理含义，而非通用计算方法，则优先级上升。
- **Nature Sustainability**：只有在最终加入可归因的能源、排放、公平或政策尺度
  可持续性结果时才适配；当前交通运行与韧性主线本身不足以自动支持该定位。

官方范围依据：

- [Nature Computational Science aims and scope](https://www.nature.com/natcomputsci/natcomputsci/natcomputsci/about/aims)
- [Nature Machine Intelligence aims and scope](https://www.nature.com/natmachintell/submission-guidelines/about/aims)
- [Nature Sustainability aims and scope](https://www.nature.com/natsustain/submission-guidelines/about/aims)
- [Nature initial submission](https://www.nature.com/nature/for-authors/initial-submission)

## Nature 主刊稿件骨架

按 2026-08-29 查阅的官方要求，初投格式具有弹性，建议把正文和图整合为一个带行号的
Word 或 PDF。内部工作稿仍应从一开始按可转为生产稿的结构组织：

1. 不超过约 75 个字符、两行以内、避免缩写和过度技术化的英文标题；
2. 作者、单位与通讯作者占位；
3. 约 200 词、带引用、面向跨学科读者的首段摘要；
4. 约 2,500 词与 4 个适度展示项的 6 页路线，或约 4,300 词与 5–6 个展示项的
   8 页路线；最终由证据密度决定，不为凑页数删去关键限制；
5. 通常不超过约 50 篇主文参考文献；方法参考文献另列；
6. 在线 Methods，通常约 3,000 词但以完整解释和可复现为先；
7. 独立的 Data availability 与 Code availability；
8. Acknowledgements、Funding、Author contributions、Competing interests、
   Additional information；
9. 最多 10 个多面板 Extended Data 展示项；大规模数据和专门计算才进入 Supplementary
   Information，能放入 Extended Data 的常规图表不转移到 SI。

正式结构和长度依据：

- [Nature formatting guide](https://www.nature.com/nature/for-authors/formatting-guide)
- [Nature final submission](https://www.nature.com/nature/for-authors/final-submission)

## 图与表的生产约束

- 初投图应嵌入正文并与图注同页；最终图优先提供可编辑矢量层。
- 使用 RGB；位图至少 300 dpi；主图按约 90/180 mm 单/双栏宽、最大约 170 mm 高
  设计，最终尺寸字体保持约 5–7 pt。
- 全稿统一 Arial 或 Helvetica 图中文字；不用彩虹色标，不用红—绿作为唯一对比，
  同时提供形状、线型或符号编码。
- 图注少于 250 词，以简短标题句开头，并给出独立理解图所需的科学定义、样本量、
  统计量、误差线和检验方向；不把内部阶段或审核记录写进图注。
- 每张表用一句短标题说明所展示对象；样本单位必须明确区分城市、母事件簇、随机化
  走廊/区域、区间和算法重复，机器或随机种子不得写成科学样本量。

## 当前建议的主图叙事（只定问题，不预填结果）

1. **极端事件与级联机制**：城市道路交通网络、局部供给损失、上游回溢影响图、
   可行性—放大联合边界与可证伪预测问题。
2. **现实观测与物理智能测量**：稀疏异步数据、时间可得性、三类边际预测分布以及
   物理约束如何改变可辨识性；不把边际 CRPS 解释为联合依赖证据。
3. **前瞻预测与跨城市外部验证**：母事件簇级校准、候选减比较器 Brier 差、未知结局
   的预注册处理、城市异质性与负对照。
4. **机制干预与交通信控韧性**：原始有限时域交通延误、集群 ITT、软伤害非劣、五项
   硬安全否决以及目标运营分布风险上界的合取判定。
5. **适用域与失败边界**（若采用 8 页路线）：模型失效、纯 PINN 必要性、比较器、
   计算环境敏感性和外推限制。

任何尚无结果的面板只保留设计占位，不生成示意性“结果”或替代真实数据的图形。

## 可复现性与披露

Nature 要求原始研究提供 Data availability，并对中心代码提供 Code availability；
最小可验证数据、代码、协议、统计检验方向、精确样本量和重复定义必须可追踪。官方
页面还明确要求披露 LLM 的实质性使用，且 LLM 不具备作者资格。因此，最终 Methods
须用中性、可核查措辞说明 AI 工具在方案审计、代码辅助或语言编辑中的实际作用，所有
科学判断、结果核验和作者责任由具名作者承担；不得把 AI 列为作者，也不得隐瞒使用。

依据：

- [Nature reporting and availability policies](https://www.nature.com/nature/editorial-policies)
- [Nature initial-submission AI and authorship guidance](https://www.nature.com/nature/for-authors/initial-submission)

## 进入投稿写作前仍需闭合的证据

- 真实、前瞻、可审计的未计划突发局部供给损失事件总体与独立结局；
- 端点、预测时钟、比较器、缺失结局、统计功效和安全风险阈值的结果前固定；
- 至少两个层面的外部证据：跨城市迁移与独立生成/运营来源；
- Pure PINN、Hybrid 与 Reference 的公平比较和失败结果；
- 计算环境等价性/敏感性证据，且不把机器或随机种子增加到科学样本量；
- 代码、数据、图源数据、统计输出与投稿数字之间的一对一可重建关系；
- 具名作者、贡献、数据权利、场地/安全责任与利益冲突信息。

在这些项目闭合前，可以准备无结果稿件骨架和图表规范，但不能填写 Nature 级结论、
结果数字或声称投稿就绪。
