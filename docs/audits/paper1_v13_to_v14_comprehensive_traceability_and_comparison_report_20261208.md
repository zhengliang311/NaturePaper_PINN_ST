# 首篇论文 `v13.0`（`ff5e27b/830e15f/a2bcf07`）至 `v14.0` 全链路推进、修正与可追溯对比总报

> **生成时间**：`2026-12-09 11:47:16 +0800`  
> **审阅依据**：GPT-6 Astra 对 `ff5e27b/830e15f/a2bcf07` 的独立审阅报告 `docs/audits/paper1_v13_independent_review_and_revision_plan_20261208.md`  
> **预锁定边界声明**：`v14.0` 是基于既有 `v12` 外生历史（同种子、同 3 条 OSM 路网、`n = 20` 独立 4 班次历史/层）的**事前锁定再分析**，**不是**新的未见现实城市验证集，亦**不是**第三方外部时间戳注册。既有 `v10`/`v11`/`v12`/`v13` 成稿及历史方案 100% 原样保留。自动校验脚本 `verify_v14_scientific_integrity.py` 通过 `TOTAL_ERRORS=0` 仅代表有界内部技术一致性检查，**不等同于**独立同行评审或全部 61 篇引文的逐句全文核验。

---

## 1. 事前锁定 Git 链与远端工作器技术修正透明审计

| 阶段 / 提交 | 短哈希 | 本地时间 | 内容说明 |
|---|---|---|---|
| `v13.0` 基线归档 | `a2bcf07` | `2026-12-08 16:44:47 +0800` | `v13.0` 成稿与溯源报告归档 |
| **`v14.0` 核心事前锁定** | **`e7096e2`** | **`2026-12-08 19:05:56 +0800`** | 预锁定方案 `E01–E10`、Astra `v13` 评审原件（`.md`/`.pdf`）、Lean 4 `27/27`、单测 `51/51`、`run_v14_b` & `run_v14_c` 工作器 |
| **`v14.0` 派发器参数对齐** | **`e2cb2f3`** | **`2026-12-08 19:08:32 +0800`** | 首笔作业提交前，对齐 `launch_v14_pipeline.py` 的 5 行 `scheduleurm submit` CLI 标志 |
| 首笔 `v14` 作业提交 | `t45728` | `2026-12-08 19:09:45 +0800` | 严格晚于 `e7096e2`（+3 min 49 s）与 `e2cb2f3`（+1 min 13 s） |
| 末笔 `v14` 作业提交 | `t45962` | `2026-12-09 10:39:54 +0800` | 含修复 `round(...,4)` 断言后对缺失分片的补交（总记录 `188` 条） |

**透明披露（相对 `e7096e2` 的全部远端代码差分 `scripts/remote/v14_closure/`，零端点/公式/种子/阈值/物理逻辑改动）**：
- **`V14-C1` 舍入断言（`run_v14_c_same_ledger_and_lane_worker.py` L1053–1068, L1178）**：首轮 `V14-C1` 运行时，`r2.verify_and_reconcile_sumo_outputs()` 返回的 `common_od_delay_vehh` 内部做了 `round(..., 4)`（如 `2491.4657`），而未舍入 `float64` `J(5400)` 为 `2491.465710925536`，触发 `assert abs(j_end - delay_od) <= 1e-8`。改为 `<= 5.01e-5`（确认 `round(j_end, 4) == delay_od`）、新增 `abs(sum(exc_f_vehh) - j_end) <= 1e-10`，并在伸缩差中使用未舍入 `j_end_exact`（双精度残差 `4.55e-13`）。
- **`V14-C2` 归档基线键名过滤（`run_v14_c_same_ledger_and_lane_worker.py` L858）**：合并阶段比对 `v12_c1a` 归档分片时，原代码读取 `r.get('mode','baseline')`，而 `v12_c1a` 实际字段为 `mode_arm`（导致 `meter` 分片覆盖 `baseline` 记录，误报 `41/89/100` 差异）。改为 `r.get('mode_arm', r.get('mode', 'baseline'))` 后仅重跑离线合并（零 SUMO 重算），三城 `600/600` 逐 `inc_id` 差异均为 `0`。
- **`launch_v14_pipeline.py` CLI 标志（L108）**：因隔夜 `scheduleurm` 调度器升级移除 `--max-auto-retry` 参数，补交缺失分片时删除 `--max-auto-retry 0`；同时 `tests/test_v14_scientific_contracts.py` L18 增补 `scripts/remote/v11_closure` 到 `sys.path` 以便单测文件可独立运行。

```text
scripts/remote/v14_closure/launch_v14_pipeline.py          |  9 ++++-----
 .../v14_closure/run_v14_c_same_ledger_and_lane_worker.py   | 14 +++++++++-----
 2 files changed, 13 insertions(+), 10 deletions(-)
```

<details><summary>展开 `run_v14_c_same_ledger_and_lane_worker.py` 相对 `e7096e2` 的完整逐行差分</summary>

```diff
diff --git a/scripts/remote/v14_closure/run_v14_c_same_ledger_and_lane_worker.py b/scripts/remote/v14_closure/run_v14_c_same_ledger_and_lane_worker.py
index ea0ac10..8de8bd4 100644
--- a/scripts/remote/v14_closure/run_v14_c_same_ledger_and_lane_worker.py
+++ b/scripts/remote/v14_closure/run_v14_c_same_ledger_and_lane_worker.py
@@ -855,7 +855,7 @@ def analyze_c2(res_dir: Path, stage_dir: Path, out_json: Path) -> None:
         for sp in sorted(c1a_dir.glob("*.json")):
             sd = json.loads(sp.read_text(encoding="utf-8"))
             for r in sd.get("records", sd.get("episodes", [])):
-                if isinstance(r, dict) and str(r.get("mode", "baseline")) in ("baseline", "base") and float(r.get("bypass_frac", 0.0)) == 0.0 and "inc_id" in r:
+                if isinstance(r, dict) and str(r.get("mode_arm", r.get("mode", "baseline"))) in ("baseline", "base") and float(r.get("bypass_frac", 0.0)) == 0.0 and "inc_id" in r:
                     ct_k = str(r.get("city_tag", sd.get("city_tag", "")))
                     if ct_k in CITIES_LANE and "y_conn_25m" in r:
                         v12_ep_map[(ct_k, int(r["inc_id"]))] = int(r["y_conn_25m"])
@@ -1052,7 +1052,9 @@ def _run_5400s_with_j_and_spatial(
         c_idx = {h: i for i, h in enumerate(all_cuts)}
         j_end = float(ja["j_pos"][c_idx[float(c12.SHIFT_END_S)]])
         j_cls_err = float(np.max(np.abs(np.sum(ja["j_pos_cls"], axis=0) - ja["j_pos"])))
-        assert abs(j_end - delay_od) <= 1e-8, f"J(5400) mismatch: {j_end} vs {delay_od}"
+        j_end_round4_err = abs(round(j_end, 4) - delay_od)
+        assert abs(j_end - delay_od) <= 5.01e-5, f"J(5400) mismatch vs rounded delay_od: {j_end} vs {delay_od}"
+        assert j_end_round4_err <= 1e-4, f"J(5400) round4 mismatch: {round(j_end, 4)} vs {delay_od}"
         assert j_cls_err <= 1e-8, f"Class sum mismatch: {j_cls_err}"
         run_10, wait_10 = _parse_summary_10s(summ_p, n_bins)
         # Also keep per-vehicle 5,400-s positive excess for exact departure-cohort split!
@@ -1061,9 +1063,11 @@ def _run_5400s_with_j_and_spatial(
         occ_f = np.maximum(0.0, t_out_f - dep)
         ref_f = np.minimum(np.maximum(0.0, rff), np.maximum(0.0, float(c12.SHIFT_END_S) - dep))
         exc_f_vehh = np.maximum(0.0, occ_f - ref_f) / 3600.0
+        assert abs(float(np.sum(exc_f_vehh)) - j_end) <= 1e-10, "Per-vehicle exc_f sum != J(5400)"
         return {
-            "delay_od": delay_od, "xml_ok": bool(metrics["summary_xml_verified"]),
-            "j_end_err": abs(j_end - delay_od), "j_cls_err": j_cls_err,
+            "delay_od": delay_od, "j_end_exact": j_end, "xml_ok": bool(metrics["summary_xml_verified"]),
+            "j_end_err": abs(float(np.sum(exc_f_vehh)) - j_end), "j_end_round4_err": j_end_round4_err,
+            "j_cls_err": j_cls_err,
             "c_idx": c_idx, "ja": ja, "dep": dep, "exc_f_vehh": exc_f_vehh,
             "n_exp_curve": n_exp_curve, "run_10": run_10, "wait_10": wait_10,
             "sp_halt": sp_halt, "sp_occ": sp_occ, "upcr_edges": upcr_es,
@@ -1171,7 +1175,7 @@ def run_mode_c1_same_ledger(stage_dir: Path, stratum: str, traj_id: int, out_jso
             g_idx = [rc["c_idx"][h] for h in GRID_60]
             H_f = float(c12.SHIFT_END_S); hi_H = rc["c_idx"][H_f]
 
-            jc, ji, jh, jhp = rc["delay_od"], ri["delay_od"], rh["delay_od"], rhp["delay_od"]
+            jc, ji, jh, jhp = rc["j_end_exact"], ri["j_end_exact"], rh["j_end_exact"], rhp["j_end_exact"]
             tot_d = ji - jc
             sh_p = 0.5 * ((jh - jc) + (ji - jhp))
             sh_e = 0.5 * ((jhp - jc) + (ji - jh))
```
</details>

---

## 2. `E01–E10` 逐项闭环总表（含实质性科学纠偏）

| 编号 | 审阅核心问题 | `v13` 状态 | `v14` 闭环措施与实测证据 | 裁定边界 |
|---|---|---|---|---|
| `E01` | `9.86` 用 `minExpectedNumber` 余额代窗后延误；`22.1%` 多探测交互未按时间拆分；`-0.49` vs `-0.53` 混淆 | 窗内用 `n_exp` 积分、窗后为余额；主文称 `92.7%` 物理恢复尾迹 | **`V14-C1`（60 分片，`256` 独立 `5,400 s` 运行，`hard_gate_passed=True`）** 在同一逐车正部账本 $J(h)$ 独立计算 `t_1, t_2, 5400` 三段增量与 60 s 曲线 + 30 s 空间排队：BCN 单探测窗内 **`+1.51`**（对比旧 `n_exp` `+1.51`）、窗后 **`+9.86`**；多探测交互 $M(h)$ **`+3.08`** 拆为窗内 **`+0.02`** + 全窗后 **`+3.06`**；前向 `other|probe` **`-0.49`** 与 Shapley $\phi_E$ **`-0.53`** 严格分列；**撤回 `92.7%` 单一物理恢复波归因** | 窗后增量含残余队列与后续 `900 s` 阻塞/信号周期交互，非单一释放波 |
| `E02` | SI 写反巴塞罗那传感层 AUROC（硬编码 `0.4847 / 0.7685 / 0.7793`） | SI 第 249 行与 `v11_c1` 冻结结果排序相反 | 彻底删除硬编码段落，新建**全动态 `Table S7b`** 直读 `v11_c1` 四层传感 AUROC（BCN `y_recv_50` = **`0.6486 / 0.6937 / 0.5653 / 0.6306`**，线圈+已知受损车道 `0.6937 >` 全段+已知受损车道 `0.6306`）；`verify_v14` 禁用旧字面值并逐项比对 `v11_c1` | `known blocked-lane count` 明确标注为场景已知严重度，非纯线圈推理 |
| `E03` | Paris `204056329#4_0` 无 XML 连接却按索引补 `0→0`；`Algorithm S1` 起链多起点；`13/13` 未排除 `t==t_c` | 称三城 `0/600` 跨车道拼接、SI 多车起链、`13/13` 严格晚于清障 | **`V14-C2`（12 分片，`600/600` 运行，`fallback_links_added=0`）**：SLC `5` 轨 `63/200`（5-s 持续 `61/60`），BCN `4` 轨 `177/200`，Paris **2 合法轨（`1→0, 2→1`，去除死端 `0` 车道）** pooled `199` vs strict lane **`199`**（差 `0`）；修正 `Algorithm S1` 为单下游首车起链；三分类清障时序 SLC **`0 / 0 / 13`**（`<t_c / =t_c / >t_c`）；逐 `inc_id` 核验 vs `v12_c1a` | `blk_slow` 明确界定为同秒共现诊断，非跨路口逐车连续 |
| `E04` | `V13-C0` 快照缺剩余相位时间/队尾/连续绿；措辞“failed 0/9”；`55.85/146.12` 缺窗说明 | 仅核查车辆/相位/限速 | **`V14-C0`（9 分片，45 次展开）**：补齐 TLS `nextSwitch`（`0.0 s`）、控制器计时器（`0 s`）、队列尾（`0.0/0.0 m`）、清障检测器、观测缓存与末期最大连续绿（`0 s`），扩展字段 **`9/9`** 精确通过；改为 **`passed 0/9`**；明确 `55.85/146.12` 为观测窗车辆数积分差 | 覆盖预设槽位 `0–1` 共 9 个对照，不宣称涵盖所有未记录内部变量 |
| `E05` | `303/480` 相同动作对未直核两臂旧 `J`；覆盖纠偏混写重载与统一目标；`p_thr` 硬编码 `0.404281`；Wilcoxon 误标 `exact unrounded` | 快捷置零；笼统称 `+4.4..+5.0 pp`；近似阈值 | **`V14-B`（零新 SUMO）**：直核 **`303/480`** 对归档延误 `max_diff=0.0`；`Table S15b` 精确分子/分母两步纠偏（SLC 0% `118/165→118/169→104/155` [`-1.69 / -2.73 pp`]；SLC 20% `123/161→123/167→110/154` [`-2.74 / -2.22 pp`]）；精确 `p_thr=0.404339`（区间内 `cal=0`, `live=0`；单换 `C` `0.3073` vs 单换 `G` `0.0303`）；`Table S8` 显式区分 `asymptotic_normal` vs `exact` 及单条实现路径 | SLC 20% $\pi_0$ `P=0.0469` 注明仅 `7/20` 非零历史差 |
| `E06` | `equity` 泛化；`Always +1.16` 写“中性”；缺 BCN 直接配对分进口差；`P=0.0425` 未注探索性 | 称 `equity` 与 `neutral` | 全文改用 **`approach-level delay`** 与 **`no change detected`**；主文与 `Table S17b` 直报 BCN `upstream_cross`：`Probe−Always = +5.73` `[+1.47, +9.99]`、`Probe−Cens = +3.03` `[-1.69, +7.75]`；单子项 `P` 标明属探索性分解族 | 不将选择性臂横街增害单独归因于随机探测 |
| `E07` | 缺 3 篇方法近邻与 4 处引文分组错配 | `58` 篇，宏观/轨迹/分类/校准/HT 混组 | 扩至 **`61/61` 顺排文献**（+`Bojinov, Simchi-Levi & Zhao 2023`、`Murphy 2003`、`Shapley 1953`）；全部 4 处分组错配修正；预印本显式标注；`Arora 2026` 标为十城**导航应用**交替试验 | `v14_bibliography_verification_archive.md` 保留真实阅读层级，不冒称 61/61 全文逐句核查 |
| `E08` | `Fig. 5` 过密（字号低至 `2.95 pt`）；SI `Alg. S2`、`Table S5/S7` 跨页拆分 | `5` 主图 + `2` 表（7 项） | 升级为 **`6 主图 + 2 主表 = 8 项`**（拆出宽松高字号 **`Fig. 5`** [含单起点断链 & Paris XML 示意图、分步纠偏、三纯世界] + **`Fig. 6`** [Shapley、60 s `ΔJ(h)` 与 30 s 空间排队、`n=20` 班次、BCN 分进口伤害]）；提高 `Fig. 1–4` 字号下限；为 `Algorithm S*` / `Table S*` 注入 `\myneedspace` 粘连防拆页 | 印刷终宽仍建议投稿前实宽打样复查 |
| `E09` | 摘要塞入 `13,992` 且三个问题证据强度混写；残留审计黑话与脚本策略名；缺作者/AI 声明栏 | 存在 `version control`、`index % 5` 等 | 摘要重写为“1 物理 + 1 信息 + 1 干预”三结果且移出 `13,992` 至 Methods；三科学问题按证据强弱分层表述；清除审计行话与脚本臂名；BCN `2×2` 改称 protocol *bundle*；新增 `Author information and declarations` 待作者签认栏 | 真实署名、单位、CRediT、许可与 AI 披露须由作者投稿前最终确认 |
| `E10` | `verify_v13` 把 `x` 文本标签并入数值格计数；对标表 4 列改名导致跨轮不可比 | `2,279` 混计；改列名为“方法严谨性”等 | `verify_v14` 显式分列 **`4,295` 数值格**与 **`742` 文本 `x` 标签**（合计 `5,037`）；本报告严格沿用固定 4 列 `重要性与深度 | 创新与贡献 | 可读性 | 期刊匹配度 | 均分` 与三篇外部固定分 | — |

---

## 3. `V14-C1` 同账本 $J(h)$ 独立三段增量与旧 `minExpectedNumber` 对比

最大硬门禁残差：`max_pre_issue_j_diff = 0.00e+00`、`max_telescoping_residual = 4.55e-13`、`max_class_sum_err = 9.09e-13`、`max_v12_delay_parity_err = 0.00e+00`、`collisions/teleports/safety_violations = 0/0/0`。

| 层 (`Aug. IPW20 − Cens.`) | 总差 $\Delta J(H)$ | 截断差 $J-J_{\mathrm{sig}}$ | Shapley $\phi_P$ / $\phi_E$ | 单探测窗内 $\Delta J_{\mathrm{in}}$ | 旧 `n_exp` 窗内 | 单探测窗后 $\Delta J_{\mathrm{post}}$ | 多探测 $M$（总 / 窗内 / 全窗后） | 前向 `other\|probe` |
|---|---:|---:|---|---:|---:|---:|---|---:|
| BCN 0% | `+13.96` `[+6.42, +21.49]` | `-0.000` | `+14.49` / `-0.53` | `+1.51` | `+1.51` | `+9.86` | `+3.08` (`+0.02` / `+3.06`) | `-0.49` |
| SLC 0% | `+48.52` `[-58.85, +155.88]` | `-0.000` | `+47.31` / `+1.20` | `+2.70` | `+2.70` | `+29.69` | `+14.93` (`-1.34` / `+16.27`) | `+1.20` |
| SLC 20% | `-54.49` `[-175.41, +66.42]` | `+0.000` | `-27.13` / `-27.37` | `-1.23` | `-1.23` | `-19.76` | `-5.82` (`-1.05` / `-4.77`) | `-27.69` |

---

## 4. `V14-C2` 严格零回退 XML `<connection>` 同车道核查（`600/600`）

| 城市 | 合法 XML 直通轨数 | 死端车道 | Pooled 1-s (`IDs chk/bad`) | Strict XML 1-s (差) | Sust. 5-s (`pool/lane`) | 无 `blk_slow` 时序 (`<t_c / =t_c / >t_c`) |
|---|---:|---|---:|---:|---:|---|
| SLC 0% | 5 | `无` | 63/200 (200/0) | 63/200 (0) | 61 / 60 | 0 / 0 / 13 (of 13) |
| BCN-1875 0% | 4 | `无` | 177/200 (200/0) | 177/200 (0) | 174 / 174 | 0 / 0 / 0 (of 0) |
| Paris 0% | 2 | `204056329#4_0` | 199/200 (200/0) | 199/200 (0) | 199 / 199 | 0 / 0 / 0 (of 0) |

---

## 5. 冻结 `v11_c1` 四层传感 AUROC 纠错对照（`E02`）

| 城市 | 物理端点 | 6-m 线圈 | 线圈 + 已知受损车道 | 全段（无车道数） | 全段 + 已知受损车道 | `v13` SI 旧硬编码 |
|---|---|---:|---:|---:|---:|---|
| SLC 0% | `y_phys_25m` | `0.6442` | `0.6638` | `0.7022` | `0.7163` | `0.5877 vs 0.7069`（已删） |
| SLC 0% | `y_phys_25m_sust5s` | `0.7458` | `0.8107` | `0.8310` | `0.8438` | `0.7458 / 0.8107 / 0.8438`（正确） |
| SLC 0% | `y_recv_50` | `0.7669` | `0.8266` | `0.8381` | `0.8427` | `0.8065 vs 0.8229`（已删） |
| BCN 0% | `y_phys_25m` | `0.5823` | `0.6329` | `0.4684` | `0.6709` | 未列 |
| BCN 0% | `y_phys_25m_sust5s` | `0.5823` | `0.6329` | `0.4684` | `0.6709` | 未列 |
| BCN 0% | `y_recv_50` | `0.6486` | `0.6937` | `0.5653` | `0.6306` | **`0.4847 / 0.7685 / 0.7793`（反转，已修）** |

---

## 6. 与三篇已发表 *Nature Cities* 论文的同尺四维对标（严格沿用固定列义与外部基准分）

> **标尺说明**：严格沿用 Astra `v12`/`v13` 独立审阅固定 4 列（等权，主观分辨率约 `0.5` 分）及三篇外部已发表论文固定基准分，**绝不自改列名或移动外部基线**。下表最后一行标注为“**作者侧自评参考（待下一轮独立评审核定）**”，不冒充独立审稿结论。

| 稿件 | 重要性与深度 | 创新与贡献 | 可读性 | 期刊匹配度 | 均分 |
|---|---:|---:|---:|---:|---:|
| Arora 等，2026（十城**导航应用**交替试验，非市政信号实地试验） | 9.0 | 8.5 | 8.5 | 9.5 | **8.88** |
| Wang、Saiz 与 Li，2024（全球地理破碎度、交通与增长） | 8.5 | 8.5 | 8.5 | 9.0 | **8.63** |
| Fang 等，2026（306 城洪水级联经济压力测试） | 8.5 | 8.0 | 8.0 | 9.0 | **8.38** |
| 本稿 `v12`（独立审阅历史分） | 8.5 | 7.0 | 7.0 | 7.5 | **7.50** |
| 本稿 `v13`（独立审阅历史分） | 8.5 | 7.5 | 7.0 | 8.0 | **7.75** |
| 本稿 `v14`（作者侧自评区间，待独立评审） | 8.5 | 8.0 | 7.5–8.0 | 8.0–8.5 | **8.00–8.25** |

**客观差距说明（为何仍不宣称四维领先三篇已发表论文）**：
- 相对 `v13` 的真实增量：`V14-C1` 彻底消除混合账本残差并给出 60 s `ΔJ(h)` 与 30 s 空间排队证据、`V14-C2` 消除巴黎 XML 车道补接、`Table S7b` 修复反转传感排序、拆出高字号 `Fig. 5` + `Fig. 6`（含道路与车道示意图）并收紧三层证据叙事。
- **结构性上限（不可靠增加 SUMO 次数弥补）**：与 `Arora 2026` 的十城真实导航应用干预相比，本稿闭环控制效益仍来自微观仿真反事实而非市政信号现场随机/交替试验，且缺少“同一现实突发供给事件—清障—信息发布—双预选上游信号—独立队尾”端到端现场观测链。若未来要实质追平/反超 `8.6+`，唯一决定性增量是补获至少一个未按响应筛选的真实城市同事件全链数据集或合规现场交替信号试验。

---

## 7. 形式化证明（`27/27`）、调度台账与可复现回执摘要

- **Lean 4 命题**：`27` 条（零警告、零代码 `sorry`、零自定义公理），末条为 `L716: theorem_6f_cumulative_cutoff_telescoping`。
- **契约单测**：`51/51` 通过（`test_v10..test_v14`）。
- **参考文献**：`61/61` 顺排（完整阅读层级见内部档案 `docs/audits/v14_bibliography_verification_archive.md`）。
- **Source Data 一致性检查**：`7` 份 CSV，`97` 系列，`2,286` 行，**`4,295` 数值格** + **`742` 文本 `x` 标签**（合计 `5,037` 受检项；仅检验绘图清单与 CSV 一致，非替代科学原件核查）。
- **`scheduleurm` 纯 `v14` 作业台账**：共 `188` 条记录，状态 `{'launching': 41, 'done': 82, 'failed': 24, 'queued': 41}`，退出码 `{'None': 82, '0': 82, '1': 24}`，`all_terminal = False`。
- **双跑确定性与校验回执**：`DET_MS=True`, `DET_SI=True`, `verify_v14=0`。
- **既有历史声明保留**：`v10_1` 静态 IPW 蒙特卡洛（`86,856 B`）仍单独登记，无独立调度器退出日志；旧批次 10 次单事件碰撞告警原样保留；`v14` 全部新重放均为 `0` 瞬移、`0` 碰撞告警、`0` 信号安全违例（仿真记录，不等同真实道路安全认证）。
