# 首篇真实城市数据与事件资产总盘点

日期：2026-11-11。结论：两次用户报告提供了有价值的具体原件入口，足以扩大并重新排序城市候选，但还不是已经完成的多城三问实证。采用方式是按事件证据、观测端点、控制约束和模型迁移分工；不要求每城包办三问，不将不同城市的缺项相互拼接。供给损失仍为主线，纯需求扰动和复合冲击分别研究。

两份报告已分别全文读取（旧报告16页、新报告12页）。本轮还查看新ZIP的README、25行项目目录及14份CSV的表头。报告中的交通数值、匹配数量和结果未在本项目独立复算。以下“报告样例”均指用户资料所述，不代表本轮重新分析；“原源核实”指官方说明、作者论文、代码或发布元数据。既有审计支持的事项不重复取数。零新交通计算、SSH或调度任务。

## 当前：Songdo取数入口已通过本地测试，原件待读取

用户提供的Robert Fonod[回复正文](../../artifacts/local_metadata/songdo_abe_pilot_20261112/author_reply.txt)明确：碰撞后的影响在2022-10-05_A的AM3／AM4，邻口B／E也有同期AM3／AM4，均属[Zenodo v2记录17924857](https://zenodo.org/records/17924857)。作者表示暂无公开事件说明／索引，车辆ID在session、hover之间及hover内部均可能变化。联系记录已更新，不重复发送或自动催信；正文来源是用户粘贴，并非邮箱原始导出。

已固定三个指定ZIP、六个CSV，共一个已曝光事后开发案例，使用原第四个E0片段。公开页面列出三ZIP约157.6／193.9／110.9MB，总约462.4MB，确切字节数及内部成员待核。下载上限550MiB／900s，成员检查900s／1GiB，单线程、自动重试0、本地回传不超过256KiB。11月25日完成单任务取数入口及11项人工测试，目标Linux节点、部署提交和实际调度仍待核验。 [一次读取范围](../../artifacts/local_metadata/songdo_abe_pilot_20261112/read_scope.json) · [入口准备记录](../../artifacts/local_metadata/songdo_abe_pilot_20261112/server_entry_preparation_20261125.json)

实现和测试两路已汇合，见[准备记录](../../artifacts/local_metadata/songdo_abe_pilot_20261112/preparation_receipt.json)。最后25项检查通过（0.67s），仅使用人工CSV／ZIP；六成员归属与各自数据隔离、缺失／重复保留、时间间隙和小摘要输出已验证。最初两轮测试目录错误保留，未改变科学规则或系统权限。程序不跨文件识别车辆，不计算需求，不自动判断回溢；1s记录出现区间不是整秒连续可见，更不是无车真值。这些是实现准备，不写入主文／SI的科学结果。

两路解释准备已汇合。共同Local_X／Local_Y为EPSG:5186；各口正射图像素坐标需各自地理定位，不能直接拼接。文件及drone的记录包络只说明存在车辆记录；有效道路覆盖、共同窗口须另有依据，Visibility不能代替整条道路的连续观测。先按空间几何判断排队与受阻，不按ID数计需求或默认全程跟踪。AM3／AM4均为事后，不能相互充当事前对照；B／E邻口关系不等于已核有向上游。首次看到排队不等于首次到达；空窗内发生／消散仍可能未知，普通红灯排队与供给受损回溢分开。

该先导减少的核心未知是：**这一个真实供给事件是否有可独立观察的跨路口传播端点。** 预期交付六成员清单、有向空间关系与未知项、记录／有效覆盖时间图，以及一次用途判断（Q1、仅局部响应或证据不足）；不以插值、模型队列或新增日期补成现场真值。具体碰撞／清障时间、受损车道与方向仍未知，不因作者回复就认定Q1成立。缺Q3不阻止可独立成立的Q1。

实际下载和读取为NOT_RUN。当前记录尚无远程访问恢复依据。获准后核验固定源码、实际Linux环境及单核分配，再通过Scheduleurm执行一次。原件留服务器，小量回传。E0未闭合，E1–E5未运行。 [访问记录](../../artifacts/local_metadata/songdo_abe_pilot_20261112/access_blocker_review.json)

## Darmstadt定向原件检索的结束判断

用户单独同意后，三路共完成9条限定检索，读取2份此前未核查的市政正文，未读取图纸或交通值。[2022年建桥说明](https://www.darmstadt.de/presseportal/pressemitteilungen/einzelansicht/neubau-der-rheinstrassenbruecke-ueber-die-hauptbahnhofgleise)仅提供当时计划；[2023年8月交通调整通知](https://www.darmstadt.de/presseportal/pressemitteilungen/einzelansicht/neubau-rheinstrassenbruecke-ab-5-september-vorarbeiten-fuer-geaenderte-umleitungsfuehrung-im-kreuzungsbereich-rheinstrasse-berliner-allee)补充东侧Berliner Allee节点的转向安排，都没有事故上游检测器图。另有A003／A007官方PDF检索命中，但未打开、未核图，也未证明其属于事故进城有向上游或在2025年适用，因此不为增加地图数量而继续读取。各来源访问层级与查询合并见 `artifacts/local_metadata/e0_followup_20261111/darmstadt_bounded_direction_search_receipt.json`。

**本次检索结束；现有证据下，该事故不进入首篇核心跨口传播验证。** 保留其真实事件和道路背景用途，不将“未取得所需图纸”解释为“城市无数据”或“没有回溢”。不追加交通切片、扩城／换例或仿真，不以辅助资料代替独立端点。E0仍未闭合，E1–E5未运行；服务器访问限制未改变。本轮零下载、零远程命令、零调度提交，主文／SI与科学Source Data未改。以下各轮结论保留历史。

## 此前三路补充核验结论

用户再次授权后，本轮并行处理Darmstadt事故方向、Melbourne 4560工程单件和Bangkok人工观测依据。三份摘要在 `artifacts/local_metadata/e0_followup_20261111/`；本轮是有界元数据工作，没有交通分析或服务器任务。下节四路的实际结论保留；其末尾将Bangkok列为唯一待办的排序由本节取代，辅助观测不再作为核心事件判断的前置。

汇合核对：三份JSON共18,111 B均可解析；Darmstadt事故／历史道路资料、Melbourne工程集合和Bangkok人工调查分别保留身份与时钟，交通读取及新调度提交均为否。只合并用途结论，没有合并不同城市的效应或把摘要当原始科学数据；未改主文、SI或科学Source Data。

**Darmstadt取得了会改变空间联结的历史依据，但尚不能读取交通值后直接判回溢。** [警方公告](https://www.presseportal.de/blaulicht/pm/4969/6064095)确认两车向市中心行驶，事故位于Rheinstraße与Deutsche-Telekom-Allee交叉处。[2023年市政通知](https://www.darmstadt.de/presseportal/pressemitteilungen/einzelansicht/neubau-der-rheinstrassenbruecke-beginn-der-kanalbauarbeiten-einbahnstrassenring-ab-3-april-komplett-in-betrieb)及[2025-03-28通报](https://www.darmstadt.de/presseportal/pressemitteilungen/einzelansicht/ein-statt-mehrfeldtraegerkonstruktion)支持事发前进城交通已采用施工单向绕行环线，不能沿未经改道的Rheinstraße直线排列上游。这是有日期资料支持的连续性判断，仍不是事故日逐车道执行记录。新官方静态GeoJSON核实A018／A001／A002／A007点位，但不含检测器、车道或转向；四点东西排序不是同向观测链。旧A018图未重试，交通月包未读。继续保留真实事件候选，独立空间区间端点仍缺方向图支持。

**Melbourne保持工程约束候选，不进入控制实验。** [4500–4749官方资源](https://opendata.transport.vic.gov.au/dataset/traffic-signal-configuration-data-sheets/resource/1bc2b6e5-8ad9-4603-8090-a72e1bd3ec14)可读集合与字段说明，但4560单件未取得。约2.66 GB总包未下载；一次资源元数据HTTPS请求在SSL阶段失败，未取得ZIP地址、成员或范围读取依据，不据此断言不支持Range。D18／D19、XSF、清空与相位约束以及2025-10-12适用期均未核实。集合更新日期不能替代单件修订／适用日期。

**Bangkok只补独立观测方法依据。** [作者日期表](https://www.nature.com/articles/s41597-022-01448-6/tables/2)区分2014-07-31人工调查与11月才开始的自动信号记录，二者不能拼接。论文说明人工资料按路口分CSV、覆盖两个高峰，但三个RAR尚未读，成员级共同窗口、原始分辨率和单位仍未知。保留原99,831 B三包作为一次有界服务器结构读取候选，不为其编造供给事件；它也不能替代Darmstadt等目标事件的端点。

**当前决定：先补事件方向与独立端点所缺的具体原件，不启动仿真或为资源利用扩分片。** 三路没有形成可独立裁决跨口传播的同事件链，E0尚未闭合，E1–E5未运行。没有新Scheduleurm任务、环境安装或待合并的计算结果；已有SSH安全审查拒绝仍未解除，本轮未换入口重试。工程资料与普通元数据可继续按明确新来源处理，但Darmstadt交通切片须先明确重分配现有四片段中的名额并固定成员、窗口与预算，不能自动成为第五片段。没有新可读方向图／单件或获准服务器访问时，本批结束，不重复检索、迁机或用模型补造端点。需要的是具体原件或访问条件改变，而非更多核心数。

## 本日此前四路原件核验与汇合

用户已授权按下列四路执行。本次完成空间、字段、版本及端点来源的并行核验；小摘要在 `artifacts/local_metadata/e0_linkage_20261111/`。它们是已读原件的元数据摘要，不是交通结果或完整原文件。未在本地分析交通响应，未生成新科学Source Data。以下结论更新后文早先的“下一轮”状态；原报告及历史评判保留。

**Portland：885204不进入逐路口回溢主验证，保留事件—控制器档案专项。** 仅读[ArterialData.zip](https://new.portal.its.pdx.edu/static/files/fhwa/ArterialData.zip)前1,283 B的四份空间成员，核得4组系统检测器分布在Killingsworth、Fremont、Burnside和Flavel，并非全部集中于Burnside；用户报告这项位置判断须更正。目标Raymond4076、Foster4113及紧邻上游Holgate4112、Boise4230无系统检测器，最近上游系统检测点Burnside之间仍跨多个未观测路口。[两份配时PDF](https://new.portal.its.pdx.edu/static/files/fhwa/82nd%20Avenue%20Timing%20Plans.zip)确认4076.2／4113.2控制器身份，但导出于10月20日，晚于10月8日事件。年程序覆盖事件日不能证明参数未变。原885204事件行与05:27两控制器的2／11条状态仍未由本项目读取，保留为报告线索；其原件读取也不能补出缺失队尾链。后续若单独选择Q2档案用途，才在服务器读取固定一分钟，不为本例Q1再取交通值。

**Nagoya：三节点有向定义确实能连接，但不能据此认定是供给受损链。** 从[官方2026年9月Type C包](https://www.jartic.or.jp/d/opendata/202611010000/typeC_aichi_2026_09.zip)仅读取定义成员：9月12日与19日六条目标定义均为信息源301B、mesh523657、普通道路2、link版本202500；196→205→285分别以457、458连接，反向为453、454，两个日期定义一致。这是实质空间联结进展，不是控制时间序列或流量复现。官方点图支持该链位于瑞穗场馆以南；本次[赛事规制资料](https://www.aichi-nagoya2026.org/ja/transport-information/)没有把实际封闭、方向与起止时刻连到目标链。公告中的临时规制、双向封路和禁止停车不能混为供给损失。Type C尚缺纯绿／黄／全红分解、相位起点及实际灯态；Type B与控制时间序列未读，不能把定义版本相同改写为全数据版本一致。当前保留有向设置／计数方法用途，不因赛事日身份就读大月包或扩大到64口。

**Toronto：五个日期身份已由官方元数据确认，空间用途应改为绕行网络。** 2024-06-20的PX78、62、79、274、77分别是University/Adelaide、Bay/Adelaide、University/Richmond、Spadina/Adelaide、University/King，官方count_id依次110035、110034、110043、110037、110042，登记调查时长均14 h。它们不是Queen沿线连续五口。官方信号说明仅保留近7日、依赖中央通信且不覆盖SCOOT／SCATS，不能把仓库存下的稀疏state插值成当日连续执行。当前静态注册不证明2024执行；计数与仓库历史版本不混池。`n_appr`表示从北侧驶入，即南向行驶，不能按字面标成北向。机动车转向、按跨越路腿汇总的行人及无完整转向的自行车口径不同，行人还可能跨腿重复；资料不等于全部尝试需求。具体[官方计数字典](https://github.com/CityofToronto/bdit_data-sources/blob/master/volumes/short_term_counting_program/README.md)及[信号资源](https://ckan0.cf.opendata.inter.prod-toronto.ca/api/3/action/package_show?id=traffic-signal-timing)依据随Toronto小摘要保存。本例转为多方向观测与绕行背景用途，尚不能计算真实控制收益。

**独立端点路线：Bangkok已有小原包清单；Songdo事故分卷仍未定位。** [Figshare官方API](https://api.figshare.com/v2/articles/14643411)确认v1、CC BY 4.0及manual-signal／manual-queue／manual-volume三个RAR，分别27,420／6,852／65,559 B，合计99,831 B。[作者论文](https://doi.org/10.1038/s41597-022-01448-6)明确2014-07-31人工资料与2016传感器资料为不同批次。三个原包尚未取得，须先核成员、单位、时间分辨率及共同路口窗口；即使通过，也仅是无匹配供给事件的独立观测专项，不把2016流量插值队列当独立端点。[Songdo发布说明](https://zenodo.org/records/17924857/files/README.md?download=1)的公开样片仅为2022-10-07 PM5前60 s的29段，不能视为已覆盖作者提到的事故时窗。本次论文／发布元数据仍未给事故日期—路口—session定位，不盲下80卷或26.8 GB样片。第四个交通片段尚未选择或读取。

### 执行状态与下一决定

本轮调度器只读缓存显示GPU2有资源，但缓存不能证明本次依赖就绪。为Bangkok原包结构读取所需的GPU2 Python／CPU亲和／RAR工具检查，第一次命令被本地沙箱拒绝包装截断；正常提权申请随后被会话安全审查拒绝，未观察到远程命令执行。未安装环境、未创建远程输入输出、未提交Scheduleurm任务；没有可收回或合并的服务器结果。该阻碍属于本会话的SSH访问限制，不证明GPU2宕机或数据失败；不换入口绕过、不重复空连接。

四路汇合已把具体资料身份、用途和缺口分开，**E0的元数据子阶段完成，但原件片段／独立端点联结仍未完成，E1–E5未运行**。没有任何一城在本轮取得可独立裁决的供给事件跨口传播链，不据此宣布全城无用。当前不启动大规模仿真、不向离线节点预装无任务环境。

回收检查：四份摘要共38,433 B均可解析；Nagoya六定义／两有向link、Toronto五个唯一PX—count_id、Bangkok三个文件大小及未派发状态与汇合文字一致。Portland交通行未读状态仍为false。此检查只防止四路元数据错配，没有合并交通效应、重算结果或增加科学样本。

上轮Bangkok三份人工档案的结构读取保留为辅助待办，仍在第四片段上限内；它不阻塞核心事件选择，当前优先级见本文件顶部。Portland／Toronto档案专项仅在明确会改变哪项信息或观测判断时取值，Nagoya不为弥补缺失供给链继续取响应。没有具原件依据的同事件端点时，按管线报告缺口，不自动换事件、增加第五片段或用模型生成真值。

## 一 采用决定与当前优先级

**首轮事件原件联结优先Portland、Nagoya、Toronto；Darmstadt、Melbourne及Salt Lake City继续保留，按其下一具体缺口推进元数据。独立端点路线并行核Bangkok与Songdo。** 这改变取数顺序，不改变三问标准或宣称城市已经合格。

| 城市及资产 | 真实事件与资料基础 | 对首篇最有用的工作 | 当前决定性缺口 |
| --- | --- | --- | --- |
| Portland，PORTAL/FHWA 82nd Avenue | 官方2011-09-15至11-15事件、32控制器相位和配时档案。报告885204为Raymond–Foster南向车道损失，884024为Powell横向事故 | 优先联结局部供给损失与实际服务；Q2记录缺失及事后信息问题 | 只有4组动脉系统检测器，需确认受损段是否有独立交通端点。事故行是全过程汇总，不能把最大影响或最后更新时间当当时输入／清障 |
| Nagoya，NUMo与JARTIC月档 | 报告2026-09-19亚运开幕日及09-12对照，64信号节点、93有向断面、43条双端可配路段，最大连续观测分量4节点 | 有向信号—流量联结、真实路网局部模型、Q1服务分辨与Q2观测范围 | 所列数量尚未复算；警方ID、link版本与SUMO movement需连接。Type C split含绿黄全红，不是纯绿时；没有实际灯色与独立队尾 |
| Toronto，Queen施工与King Street TIFF | Queen自2023-05-01长期封路；报告2024-06-20五口多模式计数与稀疏state。2019/2022 TIFF另有事件与对照日转向计数 | 优先多方向、多模式后果和Q3反事实约束；Q2稀疏状态观测 | 2024长期施工、2019/2022节庆不是同一次事件。作者建网入口仅tls.set/tls.rebuild，不等于读入真实配时；15分钟流量不是全部尝试需求或延误 |
| Darmstadt，市政检测与警方公告 | 2025-06-26事故约两小时封路、2023 Heinerfest；分钟计数与占有时间字典已核 | 供给事件与分钟响应、Q1/Q2外部候选 | 闭塞主向、有序上游链、信号及独立传播端点未连好。侧向检测器不代表主向回溢 |
| Melbourne／Dandenong，DTP | 2025马拉松封路通知、SCATS计数月包及控制器操作表目录；Webster永久拓扑工程 | 计划供给变化、实际工程执行约束和Q3模型依据 | 4560具体表、历史适用期、探测器方向未取得；AEST字典与10月当地时间需澄清。设计功能不等于当日启用 |
| Salt Lake City，RESCO／UDOT | 2023事故点、Open Streets及赛事；原转向计数与开源模型 | 同期分向需求联结、冲击类别和模型迁移 | 事故是否阻塞、实际清障及历史执行相位未闭合；共享转向分配和随机生成的车辆不是实测逐车OD |
| Bangkok Sathorn，Chula-SSS／Sathorn数据 | 2014人工队列、转向与相位记录；2016另一批现场管理试验及高频探测资料 | 优先独立排队／相位端点、微宏模型观测检验；具输入后研究真实管理案例 | 两年资料不能拼成同日；尚无同窗独立局部供给事件。模型文件、现场实际程序及受影响方向须区分 |
| Songdo Incheon，Songdo Traffic／Geo-trax | 作者记录真实事故及后续车辆占道，多路口航拍轨迹发布 | 有希望直接补Q1独立队尾／占道响应及微观传播端点 | 事故发生于换电池间断；需定位具体分卷、时窗、邻口覆盖与信号资料，不能把开始时刻补成已知 |
| London，Traffic4cast／TfL | 2019 RideLondon封路和需求转移；官方确认绕行信号策略；TfL计数与HERE速度来源不同 | 城市尺度影响、独立速度响应及外部适用范围 | 图经裁剪且计数缺方向关联；滚动窗和聚合语义待核。策略未给逐口绿时参数；不是秒级队尾或完整需求网络 |
| La Vergne，1000DaySim | 三口1096天转向计数与SUMO模型；2022-12-03市政游行占西行车道，2023-12-02活动取消 | 长时段背景、计划占道与真实计数联结、事件标签校验 | 三口与游行方向的几何交集、实际实施／清障和当日信控未核。取消日受天气影响，不自动作对照 |
| Xuancheng，SYSU全城平台 | 2023年4月AVI重建行程、CityFlow道路及标准相位；清明、五一前夕与首日 | 需求扰动、需求重建误差和城市规模迁移的辅助验证 | 非供给损失主样本，非实际执行相位。AVI清洗与路径补全可能删除严重延误，应先核重建偏差；不拿仿真队列作现场真值 |

Bangkok、Songdo的价值在独立观测，不是将其端点“借给”Portland充当同一事件真值。若Portland受损段缺队尾证据，可以支持实际信号与事件信息研究，但Q1主验证须另选有端点的事件，不能用模型自生成队列补齐。

## 二 会改变实验设计的具体发现

### Portland的事件行和交通端点

新的[PSU公开入口](https://new.portal.its.pdx.edu/fhwa/)实际提供事件、配时、相位和动脉资料。此前its-rde失效不表示这条入口失效。[官方事件字典](https://new.portal.its.pdx.edu/static/files/fhwa/Freeway%20Data%20Documentation.pdf)说明每事故汇总为一行，受影响车道数取全过程最大值；starttime为确认时间，duration由最后更新减确认时间构成。它们支持事后描述，不自动支持逐时供给或在线可见历史。

[动脉字典](https://new.portal.its.pdx.edu/static/files/fhwa/Arterial%20Data%20Documentation.pdf)确认32控制器与仅4组系统检测器。Bluetooth匹配有20分钟窗、按前10次均值加1个标准差过滤，并在9/15–10/17有时钟问题。因此长拥堵行程可能被选择性剔除，不能直接作为无偏队尾或恢复真值。相位记录时刻、探测上传时刻和控制端获知时刻也不同。报告885204的原事件行、2/11条相位记录及实际检测覆盖仍待服务器复现。

### Nagoya的控制设置与空间链

[控制归档作者说明](https://github.com/shiwaku/jartic-traffic-signal-cycle-converter)支持保存JARTIC原始月ZIP，同时另生成小时平均可视化。其split比例包含绿、黄、全红总时段，不能直接乘周期当有效绿时。路口须用信息源代码与路口号共同识别；有向link及版本不可丢弃。[交通归档](https://github.com/yasumorishima/japan-road-traffic)的Parquet是清洗转换结果，测点元数据可能取月内常见名称，原冲突／丢行依据保存在manifest。应核目标月份和具体有向链，不把全市64节点理解成64口连续队列。

NUMo旧259/1593周期对应、小时平均与启发式分配限制继续成立，但不能据此否定新2026原始Type C的独立价值。2021需求、2023模型配置和2026赛事资料分开。JARTIC[使用规则](https://www.jartic.or.jp/d/opendata/riyou_kiyaku.pdf)允许按条款使用并要求来源及加工说明；镜像代码许可不能代替原数据规则。官方按月替换，镜像的确有保存价值，本轮未下载目标月大包。

### Toronto的状态与建网方法

官方[Queen封路](https://www.metrolinx.com/en/discover/queen-street-diversion-starts-may-1-for-ontario-line-work)与[TTC 2022 TIFF公告](https://www.ttc.ca/news/2022/September/Taking-the-TTC-during-TIFF)支持真实供给变化及公交改道。报告称仓内有2024同日66,912行、851个TCS，五口332行；本轮仅核到相应原目录和样本表头，未重算这些数。`PHASE_STATUS`、`LAST_UPDATED`须核真实采集语义，稀疏快照不可插值成连续绿灯。

所查[建网入口](https://github.com/Jahandad-Baloch/TorontoSUMONetworks/blob/main/modules/network/traffic_network_creation.py)只用信号位置ID重建TLS，没有读timing ZIP。这不是对整个仓库所有路径的否定，但该入口不能直接作历史灯态回放。公交计数是车辆数，不是乘客数；过路计数不含所有未服务需求。2024长期封路期资料也不能反推2023封闭初日传播。

### 需求重建与聚合观测

宣城[作者论文](https://doi.org/10.1038/s41597-026-06892-2)采用AVI匹配、清洗与缺失路径补全，段旅行时间筛选涉及300秒上界。严重受限时的代表性须核，不能预设为完整无偏尝试需求。报告725非虚拟、71虚拟对象与论文791路口口径不同，需按对象定义解读；虚拟节点不是独立信控路口。

London[论文](https://proceedings.mlr.press/v220/neun23a/neun23a.pdf)的图不是完整可执行SUMO路网；[TfL字段答复](https://tfl.gov.uk/corporate/transparency/freedom-of-information/foi-request-detail?referenceId=FOI-3910-2324)对路口流量是总量还是平均值仍有不确定性。滚动快照不能直接求和。官方事后[管理报告](https://content.tfl.gov.uk/board-20190918-agenda-and-papers.pdf)确认策略存在，但不提供每口动作参数。以上资料适合限定尺度响应，不直接给方向守恒或队尾端点。

## 三 其他城市及历史资产的完整分工

以下结合两份报告和项目既有审计，重复城市按具体资产拆开。不是新读全部原件，也不据城市名字计独立证据数。

| 城市／地域及资产 | 可以采用的用途 | 当前边界或保留状态 |
| --- | --- | --- |
| Los Angeles，NGSIM Lankershim | 真实多口轨迹、相位及排队观测方法 | 2005短窗；未配供给损失事件 |
| Dongguan，CityArtery | 真实多口轨迹、相位与语义，观测算子／模型检验 | 2024-06-04至07；未配事件，不能作为所有尝试需求 |
| Tianjin／Changchun，SinD | 真实轨迹、灯色及多模式微观端点 | 部分公开样本与需申请全量分开；未联结供给事件 |
| Aschaffenburg，IMPTC | 单口轨迹和1Hz信号专项 | 无上游链与事件，不作跨口传播验证 |
| Athens，pNEUMA | 稠密多模式轨迹与路网响应 | 原资产无完整信号方案，推断相位不是独立执行日志 |
| Xuancheng，FLUID | 匿名独立路口观测与模型专项 | 与SYSU全城AVI是不同资产，不能凭同城拼为同一事件 |
| Hamburg，TLD实际灯态 | 控制器／平台时钟、车道和灯色编码 | 尚无同窗历史事件联结；不是研究端信息到达时延 |
| Zurich，感应检测与信号数据 | 单口编码、观测方法及感应程序专项 | 原数据未取得；黄灯合并影响安全过渡用途 |
| Chattanooga，DGMARL现场日志 | 多口软件动作、服务记录与指令链研究 | 三次5/5/15分钟；缺匹配基准和物理执行确认，不作供给事件或现场净收益验证 |
| Birmingham Michigan，OSaaS | 真实配时优化部署与方法比较参考 | 原轨迹和SPaT因隐私未公开，公开处理表不能替代本项目独立事件资料；注意非商业条款 |
| Atlanta，I-85倒塌／ARC | 真实运营应对和区域外部性背景 | 小时或时段资料，缺逐口动作与全方向因果后果；NGSIM Peachtree为另一个微观资产 |
| Ingolstadt，新TUM多日模型 | 日期明确的真实路网技术迁移候选 | 逐小时平均控制、部分人工延绿，尚未联结同日事件与独立端点 |
| La Vergne、Bologna、London | 计划活动及区域需求／供给混合冲击的外部候选 | 不与未计划事故混池；Bologna旧比赛模型时钟不当真实比赛日记录 |
| Taipei | 官方时制与事件／VD联结备选 | 当前时制InfoTime不代表历史执行，尚无单事件链 |
| Pasadena | 实际已取得元数据DOC，综合档案备选 | 原交通包与条款未核，不重复旧失败入口 |
| Cambridge Mill Road | 施工、桥封闭、火灾与绕行恢复 | 小时观测，仅较慢尺度；复合暴露分开 |
| Nashville I-24 FT-AED | 事故与高频雷达响应外部域 | 事件取数技术失败保留；同源速度图标签和传播平滑不能当独立真值，缺城市信控 |
| California，TraffiDent／XTraffic／PeMS | 多事故与交通响应的高速外部检验 | 版本／日期分开，无城市执行信号；不补Q3城市数 |
| Florida，Hurricane Milton | 疏散、停电与混合冲击外部范围 | 原件／许可尚未闭合；不是纯需求或单一事故 |
| Madrid，MMTD／市政观测 | 多源交通观测备选 | 2024-08处理数据与当前事件流不能自动对齐；部分TomTom未公开、信控未配 |
| Munich，新TUM模型 | 真实路网及典型日技术候选 | 非事件日，同窗实际信控及事件未配 |
| Perth | WebEOC历史事件、SCATS线索 | 具体日执行资料未连好，部分入口登录；不默认联系机构 |
| Sydney | 历史Traffic／Live Traffic来源线索 | 尚无稳定事件—方向—相位—端点联结 |
| Netherlands／Amsterdam，NDW及VLOG | 欧洲事件／高频信控的长期备选 | NDW原序列时间冲突后终止且0完成；VLOG无合法账户和同日联结。不是道路阴性，本任务不重新探测 |
| Tampa CV Pilot | BSM/TIM/SPaT接口经验 | 既有公共样本没有正时长共同UTC窗和共同RSU；未有公开MAP，不能拼完整事件 |
| New York City／Manhattan | DOT速度、碰撞、CV及模型背景 | 多资产时空不一致，CV EVENT不能代供给损失；当前摄像头无历史录像；Manhattan模型不是事件实证 |
| Wyoming I-80 | 高速CV背景 | 不是城市信号验证资产 |
| San Francisco，SFCTA dta | 市级模型代码和控制导入方法 | 报告目标控制文件仅头部，未给完整事件日信控 |
| Daejeon Seo-gu，RealLight | 真实地图模型、分时方案的技术备选 | 未联结实际事件与实测放行，不当现场效果 |
| Hangzhou／Jinan／Nanchang | CityFlow及信控基准、需求模型参考 | 真实事件日、信控执行和独立端点未连好 |
| Monaco MoST／Dublin／Luxembourg LuST／旧Ingolstadt InTAS／旧Hamburg TAVF | 历史无事件仿真诊断与实现经验归档 | 既有对照不合格，不重开事件臂；旧结果退出新稿。新公开原件可另作判断，不把旧限制扩大为全城永久禁用 |
| Berlin BeST／Cologne TAPAS | 典型日真实地图模型背景 | 无同窗供给事件证据；Berlin旧导入与新BeST分别登记 |
| LIS／RIO旧外部源代号 | 历史隔离候选记录 | 不从代号推定已取得城市数据、许可或事件，不作有效城市计数 |
| UTD19多城库 | 城市流量尺度和外部观测背景 | 40城不等于40个独立冲击证据，缺配套信控、事件和可见时间 |

既有依据：[第一报告评判](city_asset_report_assessment_2026-11-11.md)、[公开原件筛查](public_city_originals_screening_2026-11-11.md)、[事件成套检索](real_event_data_bundle_search_2026-11-10.md)、[资料联结状态](real_city_data_linkage_readiness_2026-11-10.md)、`data/registry/public_data_feasibility.yaml`、`data/registry/external_sources.yaml`及各城市原审计。历史DEVELOPMENT_ONLY约束旧导入／已见资产，不自动禁止该城新的独立日期和原件。

新增专项来源：[Sathorn论文](https://doi.org/10.1038/s41597-022-01448-6)、[Sathorn发布](https://doi.org/10.6084/m9.figshare.14643411.v1)、[Songdo作者论文](https://arxiv.org/html/2411.02136v3)、[Songdo发布](https://zenodo.org/records/17924857)、[SinD](https://github.com/SOTIF-AVLab/SinD)、[Chattanooga作者论文](https://www.mdpi.com/2073-8994/18/10/1659)、[OSaaS论文](https://doi.org/10.1038/s41467-024-45427-4)、[1000DaySim作者说明](https://www.vanderbilt.edu/valiant/2025/06/20/1000daysim-open-source-traffic-simulation-with-real-data-over-long-time-horizons/)。

端点原件还有两个重要约束：Sathorn的CCTV时间为区间起点，线圈／热成像时间为前5秒区间终点；2016-10估算队长不能替代2014人工队长。Songdo车辆ID只在单个CSV内唯一，不能据ID跨口追踪；已列字段未含实际信号，完整原视频也不是公开演示片段。geo-trax的SUMO导出仍列计划功能，不是已经可运行的城市SUMO包。

## 四 新ZIP的25个项目与样本使用

项目目录确有25行，包含同城多个仓库、数据加工工具和一般仿真模型，不能写成25个城市或25套完整事件。下列逐项保留，避免去重时遗漏；这里只确认目录内容，详细证据程度依上文。

| 序号 | 仓库 | 归入用途 |
| --- | --- | --- |
| 1 | ToyotaInfoTech/numo | Nagoya路网模型 |
| 2 | shiwaku/jartic-traffic-signal-cycle-converter | 日本警方控制原档及加工，两者分开 |
| 3 | yasumorishima/japan-road-traffic | 日本交通归档与清洗转换 |
| 4 | Jahandad-Baloch/TorontoSUMONetworks | Toronto市级原件与建网 |
| 5 | schoolofcities/king-street-toronto | Toronto转向调查与TIFF联结 |
| 6 | sysu-mqz/Hierarchical_traffic_control_platform | Xuancheng重建需求与CityFlow |
| 7 | iarai/NeurIPS2022-traffic4cast | London计数／速度及图资产 |
| 8 | adus/portal-documentation | Portland文档；原数据在PSU |
| 9 | TUM-VT/sumo_ingolstadt | Ingolstadt多日模型 |
| 10 | silaslobo/InTAS | Ingolstadt另一模型，不与9混成一个版本 |
| 11 | SathornModel/Chula-SSS | Bangkok模型 |
| 12 | EEM0N/sathorndata.github.io | Bangkok现场数据处理与发布指针 |
| 13 | Pi-Star-Lab/RESCO | Salt Lake City原计数和模型等 |
| 14 | DLR-TS/sumo-scenarios | Bologna比赛场景 |
| 15 | Lab-Work/SUMO_from_data | La Vergne长期数据与模型 |
| 16 | rfonod/geo-trax | 轨迹提取工具；Songdo原轨迹另在Zenodo |
| 17 | SOTIF-AVLab/SinD | Tianjin／Changchun轨迹专项 |
| 18 | VijiKK/DGMARL_FieldTest_Logs | Chattanooga现场软件日志 |
| 19 | michigan-traffic-lab/osaas-public | Birmingham处理数据和代码 |
| 20 | sfcta/dta | San Francisco模型工具 |
| 21 | camuslab/RealLight | Daejeon仿真候选 |
| 22 | lcodeca/LuSTScenario | Luxembourg典型日场景 |
| 23 | mosaic-addons/best-scenario | Berlin典型日场景 |
| 24 | lcodeca/MoSTScenario | Monaco模型 |
| 25 | traffic-signal-control/RL_signals | Hangzhou／Jinan信控基准入口 |

样本合并需要保留几个实际重叠关系：Nagoya两表覆盖同一事件／测点而非新增样本；Toronto160窗与官方280窗存在重叠且报告指出自行车版本差异，332行信号又被多表引用；2019计数不能直接作2024季节与日期匹配对照。London为滚动计数，SLC同早报告重复，La Vergne三路口过车量不是不重复车辆数。报告中的2023游行已由官方[更正公告](https://www.lavergnetn.gov/CivicAlerts.aspx?AID=535&ARC=898)确认取消，不能标实际供给冲击。以上关系将在服务器按原键、版本和时间核对，不在本地计算交通效应。

新PDF和ZIP原样保存于 `artifacts/local_metadata/github_city_report_20261111/`，分别968136和108478字节。旧PDF保存在 `artifacts/local_metadata/city_asset_report_20261111/`。压缩包自带SHA256表保留，本轮没有新增无用途校验值、解压交通表或执行包内内容。文件是用户提供的研究材料，不是经本项目完成验证的科学Source Data。

## 五 下一轮并行顺序和结束条件

本轮是资产评判，不派发科学计算。下一轮保持最多四个开发片段的范围，将原四城顺序调整如下；未启动旧配额不累计为新样本配额。元数据核查不占交通片段，但必须只解决具体缺口。

1. **Portland事件联结**：以已曝光885204为固定开发案例，核原汇总行、历史道路方向、4076/4113配时及短窗实际相位，先定位四组检测器。产出该事件可支持的端点与信息字段。没有独立传播端点时结束其Q1主验证用途，不换更拥堵案例救结果。
2. **Nagoya有向链重建**：先核报告196→205→285链的Type B/C版本、movement、split分解依据和同期流量；整套事件／对照作为一个联结样例。若没有可靠地理映射或目标规制，保留为设置／计数研究，不扩到64口全网。
3. **Toronto方向后果**：固定报告2024-06-20 Queen施工五口开发片段，核PX/TCS、state字段、时区、版本差异及调查覆盖。TIFF留作另一事件类元数据，不与2024拼接。产出方向和模式可观察范围，而不是先计算控制收益。
4. **独立端点路线**：先核Bangkok 2014共同人工窗口与Songdo事故分卷的元数据；只在其中一个具备同窗原件及明确用途后，使用第四个片段。Bangkok若无供给事件，仅作端点／观测方法开发；Songdo若不能定位，不自动下载80卷。二者不同时增加为第五个片段。

Darmstadt、Melbourne、Salt Lake City继续做各自已明确的原图／操作表／事件供给性质元数据准备，作为主事件联结或外部检验候选；其下一交通片段须在上述范围结束后另明确，不同时铺开所有城市。London、La Vergne与Xuancheng保留专项队列，先不整城仿真。公开原件足够时直接使用，不默认联系机构；必须补受限资料才将该用途缺口交给用户判断。

片段前固定必要成员、窗口、来源版本、一次性取数／计算预算、服务器输入输出和小回传上限。有网取数与分析在GPU1/GPU2/311linux，经Scheduleurm执行；离线节点只有实际需要批量独立母事件时才准备环境和依赖。以完整母事件配对派发，不拆耦合路口充样本；服务器先核身份、方向、时钟、角色、缺片／重复与真实退出再合并，小回传摘要。

E0完成后才定E1总体及独立端点，继而并行E2机制／E3信息，具备合法动作与完整需求范围后做E4，最后E5独立迁移。没有独立端点的城市只报告其可支持的响应，不补造队尾；没有实际到达时钟只作事后或明示理想信息；没有现场控制结果只作经独立验证模型的反事实。可迁移性应由固定机制在未参与开发的事件／走廊／城市上成立及失效边界来证明，不由城市名单长度来证明。

## 六 当前完成度与论文使用

已完成本次来源评判、资产分工和公开入口更新。尚未完成任一新真实城市的完整事件证据链，E0仍未闭合，E1–E5未运行；当前没有这轮在等结果的科学作业。此前具体事件／对照的交通响应已在两份报告展示，按开发曝光保存，不能称独立留出。未来未见事件可在元数据与角色固定后纳入；已见事件不因换模型、城市表或文件名恢复独立性。

论文最终可以使用多城市的不同证据层，但至少一条可追溯事件链须连接所声称的三问，不能把A城供给事件、B城队列、C城信号拼成一次实证闭环。纯需求事件用于竞争解释，不悄悄改供给主线。旧人工网络实验不进入新主文、SI和Source Data，旧结果与反例原样留历史。公开模型、程序成功及数据条目多都不是Nature子刊贡献；决定性贡献仍是经真实独立证据支持的机制、信息增量与有实质尺度的合法干预规则。
