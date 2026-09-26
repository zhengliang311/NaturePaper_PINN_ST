# NDW v0.4 静态拓扑续传与六时点待运行状态

GPU1 在独立目录 `/home/erzhu419/naturepaper_pinn_st/ndw_v04_2575f9e_sequence_r1` 运行源提交 `2575f9e`。针对前一次真实发生的 VILD ZIP 传输中断，本次仅在同一强 ETag、HTTP 206 和精确续传字节范围成立时接受续传；下载完成后仍由原 ZIP/DBF 解析器验证拓扑。前次失败目录保持不变。

截至 2026-09-26 18:49:23 UTC，紧凑 `run.log` 已记录 `SEQUENCE_STARTED`；这说明本次静态拓扑预取和解析已通过。`run-summary.json` 为 `RUNNING`、`resolved_slot_count=0`、`traffic_values_read=false`，预定 2026-10-01 至 2026-10-02 的六时点尚未开始。当前证据仅支持“已待运行”，不支持任何有向路径或交通效应结论。小型日志与摘要保存于 `artifacts/remote_evidence/ndw_v04_2575f9e_gpu1_armed/`。
