# 真实城市与事件资料核验汇合

日期：2026-11-10。承接真实城市执行管线 A/B/C，仅核目录、字典、访问与端点定义。结论是**元数据核验已汇合，成套原件及事件联结未就绪**；E0 尚未完成，E1–E5 未运行。未读取事件交通结果，未分配开发／保留城市，未取得可枚举的母事件清单；这不表示没有合格事件。

本日后续授权的公开档案／FT-AED三路工作已汇合：两座城市未找到新的可用相位—事件原件入口；FT-AED已确认可下载的按日原始事件日志并取得真实表头。仅完成访问与字段核验，未读取事件正文或交通响应，不改变上述阶段状态。以下保留初轮结论，新增结果见D。

## A Portland

[干道 API](https://data.transportation.gov/api/views/bagt-569v)与[高速 API](https://data.transportation.gov/api/views/6bhp-rgk2)可读。干道 `timestamp` 是上传时刻，`sampleperiod` 元数据含15/60秒，占有率单位0.1%；高速 `starttime` 是20秒区间起点，占有率为百分数。不能把这些字段统一成采样结束或首次可见时间。

官方[字典 Appendix A.7](https://rosap.ntl.bts.gov/view/dot/26508/dot_26508_DS1.pdf)区分实际绿／黄状态位、请求、路口及检测站映射和独立配时计划。32个信号不等于32个有观测的路口；同位置多个检测器不构成多个传播端点。事故档案名为 Freeway Incidents，尚未确认82nd Avenue直接供给受损事件；I-205事故诱发绕行不能改称干道局部供给损失。

高速 API 列出的唯一 DOC 附件为 `Portland Metadata documentation(1).doc`，asset ID `eea072f2-ea94-4a6f-8e95-3c460f62af3c`。[具体端点](https://data.transportation.gov/api/views/6bhp-rgk2/files/eea072f2-ea94-4a6f-8e95-3c460f62af3c?download=true&filename=Portland%20Metadata%20documentation%281%29.doc)本轮实际 HEAD、随后一次 GET 均为404；网页缓存的二进制类型提示不是取得原件。PSU索引中的相位／事件 ZIP 名称尚无核实可用的具体链接和体积，未重试先前超时的目录。

下一必要输入是可访问的原相位、事件及有效日期内的道路—车道—检测站映射。只有新具体入口或档案恢复证据才续查，不重复404端点。

## B Pasadena

[当前 API](https://data.transportation.gov/api/views/xig6-cb63)实际返回8,946字节元数据；`assetType=file`，blob及唯一附件均指向 Metadata.doc，标称199,680字节。附件 ID `8acb5b72-10c6-4c59-be2e-44a55fad3b1b` 的[有界 GET](https://data.transportation.gov/api/views/xig6-cb63/files/8acb5b72-10c6-4c59-be2e-44a55fad3b1b?download=true&filename=Pasadena_Test_Data_Sets_Metadata.doc)返回200及199,680字节，先前 HEAD 为404。只在内存提取可读元数据段，未作完整Word转换、未保存原件或读取交通数据。

当前目录、旧目录／搜索索引的资源类型出现 ZIP／MS Word 不一致，均指同一 `xig6-cb63` 资产。旧目录回到当前目录，没有取得新的原始包地址。ZIP标签下载入口的一次 HEAD 在重定向后读超时，未下载大包；不能据此断言整个数据集不存在或所有 GET 不可用。原 Sep20–Oct3 相位文件名仅保留为历史检索线索，**不是本轮已取得的相位覆盖**。

DOC描述历史全环境约733GB，并列出原RDE注册及不得向第三方传播的使用要求；当前 API／目录标注 CC BY-SA，部分嵌套版本亦有差异。须澄清目标原始子资产的现行保存、审稿访问及再利用条件，不能用目录标签覆盖旧条款，也不能直接断言全部原件禁止使用。本轮未注册或联系机构。

结合[字典 Appendix A.6](https://rosap.ntl.bts.gov/view/dot/26508/dot_26508_DS1.pdf)和DOC，当前用途判断如下：

| 资产组 | 已知字段性质 | 尚不能支持的推论 |
| --- | --- | --- |
| 01网络、14信号 | 当年道路属性；灯色变化、时间、SystemID及事件代码 | 未取得SystemID到有向movement的原映射、时区和完整记录，不等于合法动作合同 |
| 08施工、09事故 | Lane Closure五分钟快照、RIITS一分钟快照；位置、方向／受影响车道等字段 | 通知或计划起止不是实际失效／清障；快照数不是母事件数；首次可见时间待核 |
| 城市检测与PeMS | 城市17处主要为五分钟线圈计数；高速另有30秒／五分钟资料 | 不能把高速频率移给城市检测；文件名含Turn不证明完整实测转向；计数不等于尝试需求 |
| OD、预测流、容量／延误、检测器影响 | 含估计、模拟、融合和模型衍生量 | 不能作为候选模型的独立排队或回溢真值 |

下一必要输入是可访问的01/08/09/14原目录与字段／映射，以及城市观测的端点覆盖依据；先核文件目录，不打开评价城市交通结果。

## C 三问的最小证据连接

**传播：** 在受损道路及所声称越过的每个路口，独立资料必须能区分正常红灯停车与“有待服务车辆、实际可通行信号、下游接收受限”。输出发生／未发生／未知及起止区间；低速、五分钟流量下降或单点高占有率本身不足。持续尺度依据实际采样和开发资料确定，不事后插值得到秒级真值。

**信息：** 分开物理影响／恢复、测量区间、记录／上传、版本首次可见与交付时刻。无首次可见或延迟依据时只能作事后机制或明确假设的信息回放，不能宣称现实在线识别。

**干预：** 需movement权限、冲突与共享接收关系、最小绿／黄灯／全红／行人及回接规则，以及所有受影响方向的需求、初始排队和接收依据。灯色日志不单独给出合法动作；过车量不补足未进入需求。

联结以城市＋母事件为根，连接有效日期内的事件方向／车道、道路／movement、检测区间与信号组，保留各自时区、时间语义、来源和实测／衍生性质。不凭同日或最近坐标直接合并，不把两个城市、快照和检测器混作重复样本。

## D 后续公开档案与FT-AED有界核验

**Portland／Pasadena：** 两路各完成四条定向检索，未重复原404附件或超时目录。Portland新增命中仍是已知检测表及其索引，不是相位／事件ZIP。Pasadena未取得01/08/09/14原始子资产；[USDOT当前sandbox](https://github.com/usdot-its-jpo-data-portal/sandbox)说明的CV Pilot、WZDx目录没有给出Pasadena迁移路径。历史 `www.its-rde.net` 本次呈现与该交通档案无关的通用博客内容，不再作为当前USDOT入口使用，也不向其提交凭据。此结论仅是本次有界检索未取得原件，不断言档案不存在。

**FT-AED公开访问：** [作者仓库](https://github.com/acoursey3/freeway-anomaly-data)API返回200；其中交通CSV为134字节Git LFS指针，声明原件123,234,268字节，未下载原件。[作者Box](https://vanderbilt.box.com/s/f2hs7pvrivdzgzklui31uvutwggbuttz)及其`supplementary data`目录实际GET200，列出`event_data`约1.87MB与`rds_data`约3.56GB。只读取[event_data第一页](https://vanderbilt.box.com/s/f2hs7pvrivdzgzklui31uvutwggbuttz/folder/280424414279)的20项文件元数据；目录共五页，未将第一页当完整事件清单。未打开rds_data目录或下载交通数据。

按原主窗口首个周一选择`2023-10-02.csv`作字段核验，而非按交通效果选事件。[文件页面](https://vanderbilt.box.com/s/f2hs7pvrivdzgzklui31uvutwggbuttz/file/1622801619738)GET200、标称7,497字节并允许下载；[公开下载端点](https://vanderbilt.box.com/index.php?rm=box_download_shared_file&shared_name=f2hs7pvrivdzgzklui31uvutwggbuttz&file_id=f_1622801619738)在Range请求下返回206、text/csv、响应范围1,024字节，只提取表头后关闭，未解析事件记录或保存原始文件。实际表头为：

```text
event_update_time;milemarker;event_update_type;event_id;classification;status
```

这些字段支持下一步检查同一event_id的更新结构，但字段名本身不证明时区、首次可见时间、实际失效／清障时刻或车道限制语义。目录快照数不当作母事件数。作者LICENSE明确覆盖数据集；公开取用不要求本轮注册或联系机构，但这不补足尚缺的城市信号与动作资料。

**独立性与时钟：** [原论文](https://proceedings.neurips.cc/paper_files/paper/2024/file/1c2e08b3af7fee5cdc2755c654738c33-Paper-Datasets_and_Benchmarks_Track.pdf)、[补充材料](https://proceedings.neurips.cc/paper_files/paper/2024/file/1c2e08b3af7fee5cdc2755c654738c33-Supplemental-Datasets_and_Benchmarks_Track.pdf)与作者README联合核定：

- `crash_record`为官方报告信息；`human_label`来自专家观察同一RDS速度时空图，不是独立事故或传播裁决。README另述“expected actual crash times”文件，但其推导依据尚不明，不能直接当实际事故时刻真值。
- 速度缺失采用含自由／拥堵波传播特征的Adaptive Smoothing Method补值；流量／占有率采用局部均值。平滑插补形成的传播形态不能证明被研究的波速或传播机制。资料尚未证明预处理只用当时前缀，不能直接作因果在线输入。
- 30秒`time_unix`被称为测量时刻，尚未核定区间起止、时区与交付语义。I-24西向里程与车道方向可供联结，但论文个案中的更新／车道封闭文字不能替代整套事件字段的实际核验。

这批来源的新增价值是**可读取的真实官方事件更新记录**。尚不能据此宣布独立物理端点、现实在线信息或城市信号干预就绪。原RDS、缺失标记与补值前记录的可得性仍待核定；原始事件日志与原始雷达记录不是同一资产。

后继最小工作仅是服务器端一个小型事件日志的版本／时间／定位结构核验，以及不读交通效果的RDS资产说明核验；须先固定用途、读取范围与退出条件，不启动传播或控制实验。若仍没有可独立判读的物理端点，则保留其事故报告／交通响应备选用途，不通过追加样例或改用人工标签补过。两城市本轮搜索结束，只有新的具体入口或权限依据才续查。

## E 单份事件日志结构核验

用户“下一项”承接D节后继，固定源码`26d2f826d610f0afcc4a3e70d319d00a1a3fd60a`，仅新增`inspect_ftaed_event_log.py`。按已见元数据选择原主窗口首个周一`2023-10-02.csv`，不是按交通效果选例；本文件归技术开发，不作独立评价事件。只读其事件更新、ID、位置、分类及状态结构，不下载雷达或读取交通响应。四项人工CSV结构检查通过；独立代码核对指出的响应截断风险已用同次响应声明长度及既知7497字节核对处理，无额外请求或哈希。

Scheduleurm任务`t30914`限定GPU2、CPU23单线程、Python3.11标准库、50秒/512MiB、单次下载且正文至多32768字节、自动重试0。源码从固定提交提取，不带入其他未提交改动。服务器新目录为`/home/erzhu419/NaturePaper_PINN_ST_runs/ftaed_metadata_26d2f82_r1`；目录已存在则停止，不覆盖。取数前检查解释器及CPU亲和；这不是物理实验，不借用旧物理准入结论。原CSV若取得只留服务器；未启用结果目录自动同步。

**实际结果：取数失败，结构尚未读取。** 2026-11-10T08:49:09.781440Z至08:49:30.672384Z，实际进程退出1，日志包含`FTAED_PROCESS_EXIT=1`；解释器3.11.15、前后亲和均[23]，峰值RSS25,544KiB、耗时20.890935秒。请求产生URLError，未取得HTTP正文及结构读出；摘要未保存底层连接错误原因，不断言DNS、TLS或超时中的某一原因。不是数据格式失败、无合格事件或交通科学阴性。本次不重复请求、不迁机补过，也不以本地下载替代服务器读取约定。

实际日志通过调度器只读取得，原工具响应及其中stdout摘要保存后分别为1,343和1,075字节（含结尾换行），位于`artifacts/remote_evidence/ftaed_metadata_26d2f82_r1/`。已核任务ID、源码提交、文件ID与实际退出一致；`structure-summary-from-stdout.json`明确来自stdout，不冒充另行下载的服务器原文件。取日志时调度缓存仍为running，不能据此否定已见的进程退出，也不因缓存未更新重复启动。Git固定及调度状态写入的本地沙箱限制均走正常自动审查；原失败命令未生成科学运行，不绕过限制。

并行RDS目录新核验：公开[目录](https://vanderbilt.box.com/s/f2hs7pvrivdzgzklui31uvutwggbuttz/folder/280423579054)GET200，列有`processed_data`、`smoothed_data`两个分支，说明字段为空。未打开交通文件；名称不证明processed_data未经插补，未取得缺失mask或完整时钟字典。首次TLS失败无正文，首次GET后仅为修正赋值JSON解析再GET一次，修复后停止，不继续探测交通文件。后加Box分支与原数据卡的“仅保留预处理数据”分别记录，不能互相替代证据。

## F Box重定向连接诊断

本轮“下一步”仅定位E节连接失败，不重下载文件。固定脚本`3735c085c9c26ec1a3b5fde16fa3f2fefc6f8e7e`经三项人工接口检查及独立代码核对，Scheduleurm `t30916`要求GPU2、CPU23、45秒/512MiB、最多三次HEAD、自动重试0；沿用默认代理处理和证书校验。实际2026-11-10T09:09:36.309688Z–09:09:45.193553Z，Python3.11.15、前后亲和[23]，耗时8.883900秒、峰值RSS25,628KiB、实际sentinel退出1。新目录`/home/erzhu419/NaturePaper_PINN_ST_runs/ftaed_connection_3735c08_r1`，无环境或网络配置变更。

第一跳`vanderbilt.box.com`解析出74.112.186.157及2620:117:bff0:12d::，实际连接前者，TLS1.3成功并返回301。第二跳`vanderbilt.app.box.com`解析出59.24.3.173及2001::1，连接阶段返回URLError，底层OSError errno101 `Network is unreachable`；未取得TLS成功记录或HTTP响应。解析过程有返回值，但地址正确性未核定；该错误是连接尝试最终返回值，不足以把所有地址的失败归结为IPv6，也不能确认DNS污染、证书错误或源服务宕机。未配置代理。两次HEAD尝试均未读取正文，第二次未能确认HTTP请求到达服务端；没有事件或交通分析。

任务日志及其stdout原摘要保存在`artifacts/remote_evidence/ftaed_connection_3735c08_r1/`，已核任务／提交／前序身份、两跳方法与实际退出一致；stdout文件不冒充独立拉取的服务器原件。取日志时t30916缓存仍running，以实际退出为准；原t30914现已failed/exit1。派发等待来自调度器资源探测，随后正常启动，不是Box响应等待。本次诊断结束；只有该重定向域名的可靠解析／出口恢复证据才触发单独有界取数恢复，不改系统DNS、不猜IP、不关闭证书校验，不追加空请求。结果只缩小技术阻碍的位置，E0与科学结论不变。

## 汇合决定与后继

各路分别按原来源与资产ID核对：两城元数据、FT-AED事件日志访问与端点要求没有合并成一个已存在的数据包。初轮无服务器任务；后继E节取数及F节响应头诊断均已实际退出1，未取得事件正文。没有交通实验、环境安装、待合并科学shard或可分析交通结果；历史任务未重启。当前缺口是原始档案、来源语义与已定位至重定向域名的服务器连接，不是计算规模。

下一项需要新的可用服务器取数路线证据，或新的真实城市档案及其使用条件依据；无这些输入不重复取数／目录检索。恢复时先核本次失败记录与既有文件状态，再决定单独有界恢复，不覆盖原失败。新城市原件到位后按E0先依据元数据分配角色，再在服务器读取开发城市最多三个按日期／ID取最早的技术样例。联系持有方仍需单独授权。FT-AED等备选只能补其实际支持的问题，不用高速响应替代城市信号三问。

取得有效输入后，批量处理才经Scheduleurm按完整母事件分片；先核本次依赖和环境，自动重试0，在GPU1/GPU2/311linux汇总身份、完整配对、真实退出、单位／时钟及固定分母，最后小拉摘要。当前没有科学预算或输入，不能为了占用核心派空任务。

旧人工网络实验、验证及成绩不进入新首篇主文／SI／科学Source Data；其历史文件不改动。本轮没有新交通科学结论，不更新论文结果段。
