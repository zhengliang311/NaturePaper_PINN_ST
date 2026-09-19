# NDW 当前事件—结构化道路方向测点对可联结性探针

状态：`DESIGN_IMPLEMENTED / LOCAL_CONTRACT_TESTS_PASSED / SERVER_RUN_NOT_STARTED`。

## 科学问题

本探针检验一个有限问题：在不读取事件空间覆盖和交通测量值之前，先把当前 v3 测点配置中的
全部 60 s 任意车辆流量—速度候选站点，与 NDW 官方旧版测点表作 exact-ID 交叉映射；随后能否
把一条按事件字段结果中立选择的当前突发事件报告，与两个共享同一结构化道路引用和行驶方向的
当前测点联结。

上一轮三个固定 ID 的旧版元数据探针已确认，exact ID、`locationForDisplay`、
`measurementSide` 和 `specificLocation` 在实际产品中可用。该结果只支持设计新快照，不能回溯
改变已完成快照的方向联结阴性。

## 冻结执行顺序

1. 下载并解析当前 v3 测点配置，建立全部具有坐标及 60 s `anyVehicle` 流量、速度索引的唯一
   ID 候选集合。
2. 下载旧版测点表，对上述全部 ID 作 exact-ID 映射并冻结可用集合。每个可用映射须唯一命中，
   具有唯一 `locationForDisplay` 坐标、唯一受支持 `measurementSide`、唯一
   `specificLocation`，坐标差不超过 50 m，且旧版记录时间不晚于当前配置产品。
3. 只有可用映射不少于两个时才下载当前测量产品。第一遍只读产品时间和站点源时间；全国源
   时间跨度不得超过 60 s。
4. 当前事件产品最后下载。事件发布时间须覆盖最晚测量时间且滞后不超过 300 s；事件选择沿用
   已冻结的类型、确定性、安全相关、三小时窗口、时间覆盖和排序规则。
5. 在不读取交通值的条件下选定一次站点对，随后第二遍只读取该站点对的配置索引对应值。数值
   无效、版本不一致或两站不同窗时不得更换站点对。

原始压缩产品只存在服务器临时目录。运行目录只允许保留 `run.log` 和
`run-summary.json`；紧凑摘要只记录覆盖计数、入选事件和入选站点对，不输出全量交叉映射。

## 当前产品 schema 合同

服务器只读结构预检确认，三个当前产品均以 DATEX II v3 `messageContainer` 为根，根和唯一直接
`payload` 的 `modelBaseVersion` 均为 `3`。在任何业务记录解析前，软件分别要求以下解析后的
QName：

- 测点配置：`{http://datex2.eu/schema/3/roadTrafficData}MeasurementSiteTablePublication`；
- 当前测量：`{http://datex2.eu/schema/3/roadTrafficData}MeasuredDataPublication`；
- 当前事件：`{http://datex2.eu/schema/3/situation}SituationPublication`。

根 QName 固定为 `{http://datex2.eu/schema/3/messageContainer}messageContainer`，唯一直接 payload
QName 固定为 `{http://datex2.eu/schema/3/messageContainer}payload`。根、直接 payload、任一级
版本或解析后的 `xsi:type` 不符均为技术失败，不进入科学阴性判定。摘要只记录上述五项紧凑
schema 元数据。旧版方向表继续使用已经验证的 SOAP/DATEX II v2 合同。

## 道路方向与站点对

道路方向键严格定义为原始结构化字段元组：

```text
(specificLocation, measurementSide)
```

站名、设备 ID 中的 `hrl/hrr` 和 `roadNumber` 均不参与连接，也不作为失败后的后备字段。
事件与测点方向的圆周角差固定为不超过 45°，空间半径固定为 3 km。只在完全相同的道路方向键
内生成两个不同 ID 的无序站点对，依次按两站中较大的事件距离、两站事件距离之和、较小 ID、
较大 ID 升序选择一次。

`measurementSide` 只给出行驶方向，`specificLocation` 只给出共同结构化道路引用；两者没有
沿道路里程或拓扑顺序。因此本探针不定义上下游，也不使用经纬度投影制造上下游标签。

## 时间与判定边界

当前配置产品必须不晚于测量产品发布时间，且到测量源时间窗的距离不超过 300 s；测量产品
发布时间相对最晚源时间的滞后不超过 300 s。旧版产品与其映射记录不得晚于当前配置产品。
旧版元数据是静态配置，不设置缺乏官方依据的任意最大日龄；其日龄明确记录，解释依赖 exact ID
与当前坐标复核，而不把它称为同时期独立观测。

成功状态 `CURRENT_SNAPSHOT_STRUCTURED_DIRECTED_ROAD_PAIR_LINKABLE` 最多表示：一条当前事件报告
附近存在两个共享一个官方结构化道路方向键的当前测点，并且两站在同一当前产品窗口内具有有效
的 60 s 流量和速度值。它不建立事件与道路的精确身份对应、上下游、事件真实性、容量损失、
事前基线、因果效应、交通状态传播、物理恢复、城市交通信控系统韧性或 PINN 性能。

下载/解析错误与跨产品时间不一致属于技术失败。无合格事件、固定事件附近无映射站点对、无方向
相容站点对、无共享道路方向键、站点对不同窗或没有共同有效值，均保留为预先定义的科学阴性。

## 软件验证范围

聚焦测试检查：全体当前候选均进入 legacy 交叉映射；动态产品只能在映射冻结后获取且事件最后
获取；道路方向键必须完全相等；45° 边界包含；配对排序固定；首选站点对数值失败后不替换；
时间失败与科学阴性分离；运行目录只保留日志和紧凑摘要。测试不访问 NDW，不构成交通科学结果。

本地聚焦合同测试结果：`22 passed in 0.39 s`。测试覆盖 0°/360° 圆周角差、负事件发布时间
滞后失败、在允许访问任一动态产品前遍历并冻结全部当前候选，以及三个当前产品各自的错误根、
根版本、payload 版本和 `xsi:type` 拒绝；另验证直接 payload 必须唯一。尚未运行正式服务器
快照，因此当前结论仅为软件合同验证。
