# 真实突发道路供给损失数据：城市候选再筛查

日期：2026-09-27。仅核对官方元数据与字段说明；未下载事件或交通记录，未指定验证城市。

**结论：尚无可直接用于真实事件验证的完整同地、同日数据面板。** 事故记录本身不等于可量化车道供给损失；检测器过车数也不能单独证明排队跨越两个上游信号路口，更不能识别信号控制的因果效应。

- **墨尔本（优先核验）**：[非计划道路扰动 v3](https://opendata.transport.vic.gov.au/dataset/unplanned-disruptions-road/resource/1b185c7f-d4b2-404d-a65c-b5a80da7582d)给出点/线位置、受影响车道数、影响类型、记录创建与关闭时间；它是近实时接口，未确认可取得历史修订，`created`不是物理阻断起点，`endTime`只是预计下次更新。[事故档案](https://opendata.transport.vic.gov.au/dataset/victoria-road-crash-data/resource/5df1f373-0c90-48f5-80e1-7b2a35507134)有日期、时间和坐标，但官方说明事故时间可能取整至5分钟甚至1小时，且无车道封闭强度。[SCATS数据](https://opendata.transport.vic.gov.au/dataset/traffic-signal-volume-data)有15分钟分车道检测器计数，[信号站点](https://opendata.transport.vic.gov.au/dataset/victorian-traffic-signals)有位置，[配置表](https://opendata.transport.vic.gov.au/dataset/traffic-signal-configuration-data-sheets)有静态相位与检测器功能；未核实同一事件的实际相位序列、队列/速度观测和两个上游路口的时空覆盖。上述门户资源标注CC BY 4.0；扰动接口另需`KeyID`。
- **珀斯（条件性后备）**：[WebEOC历史事件图层](https://services2.arcgis.com/cHGEnmsJ165IBJRM/arcgis/rest/services/Incidents_Historical_2016_2017/FeatureServer/0)含UTC起止、事件类型、经纬度；[现行事件/封路源](https://catalogue.data.wa.gov.au/en/dataset/mrwa-webeoc-road-incidents)提供实时候选。[TrafficMap说明](https://reportingcentreresources.mainroads.wa.gov.au/pdf/TrafficMap_Information_Sheet_Traffic_Lights.pdf)确认检测器计数和SCATS实际相位历史，但常规15分钟导出选择尽量避开假日和已知重大天气事件的“典型周”，特定事件日期需向主管部门申请；[官方建模说明](https://www.mainroads.wa.gov.au/globalassets/technical-commercial/technical-library/road-and-traffic-engineering/traffic-modelling/operational-modelling/signal-data-information-for-modelling-a.pdf?v=49f708)称相位历史一般仅可追溯约24个月，未证实与2016—2019年事件档案重叠。事件档案标注CC BY 4.0；信号导出与论文数据再分发条款未核实。SCATS检测器在拥堵时可能少计，不能观测未通过路口的车辆。

**唯一下一步访问核验：** 在取得Transport Victoria合法`KeyID`后，仅对一个城市道路事件和相邻信号站点的一天，核对事件修订/实际封闭时刻、检测器方向与连续观测、两个上游路口及实际相位记录是否可共同取得。若仍缺精确供给损失或独立排队端点，不将其升级为现实验证样本。
