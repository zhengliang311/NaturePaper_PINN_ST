# T2 v0.5 配对 campaign roster 生成与保留协议

状态：`IMPLEMENTED_LOCAL_PURE_GENERATOR_NOT_CONTRACT_REFROZEN`

证据角色：内部、开发期、非授权型软件工件

执行边界：不导入 SUMO/TraCI，不调用 `simulationStep`，不访问任何锁定城市或测试结果

## 1. 目的与边界

`src/cascade_pinn/sumo/campaign_manifest_v05.py` 从下列现有冻结 authority 派生一个
确定性的完整配对 roster：

- `configs/physics/t2_demand_behaviour_contract_v0.5.yaml`；
- `configs/physics/t2_sumo_structural_contract.yaml`；
- `configs/physics/t2_demand_authority_projection_v0.5.json`。

生成器同时调用纯 Python 的 v0.5 demand bundle 与 route XML renderer，以绑定十二个已授权
profile/seed 输入的 bundle payload、bundle artifact 和 route XML SHA-256。生成器不会改变上述
冻结文件，也不会把其 `NOT_RUN`、`HOLD` 或 `campaign_generator_status=NOT_IMPLEMENTED`
自动改写为通过。正式修改该状态必须在源码提交、独立复核和版本化 authority 重冻结之后进行。

本 roster 中的 `roster_pair_id` 是执行计划坐标，不是
`run_evidence_v05.SharedPairedInputAuthority.scenario_pair_id`。后者还依赖服务器首步前实际读取的
lane baseline、TLS 初态和其它原始证据，不能在本地推测。`run_id` 是唯一的计划运行 ID，后续
launch manifest 必须原样复用；服务器生成的真实 `scenario_pair_id` 必须在首次交通步之前与
`roster_pair_id`、两个 `run_id` 形成不可变交叉绑定。

## 2. 完整 roster 与顺序

顺序严格取自 ordered authority projection，而不是对 factor 名称或取值重新排序。

1. `T2_V05_SMOKE_75_MINUTE`：
   `severity_profiles → behaviours → seeds → demand_profile → tls_plan`，共
   `2 × 3 × 2 × 1 × 1 = 12` 个 pair、24 个 run。
2. `T2_V05_FROZEN_STRUCTURAL_CAMPAIGN`：
   `severity_profiles → behaviours → demand_profiles → tls_plans → seeds`，共
   `2 × 3 × 2 × 2 × 5 = 120` 个 pair、240 个 run。
3. 每个 pair 的 run 顺序严格为 contract 中的 `[EVENT, NO_EVENT]`。

每条 pair 绑定 campaign、pair order、行为、事件强度、需求 profile、seed、TLS plan、方法
源码集合、authority 集合、demand bundle 和 route XML 哈希。`pair_input_sha256` 覆盖完整有序
坐标；`roster_pair_id` 由该哈希派生。每条 run 再绑定 arm、arm order、campaign run order
和 pair 输入哈希；`run_id` 由 run identity 哈希派生。smoke 与冻结 campaign 的 seed、pair ID
及 run ID 必须全部互斥。

## 3. 防遗漏、重复和选择性删除

manifest 使用三层 fail-closed 机制：

- 每个 campaign 记录声明 pair/run 数、完整有序 `pair_records` 以及
  `campaign_payload_sha256`；
- 顶层记录 132 pair、264 run 的总数和 `manifest_payload_sha256`；
- `verify_campaign_manifest_structure_v05` 不只验自哈希，还从当前冻结 authority、projection、源码字节
  与 demand/route renderer 完整重生成并逐字节比较。攻击者即使删除记录后重算所有自哈希，
  仍会因重生成差异而失败。

`verify_complete_retained_run_id_roster` 只验证结果保留流程的身份清单前提：retained run ID
必须与 manifest 的完整运行顺序逐项相同，缺失、重复、额外或重排均为 campaign roster
硬失败。该函数不验证结果记录的状态、证据或指标字段，因此不能单独证明正式结果记录完整；在执行前
仍需实现并冻结独立的版本化结果记录 schema/verifier。届时每个 `run_id` 都必须对应一条通过该
verifier 的记录，状态可以是成功、失败，或硬失败停止后的“未尝试”，但不得缺席。

## 4. 生成方式

只在目标源码已提交后使用 CLI。CLI 会在写输出之前验证：给定 40 字符 commit 是当前精确
`HEAD`、仓库根目录正确、工作树（含非忽略的未跟踪文件）洁净，且本生成器读取的全部方法源码
和三个 authority 文件的当前字节与该 commit 中的 Git blob 逐字节相同。所有 Git 子进程均
清除继承的 `GIT_*` 重定向环境，并以命令行和环境双重禁用 replacement objects，同时关闭
fsmonitor/untracked-cache 快捷路径。生成后、写入前会再次执行 preflight，并从当前已提交字节
重生成比较，以拒绝检查与生成之间的工作树漂移：

```text
python -I scripts/sumo/generate_campaign_manifest_v05.py \
  --source-commit <clean-commit> \
  --output <new-write-once-path>/t2_campaign_roster_v0.5.json
```

CLI 强制 Python isolated mode，并把解析后的仓库 `src` 放在导入路径首位。实际执行闭包包含
`cascade_pinn` 与 `cascade_pinn.sumo` 两个 package initializer、model/mapping/ledger 三个
primitives，以及 campaign/demand/route-renderer 三个叶子模块；八个模块的 `__file__`、module
origin 和 source loader 均须指向本仓库预期 `.py` 文件，且其源码全部进入 manifest/Git blob
绑定。导入前后还拒绝相应目录中的同名扩展/字节码/包工件，并把字节码读取重定向到新建空目录、
禁止写入，导入后确认空目录并移除，避免已忽略缓存替代已绑定源码且不遗留临时目录。这些约束共同
拒绝 `PYTHONPATH` 影子包、同目录优先 loader 和预载依赖。解释器可执行文件、系统级 import
hook/site customization 和 Git 可执行文件本身仍属于外部可信运行时边界，必须由服务器环境记录
与软件工件哈希另行绑定；Python 进程不能在解释器已被控制时自证可信。输出路径使用独占创建；
已存在的文件不会被覆盖。
纯 Python API 为确定性单元测试仅对 commit
字符串做语法检查，不能替代上述 Git preflight；可用于来源审计的工件必须由 CLI 生成。输出不含
时间戳，因此相同 authority、相同源码字节和相同 commit 必须产生逐字节相同的 manifest。
方法绑定记录生成器模块及 CLI、需求生成器、route renderer、行为控制器、事件时序和配对运行
证据源码的相对路径、字节数与 SHA-256。纯结构 verifier 仍依赖调用方从独立可信来源提供预期
commit；它不会仅凭 manifest 内自报的 commit 字符串证明 Git 历史，也不返回可被误当作信任凭证
的“已验证对象”。来源复核必须显式组合 Git preflight 与结构重生成。

生成成功仍不授权任何交通仿真。服务器端在开始 smoke 前还必须满足 v0.5 contract 中的所有
环境锁定、SV/DB-SV、TLS 激活、prelaunch evidence、pair runtime attestation 和 first-step
authorization 条件。120-pair campaign 的实际执行仍须遵守 smoke 完成后的独立冻结时序。

## 5. 验证

独立测试位于 `tests/sumo/test_campaign_manifest_v05.py`，覆盖：

- 12/24 与 120/240 的完整 Cartesian roster 和 authority 顺序；
- EVENT/NO_EVENT 双臂、全局 ID 唯一性与 smoke/frozen seed 隔离；
- 十二个 demand/route 输入和全部方法源码哈希；
- 删除 pair、修改行为、删除 run 后即使重算自哈希仍被重生成拒绝；
- retained run-ID roster 的选择性删除、重复及重排拒绝；
- 不存在可由对象类型替代重新复核的 verified wrapper；
- authoritative CLI preflight 对精确 commit、洁净工作树和 Git blob 字节的绑定。
- Git replacement-ref 树替换、`PYTHONPATH` 影子导入及同目录竞争加载工件均被负向测试拒绝。

这些测试是纯 Python 软件验证，不构成经验交通效应、现实因果、门槛通过或投稿结论。
