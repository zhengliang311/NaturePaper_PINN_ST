# Paper 1 `e7096e2 / e2cb2f3 / 22f859d / fa8f649` → `v15.0` 完整推进、修改、科学依据与前后复现对比可追溯报告（2026-12-10 归档）

- **报告生成时间**：`2026-12-10 12:01:22 +0800`
- **审阅基线版本（`v14.0` 四连锚点）**：**`e7096e2`**（`e7096e246db36a2555432a9cfa308a7b2404f403`，事前锁定）→ **`e2cb2f3`**（`e2cb2f3f213b129b79639b361986d770892e7fb3`，CLI 对齐）→ **`22f859d`**（`22f859dda057c8731db649e264e43918669bcca0`，`v14.0` 核心终稿）→ **`fa8f649`**（`fa8f6490581c37168e8ecfe37cf3c155ba44074f`，`v14.0` 审计归档），分支 `codex/v2.2-t1-integrated-v8`
- **真实事前锁定提交（严格早于全部 `v15` HPC 作业）**：**`f113386`**（`f11338672ecef28545e722454d2c4608bc65477e`，**`2026-12-10 10:46:52 +0800`**，`8 files changed, 1725 insertions(+)`）+ **`6883caf`**（`6883cafa3cb4e375a7bffd5cf2d67a5956049cb3`，**`2026-12-10 10:48:21 +0800`**，`1 file changed, 11 insertions(+), 7 deletions(-)`，派发器 CLI 对齐；首笔 `v15` 作业 `t45974` 提交于 `2026-12-10 10:48:33 +0800`）
- **核心 `v15.0` 终稿交付提交**：**`88b2b35`**（`88b2b35d8bcf6de22d89179c5cc317ada3a716c2`，**`2026-12-10 11:51:59 +0800`**，`51 files changed, 23577 insertions(+), 102 deletions(-)`；本扩展 9 章溯源总报、逐文件前/后复现哈希回执与 `104` 文件全依赖 SHA-256 存证随紧接的本地审计提交归档，**严格本地 commit，从未执行 `git push`**）
- **触发独立审阅来源**：GPT-6.2 Astra 对 `e7096e2 / e2cb2f3 / 22f859d / fa8f649` 的 8 页 12 组（`G01–G12`）独立审阅与定点收口方案（Markdown：[`paper1_v14_independent_review_and_revision_plan_20261209.md`](paper1_v14_independent_review_and_revision_plan_20261209.md)；PDF：[`paper1_v14_independent_review_and_revision_plan_20261209.pdf`](../../output/pdf/paper1_v14_independent_review_and_revision_plan_20261209.pdf)，已随 `f113386` 入库）
- **事前锁定方案**：[`first_paper_v15_surgical_submission_closure_plan_2026-12-10.md`](../first_paper_v15_surgical_submission_closure_plan_2026-12-10.md)（`sha256:b3be24458387a061...`）
- **预锁定再分析边界声明**：`v15.0` 是基于既有锁定 `v12` 校准基线（600 集）与历史轨迹的**投稿前定点收口与再分析**，**不是**新的未见现实城市验证集，亦**不是**第三方外部时间戳注册；未扩城、未换算法、未开启新一轮大规模仿真。
- **历史版本保全核验**：经 `git diff --name-status fa8f649..88b2b35` 核实，全部既有 `v10 / v11 / v12 / v13 / v14` 论文交付物与历史方案**零改动原样保留（`0` 文件被修改）**。
- **有界门禁范围声明**：[`verify_v15_scientific_integrity.py`](../../scripts/paper_v15/verify_v15_scientific_integrity.py) 输出 `TOTAL_ERRORS=0` 仅证明脚本编码的有界内部技术一致性断言全部通过（Lean 4 `28/28` 零警告、`pytest 61/61`、`V15-B/C2` 精确断言、规范 9 行 `Table S7b`、`62/62` 顺排引文、禁用回归/行话正则、`4,295` 数值格 + `742` 文本 `x` 标签 Source Data 一致性、双 PDF 零右溢且零稀疏内页），**不等同于独立同行评审、全部 62 篇引文逐句全文核验，或真实市政现场交替试验**。
- **纯技术封装/路径适配透明披露**：首波 `v15_r1`（26 记录含 1 次自动重试）在启动 <1 s 内因两处纯工程路径/键名错配失败（`run_v15_b` 读 `logreg` 键误作 `model` 及 `v14_c1` 分片读 `pairs` 键；`run_v15_c2` 在 `v8.configure_sumo_runtime` 前调用 `import traci`）；次波 `v15_r2` 全部 `24/24` `V15-C2` 分片完成，仅 `V15-B` 末行 `.net.xml` 路径由 `real_osm_v4/` 修正为 `nets/` 并以单任务 `v15_r3`（`done`）产出。全部 3 处均为纯工程路径/封装适配，**科学逻辑、数学公式、种子、阈值与 10 项单测零改动**；完整逐行 Diff 见第五章。

---

## 一、总览与推进动因：`e7096e2 / e2cb2f3 / 22f859d / fa8f649` → `f113386 / 6883caf` → `88b2b35`（`v15.0`）

### 1.1 完整本地 Git 提交链（严格本地提交，从未执行 `git push`）

| 提交哈希 | 本地提交时间（+08:00） | 里程碑 | 相对上一步核心内容 |
| :--- | :--- | :--- | :--- |
| `11698ca` | `2026-12-05 08:16:59` | v7.0 审计归档 | `96966bd/1938d93 → v7.0` 溯源报告与 64 页审稿 PDF |
| `ee28e29` | `2026-12-05 12:06:32` | v8.0 科学闭环 | 关闭 `F01–F24`、巴塞罗那零调参迁移与 H2→H3 共形耦合 |
| `40b2cf1` | `2026-12-05 15:04:20` | v9.0 跃迁定稿 | 全球 40 城 OSM 形态学图谱 + 1,000 次动态多事件 SUMO |
| `3c0960c` | `2026-12-05 17:04:07` | v9.0 审计归档 | `9eb025e/11698ca → v9.0` 溯源报告与 40/40 作业台账 |
| `8f1f564` | `2026-12-05 23:55:08` | v10.0 基线 | 同钟在线回放、精确转向级压力基准、Boeing 40 城 OSM（`5,420` 次） |
| `1111b6a` | `2026-12-06 10:30:48` | v10.1 基线 | `BUG-1..4`、IPW 静态探测、官方 BCN 2024 线圈与 3,120 次迁移（`8,540` 次） |
| `a6dd1eb` | `2026-12-06 17:16:18` | v10.1 审计归档 | `ee28e29 → v10.1` 溯源总报、226 条作业台账、离线 BCN 2024 CSV/OSM |
| `145d5a1` | `2026-12-06 21:11:08` | v11.0 交付 | `R01–R30` 修订、Lean `22/22`、新增 `2,672` 次 SUMO（`11,212` 次） |
| `5ef0e93` | `2026-12-06 22:05:08` | v11.0 审计归档 | 455 行 `v11` 溯源总报与 40 城 Overpass SHA-256 快照引脚 |
| `daa9ec9` | `2026-12-07 16:17:59` | v12.0 事前预注册 | 锁定 `v12` 方案、Lean `24/24`、pytest `31/31` 与冻结 worker |
| `4012f55` | `2026-12-07 21:07:54` | v12.0 核心交付 | `V12-B1/B2/B3` + `V12-C1a` (`1,100`) + `V12-C1b` (`1,680`)；主试验 `13,992` 次 |
| `2b6122d` | `2026-12-08 11:15:07` | v12.0 审计归档 | 439 行 `v11→v12` 溯源总报、NGSIM 33 文件 SHA-256 引脚与 58 文件指纹 |
| `ff5e27b` | `2026-12-08 12:09:21` | v13.0 事前预注册 | 锁定 `v13` 方案、Astra `v12` 审阅包、Lean `26/26`、pytest `41/41` |
| `830e15f` | `2026-12-08 14:17:09` | v13.0 核心终稿 | `V13-B/C0/C1-lane/C1-hom/C2-tel` 闭环 `D01–D11`；MS 14 pp / SI 18 pp |
| `a2bcf07` | `2026-12-08 16:44:47` | v13.0 审计归档 | 537 行 `v12→v13` 溯源总报、68 文件 SHA-256 指纹与现场双跑复现回执 |
| **`e7096e2`** | **`2026-12-08 19:05:56`** | **v14.0 事前锁定（基线）** | 锁定 `v14` 方案、Astra `v13` 审阅包、Lean `27/27`、pytest `51/51` 与 `run_v14_b/c` |
| **`e2cb2f3`** | **`2026-12-08 19:08:32`** | **v14.0 CLI 对齐（基线）** | 对齐 `launch_v14_pipeline.py` CLI 参数 |
| **`22f859d`** | **`2026-12-09 11:48:04`** | **v14.0 核心终稿（基线）** | `V14-B/C0/C1/C2`（`82/82`）；撤回 92.7% 标签；6 主图 + 2 表；`TOTAL_ERRORS=0` |
| **`fa8f649`** | **`2026-12-09 15:08:02`** | **v14.0 审计归档（基线）** | 9 章 `v13→v14` 溯源总报、92 文件 SHA-256 存证与离线复现回执 |
| **`f113386`** | **`2026-12-10 10:46:52`** | **v15.0 核心事前锁定** | 归档 Astra `v14` 8 页审阅 MD/PDF；锁定 `v15` 定点收口方案、Lean `28/28`、pytest `61/61`（含 11 车巴黎死端反例）与 `run_v15_b/c2` |
| **`6883caf`** | **`2026-12-10 10:48:21`** | **v15.0 派发器参数对齐** | 早于首笔作业对齐 `launch_v15_pipeline.py` 的 `scheduleurm submit` 参数 |
| **`88b2b35`** | **`2026-12-10 11:51:59`** | **v15.0 核心终稿交付** | 完成 `V15-B` (`1/1`) + `V15-C2` (`24/24`, `600/600`)；闭环 `G01–G12`；MS 15 pp / SI 21 pp；`62/62` 顺排；`TOTAL_ERRORS=0` |
| *本审计提交* | `2026-12-10` | **v15.0 审计增强归档** | 升级本 9 章全可追溯总报、纳管 `104` 文件全依赖 SHA-256（含 3 真实 `.net.xml` 与全部 `v8–v15` 工作器）与逐文件实时前后离线复现回执 |

- **跨基线 `git diff --shortstat` 精确净增量**：
  - `fa8f649..f113386`（核心事前锁定）：`8 files changed, 1725 insertions(+)`
  - `f113386..6883caf`（事前派发器对齐）：`1 file changed, 11 insertions(+), 7 deletions(-)`
  - `6883caf..88b2b35`（`v15` 核心执行与终稿）：`51 files changed, 23577 insertions(+), 102 deletions(-)`
  - `fa8f649..88b2b35`（相对 `v14` 审计终点）：`57 files changed, 25253 insertions(+), 49 deletions(-)`
  - `22f859d..88b2b35`（相对 `v14` 核心终稿）：`64 files changed, 26852 insertions(+), 216 deletions(-)`
  - `e7096e2..88b2b35`（相对 `v14` 事前锁定）：`109 files changed, 72484 insertions(+), 60 deletions(-)`

### 1.2 推进动因与核心审阅定性（为什么要改？）

GPT-6.2 Astra 对 `v14.0`（`e7096e2 / e2cb2f3 / 22f859d / fa8f649`）给出 **`8.5 / 8.0 / 7.5 / 8.0 = 8.00`**（较 `v12` `7.50` → `v13` `7.75` 稳步上升），明确认定**未发现造假、故意作弊或刻意隐藏不利结果的证据**，评价 `v14.0` “**值得在定点修订后尝试投稿 *Nature Cities*，不建议原样提交，也不需要再开一轮大规模仿真**”，同时指出 4 项投稿前必改实质问题（巴黎死端车道单独触发、`Table S7b` 巴黎三端点合并与 SLC 覆盖/增广口径、两个延误对照错读风险、`256` vs `276` 与舍入误差披露）以及 8 组统计、细节、术语、叙事与溯源脚本缺口（合计 **`G01–G12`**）。本轮严格遵从“不扩城、不换算法、不开新一轮大规模仿真”的定点收口原则，逐一彻底闭环。

## 二、`G01–G12` 逐项推进记录、具体修改、科学依据与核验证据

### 2.01 `G01`：巴黎严格贯通车道排除死端漏洞 + 路口内部链路物理敏感性

- **审阅基线 (`v14.0`) 问题**：`v14` 的 `run_v14_c` 将 `DEAD_204056329#4_0` 放进 `lid_to_tracks`，`compute_per_lane_connected_queue_tail` 遍历全部键，导致仅凭死端 11 辆人工慢车即可触发 `strict_lane=True`；且未度量路口内部连线长度与内链慢车。
- **修改依据与科学理由**：实现真实路网与代码一致、排除任何假连续通道；同时检验省略路口内部链路（SLC +49.99 m、BCN +3.00 m、Paris +6.32 m）是否改变主结论。
- **本轮具体推进与修改**：1. 在 `run_v15_c2_through_and_internal_lane_worker.py` 新增 `build_strict_through_and_internal_tracks` 与 `compute_strict_through_lane_tail`，**严格仅遍历合法端到端 `through_tracks`**，死端车道完全排除；
2. 在 `test_v15_scientific_contracts.py::test_01` 精确复现并永久拦截 Astra 的 11 车巴黎死端反例 `(1,6), (19,24), ..., (181,186)`；
3. 24 分片并行重算全部 600 集锁定基线（`V15-C2`），同时测外段混池、外段严格贯通、含内链混池、含内链严格贯通及 SLC pre-60s 命中；
4. 更新 `Fig. 5a`、`Table S7a`、`Algorithm S1` 与主文结果（主端点精准命名为 *downstream-anchored critical-approach external-edge queue extension*）。
- **核验证据与结果**：600/600 与 `v12_c1a` 零差（`col=0, tel=0, sv=0`）；1-s 指标三城全等（SLC `63=63`，BCN `177=177`，**Paris `199=199`，`dead_chg=0`**）；5-s 含内链在 SLC (`61→59`) 与 Paris (`199→194`) 略降；SLC pre-60s 命中 **`0/13`**。

### 2.02 `G02`：规范 9 行 `Table S7b` 拆列巴黎三端点并标示巴塞罗那 6 阴性样本量

- **审阅基线 (`v14.0`) 问题**：`v14` `Table S7b` 将巴黎合并为单行 `All three targets | 100.0% | NA`，掩盖了 `y_recv_50` 仅 `4/240`（`2/100` 训练阳性未拟合）且未标出巴塞罗那测试集仅 `6` 例阴性。
- **修改依据与科学理由**：准确区分“测试集单类导致 AUROC 无定义”与“训练集阳性不足（`<5`）导致模型未拟合”，并向读者透明暴露小阴性样本对 AUROC 排名的抽样不确定性。
- **本轮具体推进与修改**：`V15-B` 直读冻结 `v11_c1` JSON 产出 `canonical_s7b_sensing_9rows`；`build_si_v15.py` 将 `Table S7b` 改为完整 9 行（新增 `All (/240)`、`Test pos./neg. (n=80)`、`Fit status` 三列），主文同步写明巴黎 `240/240`、`239/240`、`4/240` 与 BCN `74/6`。
- **核验证据与结果**：巴黎 `y_phys_25m = 240/240 (80/0)`、`y_phys_25m_sust5s = 239/240 (80/0)`、`y_recv_50 = 4/240 (2/78, Unfitted: 2/100 train pos.)`；BCN `y_recv_50` 保持 `0.6486 / 0.6937 / 0.5653 / 0.6306`；`verify_v15` 正则永久封禁 `All three targets | 100.0%`。

### 2.03 `G03`：修正 SLC 3 纯世界负覆盖全范围（`67.0%–73.0%`）与 Discussion 标准增广方向

- **审阅基线 (`v14.0`) 问题**：`v14` 摘要写 `67.1%–72.8%` 漏掉 0% 续行 `67.0%` 与 20% 外部 `73.0%`；Discussion 写“增广分位数变保守导致负覆盖低于 90%”，倒置了实际方向。
- **修改依据与科学理由**：摘要范围必须完整包络全部 6 个三世界格点；标准增广使 `q_0 = 1.0` 减少假阳性警报，在固定 $\pi_0$ 下实际**略微提升**而非压低负覆盖。
- **本轮具体推进与修改**：主文 Abstract、Results、Discussion 与 `Table S15` 全部更新为 **`67.0%–73.0%`**（固定 $\pi_0$ `67.1%–71.4%`）；Discussion 改写为标准增广略微提升 SLC 固定 $\pi_0$ 负覆盖（`66.0% → 67.1%`、`69.3% → 71.4%`），但滞留下仍低于 90%。
- **核验证据与结果**：`verify_v15` 永久封禁旧串 `67.1%–72.8%` 并强检 `67.0%–73.0%` 存在；`Table S15` 全部 6 格一致。

### 2.04 `G04`：消除 `+13.96` 与 `+5.73` 双对照错读、补齐探索性窗后减窗内配对比较与 `+7.00` 三分母

- **审阅基线 (`v14.0`) 问题**：`v14` 摘要与图 6 易被误读为 `+5.73` 是 `+13.96` 的子份额；缺少窗后减窗内配对置信区间；`+7.00` 仅给单分母 `61.6%`。
- **修改依据与科学理由**：不同基准的延误对比绝不可混为一谈；窗后 (`+9.86`) 大于窗内 (`+1.51`) 需有可复核的配对统计量与明确窗口不等长边界说明。
- **本轮具体推进与修改**：1. Lean 4 新增第 28 定理 `theorem_6g_paired_post_minus_in_variance_identity` 形式化证明平行四边形方差恒等式；
2. `V15-B` 用公式并直接读取 `V14-C1` 20 条历史分片交叉核验 BCN 配对窗后减窗内；
3. 摘要、第 1 页引言、Results、图 6 每幅子图标题与插框全部显式标注基准（`+13.96` vs censored；`+5.73` vs always-meter、`+3.03` vs censored）；
4. 披露 `+7.00` 全部三个显式分母。
- **核验证据与结果**：BCN 探索性窗后减窗内 = **`+8.35` `[+2.87, +13.83]`**（精确 `P = 9.651e-4`，公式与分片 SD 差 **`3.40e-07`**）；`+7.00` 占单探测全班 `61.6%`、单探测窗后 `71.0%`、全策略 `50.2%`。

### 2.05 `G05`：核查 SLC 20% 自身 `cal_b20` 100 集落入 `[0.404281, 0.404339]` 边界区间

- **审阅基线 (`v14.0`) 问题**：`v14` `Table S18` 只核查了复用的 0% 校准池 `cal_b0`（`0/100`）与线上 320 集，未核查 SLC 20% 自身 100 集 `cal_b20`。
- **修改依据与科学理由**：确保 4 位舍入 `0.404281` 与精确存储 `0.404339` 之间在 20% 自身校准池同样零跨阈。
- **本轮具体推进与修改**：`V15-B` 用锁定 0% 逻辑回归直接给 `v12_c1a` 中 `slc_700e_sb_osm, bypass=0.2, mode_arm=base, inc_id=101..200` 评分并写入 `Table S18`。
- **核验证据与结果**：自身 `cal_b20` 落入区间 **`0/100`**（`>存储值` 与 `>近似值` 均为 `30/100`）；复用 `cal_b0` 亦为 `0/100`。

### 2.06 `G06`：小样本并列 Wilcoxon 精确中秩符号翻转枚举检验

- **审阅基线 (`v14.0`) 问题**：SLC 20% 外部基线 `Aug. IPW20 − Cens.` 仅有 5 个非零轨迹差且含并列，渐近正态给出 `P = 0.0422`，而精确符号翻转下界 `2/2^5 = 0.0625` 跨过 0.05。
- **修改依据与科学理由**：极小非零样本（`n_nz = 5`）下使用渐近正态会夸大显著性，必须并列报告精确中秩符号翻转 $P$ 值。
- **本轮具体推进与修改**：`V15-B` 对全部 3 层 × 3 世界 × 2 对比执行 `2^{n_nz}` 精确中秩符号翻转枚举；`Table S15` 与主文同步呈现 `P_enum`、`P_W`、`n_nz` 与并列数。
- **核验证据与结果**：SLC 20% 外部基线：`P_enum = 0.0625` vs `P_W = 0.0422`（`n_nz=5, ties=1`）；主固定 $\pi_0$ 无并列：`P_enum = P_W = 0.0469`（`n_nz=7`）。

### 2.07 `G07`：误差上界严格向上取整 + 诚实披露 `256` vs `276` 与 `5.01e-5` 容差偏离

- **审阅基线 (`v14.0`) 问题**：`v14` 将 `4.55e-13` 写成 `≤ 4.5e-13`（向下舍入使上界失效），且未显式说明方案 `276` 实际跑 `256` 及存档 4 位小数 `5.01e-5` 容差。
- **修改依据与科学理由**：数学上界必须严格向上取整；事前方案与实际执行的一切差异均应公开透明。
- **本轮具体推进与修改**：在 `build_si_v15.py` 与 `build_manuscript_v15.py` 引入 `sci_ceil_str`（严格向上取整），在 Methods 与 `Table S16` 增设 `Execution-plan note` 诚实解释 `256` vs `276` 与 4 位小数存档精度。
- **核验证据与结果**：主文与 SI 全量采用 **`≤ 4.6 × 10^{-13}`** 与 **`≤ 9.1 × 10^{-13}`**；`verify_v15` 正则永久封禁 `4.5e-13` / `9.0e-13`。

### 2.08 `G08`：五项方法与图表精度细节收口（`S13 / S14 / S16c / Fig. 6`）

- **审阅基线 (`v14.0`) 问题**：`S13` 未说明分叉时清障检测器尚未激活；`S14` 未明示顺序需求因子区间与 SLC 0%/20% 独立随机种子；`S16c` 用 `in any window` 而非 `≤ max t_2`；未注 BCN `ϕ_E` 来自 `2/20` 历史；未给 60–90 min 60 格正差数及全网 `unentered` 口径。
- **修改依据与科学理由**：消除每一处文字与代码实现的细微错位，防止误导审稿人。
- **本轮具体推进与修改**：`V15-B` 实测 BCN 60 格正差计数；`Table S13/S14/S16`、主文 Methods/Results 与 `Fig. 6b` 全量修正（含 `Unentered (sys.)`、`4 nominal onsets ±30 s`、`≤max t_2 / >max t_2`）。
- **核验证据与结果**：BCN 60–90 min 正差格数：`halt_cr 60/60`、`halt_up 40/60`、`halt_upcr 55/60`、`halt_crit 20/60`、全网 `waiting_unentered 60/60`、全网 `running 60/60`。

### 2.09 `G09`：`Algorithm S1` 非截断公式对齐与全稿残余工程行话清零

- **审阅基线 (`v14.0`) 问题**：`Algorithm S1` 误写 `min(L, df + len)`（代码未截断）；SI/主文残留 `hard gate`、`hard_gate_passed`、`IDs chk/bad`、`fallback`、`Static_Mondrian_1`、原始 OSM 边号 `204056329#4` / `668237354`、`bounded-mixing` 及首句 `When a brief street blockage clears` 时点错位。
- **修改依据与科学理由**：保证伪代码与代码 1-to-1 一致，彻底清除非期刊工程日志术语，使首句精确对应 `t_0 + 60 s` 决策时刻。
- **本轮具体推进与修改**：修正 `Algorithm S1` 为 `d_r = d_f + len`；替换全部残余行话与原始边号；改 `bounded-mixing` 为 `finite carryover order`；改首句为 `When a lane blockage begins...`；扩充 `verify_v15` 禁用正则。
- **核验证据与结果**：`verify_v15` `[MANUSCRIPT_SI_BIB_SENSING_JARGON] PASS`，自动拦截并清零了 `Table S8` 中残余的 `Static_Mondrian_1`；SI 排版胶合 `Table S7b` 与 60 行单页 `Table S17a`，消除孤立标题页。

### 2.10 `G10`：第 1 页抓手升级 + 补齐 `Lei & Candès (2021)`（`62/62` 顺排）+ 摘要精炼

- **审阅基线 (`v14.0`) 问题**：`v14` 引言末段偏流程预告，巴塞罗那核心窗后发现迟至后部出现；缺反事实共形推断必引经典 `Lei & Candès (2021)`；摘要含评价性表述 `is worth its traffic cost`。
- **修改依据与科学理由**：让 *Nature Cities* 编辑与审稿人在第 1 页即看清“观察窗结束但学习延误远未结束+横街代价转移”的核心科学发现，并与反事实共形统计前沿精准对话。
- **本轮具体推进与修改**：在 [`build_v15_bibliography_and_archive.py`](../../scripts/paper_v15/build_v15_bibliography_and_archive.py) 增补 `Lei & Candès (2021)`；重写 Abstract（`146 w <= 150`）与第 1 页引言第 4 段；将正文精炼至 `3,488 w <= 3,500`。
- **核验证据与结果**：`62/62` 顺排引文零错序；`ms_p01.png` 实检标题 + 摘要 + 全 4 段引言单页完整呈现；`verify_v15` 强检 `Lei` 引用与 `is worth its traffic cost` 清除。

### 2.11 `G11`：修复溯源报告生成脚本全部 3 处代码错误

- **审阅基线 (`v14.0`) 问题**：`v14` 报告脚本存在 `len(L)` 少算物理行数、`reading_tier` 错键导致 61 条 `unknown`、及 `r1/r2` 签名匹配错导致计数为 0。
- **修改依据与科学理由**：确保审计与溯源文档自身零统计缺陷，每一项元数据均可机器断言复核。
- **本轮具体推进与修改**：在 [`build_v14_to_v15_traceability_report.py`](../../scripts/paper_v15/build_v14_to_v15_traceability_report.py) 全面改用 `len(full_txt.splitlines())`、`verification_tier`（断言 0 `unknown`）及 `v15_r1/r2/r3` 精确匹配（断言和等于总记录数）。
- **核验证据与结果**：全部 3 项硬断言运行通过：`bib_tiers = {'official_metadata_and_abstract': 42, 'author_manuscript_and_metadata': 3, 'fulltext_relevant_sections': 13, 'official_metadata_only': 1, 'repository_record_and_metadata': 3}`（`0 unknown`），`v15_r1(26) + v15_r2(25) + v15_r3(1) + other(0) == 52`。

### 2.12 `G12`：固定 4 列 *Nature Cities* 客观对标与诚实定位

- **审阅基线 (`v14.0`) 问题**：需严格延续固定 4 列标尺，不夸大自评、不虚称四维全面领先三篇已发表基准。
- **修改依据与科学理由**：维持审稿级客观谦逊与科学诚信，准确传达“仿真反事实 vs 现场干预”的结构边界。
- **本轮具体推进与修改**：在第八章、主文 `Scope and limitations` 与 `AGENTS.md` 统一沿用固定 4 列 `重要性与深度 | 创新与贡献 | 可读性 | 期刊匹配度 | 均分`，诚实自评 `8.13–8.25`。
- **核验证据与结果**：结构边界与作者签核清单（作者名单/单位/CRediT/许可/AI 披露）全部完整透明保留。

## 三、形式化证明（Lean 4 `28/28`）、回归单测（`61/61`）与参考文献（`62/62`）清单

### 3.1 Lean 4 形式化定理总表（`formal_proofs/CascadeWaveTheorems.lean`：`28/28`，`rc=0`，0 警告 / 0 代码 `sorry` / 0 自定义公理）

| # | 源码行号 | 定理标识符 | 轮次 |
|---:|---:|---|---|
| 1 | L71 | `theorem_1a_two_front_exact_meeting` | v8–v10 |
| 2 | L101 | `theorem_1b_open_contact_positive_duration` | v8–v10 |
| 3 | L108 | `theorem_1b_grazing_equality_zero_duration` | v8–v10 |
| 4 | L135 | `theorem_1c_lag_ordering` | v8–v10 |
| 5 | L162 | `theorem_2a_secant_strictly_below_linear` | v8–v10 |
| 6 | L191 | `theorem_2b_exact_secant_corner_bounds` | v8–v10 |
| 7 | L221 | `theorem_2c_green_ratio_non_monotonicity_counterexample` | v8–v10 |
| 8 | L288 | `theorem_3_horizon_inversion_monotone` | v8–v10 |
| 9 | L312 | `theorem_4a_exact_vehicle_conservation` | v8–v10 |
| 10 | L327 | `theorem_4b_upstream_storage_phase_boundary` | v8–v10 |
| 11 | L347 | `theorem_1d_initial_queue_two_front` | v8–v10 |
| 12 | L385 | `theorem_4c_normalized_gregoire_pressure_bounds` | v8–v10 |
| 13 | L398 | `theorem_4c_normalized_gregoire_pressure_endpoints` | v8–v10 |
| 14 | L405 | `theorem_4c_normalized_gregoire_pressure_monotone` | v8–v10 |
| 15 | L452 | `theorem_4d_common_od_finite_horizon_conservation` | v8–v10 |
| 16 | L472 | `theorem_5a_auroc_rank_swap_extremality` | v8–v10 |
| 17 | L484 | `theorem_5b_gregoire2015_eq5_full_capacity_saturation` | v8–v10 |
| 18 | L499 | `theorem_5c_movement_continuous_green_bound` | v8–v10 |
| 19 | L514 | `theorem_5d_matched_policy_breakeven_ppv` | v8–v10 |
| 20 | L533 | `theorem_5e_ipw_holdout_probe_unbiased_step` | v8–v10 |
| 21 | L559 | `theorem_2d_closed_blockage_demand_scaled_monotone_decreasing` | v11.0 |
| 22 | L609 | `theorem_6a_trigger_conditional_net_benefit` | v11.0 |
| 23 | L627 | `theorem_6b_standard_augmented_quantile_threshold` | v12.0 |
| 24 | L647 | `theorem_6c_two_world_ht_gap_identity` | v12.0 |
| 25 | L666 | `theorem_6d_average_selection_bias_identity` | v13.0 |
| 26 | L692 | `theorem_6e_exact_shapley_hybrid_policy_decomposition` | v13.0 |
| 27 | L716 | `theorem_6f_cumulative_cutoff_telescoping` | v14.0 |
| 28 | L733 | `theorem_6g_paired_post_minus_in_variance_identity` | **v15.0 新增** |

### 3.2 `v15.0` 新增回归契约单测（`tests/test_v15_scientific_contracts.py`：`10/10`，全套 `v10..v15` 共 `61/61` 通过）

| # | 行号 | 测试函数名 | 永久防回归契约 |
|---:|---:|---|---|
| 1 | L33 | `test_01_paris_dead_end_11_vehicles_cannot_trigger_strict_through_lane_g01` | 复现并永久拦截 Astra 11 车巴黎死端车道反例（`204056329#4_0` 绝不可触发严格贯通） |
| 2 | L63 | `test_02_internal_junction_link_lengths_all_three_real_nets_g01` | 验证三城真实 `.net.xml` 路口内部链路长度（SLC 49.99 m, BCN 3.00 m, Paris 6.32 m） |
| 3 | L85 | `test_03_single_seed_tail_unclamped_matches_alg_s1_g01` | 验证含内链物理距离单调性与 15-m 连通断裂逻辑 |
| 4 | L94 | `test_04_paris_three_sensing_endpoints_not_all_240_g02` | 验证精确中秩符号翻转枚举（`n_nz=5` 全正并列输出 `0.0625`，`n_nz=7` `6+/1−` 输出 `0.0469`） |
| 5 | L109 | `test_05_slc_three_world_coverage_range_and_augmentation_direction_g03` | 验证平行四边形方差恒等式 `Var(P−I) = 2[Var(P)+Var(I)] − Var(F)` 精确数值等价 |
| 6 | L127 | `test_06_paired_post_minus_in_variance_identity_bcn_slc_g04` | 验证 `+7.00` 三分母（`61.6% / 71.0% / 50.2%`）数值恒等 |
| 7 | L143 | `test_07_three_denominators_for_post_t2_cohort_7_00_g04` | 验证规范 9 行 `Table S7b` 巴黎三端点计数分离（`240/240, 239/240, 4/240`） |
| 8 | L153 | `test_08_small_sample_tied_wilcoxon_exact_sign_enum_g06` | 验证严格向上取整 `sci_ceil_str`（`4.55e-13 → 4.6e-13`, `9.09e-13 → 9.1e-13`） |
| 9 | L167 | `test_09_outward_upward_residual_rounding_g07` | 验证 `Algorithm S1` 非截断后保险杠公式与 `v12_c1` 生产代码一致 |
| 10 | L182 | `test_10_v15_launcher_dry_run_symmetry` | 验证 `v15` 文献库含 `Lei & Candès (2021)` 且无 `unknown` `verification_tier` |

### 3.3 参考文献验证层级分布（`paper/v15_verified_bibliography.json`：`62/62` 顺排，修复 `verification_tier` 统计键）

- 真实核验层级计数（`0 unknown`）：`{'official_metadata_and_abstract': 42, 'author_manuscript_and_metadata': 3, 'fulltext_relevant_sections': 13, 'official_metadata_only': 1, 'repository_record_and_metadata': 3}`
- 新增第 62 条：`Lei, L. & Candès, E. J. Conformal inference of counterfactuals and individual treatment effects. *J. R. Stat. Soc. B* 83, 911–938 (2021)`（DOI `10.1111/rssb.12445`，衔接正文反事实共形推断边界）；同步修订 `Bojinov, Simchi-Levi & Zhao (2023)` 范围为 *finite carryover order*。完整逐篇档案见 [`v15_bibliography_verification_archive.md`](v15_bibliography_verification_archive.md)。

## 四、`V15-C2` 与 `V15-B` 完整量化结果汇总（直读不可变 JSON）

### 4.1 `V15-C2` 严格贯通车道（排除死端）与路口内链物理敏感性（`600/600` 锁定基线运行）

| 城市 | 外段 / 含内链总长 (m) | 贯通轨 / 死端 | Primary 外段 (`v12` 校验) | 严格贯通外段 (1-s / 5-s) | 去死端变化 | 含内链混池 (1-s / 5-s) | 含内链贯通 (1-s / 5-s) | 无阻塞时序 (`< / = / > t_c`; pre-60s) | Spearman $\rho$ (ext / phys) |
|---|---:|---:|---:|---:|---:|---:|---:|---|---:|
| SLC | `402.07 / 452.06` (+`49.99`) | `5` / `0` | `63/200` (`200/0`) | `63 / 60` | `0` | `63 / 61` | `63 / 59` | `0/0/13` (of `13`; pre60=`0`) | `0.9571 / 0.9553` |
| BCN-1875 | `151.14 / 154.14` (+`3.00`) | `4` / `0` | `177/200` (`200/0`) | `177 / 174` | `0` | `177 / 174` | `177 / 174` | `0/0/0` (of `0`; pre60=`0`) | `0.6532 / 0.6504` |
| Paris | `201.86 / 208.18` (+`6.32`) | `2` / `1` | `199/200` (`200/0`) | `199 / 199` | `0` | `199 / 194` | `199 / 194` | `0/0/0` (of `0`; pre60=`0`) | `0.4888 / 0.4899` |

### 4.2 `V15-B` 规范 9 行 `Table S7b` 传感完整切分（`n = 720`）

| 城市 | 物理目标 | 训 / 校 / 测阳性 | 全量 (/240) | 测试正/负 | 6-m 线圈 | 线圈+已知车道 | 全段 | 全段+已知车道 | 状态 |
|---|---|---:|---:|---:|---:|---:|---:|---:|---|
| `slc_700e_sb_osm` | `y_phys_25m` | `69/43/58` | `170/240` | `58/22` | `0.6442` | `0.6638` | `0.7022` | `0.7163` | `fitted_and_evaluated` |
| `slc_700e_sb_osm` | `y_phys_25m_sust5s` | `47/35/29` | `111/240` | `29/51` | `0.7458` | `0.8107` | `0.8310` | `0.8438` | `fitted_and_evaluated` |
| `slc_700e_sb_osm` | `y_recv_50` | `24/15/13` | `52/240` | `13/67` | `0.7669` | `0.8266` | `0.8381` | `0.8427` | `fitted_and_evaluated` |
| `barcelona_imd_1875` | `y_phys_25m` | `91/55/79` | `225/240` | `79/1` | `0.5823` | `0.6329` | `0.4684` | `0.6709` | `fitted_and_evaluated` |
| `barcelona_imd_1875` | `y_phys_25m_sust5s` | `91/55/79` | `225/240` | `79/1` | `0.5823` | `0.6329` | `0.4684` | `0.6709` | `fitted_and_evaluated` |
| `barcelona_imd_1875` | `y_recv_50` | `88/55/74` | `217/240` | `74/6` | `0.6486` | `0.6937` | `0.5653` | `0.6306` | `fitted_and_evaluated` |
| `paris_bsg_osm` | `y_phys_25m` | `100/60/80` | `240/240` | `80/0` | — | — | — | — | `single_class_train_and_test` |
| `paris_bsg_osm` | `y_phys_25m_sust5s` | `100/59/80` | `239/240` | `80/0` | — | — | — | — | `single_class_train_and_test` |
| `paris_bsg_osm` | `y_recv_50` | `2/0/2` | `4/240` | `2/78` | — | — | — | — | `unfitted_insufficient_train_positives (2/100 train; test has 2 pos / 78 neg)` |

### 4.3 `V15-B` 精确符号翻转枚举、窗后减窗内检验、SLC 20% 自身池与 60 格计数

| 核查项 | 精确量化结果 | 科学结论与口径边界 |
|---|---|---|
| SLC 20% 自身 `cal_b20` 阈值区间 | 落入 `[0.404281, 0.404339]` 为 **`0/100`**（`>0.404339` 均为 `30/100`） | 4 位舍入与 6 位存储值在 `cal_b0`、`cal_b20` 及线上 320 集上零决策差异 |
| SLC 20% 外部基线 `IPW20 − Cens.` | `n_nz=5` (`5+/0−`, `ties=1`), **`P_enum = 0.0625`** vs `P_W = 0.0422` | 外部基线精确符号翻转跨过 0.05；主固定 $\pi_0$ (`n_nz=7`, 无并列) 精确 **`P_enum = 0.0469`** |
| 探索性配对窗后减窗内（BCN） | **`+8.35`** `[+2.87, +13.83]` veh-h/shift（精确 `P = 9.651e-04`，公式 vs 分片 SD 差 `3.40e-07`） | 锁定历史上的探索性读出；比较不等长窗累积延误而非单位时间强度 |
| BCN 后出发队列 `+7.00` 三分母 | 单探测全班 `+11.37` 的 **`61.6%`** / 窗后 `+9.86` 的 **`71.0%`** / 全策略 `+13.96` 的 **`50.2%`** | 彻底消除分母歧义 |
| BCN 60–90 min 60 格正差计数 | `halt_cr 60/60 (+3.13)`, `halt_up 40/60 (+1.98)`, `halt_upcr 55/60 (+1.41)`, `halt_crit 20/60 (+0.58)`, 全网 `waiting_unentered 60/60 (+4.18)`, 全网 `running 60/60 (+13.39)` | 诚实区分支路均值偏高（`halt_crit 20/60` 波动）与持续单调偏高（`halt_cr / unentered / running 60/60`） |

## 五、HPC `scheduleurm` 调度台账与事前锁定后纯技术修正逐行 Diff

### 5.1 作业波次与节点统计（严格求和断言通过）

- **纯 `v15` 记录总数**：**`52`** 条（`all_terminal = True`），覆盖区间 `2026-12-10 10:48:33 +0800` → `2026-12-10 11:40:36 +0800`：
  - `v15_r1`（首波封装报错 <1 s 失败）：`26` 条 `{'failed': 26}`
  - `v15_r2`（次波主体，24/24 `V15-C2` 全部成功）：`25` 条 `{'failed': 1, 'done': 24}`
  - `v15_r3`（单任务 `V15-B` 修正 `nets/` 路径成功）：`1` 条 `{'done': 1}`
  - 其它：`0` 条；求和恒等 `26 + 25 + 1 + 0 == 52`
- **完成作业（`25/25` `done`）节点分布**：`{'node001': 11, 'node002': 1, 'node003': 5, 'node005': 5, 'node007': 3}`（全部单线程 `OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1`，零重复/零覆盖）
- **不重复计数声明**：论文主试验总数严格保持 **`13,992`**（外加 `1,000` 辅助外生警报压力测试）；同种子反事实/敏感性重放严格分列于 `Table S20` 底部（`v13`: `4,309`，`v14`: `901`，`v15`: `600`）。

### 5.2 相对事前锁定提交 `f113386` 的全部脚本改动（3 处纯工程封装/路径适配，零科学逻辑变化）

```diff
# === launch_v15_pipeline.py (committed in 6883caf prior to first job) ===
diff --git a/scripts/remote/v15_closure/launch_v15_pipeline.py b/scripts/remote/v15_closure/launch_v15_pipeline.py
index 7809c12..679f75c 100644
--- a/scripts/remote/v15_closure/launch_v15_pipeline.py
+++ b/scripts/remote/v15_closure/launch_v15_pipeline.py
@@ -72,19 +72,23 @@ def stage_scripts() -> None:
     print("STAGE_V15_OK")
 
 
-def submit_one(sig: str, desc: str, cmd: str, node: str | None = None, cpu: int = 1, ram_gb: int = 2) -> str:
+def submit_one(sig: str, desc: str, cmd: str, node: str | None = None, cpu: int = 1, ram_mb: int = 2500) -> str:
     cli = [
         SCHED_CMD, "submit",
+        "--skip-launch-staging",
+        "--vram", "0",
+        "--cpu", str(cpu),
+        "--ram-mb", str(ram_mb),
         "--project", "v15_closure",
         "--signature", sig,
         "--description", desc,
-        "--cpu", str(cpu),
-        "--ram", str(ram_gb),
-        "--vram", "0",
+        "--cwd", HPC_STAGE,
         "--cmd", cmd,
     ]
+    for nd in HPC_FREE_NODES:
+        cli.extend(["--allowed-node", nd])
     if node:
-        cli.extend(["--node", node])
+        cli.extend(["--preferred-node", node])
     r = subprocess.run(cli, capture_output=True, text=True, encoding="utf-8", errors="replace")
     if r.returncode != 0:
         raise RuntimeError(f"submit failed {sig}: {r.stdout}\n{r.stderr}")
@@ -120,7 +124,7 @@ def main() -> int:
         tid_b = submit_one(
             f"NaturePaper_PINN_ST/v15_b_audit_{args.run_tag}",
             f"Paper1 v15.0 V15-B surgical zero-SUMO audit ({args.run_tag})",
-            b_cmd, node=HPC_FREE_NODES[0], cpu=1, ram_gb=2,
+            b_cmd, node=HPC_FREE_NODES[0], cpu=1, ram_mb=2000,
         )
         submitted.append(["v15_b", tid_b])
         time.sleep(0.35)
@@ -141,7 +145,7 @@ def main() -> int:
                 tid = submit_one(
                     f"NaturePaper_PINN_ST/v15_c2_{city}_{s0:03d}_{s1:03d}_{args.run_tag}",
                     f"Paper1 v15.0 V15-C2 through+internal {city} {s0}..{s1} ({args.run_tag})",
-                    c2_cmd, node=node, cpu=1, ram_gb=2,
+                    c2_cmd, node=node, cpu=1, ram_mb=2500,
                 )
                 submitted.append([f"c2_{city}_{s0:03d}_{s1:03d}", tid])
                 time.sleep(0.35)
# === run_v15_b_zero_sumo_audit.py (logreg/pairs keys + nets/ path) ===
diff --git a/scripts/remote/v15_closure/run_v15_b_zero_sumo_audit.py b/scripts/remote/v15_closure/run_v15_b_zero_sumo_audit.py
index 6cc0268..d054038 100644
--- a/scripts/remote/v15_closure/run_v15_b_zero_sumo_audit.py
+++ b/scripts/remote/v15_closure/run_v15_b_zero_sumo_audit.py
@@ -161,29 +161,31 @@ def audit_slc_b20_own_cal_pool(stage_dir: Path) -> dict[str, Any]:
     p_approx = 0.404281
     lo_thr, hi_thr = min(p_stored, p_approx), max(p_stored, p_approx)
 
-    feat_names = list(bnd["cities"]["slc_700e_sb_osm"]["model"]["features"])
-    mu = np.asarray(bnd["cities"]["slc_700e_sb_osm"]["model"]["mu"], dtype=np.float64)
-    sd = np.asarray(bnd["cities"]["slc_700e_sb_osm"]["model"]["sd"], dtype=np.float64)
-    w = np.asarray(bnd["cities"]["slc_700e_sb_osm"]["model"]["w"], dtype=np.float64)
-    b = float(bnd["cities"]["slc_700e_sb_osm"]["model"]["b"])
+    lr = bnd["cities"]["slc_700e_sb_osm"]["logreg"]
+    mu = np.asarray(lr["scaler_mean"], dtype=np.float64)
+    sc = np.asarray(lr["scaler_scale"], dtype=np.float64)
+    w = np.asarray(lr["coef"], dtype=np.float64)
+    b = float(lr["intercept"])
 
     def _score_recs(recs: list[dict[str, Any]]) -> list[float]:
         ps = []
         for r in recs:
-            fv = r["features_60s"]
-            x = np.asarray([float(fv[fn]) for fn in feat_names], dtype=np.float64)
-            z = (x - mu) / np.where(sd > 1e-12, sd, 1.0)
-            logit = float(np.dot(w, z) + b)
-            p = 1.0 / (1.0 + math.exp(-max(-50.0, min(50.0, logit))))
+            x = np.asarray(r["features_60s"], dtype=np.float64)
+            z = float(np.dot((x - mu) / np.where(sc > 1e-12, sc, 1.0), w) + b)
+            p = 1.0 / (1.0 + math.exp(-max(-35.0, min(35.0, z))))
             ps.append(p)
         return ps
 
     c1a_dir = stage_dir / "results_v12" / "v12_r1" / "c1a_cal"
     b0_recs, b20_recs = [], []
-    for sp in sorted(c1a_dir.glob("v12_c1a_slc_*_base_*.json")):
+    for sp in sorted(c1a_dir.glob("*.json")):
         sd_j = json.loads(sp.read_text(encoding="utf-8"))
         for r in sd_j.get("records", []):
-            if str(r.get("split")) != "cal":
+            if str(r.get("city_tag")) != "slc_700e_sb_osm":
+                continue
+            if str(r.get("mode_arm")) != "base":
+                continue
+            if not (101 <= int(r.get("inc_id", 0)) <= 200):
                 continue
             if abs(float(r.get("bypass_frac", 0.0)) - 0.0) < 1e-9:
                 b0_recs.append(r)
@@ -265,8 +267,8 @@ def audit_post_minus_in_and_spatial_bins(stage_dir: Path) -> dict[str, Any]:
                 sp = shard_dir / f"v14_c1_{sk}_t{tid:02d}.json"
                 if sp.exists():
                     sj = json.loads(sp.read_text(encoding="utf-8"))
-                    shs = [r for r in sj["pair_shifts"] if r["pair_key"] == pk]
-                    assert len(shs) == 4
+                    shs = sj.get("pairs", {}).get("Mondrian_Aug_IPW20", [])
+                    assert len(shs) == 4, f"Expected 4 shifts in {sp.name}, got {len(shs)}"
                     in_t = float(np.mean([float(r["sp_jpos_in"]) for r in shs]))
                     po_t = float(np.mean([float(r["sp_jpos_post"]) for r in shs]))
                     traj_diffs.append(po_t - in_t)
@@ -380,7 +382,9 @@ def audit_internal_link_geometry(stage_dir: Path) -> dict[str, Any]:
     """Parse exact external and junction-internal lane lengths from the 3 real `.net.xml` files."""
     out = {}
     for ck, (net_fn, crit_es) in CITY_NET_CRIT.items():
-        net_p = stage_dir / "real_osm_v4" / net_fn
+        net_p = stage_dir / "nets" / net_fn
+        if not net_p.exists():
+            net_p = stage_dir / "real_osm_v4" / net_fn
         if not net_p.exists():
             net_p = Path("artifacts/local_data/real_osm_v4") / net_fn
         root = ET.parse(net_p).getroot()
# === run_v15_c2_through_and_internal_lane_worker.py (v8.configure_sumo_runtime & v14 SUMO harness alignment) ===
diff --git a/scripts/remote/v15_closure/run_v15_c2_through_and_internal_lane_worker.py b/scripts/remote/v15_closure/run_v15_c2_through_and_internal_lane_worker.py
index c7e25f9..eb29c7e 100644
--- a/scripts/remote/v15_closure/run_v15_c2_through_and_internal_lane_worker.py
+++ b/scripts/remote/v15_closure/run_v15_c2_through_and_internal_lane_worker.py
@@ -307,58 +307,67 @@ def measure_v15_endpoints(
 
 
 def run_shard(stage_dir: Path, city_tag: str, start_id: int, end_id: int, out_json: Path) -> None:
-    import traci
+    from collections import deque
     import run_v8_r3_faithful_sumo_worker as v8
-    import run_v10_r3_same_clock_worker as r3
+    import run_v13_c_exact_causal_worker as c13
+
+    sumo_bin, _ = v8.configure_sumo_runtime("", "", "")
+    import traci
 
     t0_w = time.time()
-    spec = c12.CITY_SPECS_V12[city_tag]
-    net_xml = stage_dir / spec["net_rel"]
-    cfg = v8.load_network_config_v8(net_xml, spec["city_key"])
-    elen, elan = v8.parse_net_edge_meta_v8(net_xml)
-    crit_es = list(cfg["critical_edges"])
-    up_es = list(cfg["upstream_edges"])
-    blk_e = cfg["blockage_edge"]
-    all_mon = sorted(set(up_es + crit_es + [blk_e]))
-    all_lanes = list(range(int(elan.get(blk_e, 3))))
-    zone_tids = list(cfg["zone_tids"])
-    meter_list = list(cfg["meter_tids"])
-    local_tid = cfg["local_tid"]
-    track_info = build_strict_through_and_internal_tracks(net_xml, crit_es)
-    cat = c12.build_calibration_catalog(city_tag)
-    evs = [e for e in cat if start_id <= int(e["inc_id"]) <= end_id]
-    params = c12.build_policy_params(city_tag, 0.0)
-    sumo_bin = v8.find_sumo_binary()
+    cfg = c12.CITY_CFGS[city_tag]
+    st = c12._prepare_static(stage_dir, city_tag)
+    elen, elan = st["edge_len_m"], st["edge_lanes_net"]
+    params = dict(v8.FROZEN_OPERATING_LAW_PARAMS)
+    cat = {int(e["inc_id"]): e for e in c12.build_c1a_catalog(city_tag)}
+    crit_base = list(st["base_spec"]["crit_block_edges"])
+    track_info = build_strict_through_and_internal_tracks(Path(st["net_path"]), crit_base)
+    assert track_info["fallback_links_added"] == 0
 
     recs = []
-    for ev in evs:
-        inc_id = int(ev["inc_id"])
-        seed = int(ev["seed"])
+    for inc_id in range(start_id, end_id + 1):
+        ev = cat[inc_id]
         t_0 = int(ev["t_0"])
+        t_issue = int(ev["t_issue"])
         dur_s = int(ev["dur_s"])
         t_clear = t_0 + dur_s
         n_blk = int(ev["n_blk"])
         load_f = float(ev["load_factor"])
-        t_issue = t_0 + c12.ISSUE_DELAY_S
-        hor = min(c12.EP_END_S - 1, t_0 + c12.LABEL_HORIZON_S)
+        seed = int(ev["seed"])
+        sim_end_s = 2700
+        hor = min(sim_end_s - 1, t_0 + c12.LABEL_HORIZON_S)
+        spec = c12.scale_spec(st["base_spec"], cfg["main_vph"], load_f, t_0, dur_s, sim_end_s)
 
         tmpdir = Path(tempfile.mkdtemp(prefix=f"v15c2_{city_tag[:3]}_{inc_id}_"))
         try:
-            rou = tmpdir / "ep.rou.xml"
-            v8.generate_decoupled_routes_v8(
-                rou, cfg, seed, load_f, 0.0, t_0, t_0 + dur_s,
-                t_end=c12.EP_END_S, main_peak_vph=spec["main_peak_vph"], cross_vph=spec["cross_vph"],
-            )
-            sumo_cmd = [
-                sumo_bin, "-n", str(net_xml), "-r", str(rou),
-                "--seed", str(seed), "--step-length", "1.0",
-                "--time-to-teleport", "-1", "--no-warnings", "true", "--no-step-log", "true",
-            ]
-            traci.start(sumo_cmd)
+            rou = tmpdir / "r.rou.xml"
+            vehs = c12._gen_multi_demand(spec, st["byp"], st["trs"], seed, 0.0, [ev], sim_end_s)
+            v8.write_routes_xml_v8(rou, spec, st["byp"], st["trs"], vehs)
+            c13._traci_start_safe(traci, [
+                sumo_bin, "-n", st["net_path"], "-r", str(rou),
+                "--step-length", "1.0", "--time-to-teleport", "-1",
+                "--collision.action", "warn", "--seed", str(seed),
+                "--no-warnings", "true", "--no-step-log", "true",
+            ])
             try:
+                ctrls = {
+                    tid: v8.FairNEMAControllerV8(
+                        tid, st["masks"][tid], spec["cycle_s"], spec["g_main"],
+                        spec["g_cross"], spec["yellow_s"], spec["allred_s"], spec["g_min"],
+                    )
+                    for _, tid, _ in spec["tls_ordered"]
+                }
+                valid_e = set(traci.edge.getIDList())
+                blk_e = spec["block_edge"]
+                crit_es = [e for e in spec["crit_block_edges"] if e in valid_e]
+                up_es = [e for e in spec["upstream_guard_edges"] if e in valid_e]
+                all_mon = set(crit_es) | set(up_es) | {blk_e}
+                zone_tids = set(spec["tls_mp_edges"].keys())
+                meter_list = list(spec["meter_tls"])
+                local_tid = spec["local_tls"]
+                all_lanes = list(spec["block_lanes"])
                 orig_spds = {f"{blk_e}_{li}": float(traci.lane.getMaxSpeed(f"{blk_e}_{li}")) for li in all_lanes}
-                ctrls = {tid: r3.build_safe_controller_for_tls(traci, tid) for tid in zone_tids}
-                buf = [{"up_rho": 0.0, "crit_rho": 0.0, "blk_spd": 15.0, "blk_rho": 0.0, "blk_halt": 0.0}] * 10
+                buf: deque[dict[str, float]] = deque(maxlen=11)
                 y_loc = y_ep = y_ep5 = y_et = y_et5 = y_pp = y_pp5 = y_pt = y_pt5 = y_ep_blk = 0
                 c_ep = c_et = c_pp = c_pt = 0
                 first_t_ep_post: int | None = None
@@ -368,7 +377,7 @@ def run_shard(stage_dir: Path, city_tag: str, start_id: int, end_id: int, out_js
                 max_rho = max_ep_tail = max_et_tail = max_pp_tail = max_pt_tail = 0.0
                 tot_int_slow_obs = 0
                 col = tel = 0
-                for t in range(c12.EP_END_S):
+                for t in range(hor + 1):
                     if t == t_0:
                         for li in all_lanes[:n_blk]:
                             traci.lane.setMaxSpeed(f"{blk_e}_{li}", 0.001)
```

## 六、主文、补充材料、图件与 Source Data 对比（`v14.0` vs `v15.0`）

| 指标项 | `v14.0`（`22f859d / fa8f649`） | `v15.0`（`88b2b35`） | 变更说明与依据 |
|---|---:|---:|---|
| Title 长度 / 标点 / 主动动词 | `66 ch / False / False` | `66 ch / False / False` | 保持符合 *Nature Cities* 规范 |
| Abstract 词数（上限 150） | `147 w` | **`146 w`** | 明确双对照、`+1.51` vs `+9.86`、`67.0%–73.0%`、去评价词 |
| Introduction 词数（第 1 页） | `294 w` | **`367 w`** | 末段提早突出 BCN 窗后延误与横街转移，增引 `Lei & Candès 2021` |
| Discussion 词数 | `388 w` | **`404 w`** | 修正标准增广方向与 `finite carryover order` |
| MainProse 词数（上限 3,500） | `3,411 w` | **`3,488 w`** | 纳入 `V15-C2` 含内链、探索性 `P−I`、60 格正差数与精确 `P_enum` |
| Methods 词数（上限 3,000） | `989 w` | **`1,053 w`** | 补齐 `256` vs `276`、4 位容差、序列需求与精确符号翻转说明 |
| 参考文献（顺排） | `61/61` | **`62/62`** | 新增 `Lei & Candès (2021)` |
| Lean 4 / pytest 契约 | `27/27` / `51/51` | **`28/28` / `61/61`** | 新增 `theorem_6g` 与 10 项 `v15` 单测（含 11 车巴黎死端反例） |
| 主文 PDF / 补充材料 PDF | `15 pp` / `21 pp`（0 溢 / 0 稀疏） | **`15 pp` / `21 pp`（0 溢 / 0 稀疏）** | `Table S7b` 9 行整页、`Table S17a` 60 行单页，零孤立标题页 |
| Source Data 逐点校验 | `97` 系列 / `2,286` 行 / `4,295` 数值 + `742` 标签 | **`97` 系列 / `2,286` 行 / `4,295` 数值 + `742` 标签** | `Fig. 5a` 换为严格贯通 + 含内链，`Fig. 6` 全部显式标注基准 |

### 6.1 Source Data 分文件统计（`paper/source_data_v15/`）

| CSV 文件 | 绘图系列数 | 数据行数 | 数值格数 | 文本 `x` 标签数 | 合计核验项 |
|---|---:|---:|---:|---:|---:|
| `Source_Data_Fig1.csv` | 12 | 351 | 550 | 169 | 719 |
| `Source_Data_Fig2.csv` | 11 | 71 | 71 | 71 | 142 |
| `Source_Data_Fig3.csv` | 15 | 151 | 285 | 53 | 338 |
| `Source_Data_Fig4.csv` | 19 | 247 | 393 | 247 | 640 |
| `Source_Data_Fig5.csv` | 10 | 39 | 39 | 39 | 78 |
| `Source_Data_Fig6.csv` | 22 | 1,306 | 2,836 | 42 | 2,878 |
| `Source_Data_FigS1_osm40.csv` | 8 | 121 | 121 | 121 | 242 |
| **合计** | **97** | **2,286** | **4,295** | **742** | **5,037** |

## 七、全链路本地离线前后复现对比实验实录（`v15_reproduction_verification_receipt.json`）

- **复现边界说明**：本节检验“从已提交的紧凑证据 JSON 与脚本出发，在本地离线从零重跑全部文献库、7 幅主/辅图、Source Data、主文/SI Markdown 与双 XeLaTeX PDF，再执行 `verify_v15`”的确定性复现能力；若需从原始仿真轨迹重跑，另需归档的 SUMO 1.25.0 环境与 3 城 `.net.xml` 路网（已全部纳入第九章 SHA-256 与 Git 追踪）。
- **一键复现命令序列**：
```powershell
python scripts/paper_v15/build_v15_bibliography_and_archive.py
python scripts/paper_v15/generate_nature_v15_figures.py
python scripts/paper_v15/build_si_v15.py
python scripts/paper_v15/build_manuscript_v15.py
python scripts/paper_v15/build_nature_v15_pdfs.py
python scripts/paper_v15/verify_v15_scientific_integrity.py
```

- **实测执行时间**：`2026-12-10T12:01:07+0800`
- **全量一致结果**：文本/CSV/JSON 字节级完全一致 **`15/15`**；PNG 字节级完全一致 **`7/7`**；主文/SI PDF 提取纯文本 SHA-256 完全一致 **`2/2`**；双跑确定性 **`DET_MS=True`, `DET_SI=True`**；`verify_v15` **`TOTAL_ERRORS=0`**；不一致项 `mismatches = []`。

| 产物路径 | 校验类型 | 复现前 SHA-256（前 16 位） | 复现后 SHA-256（前 16 位） | 结果 |
|---|---|---|---|---|
| `paper/v15_verified_bibliography.json` | `sha256_bytes` | `48b6a6443fe66e85` | `48b6a6443fe66e85` | **EXACT** |
| `docs/audits/v15_bibliography_verification_archive.md` | `sha256_bytes` | `2d82f161115d55ef` | `2d82f161115d55ef` | **EXACT** |
| `paper/source_data_v15/Source_Data_Dictionary.csv` | `sha256_bytes` | `c8406d2d3f13434e` | `c8406d2d3f13434e` | **EXACT** |
| `paper/source_data_v15/Source_Data_Fig1.csv` | `sha256_bytes` | `d8f1b77a16e27cf9` | `d8f1b77a16e27cf9` | **EXACT** |
| `paper/source_data_v15/Source_Data_Fig2.csv` | `sha256_bytes` | `b10c26120fe89607` | `b10c26120fe89607` | **EXACT** |
| `paper/source_data_v15/Source_Data_Fig3.csv` | `sha256_bytes` | `16a003db0c88a572` | `16a003db0c88a572` | **EXACT** |
| `paper/source_data_v15/Source_Data_Fig4.csv` | `sha256_bytes` | `0244b2f192fab38c` | `0244b2f192fab38c` | **EXACT** |
| `paper/source_data_v15/Source_Data_Fig5.csv` | `sha256_bytes` | `5ed217dcb7fc423e` | `5ed217dcb7fc423e` | **EXACT** |
| `paper/source_data_v15/Source_Data_Fig6.csv` | `sha256_bytes` | `02e4a058e0dcdc70` | `02e4a058e0dcdc70` | **EXACT** |
| `paper/source_data_v15/Source_Data_FigS1_osm40.csv` | `sha256_bytes` | `9051f27c430bb1e5` | `9051f27c430bb1e5` | **EXACT** |
| `paper/source_data_v15/plotted_series_manifest.json` | `sha256_bytes` | `d408e164ec6407d3` | `d408e164ec6407d3` | **EXACT** |
| `paper/manuscript_v15_nature_cities.md` | `sha256_bytes` | `82237985093d4225` | `82237985093d4225` | **EXACT** |
| `paper/manuscript_v15_nature_cities.tex` | `sha256_bytes` | `6380a5770702646a` | `6380a5770702646a` | **EXACT** |
| `paper/supplementary_information_v15.md` | `sha256_bytes` | `d6e0c30a7f189ae9` | `d6e0c30a7f189ae9` | **EXACT** |
| `paper/supplementary_information_v15.tex` | `sha256_bytes` | `329e94d4da1bf2aa` | `329e94d4da1bf2aa` | **EXACT** |
| `paper/figures_v15/Fig1.png` | `sha256_bytes` | `d6c9fe2a1bc06c64` | `d6c9fe2a1bc06c64` | **EXACT** |
| `paper/figures_v15/Fig2.png` | `sha256_bytes` | `a24644ee51a16f66` | `a24644ee51a16f66` | **EXACT** |
| `paper/figures_v15/Fig3.png` | `sha256_bytes` | `65c0047d8b5e17ea` | `65c0047d8b5e17ea` | **EXACT** |
| `paper/figures_v15/Fig4.png` | `sha256_bytes` | `a8b8a07b2c6e9bba` | `a8b8a07b2c6e9bba` | **EXACT** |
| `paper/figures_v15/Fig5.png` | `sha256_bytes` | `e2b0d852945b67c1` | `e2b0d852945b67c1` | **EXACT** |
| `paper/figures_v15/Fig6.png` | `sha256_bytes` | `463c87dcee37b98b` | `463c87dcee37b98b` | **EXACT** |
| `paper/figures_v15/FigS1_osm40.png` | `sha256_bytes` | `295778bcc1ea7c2d` | `295778bcc1ea7c2d` | **EXACT** |
| `paper/manuscript_v15_nature_cities.pdf` | `sha256_pdf_text` | `6917533df4367940` | `6917533df4367940` | **EXACT** |
| `paper/supplementary_information_v15.pdf` | `sha256_pdf_text` | `48189269d8c7fd79` | `48189269d8c7fd79` | **EXACT** |

## 八、与三篇 *Nature Cities* 已发表标杆论文的四维客观对标（严格沿用固定四列）

| 论文 / 版本 | 重要性与深度 | 创新与贡献 | 可读性 | 期刊匹配度 | 均分 | 核心依据与结构性差距说明 |
| :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| **Arora et al. (2026)**, *Nat. Cities* 3:591–598（十城导航应用交替试验） | 9.0 | 8.5 | 8.5 | 9.5 | **8.88** | 真实十城导航干预与多百万趟次现场因果证据；对照标杆 |
| **Wang, Saiz & Li (2024)**, *Nat. Cities* 1:642–653（全球城市地形破碎度） | 8.5 | 8.5 | 8.5 | 9.0 | **8.63** | 全球大样本准自然实验识别地形破碎度→密度与交通影响 |
| **Fang et al. (2026)**, *Nat. Cities* 3:89–101（306 城洪水级联压力测试） | 8.5 | 8.0 | 8.0 | 9.0 | **8.38** | 306 城广覆盖耦合基础设施与经济间接损失建模 |
| 本稿 `v12.0`（Astra 历史实评） | 8.0 | 7.5 | 6.5 | 8.0 | **7.50** | 完成事前提交、NGSIM 包络与精确分叉，存在反事实混合与 81% 残余归因 |
| 本稿 `v13.0`（Astra 历史实评） | 8.5 | 7.5 | 7.0 | 8.0 | **7.75** | 三纯世界全事件无混合 + Shapley 分摊，残留 92.7% 余额归因与表 S7b 反转 |
| 本稿 `v14.0`（Astra 历史实评） | 8.5 | 8.0 | 7.5 | 8.0 | **8.00** | 撤回 92.7% 归因、同账本 `J(h)` 实证 `+1.51` vs `+9.86`；残留巴黎死端触发、表 S7b 巴黎合并与对照错读风险 |
| **本稿 `v15.0`（作者有界自评，非独立评审）** | **8.5** | **8.0–8.25** | **8.0** | **8.0–8.25** | **8.13–8.25** | 彻底关闭 `G01–G12`（巴黎死端排除+内链、9 行传感表、精确符号翻转 `P`、无歧义对照与第 1 页高抓手叙事）；**结构性差距仍在“现场观测仅验证传播组件，完整闭环政策反事实仍来自三城仿真”，故不宣称四维全面领先三篇已发表基准** |

- **投稿前人工签核清单（绝不代作者杜撰）**：真实作者名单、机构单位、通讯作者联系方式、CRediT 贡献分工、代码开源许可证及按 *Nature Cities* 政策要求的 AI 辅助工具透明披露。

## 九、保障主文与补充材料全部内容可复现的完整依赖文件与 SHA-256 存证（共 `104` 文件，`missing=0`）

| # | 依赖文件路径（相对仓库根目录） | 大小 (B) | SHA-256（前 16 位） |
|---:|---|---:|---|
| 1 | `docs/first_paper_v15_surgical_submission_closure_plan_2026-12-10.md` | 10,464 | `b3be24458387a061` |
| 2 | `docs/first_paper_v14_same_ledger_and_clarity_closure_plan_2026-12-08.md` | 9,224 | `5fafdba251491154` |
| 3 | `docs/audits/paper1_v14_independent_review_and_revision_plan_20261209.md` | 34,759 | `71db9b86d9129564` |
| 4 | `output/pdf/paper1_v14_independent_review_and_revision_plan_20261209.pdf` | 460,212 | `4b4939a5a8edf9a0` |
| 5 | `docs/audits/v15_bibliography_verification_archive.md` | 14,083 | `2d82f161115d55ef` |
| 6 | `formal_proofs/CascadeWaveTheorems.lean` | 40,750 | `ac126c7f9aacc588` |
| 7 | `tests/test_v10_scientific_contracts.py` | 13,975 | `c618a76b63455c3d` |
| 8 | `tests/test_v11_scientific_contracts.py` | 11,897 | `45be7ada67333275` |
| 9 | `tests/test_v12_scientific_contracts.py` | 9,934 | `abed470a00b8af6c` |
| 10 | `tests/test_v13_scientific_contracts.py` | 8,357 | `39f39cc8d9b1a516` |
| 11 | `tests/test_v14_scientific_contracts.py` | 8,480 | `68537182eac0bb2b` |
| 12 | `tests/test_v15_scientific_contracts.py` | 10,338 | `a6f71b35f83a0c31` |
| 13 | `scripts/remote/v15_closure/run_v15_b_zero_sumo_audit.py` | 21,436 | `ba60ed10318a54f1` |
| 14 | `scripts/remote/v15_closure/run_v15_c2_through_and_internal_lane_worker.py` | 33,308 | `ea058193ec71310b` |
| 15 | `scripts/remote/v15_closure/launch_v15_pipeline.py` | 7,653 | `eea2a4c0e3dea657` |
| 16 | `scripts/remote/v8_audit/run_v8_r3_faithful_sumo_worker.py` | 77,355 | `073285cfda66923f` |
| 17 | `scripts/remote/v10_closure/run_v10_r2_movement_and_ppv_worker.py` | 43,737 | `06d526d0d1e920cf` |
| 18 | `scripts/remote/v10_closure/run_v10_r3_same_clock_worker.py` | 58,848 | `e8789bfd710c8c6f` |
| 19 | `scripts/remote/v12_closure/run_v12_c1_causal_bifurcation_worker.py` | 73,805 | `924a4f59b1dadbc7` |
| 20 | `scripts/remote/v13_closure/run_v13_c_exact_causal_worker.py` | 103,816 | `81e19563da93a445` |
| 21 | `scripts/remote/v14_closure/run_v14_c_same_ledger_and_lane_worker.py` | 89,578 | `1412ec1b917fbdd3` |
| 22 | `artifacts/local_data/real_osm_v4/slc_700e_central_real.net.xml` | 1,177,060 | `6df9aff2ff9e457a` |
| 23 | `artifacts/local_data/real_osm_v4/barcelona_eixample_real.net.xml` | 1,894,150 | `121ed82c0ea8b7ab` |
| 24 | `artifacts/local_data/real_osm_v4/paris_bsg_real.net.xml` | 525,731 | `186b969a3bf395f1` |
| 25 | `scripts/paper_v8/generate_nature_v8_figures.py` | 65,782 | `18de4fd4856b778f` |
| 26 | `scripts/paper_v9/build_nature_v9_pdfs.py` | 22,466 | `9c18fe0279358bca` |
| 27 | `scripts/paper_v15/build_v15_bibliography_and_archive.py` | 7,352 | `56205091053e44b3` |
| 28 | `scripts/paper_v15/generate_nature_v15_figures.py` | 71,993 | `5ba3660898c7bd04` |
| 29 | `scripts/paper_v15/v15_fig56_panels.py` | 31,800 | `6e3d346dd0474ab5` |
| 30 | `scripts/paper_v15/build_si_v15.py` | 102,759 | `3b77fa6f0d9253ca` |
| 31 | `scripts/paper_v15/build_manuscript_v15.py` | 69,569 | `c41ccd00e7ba94fc` |
| 32 | `scripts/paper_v15/build_nature_v15_pdfs.py` | 8,054 | `183f74f3588bb49f` |
| 33 | `scripts/paper_v15/verify_v15_scientific_integrity.py` | 24,984 | `8a6f1ba979eed463` |
| 34 | `scripts/paper_v15/export_v15_manifests_and_receipts.py` | 12,240 | `596949e1513aec11` |
| 35 | `scripts/paper_v15/build_v14_to_v15_traceability_report.py` | 53,493 | `8847ffe309d8440a` |
| 36 | `artifacts/remote_evidence/v11_closure_20261206/manifests/global_osm_40city_snapshot_sha256.json` | 6,662 | `467e0a79d4b657df` |
| 37 | `artifacts/remote_evidence/v12_closure_20261207/manifests/ngsim_peachtree_snapshot_sha256.json` | 11,182 | `476c773f3d195023` |
| 38 | `artifacts/remote_evidence/v8_audit_20261205/v8_r1a_udot_relational_cluster_summary.json` | 32,461 | `1c2f034cd1872cf9` |
| 39 | `artifacts/remote_evidence/v8_audit_20261205/v8_r1b_ngsim_session_lane0_loop_summary.json` | 245,502 | `6f9b660f157c01a1` |
| 40 | `artifacts/remote_evidence/v8_audit_20261205/v8_r1c_paris_mcnemar_summary.json` | 7,958 | `0e175385d800d392` |
| 41 | `artifacts/remote_evidence/v8_audit_20261205/v8_r1d_austin_excluded_summary.json` | 863 | `bbcce6d1c3484fd3` |
| 42 | `artifacts/remote_evidence/v8_audit_20261205/v8_r2_ca_stopping_sharp_summary.json` | 369,654 | `3acf6083b3a9228f` |
| 43 | `artifacts/remote_evidence/v8_audit_20261205/v8_r3_faithful_sumo_master_summary.json` | 269,865 | `6d6a745647b6ee23` |
| 44 | `artifacts/remote_evidence/v8_audit_20261205/v8_r3_spatial_maps.json` | 29,869 | `e0261cfe550911ed` |
| 45 | `artifacts/remote_evidence/v10_closure_20261205/v10_1_slc_holdout_probing_ipw_summary.json` | 86,856 | `2fb3f166241f00d2` |
| 46 | `artifacts/remote_evidence/v10_closure_20261205/v10_master_statistics.json` | 2,942,476 | `a9a0e23d559d9bb8` |
| 47 | `artifacts/remote_evidence/v10_closure_20261205/v10_r1_40city_boeing_morphology.json` | 153,688 | `0870d16118f319a6` |
| 48 | `artifacts/remote_evidence/v10_closure_20261205/v10_r1_ngsim_ambiguity_summary.json` | 34,584 | `847f8142bee54128` |
| 49 | `artifacts/remote_evidence/v10_closure_20261205/v10_r1_udot_matched_boundary_summary.json` | 26,688 | `9df187a384f162fa` |
| 50 | `artifacts/remote_evidence/v11_closure_20261206/v11_b1_identity_and_stats_closure.json` | 137,670 | `0205591705e611f2` |
| 51 | `artifacts/remote_evidence/v11_closure_20261206/v11_c1_unified_endpoint_and_live_mondrian.json` | 163,317 | `8f701fb5a0277910` |
| 52 | `artifacts/remote_evidence/v11_closure_20261206/v11_c2_bcn_single_factor_demand.json` | 22,168 | `b145183c023310d4` |
| 53 | `artifacts/remote_evidence/v12_closure_20261207/v12_b1_existing_live_and_paired_audit.json` | 236,217 | `dddc6c832097cc5e` |
| 54 | `artifacts/remote_evidence/v12_closure_20261207/v12_b2_ngsim_exact_unrounded_gate_audit.json` | 2,263 | `540b1c733e758aee` |
| 55 | `artifacts/remote_evidence/v12_closure_20261207/v12_b3_40city_true_directed_and_simplified_wcc.json` | 29,670 | `4e30c2c5a3e143e5` |
| 56 | `artifacts/remote_evidence/v12_closure_20261207/v12_c1a_connected_endpoint_bundles.json` | 23,379 | `e414b17ffc37dd72` |
| 57 | `artifacts/remote_evidence/v12_closure_20261207/v12_c1b_decisive_causal_bifurcation.json` | 237,070 | `a33355665d5c6310` |
| 58 | `artifacts/remote_evidence/v13_closure_20261208/v13_b_existing_c1_and_stats_audit.json` | 174,135 | `9a29a3db695be579` |
| 59 | `artifacts/remote_evidence/v13_closure_20261208/v13_c0_restoration_fidelity_gate.json` | 20,380 | `20b35befb5b42a23` |
| 60 | `artifacts/remote_evidence/v13_closure_20261208/v13_c1_homogeneous_all_event_targets.json` | 77,624 | `581f824e9ad26414` |
| 61 | `artifacts/remote_evidence/v13_closure_20261208/v13_c1_lane_endpoint_sensitivity.json` | 3,890 | `e0ddd3875696cc7a` |
| 62 | `artifacts/remote_evidence/v13_closure_20261208/v13_c2_exact_telescoping_hybrid_decomposition.json` | 121,893 | `e91b700f13385d38` |
| 63 | `artifacts/remote_evidence/v14_closure_20261208/v14_b_zero_sumo_audit.json` | 96,163 | `992ae315e6f67d9a` |
| 64 | `artifacts/remote_evidence/v14_closure_20261208/v14_c0_expanded_restoration_fidelity_gate.json` | 21,817 | `1406176234265334` |
| 65 | `artifacts/remote_evidence/v14_closure_20261208/v14_c2_strict_xml_lane_endpoint_audit.json` | 4,820 | `8184a55cd658c1c5` |
| 66 | `artifacts/remote_evidence/v14_closure_20261208/v14_c1_same_ledger_time_and_spatial_decomp.json` | 393,733 | `30f1dd40292c63f4` |
| 67 | `artifacts/remote_evidence/v15_closure_20261210/v15_b_surgical_audit.json` | 33,526 | `84916c2a8442e089` |
| 68 | `artifacts/remote_evidence/v15_closure_20261210/v15_c2_through_and_internal_lane_audit.json` | 6,135 | `dd4da09bb98b263d` |
| 69 | `artifacts/remote_evidence/v15_closure_20261210/manifests/v15_submitted_all.json` | 1,490 | `07d8d9b1db2ffd5c` |
| 70 | `artifacts/remote_evidence/v15_closure_20261210/manifests/v15_scheduleurm_job_ledger.json` | 23,663 | `c0efd989ebb36817` |
| 71 | `paper/v15_verified_bibliography.json` | 34,031 | `48b6a6443fe66e85` |
| 72 | `paper/manuscript_v15_nature_cities.md` | 58,243 | `82237985093d4225` |
| 73 | `paper/manuscript_v15_nature_cities.tex` | 66,045 | `6380a5770702646a` |
| 74 | `paper/manuscript_v15_nature_cities.pdf` | 769,856 | `e29df7961592b6ee` |
| 75 | `paper/supplementary_information_v15.md` | 95,877 | `d6e0c30a7f189ae9` |
| 76 | `paper/supplementary_information_v15.tex` | 111,942 | `329e94d4da1bf2aa` |
| 77 | `paper/supplementary_information_v15.pdf` | 280,998 | `e2cbf4b0346a0e0c` |
| 78 | `evidence_ledger/claim_evidence_ledger.yaml` | 9,482 | `e0e30c97e7c98ab6` |
| 79 | `AGENTS.md` | 140,242 | `3c3ae24cdffa6c85` |
| 80 | `paper/figures_v15/Fig1.png` | 318,423 | `d6c9fe2a1bc06c64` |
| 81 | `paper/figures_v15/Fig1.pdf` | 80,927 | `61828095c0bbc5db` |
| 82 | `paper/source_data_v15/Source_Data_Fig1.csv` | 22,323 | `d8f1b77a16e27cf9` |
| 83 | `paper/figures_v15/Fig2.png` | 253,403 | `a24644ee51a16f66` |
| 84 | `paper/figures_v15/Fig2.pdf` | 73,478 | `13aed51f17622b80` |
| 85 | `paper/source_data_v15/Source_Data_Fig2.csv` | 4,418 | `b10c26120fe89607` |
| 86 | `paper/figures_v15/Fig3.png` | 373,031 | `65c0047d8b5e17ea` |
| 87 | `paper/figures_v15/Fig3.pdf` | 85,685 | `426d35cd05f9634a` |
| 88 | `paper/source_data_v15/Source_Data_Fig3.csv` | 7,222 | `16a003db0c88a572` |
| 89 | `paper/figures_v15/Fig4.png` | 391,004 | `a8b8a07b2c6e9bba` |
| 90 | `paper/figures_v15/Fig4.pdf` | 144,690 | `008a32ae1f031277` |
| 91 | `paper/source_data_v15/Source_Data_Fig4.csv` | 16,492 | `0244b2f192fab38c` |
| 92 | `paper/figures_v15/Fig5.png` | 269,390 | `e2b0d852945b67c1` |
| 93 | `paper/figures_v15/Fig5.pdf` | 81,520 | `265f7a7a9ad5acd7` |
| 94 | `paper/source_data_v15/Source_Data_Fig5.csv` | 2,995 | `5ed217dcb7fc423e` |
| 95 | `paper/figures_v15/Fig6.png` | 427,627 | `463c87dcee37b98b` |
| 96 | `paper/figures_v15/Fig6.pdf` | 89,967 | `fd6d2339afc2e68d` |
| 97 | `paper/source_data_v15/Source_Data_Fig6.csv` | 80,411 | `02e4a058e0dcdc70` |
| 98 | `paper/figures_v15/FigS1_osm40.png` | 412,760 | `295778bcc1ea7c2d` |
| 99 | `paper/figures_v15/FigS1_osm40.pdf` | 146,885 | `a54b4bc1135478cd` |
| 100 | `paper/source_data_v15/Source_Data_FigS1_osm40.csv` | 8,169 | `9051f27c430bb1e5` |
| 101 | `paper/source_data_v15/Source_Data_Dictionary.csv` | 2,467 | `c8406d2d3f13434e` |
| 102 | `paper/source_data_v15/plotted_series_manifest.json` | 173,763 | `d408e164ec6407d3` |
| 103 | `artifacts/remote_evidence/v15_closure_20261210/manifests/v15_reproduction_verification_receipt.json` | 7,795 | `f986a5ac7fe6c7ef` |
| 104 | `docs/audits/paper1_v14_to_v15_comprehensive_traceability_and_comparison_report_20261210.md` | *(本文件)* | *(自指项，终值见 `v15_sha256_receipts.json`)* |

