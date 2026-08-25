# `Nature_SignalControl` 外部资产只读审计 v1

- 审计编号：`NSC-ASSET-AUDIT-v1`
- 观察日期：2026-08-25（Asia/Shanghai）
- 外部项目别名：`Nature_SignalControl`
- 观察到的源仓 `HEAD`：`2e00eb999fc6231dfb3adaa2012fc417e05bd775`
- 当前决定：`REGISTER_ONLY / QUARANTINE / NO_IMPORT`
- 对应登记：`data/registry/external_sources.yaml`
- 对应污染台账：`data/registry/contamination_ledger.csv`

## 1. 结论

`Nature_SignalControl` 可以作为网络输入、格式夹具和实现风险清单的**候选外部来源**，但本次审计不批准导入，也不批准任何资产进入确认性分析。LIS、RIO 仅标记为 `SEALED_CANDIDATE`；它们尚不是“干净”“独立”或“可用于盲确认”的数据。Berlin、LuST、Dublin、Nagoya、InTAS 及全部既有结果均为 `DEVELOPMENT_ONLY`，并视为 `CONTAMINATED_FOR_CONFIRMATION`。

源仓工作区处于极脏状态。审计时 `git status --porcelain=v1` 有 1,016 个条目，其中 54 个为已跟踪变更、962 个为未跟踪条目。上述计数只是 2026-08-25 的状态快照，不是稳定资产标识。除 LuST 的少量文件和部分旧结果外，多数候选城市根目录在所记录的 `HEAD` 下没有可寻址文件。因此，源 commit 只能标识审计起点，**不能标识当前工作区资产内容**；在逐文件清单和 SHA-256 冻结前，任何复制都会丢失可复现溯源。

本次只读取了仓库元数据、目录/文件名和许可证样文件的存在性，不复制源资产，不读取数据内容，不读取或输出任何凭据。绝对本机路径只用于本次只读定位，不构成可移植 provenance。

## 2. 可核验事实与风险

| 项目 | 观察 | 推论 |
|---|---|---|
| 源版本 | `HEAD=2e00eb999fc6231dfb3adaa2012fc417e05bd775` | 所有后续登记必须保留该观察值，但不能把它误当成工作区快照哈希 |
| 工作区状态 | 1,016 条 porcelain 记录；54 tracked changes；962 untracked | `EXTREMELY_DIRTY`；禁止整仓复制、打包或从目录修改时间推断版本 |
| LIS / RIO | 位于 `data/raw/candidate_cities/eth_five_city/{LIS,RIO}`；该根在记录 commit 下无已跟踪文件；存在 `preflight_slices/coverage_audit` 命名痕迹 | 已经发生过技术性预检的可能性不能排除；必须在本项目独立污染复核后才能判定是否仍可锁定 |
| Berlin | 工作区候选根在记录 commit 下无已跟踪文件 | 无 commit 可寻址快照；且参与旧项目开发，确认性用途永久禁用 |
| LuST | 记录 commit 下仅有部分根目录文件；源工作区仍有大量旧分析/结果 | commit 与当前完整 LuST 工作树不能等同；只限开发/回归 |
| Dublin / Nagoya / InTAS | 候选根在记录 commit 下无已跟踪文件 | 必须另建许可和内容哈希；但污染分类仍禁止确认性用途 |
| 既有结果 | `data/results/` 在记录 commit 下已有大量文件，工作区还有更多未跟踪结果 | 与旧假设、调参和选择过程耦合，不得作为独立重复、确认性证据或本项目效应估计输入 |
| 许可证 | 部分第三方根可见许可证样文件，部分根未见；本次未做条款审查 | “文件存在”不等于允许复制、改作或再分发；所有资产当前均为 `LICENSE_UNRESOLVED` 或 `PRESENT_NOT_REVIEWED` |

## 3. 资产分级

| 资产 | 生命周期状态 | 污染状态 | 当前允许角色 | 当前禁止角色 |
|---|---|---|---|---|
| LIS | `SEALED_CANDIDATE` | `UNKNOWN_REVIEW_REQUIRED` | 无；保持密封，仅允许元数据/污染审计 | 开发、调参、模型选择、阈值选择、效应估计、主图、确认性检验 |
| RIO | `SEALED_CANDIDATE` | `UNKNOWN_REVIEW_REQUIRED` | 无；保持密封，仅允许元数据/污染审计 | 同 LIS |
| Berlin | `DEVELOPMENT_ONLY` | `CONTAMINATED_FOR_CONFIRMATION` | 获得许可并通过导入 Gate 后的开发、格式回归、负向工程测试 | 盲城市、独立重复、确认性效应、主张支撑 |
| LuST | `DEVELOPMENT_ONLY` | `CONTAMINATED_FOR_CONFIRMATION` | 同上 | 同上 |
| Dublin | `DEVELOPMENT_ONLY` | `CONTAMINATED_FOR_CONFIRMATION` | 同上 | 同上 |
| Nagoya | `DEVELOPMENT_ONLY` | `CONTAMINATED_FOR_CONFIRMATION` | 同上 | 同上 |
| InTAS | `DEVELOPMENT_ONLY` | `CONTAMINATED_FOR_CONFIRMATION` | 同上 | 同上 |
| 全部旧仿真、控制、统计、图表和现场结果 | `DEVELOPMENT_ONLY` | `CONTAMINATED_FOR_CONFIRMATION` | 仅审计失败模式、构造回归夹具；不得读取数值来选择本项目方案 | 训练标签、超参/阈值选择、功效估计、确认性比较、外部验证、论文证据 |
| 旧 demand/weather/activity 场景 | `DEVELOPMENT_ONLY` | `SCIENTIFIC_MISMATCH` | 获许可后可作接口夹具或明确标注的次要 OOD 压力测试 | 本项目“局部道路供给冲击”的事件标签或主效应证据 |
| 旧 Webster/MaxPressure/perimeter 实现与输出 | `DEVELOPMENT_ONLY` | `REIMPLEMENTATION_REQUIRED` | 仅形成语义/失败模式核对清单 | 直接复制、直接冠名为强基线、复用旧结果或据此调参 |

`DEVELOPMENT_ONLY` 是永久的科学用途限制，不会因补齐许可证或哈希而升级为确认性资产。`SEALED_CANDIDATE` 是临时隔离状态，不代表合格；若污染复核发现研究者曾查看与本项目结局相关的 LIS/RIO 结果、据其改动模型或选择端点，则必须降级为 `DEVELOPMENT_ONLY / CONTAMINATED_FOR_CONFIRMATION`，并另寻真正独立的锁定网络。

## 4. LIS/RIO 解封协议

LIS 和 RIO 只有在下列条件**全部**满足、且由未参与模型开发的审计人签字后，才可从 `SEALED_CANDIDATE` 变为 `LOCKED_REPLICATION_ELIGIBLE`：

1. `IG-0 来源冻结`：由数据保管人从明确 allowlist 生成不可变文件清单；记录源 commit、dirty-state 摘要、源相对路径、字节数、逐文件 SHA-256 和规范 bundle SHA-256。当前 dirty 工作树不得直接打包。
2. `IG-1 许可`：保存许可证原文或权威链接快照、版本/访问日期、署名和再分发条件；许可证不明即 `NO_IMPORT`。
3. `IG-2 凭据与敏感性`：只记录扫描结论，不记录命中的秘密值；任何密码、私钥、token、cookie、连接串或含密钥日志都必须在源侧排除。不得把“已脱敏”当成默认结论。
4. `IG-3 污染复核`：逐人登记是否看过城市身份、网络统计、预检结果、旧控制结果和候选结局；核对 `preflight_slices/coverage_audit` 等痕迹的目的、生成者和时间。无法证伪与本项目决策有关的结果暴露时，降级。
5. `IG-4 协议先冻结`：先冻结城市角色、主/次终点、事件生成规则、样本排除、控制预算、统计模型、失败准则和唯一运行清单；冻结哈希必须早于任何结局计算或模型性能检查。
6. `IG-5 受控转换`：只由本项目版本化脚本从只读入站区产生派生数据；记录脚本 commit、环境锁、输入/输出哈希、丢弃记录和结构 QA。禁止手工编辑。
7. `IG-6 独立核验与解封`：双人复核清单、许可、哈希、污染声明和 freeze chronology；只授予最小权限，并把第一次结局访问写入不可追加修改的运行清单。

即便通过上述 Gate，LIS/RIO 也只是“按冻结协议可用于锁定重复”的候选，不自动满足现实事件有效性、跨城市代表性或 Nature 级外部验证要求。

## 5. 事件科学适配性

旧项目中的 holiday peak、lockdown、sports dispersal、weather 或统一 demand/capacity multiplier 主要表示需求变化或全局代理。它们不能替代本项目所需的突发、局部、可定位的道路供给损失，也不能证明由拓扑传播引发的级联机制。

本项目必须新建 topology-aware 事件生成器，并在任何正式实验前验证：

- 受影响对象是连通路段、割边/割集或预注册走廊，而不是全网统一缩放；
- `onset`、`duration`、`severity`、partial/full closure、恢复曲线及检测延迟都有可追溯定义；
- 关闭后的路线不可达性、rerouting、队列回溢和节点接收能力约束在 toy network 上有解析/人工可核对结果；
- 每个事件都有同需求、同随机种子、同初态的配对无事件对照；
- 事件库与控制器开发分离，正式事件集合在比较算法前冻结；
- 现实事件的首次可探测时间、修订历史和来源独立性单独登记。

旧场景如被保留，只能以 `LEGACY_GLOBAL_PROXY` 明确命名并进入次要敏感性分析，不能混入局部供给冲击主终点。

## 6. 基线重写与语义验证

旧代码中出现 Webster、MaxPressure 或 perimeter 名称，不足以证明其动作语义、信息预算和安全约束正确。正式比较必须在当前项目中依据公开方法规范进行 clean-room 重写，旧实现和旧输出不得作为数值 oracle。

重写后至少完成：相位/受控连接映射、黄灯和全红、最小/最大绿、lost time、冲突连接安全、决策间隔、观测可用时间、缺失值行为、队列/压力符号、tie-break、动作生效时刻、随机性和失败回退的单元测试。Webster 需核对临界流率、饱和流率、周期与绿信比分配；MaxPressure 需核对上下游压力、相位聚合和服务率；perimeter 需核对边界定义、存储目标、放行预算及与局部控制器的协调。三者都要在可人工枚举的 toy networks 上通过轨迹级 golden tests，并由独立实现审查者签字后才可命名为对应强基线。

## 7. 导入与证据 Gate

任何 `Nature_SignalControl` 资产进入本项目必须同时满足：

- `external_sources.yaml` 有唯一 `asset_id`、源相对路径、许可状态、内容哈希和用途；
- `contamination_ledger.csv` 有当前决定，且用途不越过污染上限；
- `data/registry/licenses/` 有可审查许可证据；
- 导入使用显式 allowlist，不使用目录通配、整仓复制、压缩整个工作区或同步隐藏文件；
- 入站包凭据扫描通过，且日志只保存 `PASS/FAIL` 与扫描器版本；
- 逐文件哈希、bundle 哈希、转换脚本哈希和派生输出哈希闭环一致；
- 原始数据不入 Git；仓库仅保存元数据、许可证许可的文本/链接、哈希和污染决定；
- 科学 Gate 和法律/安全 Gate 分离：即使允许复制，也不意味着允许确认性使用。

若任一信息为 `TBD`、`UNKNOWN`、`UNRESOLVED` 或核验不一致，默认决定为 `BLOCKED`。禁止复制任何源仓中的凭据或凭据载体；远程服务器密码、私钥、token 等不得写入本审计、registry、配置、脚本、命令历史、日志或投稿材料。

## 8. 本次审计未证明的事项

本次没有完成许可证法律解释、逐文件内容哈希、LIS/RIO 人员级污染访谈、协议冻结、数据质量验证、SUMO 可运行性、信号语义验证或现实事件有效性。因此，本文件是隔离和后续审计的依据，不是数据可用性或 Nature 级证据充分性的证明。
