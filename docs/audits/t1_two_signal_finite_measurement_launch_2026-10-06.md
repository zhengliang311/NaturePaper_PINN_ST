# 两信号有限概率测量部署

固定 `a13bcd8ada0605f659b4fc8821193fa1962fe7cd`；59,272 byte 增量包部署到 GPU2 `/home/erzhu419/NaturePaper_PINN_ST_runs/t1_measurement_a13bcd8_stage/source`，源基座 301d233。源码切换与干净状态实际确认；原 e743580 完成记录实际可读。新输出 `/home/erzhu419/NaturePaper_PINN_ST_runs/t1_measurement_a13bcd8_r1` 于 2026-10-06T10:01:02.032014Z 由包装父 PID 1697525 启动。CPU23/单线程命令交由本次父入口先准入，再构造和独立核算。

启动观察本身为 LAUNCHED_NOT_VERIFIED，不等于实际完成或三分量测量有效。本次仅七新连续供给候选与旧 fine CTM 观测读出，不重新运行原候选或 CTM；实际父/子退出、当前环境和独立小摘要到达后才形成结果。没有 SSH 失败或重试，未访问 NDW。

原启动实际在 preflight 前因同名入口导入失败，详见同日 import_failure 记录；原 stage 保留。最小修复固定 `ae2f8a8d3e1690078a2f6347b4d2a68a5c1abdd8`，仅 2,971 byte 增量包部署到新 stage。实际 Linux `--help` 退出 0、无交通执行；修复后包装父 PID 1699867 于 2026-10-06T10:08:21.311722Z 启动，新输出为 GPU2 `/home/erzhu419/NaturePaper_PINN_ST_runs/t1_measurement_ae2f8a8_r1`。科学输入、观测、候选、预算及判据不变；此时仍仅 LAUNCHED_NOT_VERIFIED。
