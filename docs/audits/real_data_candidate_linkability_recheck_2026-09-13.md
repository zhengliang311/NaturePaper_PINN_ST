# 现实事件—路网可联结性复核

日期：2026-09-13
性质：`P1 ACCESS AND LINKABILITY AUDIT / NO CITY ROLE ASSIGNED`

## 结论

现有公开资料仍未证明任一城市具有同一时空范围内可联结的道路供给损失、路网与信号结构、
交通状态、信息可用时间、实际恢复过程和独立级联端点。Melbourne 是当前成本最低、最值得
继续的小样本候选，但尚不是合格验证城市。G1/G2 保持 `NOT_ASSESSED`。

允许的下一步仅是：取得 Transport Victoria API 的有效 `KeyId` 后，对一个事件、其邻近道路
与信号站点以及一个站点日进行最小联结探针。现实事件建模、批量数据下载和城市角色指定继续
暂停。

## Melbourne

Transport Victoria 的[非计划道路扰动 API](https://opendata.transport.vic.gov.au/dataset/unplanned-disruptions-road)、
[静态交通信号清单](https://opendata.transport.vic.gov.au/dataset/923af458-363d-469f-bc5e-84746a80b9a2/resource/1036a318-8867-4dc6-bd84-fc3bcd6cbdb9/download/victorian_traffic_signals.csv)、
[Vicmap 道路拓扑](https://services-ap1.arcgis.com/P744lA0wf4LlBZ84/ArcGIS/rest/services/Vicmap_Transport/FeatureServer/1)、
[SCATS 流量](https://opendata.transport.vic.gov.au/dataset/traffic-signal-volume-data)和信号配置资料
形成了目前最接近完整链条的公开组合。

- 非计划扰动 v3 接口要求 `KeyId`；匿名请求返回 HTTP 401，因而尚未验证事件记录与道路、
  信号和检测器标识的实际联结。活动事件应按 `properties.status == "Active"` 判断；
  `eventLocationStatus` 的公开字段定义不能替代该状态。
- 静态交通信号清单含 5,066 个站点及 `SITE_NO`、位置和坐标。Vicmap 道路层提供 `ufi`、
  `from_ufi`、`to_ufi` 和方向字段，可支持事件附近的小范围拓扑查询。
- SCATS 公开量为 15 min 流量，站点字段为 `NB_SCATS_SITE`；当前资料没有队列、占有率或
  实际 SPaT。该时间分辨率不能独立裁决 `D=5 min` 的连续阻塞端点，也不足以重建
  `H=20 min` 内的路口级传播顺序。
- 公开事件的计划 `endTime` 不能作为实际车道开放或交通恢复时间；当前也未确认事件修订历史、
  精确车道供给损失或独立恢复端点。

因此 Melbourne 当前只能进入访问与联结性核验，不能进入现实结局分析。

## 后备候选

[Amsterdam NDW](https://docs.ndw.nu/en/dataformaten/datex2-v3/situatieberichten/actueel-beeld/)
的官方资料覆盖实时事件消息、位置参考及速度—流量观测，但现有证据尚未建立共同历史窗口、
事件修订与实际恢复、城市信号运行状态和独立级联端点。

[Sydney TfNSW](https://data.nsw.gov.au/data/dataset/2-historical-traffic-api) 的历史交通 API 与
Live Traffic 资料可提供交通和事件候选，但现有证据尚未建立稳定标识映射、信息可用时钟、
车道级供给损失、实际清障恢复、信号运行状态或独立传播端点。两者保留为后备候选，不通过
跨城市拼接补齐缺失字段。

## 下一步

取得 Melbourne `KeyId` 后，只执行一次事件—站点—日期探针：读取一页活动事件；对一个事件
附近查询道路与交通信号站点；只读取一个候选 SCATS 站点的一天流量和相应配置资料；检查稳定
标识、时间覆盖、缺失性与许可。服务器和本地仅保留字段、计数、时间范围及联结结果，不保存
完整事件历史或批量交通记录。

若不能确认精确供给损失、信息可用时间、实际恢复或可裁决的独立端点，即停止该候选。现阶段
编写更多静态探针不会改变决定。Tampa 数据申请草稿仍缺联系人姓名、邮箱、单位和职务，不得
虚构身份或代为提交。
