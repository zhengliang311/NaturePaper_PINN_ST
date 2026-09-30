# USDOT 真实事件窄字段访问核验（2026-10-01）

核验日期：2026-10-01；对象限于 USDOT 官方目录、官方字段字典与公开样例。
行为边界：未注册、未联系机构、未下载原始数据、未运行交通实验。

## 结论

存在可匿名浏览的公开样例与字段说明，但本次核验的资料未提供把单一非计划母事件、同日两处有向上游执行相位和独立高频队列/占有率闭合到同一时空主键的完整路径；这些候选尚不能进入真实事件验证。这不是对所有潜在公开资料的穷尽判断。

## 字段与访问边界

- [THEA SPaT](https://catalog.data.gov/dataset/tampa-cv-pilot-signal-phasing-and-timing-spat-sample)、[TIM](https://catalog.data.gov/dataset/tampa-cv-pilot-traveler-information-message-tim-sample) 与 [BSM](https://catalog.data.gov/dataset/tampa-cv-pilot-basic-safety-message-bsm-sample) 的公开对象均明确标为 sample，完整原始集由当前目录导向 Data Request Form。
- 旧版 [USDOT ITS Data Sandbox 文档](https://github.com/usdot-its-jpo-data-portal/sandbox) 仍称完整数据位于 public S3；本次其 Web 入口返回 403，且 CLI 说明要求 AWS 账户与访问密钥。该口径差异尚未由官方统一说明，不能据此认定完整集可在本研究约束下匿名读取。
- [THEA 官方字典](https://github.com/usdot-its-jpo-data-portal/sandbox/tree/master/doc/thea) 和新发布的 [Utah SPaT](https://catalog.data.gov/dataset/traffic-signal-change-and-clearance-interval-pooled-fund-study-utah-spat-data) 可支持执行相位/信号状态的方法验证，但不提供合格的非计划事件版本链与现实端点，不能闭合真实事件证据链。
- `metadata.recordGeneratedAt` 仅表示记录创建、签名或接收的近似 UTC 时刻，不能替代逐版本首次公开可见时间 `available_at`；TIM 的 `startTime`/`duratonTime` 是消息或警告的起始与有效期，不能替代实测物理封闭开始和清障/恢复时刻。
- [Utah BSM](https://catalog.data.gov/dataset/traffic-signal-change-and-clearance-interval-pooled-fund-study-utah-bsm-trajectories-sampl) 与 THEA BSM 是装备车辆的轨迹、速度和加速度观测；它们不是独立路侧检测器的队列长度或占有率，不得作为该现实端点的替代量。[配套碰撞数据](https://catalog.data.gov/dataset/traffic-signal-change-and-clearance-interval-pooled-fund-study-intersection-summary-and-cr) 也是建模汇总表，不是逐版本运营事件记录。

## 外部缺口与下一步

若继续使用这些候选开展真实事件验证，需取得：稳定 `event_id/version_id`、每版 `available_at`、方向/车道及实测封闭与恢复时刻；两处预映射有向上游站的同日控制器执行日志（相位起止、黄灯/全红、时区与缺失）；同向独立检测器的高频队列或占有率及位置、质量和缺失说明；以及允许研究使用、保存与审稿复核的许可或合同凭证。资料到位后先核同日有向映射和时间一致性，不能由模型补造缺失端点。
