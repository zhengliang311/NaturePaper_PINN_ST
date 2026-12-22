# 公开城市原件与事件联结筛查

日期：2026-11-11。用户授权按“可取得公开原件 → 同一真实事件、同一有向路网、同一时间窗 → 研究城市及实验”推进，不要求来自同一压缩包。本轮并行核开源场景、官方事件目录与观测来源，不再把 Portland/Pasadena 当作预定研究城市。

本轮取得了台北两份官方时制对象的实际小片段，并核清名古屋与新版 Ingolstadt 的信控来源。**尚没有一座城市完成事件、道路、信号、同期观测的四路联结。** 这是原件筛查进展，不是交通实验或真实传播结论。未联系机构、注册、SSH、安装环境或派发计算，未拉交通 CSV、ZIP、数组或检查点。

## 实际取得的台北信号原件

[官方时制目录](https://data.taipei/dataset/detail?id=0d639f73-cbcc-42c3-aa53-20efac199701)指向[时段表](https://tcgbusfs.blob.core.windows.net/dotapp/timing_plan_table.json)和[方案表](https://tcgbusfs.blob.core.windows.net/dotapp/timing_plan.json)。两次各请求前4096字节均返回HTTP206，共读取8192字节；实际总长度分别为22,453,017与38,422,541字节，未取完整对象。工具此前因对象过大不能展示，不是该来源需要授权。

两个首记录同为老泉街／防汛道路、`icid=I0SSA`、`deviceid=S0SSA10`，`InfoTime=2026-11-11T03:01:51+08:00`。时段表包含0600对应方案字符串`1`，方案表有同设备整数`1`及`phaseorder=B0`、`cycletime=30`、`offset=0`，并列绿灯、最小绿、黄灯、全红及行人字段。两表存在一个实际可读的设备—方案结构对应；这不是事件联结，也未解释B0的方向／冲突含义。时段类型、重复记录语义、InfoTime含义和历史适用日期尚未核定，不据此断言当天实际按此执行。

原字段摘录与访问记录保存在[小型元数据记录](../../artifacts/local_metadata/public_city_sources_20261111/access_receipts.json)。[官方事故目录](https://data.gov.tw/dataset/130110)列历史年度资料；当前时制不能直接配到2025或更早事故。所缺是重叠时窗的事件限制／恢复、检测器方向与历史观测，不是再下载整份时制表。

定向追加找到[今日施工资讯](https://data.taipei/dataset/detail?id=c208dabd-2da0-4e6d-8dbd-a004b9782b0a)与[道路申请活动管制](https://data.taipei/dataset/detail?id=4ad9c4ad-96e9-4fca-912d-85c22f03921f)官方目录。前者每10分钟更新，字段包括AppTime、位置、核准起迄、施工时段、IsBlock，后者含道路几何及起迄日期；当前只核目录，未取得单事件记录。核准／计划时段不等于实际封闭／恢复，“2016起收录”不证明历史文件仍可下载。指定日期的公开VD历史原件仍未取得。I0SSA仅为结果中立的首记录字段核对，不是已选研究路口，不要求候选事件必须发生在那里。

## 新候选资产的用途判断

| 城市或资产 | 已核实的来源与时间语义 | 当前不能补记成立的联结 |
| --- | --- | --- |
| 名古屋 NUMo | 作者仓库及许可可读。OSM道路、2021年度道路普查加工需求；信号周期与相位份额由JARTIC交叉口控制资料加工，确有官方信控来源 | 普查校准24小时不是事故日；未取得同日封闭／恢复和独立交通响应；信号原资料适用日期须另核 |
| Ingolstadt 新版TUM场景 | 有2020-09-16及九个2023日期配置；2023-06-19配置明确引用同日路线和信号文件。实际感应信号转换为逐小时平均固定程序，部分绿相人工延长 | 不是逐周期执行；尚无相同日期的官方供给事件、匿名可读观测原件及独立回溢端点 |
| Toronto | 官方时制、TMC、道路限制入口及开源转换代码可读；TMC为15分钟短期调查，不是各相邻路口同步连续观测 | 已检网络构造路径仅用信号位置并重建TLS，未证明导入实际配时；官方滚动时制包的覆盖和事件原件未取得 |
| Bologna | 官方2023逐小时线圈目录、2020起施工历史及旧SUMO场景可追踪；线圈有稳定站点ID和质量说明 | 旧2008／2010配时、2018需求或2014平均计数不能拼为2023事件；单条施工原件仍未取得，小时计数不作周期级回溢真值 |
| Madrid MMTD | GitHub说明及Zenodo公开记录可读，2024年8月的固定传感器处理数据、路网和掩码有公开发布；市政历史观测自2013年起 | TomTom部分商业且未发布；未找到同窗信号方案原件，不能因名称含“时空对齐”便认为已对齐事件与信号 |
| Munich 新版TUMFTM场景 | 开源路网和生成需求目录可读；典型工作日06–12时，融合线圈／浮动车数据校准 | 典型日合成需求不是某个事故日；README未给可直接联结的事件日期和实际信号来源，不与另一篇2023论文的数据拼接 |

关键一手依据：

- 名古屋：[作者仓库](https://github.com/ToyotaInfoTech/numo)、[分项来源与许可](https://raw.githubusercontent.com/ToyotaInfoTech/numo/master/LICENSE.md)、[JARTIC开放目录](https://www.jartic.or.jp/service/opendata/)、[警察厅2021事故目录](https://www.npa.go.jp/publications/statistics/koutsuu/opendata/2021/opendata_2021.html)。JARTIC说明每月初更新且更新前资料不再可取；事故字典有发生时分、位置与道路信息，未闭合清障和供给恢复。NUMo的默认teleport须在未来完整需求合同中处理，不能以移除车辆创造收益。
- Ingolstadt：[TUM仓库](https://github.com/TUM-VT/sumo_ingolstadt)、[2023-06-19配置](https://github.com/TUM-VT/sumo_ingolstadt/blob/main/simulation/Ingolstadt%20SUMO%20365/2023-06-19.sumocfg)、[构建说明](https://raw.githubusercontent.com/TUM-VT/sumo_ingolstadt/main/docs/simulation_setup.md)、[观测与时钟](https://savenow.github.io/sta-docs/data.html)。九日为2023-06-19/20/25/26/27及07-02/03/04/09；观测文档称15分钟计数、区间结束后3–4分钟到达。该时延说明不自动构成每条历史记录实际available_at。
- Toronto：[官方时制](https://open.toronto.ca/dataset/traffic-signal-timing/)、[市政计数说明](https://github.com/CityofToronto/bdit_data-sources/tree/master/volumes)、[道路限制](https://open.toronto.ca/dataset/road-restrictions/)、[网络构造实现](https://raw.githubusercontent.com/Jahandad-Baloch/TorontoSUMONetworks/main/modules/network/traffic_network_creation.py)。CrossFlow的TMC生成流量亦不能提供独立传播端点。[作者代码](https://github.com/ANTS-OntarioTechU/CrossFlow)
- Bologna：[施工历史](https://opendata.comune.bologna.it/explore/dataset/lavori-pubblici-storico/?flg=en-us)、[2023线圈](https://opendata.comune.bologna.it/explore/dataset/rilevazione-flusso-veicoli-tramite-spire-anno-2023/?flg=en-us)、[旧SUMO场景](https://sourceforge.net/projects/sumo/files/traffic_data/scenarios/Bologna_small/)、[大型场景作者说明](https://www.mdpi.com/2220-9964/10/3/165)。后者的原始OD、信号和计数有合同发布限制，不外推为全城一切资料均需授权。
- Madrid：[MMTD](https://github.com/qishenzhou/MMTD)、[公开发布目录](https://zenodo.org/records/18781181)、[市政历史观测](https://datos.madrid.es/dataset/208627-0-transporte-ptomedida-historico)、[Calle30事件说明](https://datos.madrid.es/dataset/212171-0-trafico-calle30-incidencias)。当前Calle30接口是活跃及刚结束事件，不是2024年8月历史记录；高速／环路事件也不自动代表城市信号干道局部供给损失。
- Munich：[新版仓库](https://github.com/TUMFTM/munich-sumo-scenario)。不将其作者校准指标当本项目独立验证结果。

## 访问故障与范围

SAVeNoW根服务本轮通过网页工具返回公开JSON实体目录；[2023公开公告](https://savenow.de/en/post/23-09-29-traffic-data-public/)与[仍写密码的服务说明](https://savenow.github.io/sta-docs/services.html)不一致。一次真实匿名Datastreams有限元数据GET实际HTTP404，未读Observations，已停止。Bologna一次`rows=1&q=2023`事件元数据GET在TLS阶段失败，没有HTTP状态／事件记录。Toronto CKAN本轮访问亦未取得时制ZIP元数据。以上都不解释成“必须申请权限”、源不存在或交通阴性；无新可靠路径不重复同请求。

Utah ATSPM原始日志接口文档明确认证token，511需developer key，未注册；Portland/Pasadena、FT-AED旧失效请求不重试。该结论仅针对已核接口，不声称所有城市均无公开成套数据。

## 下一项与结束条件

下一工作产出必须是一个事件的实际对应关系，而不是另一张城市推荐名单。优先补台北的历史适用期、事件和观测原件覆盖，以及名古屋的JARTIC历史适用与同期规制／交通原件；新版Ingolstadt只有可读历史观测新入口或对应日期事件原件出现时再接续。城市优先级依据当前可取得的具体文件，不能据模型成绩或拥堵响应选择。

具体对应关系记录事件ID和限制类型、物理起止或其区间、原路段／方向／车道、上游路口及检测器ID、信号方案适用期和执行性质、交通区间及时区／缺失说明、许可及文件实际取得状态。不要求同一发布者，但共同日期和有向空间关系必须有依据。仅有计划时制可以支撑明确假设下的模型基准，不冒充历史执行；缺实际执行也不是一律否定城市，而是限制可作的实证归因。仅有低频流量可以支持慢尺度响应，不能补成秒级回溢真值。

在打开真实事件交通响应前，按执行管线固定开发角色、最早符合元数据规则的技术样例及服务器小读取范围。至少一条联结完成后再固定城市和实验；若具体候选关键覆盖不重叠，明确该用途不能成立并停止该组合，不混用年份／现场与模拟，不把缺口转为默认联系机构。保留三问科学标准，旧人工结果不进入新稿。
