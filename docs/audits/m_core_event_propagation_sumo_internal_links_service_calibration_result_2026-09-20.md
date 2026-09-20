# 启用内部连接后的饱和服务标定结果

## 执行

提交 `467a670` 在 GPU2 完成一次预定执行，共运行 21 个绿时点；每点 6,550 个
SUMO 步，合计 `21 x 6,550 = 137,550` 步。数值环境为 Linux、Python 3.11.15
与 SUMO/netconvert 1.25.0；GPU2 与该软件栈只是数值执行环境，不是统计重复。实际记录
4,435,582 次活跃车辆状态观测，墙钟时间 804.17 s。

## 结果

状态为 `INTERNAL_LINKS_SERVICE_CALIBRATION_CHARACTERIZED`。从 `g=0.2` 到
`4.2 s` 的饱和 PRIMARY 服务台阶依次为
`0.075, 0.2, 0.5, 0.5, 1.0 x 14, 1.5, 2.0, 2.0 veh/cycle`；
`g=0` 的 `0 veh/cycle` 是未运行 SUMO 的解析锚点。实测台阶非递减，并为两个预定
目标形成严格包络：

- `phi=0.5`、目标 `0.625 veh/cycle`：`g=0.8 s` 的 `0.5` 为 LOWER，
  `g=1.0 s` 的 `1.0` 为 UPPER；
- `phi=0.0`、目标 `1.25 veh/cycle`：`g=3.6 s` 的 `1.0` 为 LOWER，
  `g=3.8 s` 的 `1.5` 为 UPPER。

道路交通 warning/error/fatal、碰撞、teleport、车辆账本残差和信号回读不符均为零；
137,550 次信号命令均有对应回读。所有 2,520 个周期起点均保持饱和供给，内部车道
的 2,493 次服务进入与 2,493 次完成严格闭合，没有未测量进入、未配对完成或尾段待完成记录。

## 解释边界与下一步

结果只表征默认内部连接条件下、独立全 PRIMARY 饱和流的确定性服务台阶。它授权下一阶段
事前设计“内部连接条件下无事件工况”，但尚未执行该阶段，也不授权事件效应、控制收益、
交通信控系统韧性、PINN 性能或 Nature 投稿成熟度结论。

两个目标都没有被网格点直接命中，不能线性插值成“精确标定”。特别是 `1.0 veh/cycle`
在 `g=1.0--3.6 s` 形成长平台，说明该设置下的绿时—服务关系是量化台阶，而不是连续线性映射。
下游必须保留各目标的 LOWER/UPPER 两个边界工况开展敏感性分析，不能从单一绿时推断唯一容量，
也不能依据本次结果事后扩展标定网格。

## 紧凑证据

- `artifacts/remote_evidence/sumo_internal_links_service_467a670_gpu2_r1/run.log`
- `artifacts/remote_evidence/sumo_internal_links_service_467a670_gpu2_r1/run-summary.json`
- `artifacts/remote_evidence/sumo_internal_links_service_467a670_gpu2_r1/traffic-errors.log`
