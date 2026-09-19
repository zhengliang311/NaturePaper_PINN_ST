# NDW 旧版测点方向映射探针

状态：`DESIGN_FROZEN / NOT_YET_RUN`。

## 问题与来源

上一轮当前快照已固定事件并保留方向联结阴性；最近三个测点只有不透明设备名，不能据此推断
车行方向。本探针只回答：NDW 官方旧版测点表能否以完全相同的测点 ID，为这三个已保留站点
提供结构化道路引用和基数车行方向。

[NDW 开放数据门户](https://opendata.ndw.nu/)将 `measurement_current.xml.gz` 列为匿名公开的
测点表，并公告该 DATEX II v2.3 产品将在 2027-02-09 停止，由 v3 产品替代。官方
[测点表说明](https://docs.ndw.nu/producten/meetlocatietabel/)把测点配置和位置引用列为产品内容；
[字段说明](https://docs.ndw.nu/handleidingen/DEXTER/intensiteiten-en-snelheden/)把
`measurementSide` 定义为测量所在道路侧的行驶方向，同时列出 VILD 道路号、位置码和 OpenLR
字段。测点名称是自由文本，不作为位置或方向来源；OpenLR 单个方位角也不单独构成道路身份。

## 固定合同

- 只在 Linux 服务器下载一次官方 `measurement_current.xml.gz`；压缩体不得超过 15 MB，TLS
  验证保持开启，源文件及响应头只存在于临时目录。
- 目标固定为上一正式摘要中距事件最近的三个 exact ID、v3 版本和坐标；禁止扩大目标、解码
  `hrl/hrr`、用名称中的文字猜方向或读取任何速度、流量和事件效果。旧版与新版 version 值
  只记录而不比较；身份只由 exact ID 与规范显示坐标共同验证。
- 源产品必须具有 NDW 当前实际使用的 SOAP Envelope，并明确报告 DATEX II v2 namespace、
  `modelBaseVersion=2` 和 `MeasurementSiteTablePublication`；重定向到其他 schema 是技术失败。只流式解析旧版
  `measurementSiteRecord`。每个目标 ID 必须唯一命中；结构化方向只能来自
  `measurementSide`。八个基数/斜向枚举映射到角度；`clockwise/anticlockwise` 只记录而不
  解析成绝对方向。
- exact-ID 记录的 `locationForDisplay` 还须在 50 m 内复现当前坐标，并至少提供
  `roadNumber` 或 VILD `specificLocation`；不同坐标容器绝不交叉配对。至少两个固定目标同时满足这些条件，才判定官方映射
  schema 可用。零/不足命中、重复记录、无可用结构化方向、无道路引用或坐标不一致分别保留为
  阴性；下载或解析错误是技术失败。
- 只保留 `run.log` 与 `run-summary.json`。本地只运行解析、判定和文件保留合同测试，不获取
  官方数据。

## 解释边界与后续决定

三个目标来自已经完成的快照，因而即使本探针成功，也只证明该官方元数据映射对这些固定 ID
可用，不能事后把原快照改判为有向走廊联结。成功后必须在新快照前另行固定完整候选站点映射
和联结规则；失败则不再用历史交通序列绕过同一身份障碍，NDW 现实路线保持暂停，并转入 T1
稀疏异步观测的集合可辨识性开发。本探针不建立同一道路上下游、事件影响、传播、恢复、城市
交通信控系统韧性或 PINN 性能，也不改变项目的 `DRAFT / P0` 状态。

当前软件检查为 `8 passed`；尚未进行正式服务器下载或科学判定。

## 技术尝试记录

提交 `93a7b4673f466b34047cca8a8f9712a4bac3f39c` 的第一次服务器尝试下载了 9,810,861 bytes
官方压缩文件，随后在读取任何目标记录前因冻结代码错误地要求 `d2LogicalModel` 为最外层元素而
技术失败。小流式头部诊断确认官方产品实际由 SOAP Envelope 包裹，其中仍唯一包含预期的
DATEX II v2 `d2LogicalModel`。修复只允许这个实际包裹结构，不改变目标 ID、方向枚举、道路引用、
坐标容限或判定规则；第一次尝试不是科学阴性，原始文件已随临时目录清除。
