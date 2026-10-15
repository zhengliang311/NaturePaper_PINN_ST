# 六面板供给推断数值修订已启动

固定科学源码 `c27c3cf207b0400fd14be23133616ea8423dc365`。Scheduleurm `t0189–t0200` 依次对应 P000–P011；GPU2 输出 `/home/erzhu419/NaturePaper_PINN_ST_runs/t1_lattice_c27c3cf_r1`，源码位于同前缀 `_stage/source`。每片按 issue、方案、32/64 排列，ZERO/POSITIVE 与独立读出共用 allocation，分别绑定 CPU0–11，均单线程。此批为 Q2 同信息数值充分性的一次方法修订，不读取评价标签。

96 项人工检查通过（联合运行 0.66 s）。t0180 依赖检查、t0186 Linux 部署检查实际退出均 0；四入口 help 退出均 0，原推断输入和原环境可用。部署前修复了远程父入口的同名模块导入顺序；此前 d67e576 包未执行科学工作。311linux 跳板一次握手超时后，采用已由调度器实测的 GPU2 直连完成修订源码上传，未重复科学任务。

2026-10-15 11:43:37 UTC 一次小型只读观察确认全部 12 片实际父进程在、run.log 均有 START、admitted=true、runtime_mismatch={}、dirty=false，当前源码相同。实际启动区间为 11:42:22.527967–11:42:31.217030 UTC。未见构造完成摘要、独立摘要或 host-completion；启动和环境相符不是科学验证。小记录见 `artifacts/remote_evidence/t1_lattice_c27c3cf_gpu2_r1/observed-launch.json`，它是观察摘要而非原始完成文件。

后继只在本批终止或出现新失败时收取小记录，父进程已安排自动独立核算，不另启独立脚本、不重复提交/迁机。每片科学构造/独立各 900 或 1800 s，512 MiB；其外层 2400/4200 s 只容纳两阶段及记录开销，不扩大任何科学预算。科学自动重试为零，基础设施最多初次加两次，已有输出目录不覆盖。

12 片终止后，在 GPU2 通过 scheduler 执行固定源码的 `scripts/summarize_t1_lattice_supply_smc.py`，参数 `--batch-dir` 为上述根目录、`--config configs/physics/t1_lattice_supply_smc_development_design.json --source-commit c27c3cf207b0400fd14be23133616ea8423dc365 --output-dir` 为新的外部汇总目录；30 s/512 MiB，不重新做物理或推断。读取各片实际父/子退出、完成与独立分布，保留缺片/PARTIAL及原六配对，不把缺项删成成功。输出全部42边际差异、分支证据、支持多样性、接受及成本；最终只小拉总计256 KiB以内日志/摘要，不拉完整流记录或模型。

本机 scheduler 的 wait-for-file 只检查本地文件，不能用远程完成路径伪装依赖而留下永久排队任务。因此汇总尚未提交，须观察本批终止后再提交一次。若数值仍不充分，按既定停止条件结束本次修订，判断可信推断范围，不扩粒子/种子/预算。主文/SI此时不新增方法优势或验证结果。
