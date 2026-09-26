# NDW v0.4 静态拓扑预取技术失败

GPU1 使用源提交 `c5bb2e6092ffde959411b694961f9bd45f02b778` 启动新的 2026-10-01 至 2026-10-02 六时点元数据序列。官方 VILD 6.13.A ZIP 下载中发生 `curl: (56) OpenSSL SSL_read: SSL_ERROR_SYSCALL, errno 104`。终态为 `SEQUENCE_STOPPED_STATIC_TOPOLOGY_PREFETCH_FAILURE`；六个时点均未启动，`resolved_slot_count=0`，交通流量与速度值未读取。小型日志和摘要见 `artifacts/remote_evidence/ndw_v04_c5bb2e6_gpu1_prefetch_failed/`。

这属于服务器传输失败，不是道路事件、官方拓扑或交通效应的阴性结果。保留本次输出；下一次只修复静态 ZIP 的获取与断点续传，在相同尚未到来的 UTC 时点重新启动独立序列。动态产品时间约束、事件选择与有向路径判定保持不变。
