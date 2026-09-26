# R+ 已消费 RG 后验端点回放：GPU2 启动记录

源提交 `4a4d967`；GPU2 独立源码目录 `/home/erzhu419/NaturePaper_PINN_ST_runs/t1_rplus_rg_endpoint_4a4d967_stage`，输出目录 `/home/erzhu419/NaturePaper_PINN_ST_runs/t1_rplus_rg_endpoint_4a4d967_r1`，监督 PID `4109609`。原 v0.1 依赖源码与配置相对 `d7510d8` 无差异；Python 3.11.15、NumPy 2.4.4、SciPy 1.17.1，三个 BLAS/OpenMP 线程环境变量均设为 1。

服务器零交通预检已通过：10 条 RG 参考、两个原方法、10 个 `fork` 参考进程，上限共同先验 1,024 次 LTM、方法请求 81,920 次；不运行新 CTM、RW 或同坐标真值 LTM。当前仅确认进程已启动，尚无 `run-summary.json` 或可解释的后验端点结果。后续先看小型 `run.log` 的原评分一致性和终态，再读服务器端结果；不拉取大轨迹或检查点。
