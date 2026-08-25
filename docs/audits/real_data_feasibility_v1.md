# 现实数据可行性审计 v1

日期：2026-08-25
状态：`PUBLIC_METADATA_SCREEN / NO_DATA_IMPORTED / NO_CITY_ROLE_ASSIGNED`

## 结论

公开数据足以启动物理验证、观测算子开发和多城市背景稳健性研究，但目前没有证据表明任一公开源单独拥有旗舰研究所需的“局部供给损失—路网状态—信号/控制—信息可用时钟—独立级联端点—恢复/干预”完整链条。因此，v2.2 的现实路线仍然**有条件可行**，不能把“公开数据很多”误写成 G1 已通过。

最值得优先做小样本、零结果导向 schema probe 的组合是：

1. USDOT Connected Vehicle Pilots 的 NYC/Tampa `BSM + TIM + SPaT + EVENT` 消息族；
2. NYC DOT link speed/travel-time 与 NYPD crash 候选事件的时空联结；
3. UTD19 的 40 城市探测器数据作为背景交通域、描述性广度和负对照资源；
4. NGSIM Peachtree 与 I-24 MOTION 只作节点、激波、观测算子和参考物理验证。

## 数据源—主张适配

| 数据源 | 可支持 | 当前不能支持 | 暂定角色 |
|---|---|---|---|
| UTD19 | 40 城市流量/占有率或速度背景域、异质性与描述性广度 | 独立事故真值、SPaT、恢复、在线可用时钟、干预 | breadth/background |
| USDOT CV Pilots | NYC/Tampa 的 BSM、TIM、SPaT、EVENT 消息族具有链式联结潜力 | 事件是否等于真实容量损失、完整覆盖、独立端点和审稿访问尚未验证 | 最高优先级可行性审计 |
| NYC DOT speeds + NYPD crashes | 大规模 link speed/travel-time 与独立时空事件候选 | 车道封闭强度、清障恢复、报告延迟、完整 SPaT | discovery 候选，不是事件真值 |
| NGSIM Peachtree | 城市干道车辆轨迹和观测信号变化 | 长时窗事件/恢复、多城市、前瞻流 | development only |
| pNEUMA Athens | 约 50 万条多模式轨迹、稠密城市路网和 100+ 路口 | 无独立供给损失标签；官方说明不提供信号方案且需推断；许可页面文字需复核 | development/physics only |
| I-24 MOTION | 高分辨率激波/轨迹物理 | 城市信号路网和旗舰干预 | physics validation only |
| Caltrans PeMS | 长期探测器、事故、车道封闭和路网档案 | 高速公路而非信号城市路网；延迟、标签和许可需核验 | freeway OOD/secondary only |

## 关键科学风险

- **标签错置**：crash、TIM 或 311 记录不等同于可量化道路供给损失；必须核验 lane blockage、onset、clearance 与 recovery。
- **时间泄漏**：`event_time`、`data_time`、`received_at`、`available_at` 不可混用；没有 issue-time 字段时需保守重建并做延迟敏感性。
- **选择偏倚**：只保留“传感器完整且出现明显拥堵”的事故会人为放大效果；所有合格事件先入采样框，信息不足标为 unknown。
- **城市伪重复**：同一运营系统或同一消息规范下的两个站点不自动等于两个独立城市机制复现。
- **授权误判**：公开 API 不自动允许再分发、锁定测试访问或审稿共享；逐资源冻结许可和访问快照。
- **尺度不匹配**：UTD19 的 3–5 分钟聚合适合宏观态势，但可能无法辨识短时 onset、节点活动集与 SPaT 响应。

## Gate 决定

- `G1 = NOT_ASSESSED`：尚无城市承诺、许可快照、最小 schema probe 或审稿访问决定。
- `G2 = NOT_ASSESSED`：尚无独立端点标注样本和裁决者一致性结果。
- 允许：公开 metadata 登记、零结果导向 API/schema probe、合作需求包准备。
- 禁止：下载结果后再指定城市角色、根据效果选择事件、把公开数据覆盖数当成有效样本量。

机器可读登记见 `data/registry/public_data_feasibility.yaml`。

## 官方来源

- UTD19 repository and terms: <https://www.research-collection.ethz.ch/handle/20.500.11850/437802>
- UTD19 project description: <https://utd19.ethz.ch/>
- USDOT Connected Vehicle Pilot Open Data: <https://data.transportation.gov/stories/s/Connected-Vehicle-Pilot-CVP-Open-Data/hr8h-ufhq/>
- NYC DOT Traffic Speeds: <https://data.cityofnewyork.us/Transportation/DOT-Traffic-Speeds/i4gi-tjb9>
- NYC Motor Vehicle Collisions: <https://data.cityofnewyork.us/Public-Safety/Motor-Vehicle-Collisions-Crashes/h9gi-nx95>
- pNEUMA open-traffic: <https://open-traffic.epfl.ch/>
- I-24 MOTION: <https://github.com/I24-MOTION/I24-MOTION>
- Caltrans PeMS: <https://dot.ca.gov/programs/traffic-operations/mpr/pems-source>
