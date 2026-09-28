# 悉尼突发道路供给损失：官方字段与访问核验

2026-09-29，仅核对官方资料；未注册、调用接口或下载事件记录。Transport for NSW 的[实时道路事件开发指南](https://opendata.transport.nsw.gov.au/sites/default/files/2025-08/Live%20Traffic%20NSW%20Developer%20Guide%202023-10%20v1.9_opendata_AUG25.pdf)列出未计划事件、受影响方向、封闭车道数/总车道数及事件记录时间。`created`是内部记录创建时间；`ended=true`时的`lastUpdated`是记录关闭时间，均不能直接充当物理封闭或清障时刻。[历史事件接口说明](https://opendata.transport.nsw.gov.au/data/dataset/historical-traffic-api)称覆盖近三个月，数据与文档需登录下载；未证实可取得事件的逐版可见历史。

TfNSW 的[交通建模指南](https://standards.transport.nsw.gov.au/_entity/annotation/fc870946-89af-f011-bbd2-000d3ad25307)说明 SCATS History Viewer 可导出选定日期的原始相位起止时刻。这证明相位记录的类型存在，不证明已获合法访问、与某一未计划封路事件同日的两个预选上游路口均有覆盖。事件记录中的拥堵或队列描述尚未证实具有独立的高频测量来源，不能当作独立排队端点。

**判定：悉尼保留为字段级访问候选，不是现实验证面板。** 最小缺口仍是单个事件的逐版可见时间及实际封闭/清障、同日两个预选上游信号站点的执行相位、方向匹配且独立的高频排队或占有率。未解决这些缺口前，不估计或宣称真实道路网络级联效应；现有正式 R+ 阴性结果与 RW/2700 未运行状态不变。
