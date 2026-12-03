# `NaturePaper_PINN_ST` 首篇论文重构研究方案（v3.0 单核真实多城破局版，2026-11-30 批准）

> **状态**：已获用户正式确认与批准（2026-11-30）。  
> **目标期刊**：首选 ***Nature Cities***，备选 ***Nature Communications***。  
> **配套执行管线**：[`docs/first_paper_v3_execution_pipeline_2026-11-30.md`](first_paper_v3_execution_pipeline_2026-11-30.md)  
> **历史边界**：过去人工网络合成实验（旧 400 事件、256 库存、旧人工图表与 Pure-PINN 尝试）永久退出新首篇主文、补充材料与科学 Source Data；第二篇（守恒可微 LTM/CTM + 神经事故/改道闭合）延后至首篇投稿后独立启动。

---

## 一、核心科学定位与单核主线

- **拟定英文题目方向**：*Post-clearance spillback shadows, observability blind zones, and intervention boundaries of localized urban road disruptions*
- **中文主线**：局部城市道路供给冲击的**清障后回溢阴影**、**观测盲区**与**干预边界**。
- **战略精简**：取消旧版对称“双核心驱动”与首篇 Pure-PINN 负担。唯一主核为**真实多城供给冲击的级联传播物理、信息可观测盲区与可行动干预相变边界**；精确连续 LWR/LTM 与保守观测外包界作为理论解析发动机，两座经实测校准的干净真实城市 SUMO 数字孪生子网作为合法安全干预反事实平台。

---

## 二、三大可证伪科学假设与物理定律（H1 / H2 / H3）

| 假设 | 核心科学命题与物理机理 | 核心数学对象与无量纲量 | 诚实证伪 / 回退条款 |
|---|---|---|---|
| **H1（清障后回溢阴影与无量纲相变边界）** | 局部供给冲击是否引发跨路口级联，不仅取决于静态累计供需赤字与可用存储之比，还受控于反向激波速 $w$、释放波追赶速度、信号周期脉冲与初始饱和度组成的**波动传播记忆**。这导致相当比例的真实城市供给冲击在**局部物理清障之后仍继续向上游扩散（Post-Clearance Spillback Shadow）**，且不同城市与尺度的事件在无量纲相平面上呈现一致临界边界。 | • 静态存储赤字数：$\Phi = \frac{\int_{t_0}^{t_c}[d(t)-c_{\mathrm{eff}}(t)]_+\,dt}{K_{\mathrm{avail}}}$<br>• 波动记忆—清障追赶比：$\Theta_{\mathrm{mem}} = \frac{L_k / w_{\mathrm{eff}}}{t_c - t_0}$（结合绿信比 $\gamma$ 与初始饱和度 $x_0$）<br>• 清障后阴影时长 $\Delta t_{\mathrm{shadow}} = \max\{0, t_{\mathrm{peak\_up}} - t_c\}$ 与额外跨越上游站数 $\Delta K_{\mathrm{post}}$ | 若多城真实数据中清障后上游继续扩散比例极低（如 $<5\%$）或静态 $\Phi$ 已与波动记忆判据精度无显著差异，则诚实报告静态判据充分域，绝不筛例或事后改阈值。 |
| **H2（观测盲区与信息—行动视界反转）** | 传感器间距 $L_{\mathrm{det}}$、采样聚合周期 $\Delta t_{\mathrm{agg}}$ 与事件上报交付延迟 $\tau_{\mathrm{report}}$ 共同定义物理盲区时长 $\tau_{\mathrm{blind}}$。当 $\tau_{\mathrm{blind}}$ 逼近或超过跨路口回溢到达时间 $T_{\mathrm{cascade}}$ 时发生**信息—行动视界反转**：系统在回溢锁死上游前处于物理因果盲区，单纯增加预测模型复杂度无法突破该物理信息下界。 | • 物理盲区时长：$\tau_{\mathrm{blind}} = \frac{L_{\mathrm{det}}}{w} + \Delta t_{\mathrm{agg}} + \tau_{\mathrm{report}}$<br>• 可行动提前量：$\Lambda_{\mathrm{act}} = T_{\mathrm{cascade}} - (\tau_{\mathrm{blind}} + \tau_{\mathrm{exec}})$<br>• 严格因果信息阶梯：`Info-0`（常态+几何）$\to$ `Info-1`（边界计数）$\to$ `Info-2`（+占有率/速度）$\to$ `Info-3`（+事件初报）$\to$ `Info-4`（高频实测相位与状态上界） | 若常规 5–15 min 监测网在绝大多数真实跨口级联前均具充足正提前量（$\Lambda_{\mathrm{act}} > 10\text{ min}$），则将贡献精确界定为传感密度与延迟的定量阈值图谱。 |
| **H3（局部微调上限 vs. 波前上游截流的干预相变与公平边界）** | 在二维真实信号网络中存在两类本质不同的干预机制：**Regime A（局部单周期受阻绿时微调）**受排队凸性（$W(R)\propto R^2$）与共享车道阻塞约束，净收益极小且存在未观测清障增害；**Regime B（波前到达上游关键交叉口前的多周期上游截流防锁死，Wave-Aware Upstream Gating）**通过阻断**非工作守恒的跨方向交叉口锁死**，在完整尝试需求账本下显著降低全网总延误，同时伴随明确的被截流方向代价 Pareto 公平前沿，并在信息延迟越过 $\tau_{\mathrm{blind}}$ 后收益断崖式塌缩甚至转为增害。 | • 完整尝试需求有限时域总延误（含未进入外部排队与未完成行程，固定分母）：$D_H^\pi = \int_0^H [A(t-T_{\mathrm{ff}})-E^\pi(t)]\,dt$<br>• 跨方向容量塌缩 $\Delta C_{\mathrm{cross}}$<br>• 公平前沿 $(\Delta D_{\mathrm{total}}, \max_g \Delta D_g, \text{Unadmitted}, \text{Safety}=0)$ 随 $\Lambda_{\mathrm{act}}$ 的相变曲线 | 若校准真实城市 SUMO 中 `Regime-B` 相对充分调优的 Max-Pressure / 现有感应配时无实质净收益或违背零硬安全约束，则诚实报告失效域与临界负荷条件，绝不调弱基线或放宽安全门。 |

---

## 三、全开源免邮件三层数据闭环（严禁跨城拼接单起事件）

所有数据源均为公开开放门户、Zenodo、Figshare 或 GitHub 直链，**零邮件依赖**；每层保持**同城同事件闭环**并标注证据质量等级（Grade A/B/C）：

1. **Tier 1（大样本多城实证层 — 验证 H1 & H2）**：
   - **Tier 1A（无信号大样本参照域）**：California `TraffiDent`（原 XTraffic，GitHub `XAITraffic/XTraffic-dataset` / `xaitraffic.github.io` / Kaggle），16,972 有向节点、5 min 流量+占有率+速度与 7 类 CHP 事故预对齐。明确标注为高速/匝道无信号参照域，不冒充信号控制验证。
   - **Tier 1B（欧洲信号+环路主城）**：Madrid Open Data（`datos.madrid.es`）2013–2025 15 min 流量/占有率/速度历史 CSV + M-30 2016–2025 历史事故与计划施工表（`300201-0-calle30-accidentes-historico`）+ 全城事故表 + 测点与信号路口 GIS + OSM 有向链。
   - **Tier 1C（北美正交信号主城）**：City of Austin Open Data（`data.austintexas.gov` Socrata 直链）`dx9v-zd7x` 实时事故报告（含发布与归档时钟）+ `sh59-i6y9` GRIDSMART 15 min 转向流量/速度 + `i626-g7ub` 雷达 + `v7zg-5jg9` 蓝牙走廊旅行时间 + `p53x-x73x`/`qpuw-8eeb` 信号与检测器清册。
   - **Tier 1D（跨大洲计划封道外部留出检验）**：Melbourne SCATS（`opendata.transport.vic.gov.au`）+ Paris Open Data（`opendata.paris.fr` `comptages-routiers-permanents` + `chantiers-perturbants`），严格与未计划突发事故分层。
2. **Tier 2（高频实测信号与微观排队校验层 — 校准 LTM 与观测误差算子）**：
   - **UDOT 0.1 s ATSPM（Zenodo `10.5281/zenodo.8229485`）**：盐湖城 `300W (US-89)` 与 `700E (UT-71)` 0.1 秒级实测红绿灯相位与车辆检测器事件日志；
   - **Songdo 航拍碰撞善后（Zenodo `17924857`）**：仅用 HTTP 206 Range 拉取 `2022-10-05` `A/B/E` 的 6 个目标 CSV（压缩净荷 101.6 MB，带 CRC32 校验）并完成结构与时空覆盖判读；
   - **Bangkok Sathorn（Figshare `14643411` v1，99.8 KB）** + **Dongguan CityArtery / LA Lankershim**：提供实测人工/航拍队列真值以标定单点检测器队尾观测误差算子。
3. **Tier 3（双城校准干净 SUMO 数字孪生反事实层 — 验证 H3 & Q2-Q3 闭环）**：
   - **走廊 A（北美正交信号主干网，6–10 连续信号口 + 横向次干道）**：首选 **Salt Lake City（`300W / 700E`）**——可直接在真实道路几何上接入 Zenodo `8229485` 实测 0.1 s 配时相位与检测器响应及 RESCO 转向需求，形成罕见的“实测控制器配时 + 实测流量校验”数字孪生（若 S0 核验显示 Austin 转向+事件对齐覆盖更优，则以 Austin 核心走廊为备选/补充）。
   - **走廊 B（欧洲/亚洲复杂路网，含共享转向车道或环路交织接入）**：首选 **Madrid 城市信号干道—M-30 接入子网**——与 Tier 1B 真实多年事故及 15 min 占有率/速度完全同街区闭环，形成单城 Q1–Q2–Q3 完整证据链（以 **Nagoya `NUMo` + JARTIC 5 min Type B/C** 为已验证的亚洲干净路网备选）。

---

## 四、主文五图叙事结构（对标 *Nature Cities* / *Nature Communications*）

1. **Fig. 1**：多城局部供给冲击跨路口级联与“清障后回溢阴影”实证图谱（TraffiDent / Madrid / Austin / 外部城空间分布 + 真实清障后继续扩散时空图 + Songdo / UDOT 高频微观波前插图 + 清障阴影比例与滞后分布）。
2. **Fig. 2**：无量纲级联相图 $(\Phi, \Theta_{\mathrm{mem}})$ 与多城标度坍缩、同 $\Phi$ 分叉实例、波动记忆判据相对静态存储判据的跨城增益及 UDOT 0.1 s 信号脉冲检验。
3. **Fig. 3**：真实城市感知延迟与“信息—行动视界反转”相图（`Info-0` 至 `Info-4` 实测因果信息增量 + $(L_{\mathrm{det}}, \Delta t_{\mathrm{agg}}, \tau_{\mathrm{report}})$ 可提前干预占比等高线 + 全球典型城市传感配置落点）。
4. **Fig. 4**：双城校准 SUMO 数字孪生干预边界相变——`Regime-A`（局部单周期偷绿天花板与未观测清障增害）vs. `Regime-B`（波前预测上游截流阻断跨方向锁死）vs. `Strong-MP` / 实际基线，及横纵方向代价 Pareto 公平前沿。
5. **Fig. 5**：信息延迟 $\tau_{\mathrm{blind}}$ 注入 `Regime-B` 闭环后的收益相变塌缩曲线 + 跨城锁定集与外部迁移稳健性汇总 + 面向城市交通管理的事件分级—传感—截流/拒识操作框架。
