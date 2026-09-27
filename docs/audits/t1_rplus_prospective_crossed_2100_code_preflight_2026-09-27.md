# R+ 前瞻性交叉诊断：零交通代码预检

2026-09-27。新增独立服务器端驱动 `scripts/experiments/run_t1_rplus_prospective_crossed_2100_v01.py`；未修改正式 R+ 配置、结果或既有 RG/RW 产物，尚未执行新的 CTM/LTM 交通求解。

- 本地 7 项定向测试通过：逆 Poisson 共用均匀数、共享缺失掩码与 2100 s 可见性、QMC 轨迹复用、ES-MDA 单发报路径、加权 CRPS/左连续区间、无服务器确认时拒绝运行。
- `--preflight` 的零交通输出：坐标 `(0.34375,0.65625,0.46875)`，2100 s 单发报；方法及共同先验 LTM 请求上限 33,792，另有 CTM/LTM 真值各 2 条；2700 s 与 RW 运行数均为 0。坐标与旧库的独立判重另记于主协议档案。
- 同机制两批 4096 点 QMC 轨迹由四个真值生成器—噪声单元共享，在相同轨迹上计算 Anscombe 与 Poisson 权重。每单元 ES-MDA 仅 3 次 2100 s 更新与 512 次预测；未来交通 75 目标及三个预定时窗按未加噪真值评分。
- 服务器输出保留四条真值、八份可见观测、四批 QMC 轨迹及八份 ES-MDA 后验数组；本地复核优先读取小型日志与汇总，不批量拉取这些数组。

下一步只在服务器使用项目指定 NumPy/SciPy 与 Python 环境开展小规模运行前自检，然后按[已明确的协议](./t1_rplus_prospective_crossed_diagnostic_protocol_2026-09-27.md)执行；当前代码通过零交通测试不等于新的科学结果。

GPU2 部署记录：从已有 R+ 服务器源码暂存复制计算源码与配置到独立目录 `/home/erzhu419/NaturePaper_PINN_ST_runs/t1_rplus_crossed_f63ab99_stage/`，并覆盖本轮更新的可见观测、QMC、Poisson 重加权及新诊断脚本；未复制旧结果。指定解释器 `/home/erzhu419/NaturePaper_PINN_ST_envs/pinn_py311_torch260_cu118/bin/python` 实测 Python 3.11.15、NumPy 2.4.4、SciPy 1.17.1；该目录内 `--preflight` 再次通过。新输出目录预定为 `/home/erzhu419/NaturePaper_PINN_ST_runs/t1_rplus_crossed_f63ab99_r1/`，仅 2100 s，最大 33,792 次方法/先验 LTM 请求加四条真值轨迹。与 LuST 的不同实验即使并行在 GPU2，也不计为独立科学重复。
