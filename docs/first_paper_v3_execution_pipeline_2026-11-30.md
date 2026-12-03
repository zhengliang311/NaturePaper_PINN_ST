# `NaturePaper_PINN_ST` 首篇论文可执行管线与阶段门禁（v3.0，2026-11-30 批准）

> **配套研究方案**：[`docs/first_paper_v3_research_plan_2026-11-30.md`](first_paper_v3_research_plan_2026-11-30.md)  
> **核心工程升级**：将 **Stage S0 纯数据下载/入库 I/O** 与 **Stage S1–S5 科学评估运行** 严格解耦；所有服务器计算统一通过 `scheduleurm` 提交与派发（排除 `cpu1`/`cpu2`，不干扰其他项目运行中任务，本地仅小量回传日志与紧凑摘要）。

---

## 一、工程与科学双轨治理规则

| 维度 | Stage S0（纯数据入库与结构对齐 I/O） | Stage S1–S5（科学评估、校准与反事实批算） |
|---|---|---|
| **网络与续传** | 允许 HTTP 206 Range 按成员偏移提取、分块断点续传、网络抖动退避重试、ZIP CRC32 / 行列完整性校验 | 零外网依赖（仅读服务器本地已入库、只读冻结的 Parquet/CSV/路网资产） |
| **重试与复现** | I/O 失败可从断点续拉，保留完整抓取回执（URL、状态码、字节数、CRC/行数） | `max_auto_retry=0`；写一次独立运行目录；严格记录源码提交、随机种子、真实退出码 |
| **算力分配** | 有网节点 `gpu2`（优先）/ `311linux` / `gpu1`，低核数（1–2 CPU、`vram_mb=0`） | 批算优先 `node001–007`（或 `gpu2` 空闲 CPU）；核内单线程 BLAS/OpenMP；按完整独立母事件分片 |
| **数据隔离** | 先建目录与统计覆盖，**严禁在切分锁定前查看 `LOCKED_TEST` 交通结局** | 按日期区间/走廊/外部城市冻结 `DEV` vs. `LOCKED_TEST`；锁定集仅一次性解锁 |
| **本地回传** | 仅回传 `< 64 KiB`–`256 KiB` JSON 摘要与诊断日志；原始大包留在 `/home/erzhu419/NaturePaper_PINN_ST_runs/v3_stage_s0/` | 仅回传紧凑科学指标表、配对统计与图件 Source Data；关闭自动结果目录同步 |

---

## 二、分阶段执行与硬性检验门禁（Stage S0 → S6）

### Stage S0：零邮件三层数据入库、时空对齐与建档（当前启动）
- **Wave 1（立即执行于 `gpu2`，3 个并行 1-CPU 任务，总占用 ≤ 3 空闲核）**：
  1. `v3_s0_tier2_udot_bangkok_traffident`（`scripts/remote/v3_s0/s0_ingest_udot_bangkok_traffident.py`）：
     - 下载并解析 **UDOT 0.1 s ATSPM (`Zenodo 8229485`)** 全部公开文件，清点走廊（`300W`/`700E`）、日期范围、事件码与列结构；
     - 下载 **Bangkok Sathorn (`Figshare 14643411`)** 三份 RAR（99.8 KB）并检查解压工具及表头/共同窗；
     - 抓取 `XAITraffic/XTraffic-dataset` 仓库元数据与 README，锁定 `TraffiDent` 公开下载链接供 Wave 2。
  2. `v3_s0_tier1_austin_madrid`（`scripts/remote/v3_s0/s0_ingest_austin_madrid.py`）：
     - 查询并拉取 **Austin (`data.austintexas.gov`)** `dx9v-zd7x`、`sh59-i6y9`、`i626-g7ub`、`v7zg-5jg9`、`p53x-x73x`、`qpuw-8eeb` 元数据、日期重叠窗、核心清册及近期对齐样本，计算事故—传感器空间邻近统计；
     - 检索并拉取 **Madrid (`datos.madrid.es`)** Calle 30 历史事故（`300201-0-calle30-accidentes-historico`）、测点 GIS、信号路口及 1 个完整对齐月份的 15 min 历史交通 ZIP，核验列名（`intensidad`/`ocupacion`/`vmed`）与时空重叠。
  3. `v3_s0_songdo_range6`（`scripts/remote/v3_s0/s0_songdo_range_extract_and_inspect.py`）：
     - 基于 `acquisition_feasibility_20261129.json` 已验证的 Zenodo `17924857` 三个 ZIP 尾部中央目录，用 **HTTP 206 Range 分块断点续传**仅拉取 6 个目标 CSV 的压缩正文（总计 **101,620,362 B**），逐件校验 ZIP CRC32 与解压字节数，并运行既有流式结构/时空覆盖检查，首次产出宋岛 6 成员真实读取摘要。
- **Wave 2（紧接 Wave 1 摘要回传后启动）**：
  - 批量入库 `TraffiDent`、Madrid 12–24 个月完整 15 min 交通+事故、Austin 多年度事故+转向+蓝牙对齐表、Melbourne SCATS（含 AEST/AEDT 切换日检验）与 Paris 永久线圈+施工表；
  - 依据 Wave 1 实测覆盖最终锁定 Tier 3 双城走廊（首选 `Salt Lake City 300W/700E` + `Madrid 信号干道—M-30 接入`，备选 `Austin` / `Nagoya`）；
  - 构建统一 `Event-Corridor Registry` 并冻结 `DEV / LOCKED_TEST` 切分清单。
- **Gate V0 验收标准**：
  - 服务器成功入库 $\ge 3$ 个 Tier 1 独立城市/域与 $\ge 3$ 条 Tier 2 高频信号走廊；
  - 去重后独立母事件总数 $N_{\mathrm{Tier1}} \ge 2,000$（其中信号化城市主干道 $\ge 300$ 起），含上游连续传感器链与 Grade A/B/C 标签；
  - `DEV / LOCKED_TEST` 划分与母事件合并规则冻结完成，零查看 `LOCKED_TEST` 结局。

### Stage S1：多城大样本实证图谱与“清障后回溢阴影”相图（Q1 主炮）
- 在 `DEV` 冻结与模型解耦的占有率+速度跨站点下游→上游回溢裁决规则（保留无传播/缺失固定分母）；
- 统计多城清障后继续扩散比例、滞后时长 $\Delta t_{\mathrm{shadow}}$ 与额外站点数 $\Delta K_{\mathrm{post}}$；
- 在 $(\Phi, \Theta_{\mathrm{mem}})$ 相平面上对比静态赤字判据、经验基线、信号—波动记忆连续 LTM 判据与同信息数据驱动模型，并严格分层报告突发事故 vs. 计划施工 vs. 无信号高速参照与时空置换负对照。
- **Gate V1**：跨站点回溢事件 $\ge 200$（信号化城市 $\ge 60$）；给出带 95% 簇置信区间的清障阴影发生率与波动记忆判据相对静态判据的实质改进验证。

### Stage S2：高频实测信号走廊物理校准与观测算子（Q1/Q2 微观根基，与 S1 并行）
- UDOT 0.1 s ATSPM（`300W`/`700E`）上盲测连续 LTM 信号脉冲 vs. 周期平均模型 vs. CTM；
- Bangkok Sathorn + Dongguan/Lankershim 标定单点占有率/计数到真实队尾长度的经验观测误差算子；
- 完成 Songdo `A/B/E` 6 成员真实有效窗与跨口排队微观特写裁决。
- **Gate V2**：0.1 s 走廊零质量漂移误差对比闭环 + 真实设备级观测误差经验分布 + Songdo 诚实用途裁决。

### Stage S3：实测信息盲区与“信息—行动视界反转”相图（Q2 主炮）
- 重建 `Info-0` 至 `Info-4` 严格因果信息回放（零未来字段泄漏）；
- 通过 $(L_{\mathrm{det}}, \Delta t_{\mathrm{agg}}, \tau_{\mathrm{report}})$ 物理重采样消融绘出“可提前干预级联占比”等高线相图，标注全球常规城市配置落点；
- 量化常规 5–15 min 监测网在清障前后窗口内将“已清障消散”误判为“仍在阻断”的实证风险。
- **Gate V3**：100% 因果时间戳审计通过；完整报告拒识率、覆盖率与区间宽度，明确打破平凡全存储宽度的传感门槛。

### Stage S4：双城校准干净 SUMO 数字孪生与干预边界（Q3 主炮 + Q2-Q3 闭环）
- 构建并手工清洗两座真实城市 6–10 路口信号子网（非事件基准 **0 碰撞、0 瞬移、0 无连接急停**，未拟合真实流量/速度观测 GEH < 5 占比 $\ge 85\%$ 或关键断面 MAPE $\le 15\%$）；
- 在完整尝试需求分母、零硬安全违例与固定路径(B0)/动态改道(B1/B2)下，同场对比 `Baseline-Actual`、`Strong-MP`、`Regime-A`（局部单周期微调）、`Regime-B`（波前预测上游截流防跨向锁死）与 `Oracle-Upper`；
- 将实测盲区延迟 $\tau_{\mathrm{blind}} \in \{0, 1, 3, 5, 10, 15\text{ min}\}$ 注入 `Regime-B` 闭环，绘出收益断崖坍缩曲线与横纵方向 Pareto 公平前沿。
- **Gate V4**：双城基准物理干净且实测校验通过；完整呈现 `Regime-A` 天花板 vs. `Regime-B` 网络防锁死收益、相对 `Strong-MP` 的占优/失效域以及信息延迟相变曲线。

### Stage S5：锁定测试集一次性解锁、跨城迁移与红队审计
- 冻结全部公式、阈值与策略后，一次性解锁 `LOCKED_TEST` 与外部留出城市（Melbourne / Paris），逐城分别报告（严禁混池掩盖单城失效）；
- 完成波速、清障误差、改道渗透率与算法种子敏感性审计，更新 `evidence_ledger/claim_evidence_ledger.yaml`。
- **Gate V5**：锁定集仅解锁一次；核心规律在至少两城与独立物理生成器（LTM + SUMO）方向一致；审计脚本验证零守恒漂移、零时间泄漏、零安全违例。

### Stage S6：Nature 级五图定稿、SI 证明与 100% 开放复现包
- 按五图主线撰写新首篇手稿与精炼 SI（集中设置 `Limitations & Scope`，全套数据拉取脚本与逐图 Source Data 开放可复现）。
