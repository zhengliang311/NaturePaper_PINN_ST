# 真实供给与需求冲击数据组合检索

日期：2026-11-10。目的：为首篇的传播、信息与干预三问寻找同地点、同时间的真实路网、信号执行、交通观测和事件记录。事故不是唯一候选；施工封路、火灾、活动散场与疏散也可提供不同机制的证据。

本日后续实际核验见[三路汇合记录](real_city_data_linkage_readiness_2026-11-10.md)：Portland附件实际GET404，Pasadena实际GET仅取得元数据DOC。下文相位附件日期和ZIP目录标签属于初轮线索，不表示当前原始包可访问或相位覆盖已核实；目标子资产使用条件、事件清单和独立端点仍未闭合。

## 本轮结论

Portland 与 Pasadena 的 FHWA 测试数据环境是优先城市综合候选，但后续有界检索未取得新原包。FT-AED已有真实事故报告与高频交通响应组合，其事件日志公开下载及表头已实际核实；物理端点独立性和信息时差的可判读性尚待核定，不能直接称现实验证就绪。Cambridge有真实城市封路及火灾同期计数；Florida Hurricane Milton有真实疏散交通记录。现有公开资料不是空白，但还没有完成四类要素逐事件对齐、可直接验证全部三问的数据。

下一步优先核实 Portland 的事件空间覆盖与相位档案可访问性，同时核 Pasadena 实测相位覆盖期内的事故或施工；FT-AED 保留为事故实证备选。选择按输入完整性和问题匹配，不按事件效果大小。既有合成结果保持原性质，不改写为这些城市的结果。

## 优先候选

### Portland 综合走廊数据

FHWA 记录的共同窗口为 2011-09-15 至 2011-11-15，包含 I-205 主线及匝道检测、ODOT 事故与 TripCheck 计划事件、82nd Avenue 检测、32 个信号的相位与配时，以及部分蓝牙、公交和天气资料。官方报告说明相位资料为逐秒记录；字典包括当前绿灯、黄灯位标记及检测请求，与单独的配时计划不同。[FHWA 数据环境说明](https://www.fhwa.dot.gov/publications/research/operations/15072/003.cfm)；[数据字典报告 Appendix A.7](https://rosap.ntl.bts.gov/view/dot/26508/dot_26508_DS1.pdf)。

当前 DOT 公共目录及两个检测表的元数据 API 可读取，PSU 原档案目录的直接读取超时；历史索引仍列有 ArterialPhaseTimingData、ArterialData、IncidentWeatherData 和 82nd Avenue Timing Plans。公开目录存在不等于所有旧附件已经下载可用。[PSU 档案入口](https://new.portal.its.pdx.edu/fhwa/)；[干道目录](https://catalog.data.gov/dataset/portland-oregon-test-data-set-arterial-loop-detector-data)；[干道字段 API](https://data.transportation.gov/api/views/bagt-569v)；[高速字段 API](https://data.transportation.gov/api/views/6bhp-rgk2)。

关键联结问题有三项：

- 事故档案明确含高速事件，但尚未证实存在所需的 82nd Avenue 本地供给受损事件。高速事故引起城市绕行可研究需求转移，不能冒称同一城市道路的局部供给损失。
- 干道 API 将 timestamp 定义为上传时刻，另有 sampleperiod；元数据列有 15/60 秒取值，而目录概述称分钟资料。事件日读数必须先厘清实际测量区间。高速 starttime 则明确为 20 秒区间起点。
- FHWA 描述四个干道单线圈检测器；API 中出现多个 detectorid，不直接等于多个独立路口。32 个信号也不等于 32 个有完整流量观测的路口。必须用站点映射核定方向、位置和有效重叠。

它是首选综合候选，不是已经确认完整的现场数据包。检测计数为实际通过量，不是完整潜在需求或实测 OD。

### Pasadena 综合城市数据

2011 年 9–10 月数据环境包含路网、实际信号状态变化、城市路段与转向计数、PeMS、事故和施工附件，同时也含 OD 表和大量显式标记为 Simulated 的数据。官方资料区分观测、衍生和模拟／预测，不可整体称为实测。[数据目录](https://catalog.data.gov/dataset/pasadena-test-data-sets)；[DOT 入口](https://data.transportation.gov/d/xig6-cb63)；[附件元数据](https://data.transportation.gov/api/views/xig6-cb63)；[FHWA 字典 Appendix A.6](https://rosap.ntl.bts.gov/view/dot/26508/dot_26508_DS1.pdf)。

现有可见相位附件名仅覆盖 Sep20–30 和 Oct1–3，不代表两个月连续相位。比赛日 SOV/HOV OD 表是有用线索，但其存在不证明比赛日的真实 OD 与相位同步。UCLA 官方日程列出的同期 Rose Bowl 主场比赛为 9/10、9/17、10/8、10/29，与上述相位附件日期不重叠。[UCLA 2011 日程](https://uclabruins.com/sports/football/schedule/season/2011)。

因此优先判断相位实际覆盖期内是否有可定位事故或施工，而不是宣称已经找到完整赛事数据。事故通行限制程度、清障时刻、消息首次可见时间及真实转向计数覆盖还需逐事件核定。目录的通用下载对象实际标为约 200 kB 的 metadata.doc，不应误当完整数据压缩包。

### FT-AED 真实事故与高速响应

作者公开了 Nashville I-24 约 18 英里、49 个雷达位置及四车道的 30 秒速度、流量和占有率；主要窗口为 2023 年 10 月工作日 04:00–12:00，并单列 TDOT 事故记录与人工异常标注。仓库还提供额外月份资料，但不能据此假定所有扩展窗口都有同等事件标注。[项目页](https://acoursey3.github.io/ft-aed/)；[GitHub](https://github.com/acoursey3/freeway-anomaly-data/)；[作者论文](https://proceedings.neurips.cc/paper_files/paper/2024/file/1c2e08b3af7fee5cdc2755c654738c33-Paper-Datasets_and_Benchmarks_Track.pdf)。

它可作为事故报告与交通响应备选。后续实际核验见[汇合记录D节](real_city_data_linkage_readiness_2026-11-10.md)：Box按日事件日志公开可读，但只读取目录／表头；官方首次报告、封闭记录和物理扰动起点尚未联结。人工异常标签来自同一RDS速度图；速度缺失补值使用传播特征平滑，不能拿标签／补值曲线作传播规律的独立证据。在线可见性及原始缺失标记也待核。它没有城市连续信号路口的执行日志，不能直接验证绿时重新分配。I-24 MOTION是另一资料源，未经日期和位置核对不能拼成同一次事件。[当前数据许可证](https://raw.githubusercontent.com/acoursey3/freeway-anomaly-data/main/LICENSE)。

### Cambridge Mill Road 城市封路与火灾

2019 年 Mill Road 桥施工封闭为 7/1–8/25；7/15 夜间火灾又导致 7/16–17 的额外道路封闭。官方报告和数据入口提供 15 个传感器的位置、分类和方向小时计数，包含封闭前后交通变化。[数据入口](https://data.cambridgeshireinsight.org.uk/node/315)；[官方传感器报告及事件附录](https://www.connectingcambridgeshire.co.uk/wp-content/uploads/2021/02/Mill-Road-Bridge-Closure-2019-Sensor-Report_FINAL.pdf)。

适用于真实城市绕行、需求重新分布及恢复，但小时计数不能判定秒级跨路口回溢，也没有核实到配套的实际信号执行日志。火灾叠加施工，不能把全部变化归因火灾。目录正文与机器可读起始日期有差异；若取事前基线，需先核实际可用日期，不能用后续疫情时期作无条件对照。

### TraffiDent 和 XTraffic 多事件交通记录

作者项目联结 California 大量交通节点的 PeMS 速度、流量、占有率及七类事件。GitHub 介绍 2023 年，而后续 TraffiDent 论文描述 2022–2024，使用前应确定具体发行版及对应事件覆盖。[作者 GitHub](https://github.com/XAITraffic/XTraffic)；[项目页](https://xaitraffic.github.io/)；[论文入口](https://proceedings.neurips.cc/paper_files/paper/2025/hash/7813e19a86fd73d40f7e811ab15f6d5f-Abstract-Datasets_and_Benchmarks_Track.html)。

适合多事件外部检验，但没有已确认的城市信号执行资料；事件持续时间也不自动等于物理封闭—清障或当时可见时间。数据和代码许可证不同，不能把代码 MIT 许可扩展到全部数据。

### Florida Hurricane Milton 真实需求冲击

FDOT 官方展示 2024-10-05 至 10-13 的疏散交通，约 12 万个小时交通计数，并结合停电和相邻 Georgia 交通资料。这提供真实非事故事件的需求与网络响应入口。[FDOT Datalytics](https://www.fdot.gov/statistics/datalytics.shtm)；[交通监测数据入口](https://www.fdot.gov/statistics/trafficinfo/default.shtm)。

它适合疏散时序和跨路段需求变化研究，但尚未核实同事件原始数据包、许可及实际信号记录。飓风同时影响出行需求、道路供给和供电，应视作混合冲击，不预设为纯需求实验。

## 实际信号与轨迹的补充来源

以下可补观测与执行方法依据，但尚没有可配套的供给／需求冲击事件，不能列为完整事件数据集。

| 来源 | 已公开的实际信息 | 对本项目的具体缺口 |
| --- | --- | --- |
| [IMPTC Aschaffenburg](https://github.com/kav-institute/imptc-dataset) / [Zenodo](https://zenodo.org/records/14811016) | 单路口高频轨迹、1 Hz 九组信号状态及同步文件 | 短时段正常交通；无事件档案、连续上游路口覆盖 |
| [FLUID Xuancheng](https://www.nature.com/articles/s41597-026-07110-9) / [数据](https://figshare.com/articles/dataset/FLUID_A_Fine-Grained_Lightweight_Urban_Signalized-Intersection_Dataset_of_Dense_Conflict_Trajectories/29974954) | 三处独立路口的航拍轨迹、地面视频秒级信号状态与地图 | 无实际事故／封路事件；冲突片段不是事故真值；匿名独立路口不能直接拼为走廊 |
| [Zurich Traffic Control Dataset](https://pmc.ncbi.nlm.nih.gov/articles/PMC10139941/) / [代码](https://github.com/TrafficControlDataset/data-preparation-suite) | 单路口信号组和线圈的秒级记录 | 无事件；公开序列合并了部分灯色，不能充当完整过渡执行记录 |
| [Tampa Connected Vehicle Pilot](https://data.transportation.gov/stories/s/Connected-Vehicle-Pilot-CVP-Open-Data/hr8h-ufhq/) / [官方代码](https://github.com/usdot-its-jpo-data-portal/sandbox) | BSM、SPaT、TIM 等真实车路信息 | 联网车辆不是全部需求；TIM 警告不等于独立事故事实；历史全量访问方式需核实 |

Perth 历史 SCATS 资料另有官方入口，但所指部分档案转到 Microsoft 登录页；没有绕过访问。Melbourne 检测计数与信号配置也不能直接当实际相位。NDW VLOG 的既有授权与同日事件联结缺口未改变；本轮没有访问原 NDW 运行目录。

## 如何组成可用证据

成套的标准不是文件在同一仓库，而是同一事件能连接道路／车道方向、检测区间、实际灯色、供给影响和观测可见时间。不同城市可分别支持不同结论，不能拼作一个已实施的真实闭环。事故报告时间、道路真实失效／恢复时间及数据库更新时间须分别解释。

真实完整 OD 通常并非直接观测。入口计数、转向计数及经过独立验证的 OD 估计可以提供不同层次的需求依据，但受拥堵限制的通过量不能改名为全部尝试需求。事件响应研究不必等待完美 OD；完整需求损失与不转移伤害的干预主张则必须处理未进入和未完成需求。

施工与赛事可提供真实可重复事件，但预告信息、绕行预适应与突发事故不同。将其纳入不意味着放弃供给主线：先区分直接供给损失、绕行输入变化和纯活动需求，再固定各自支持的问题。

访问与许可按实际子文件核定。Portland/Pasadena 当前 API 顶层与部分自定义字段的 CC BY-SA 版本不一致；报告的开放原则不能替代具体资产条款。公开浏览、代码许可、资料下载与可再分发不是同一件事。

## 下一步的有限并行工作

1. Portland：取得可访问的相位、站点映射与小型事件目录；只做日期、方向、位置和时钟联结。输出实际能对应的事件清单，或明确是高速事件—干道绕行而非干道本地封闭。无原件访问则保留缺口，不反复请求同一失效入口。
2. Pasadena：分开实测、衍生和模拟资产，核 Sep20–Oct3 相位期的事故／施工记录及附近实测计数。不以比赛日 OD 文件存在替代同日观测。
3. FT-AED：保留事故—交通响应的现实备选；先检查小型官方事件表的定位、首次报告与限制／清障字段，再决定最小服务器侧事件切片。并行于城市候选，但不替代城市信号干预证据。

先有可解释的真实事件组合，再决定回放、模型校准或独立评价。没有实际控制对照时，真实数据约束的反事实仿真仍是仿真，不宣称现场干预收益。需要计算时才按既有 Scheduleurm 规范在服务器执行；原始大数据留服务器。

本轮仅检索官方目录、作者仓库、字段元数据及文献；未下载大型数据、未 SSH、未派发计算、未注册或联系机构。该文件是来源筛选记录，不是新的交通实验结果，不修改既有主文结论或原实验角色。
