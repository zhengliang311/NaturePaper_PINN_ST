# 便携运行时 `Requires-Dist` 语义重放设计合同（v0.2）

> 本文件只属于内部复现与审计档案，不是论文正文、方法、扩展数据或电子补充材料。这里允许使用版本号、合同、状态、阻断项、闭包和重放等内部语言；这些表达不得进入 Nature 主刊或重点子刊的投稿叙事。

## 当前结论

v0.2 是一个独立、非授权的设计合同。它定义未来如何从 wheel 的原始 `METADATA` 字节重放 `Metadata-Version`、`Requires-Python`、`Provides-Extra` 与每一条 `Requires-Dist`，但本里程碑没有实现 requirement/marker 解析器，没有读取真实 42 件制品，也没有改变 v0.1 静态归档检查器。

因此，合同测试通过至多证明 JSON 结构、计数、输入绑定和 fail-closed 政策彼此一致。它不证明 39-wheel 科学计算环境的依赖闭包，不证明独立 eclipse-sumo wheel 的依赖闭包，不证明真实 bundle 可安装或可运行，更不授权城市道路交通仿真、PINN 训练、科学推断或正式运行时准入。`formal_eligible`、`research_execution_authorized` 与 `execution_authorized` 始终为 `false`。

## 输入与不变边界

设计合同位于：

```text
configs/environments/portable_requires_dist_replay_contract_v0.2.json
```

它只引用并锁定下列现有字节边界：

- `common_linux_portable_runtime_lock_v0.2.json`：原始 SHA-256 为 `164f6ccbe231ae82a56ee37a3ae0ac1d19536b5d94ea462913aa4b6cb59f5786`；
- 42 件制品规范化清单：SHA-256 为 `84710197aa93a21b43f4bb3c2016889f54dcc3e39ab4448cd89f7b4597004ac4`；
- v0.1 静态检查合同：原始 SHA-256 为 `640c57f51308563773f28a5b4d9d20a6ae2826aef7f9b2f04fe7bf0ec1186a2d`；
- v0.1 静态 inspector：原始 SHA-256 为 `1cdb30b58be5054cce891dbf0f11f442074202b4a43a4a52f0764da821a1f6c7`。

v0.2 不修改上述 v0.1 文件，也不把 v0.1 的归档完整性检查扩张解释为依赖语义检查。未来生产重放仍须以先前静态检查确认的精确 `.dist-info/METADATA` 成员字节为输入，并另行绑定 bundle receipt、bundle verification report 和静态检查 receipt 的外部 SHA-256。

## 42 件制品必须先分域

42 件制品的唯一允许划分是：

| 域 | 数量 | `Requires-Dist` 语义 |
| --- | ---: | --- |
| 城市道路交通与 PINN 科学计算环境 wheels | 39 | 与冻结的 39-distribution 锁和 36 条依赖边做精确闭包比较 |
| 独立 eclipse-sumo wheel | 1 | 单独闭包，绝不并入 39-wheel 的 36 条边 |
| CPython 与 uv `tar.gz` | 2 | 不适用 wheel `Requires-Dist` 重放 |

必须满足 `39 + 1 + 2 = 42`。现有运行时合同中的 36 条依赖边只描述 39-wheel 科学计算环境；它们不包含 eclipse-sumo，也不得根据 SUMO 元数据增加、删除或解释任何一条科学环境边。

eclipse-sumo 的当前独立依赖锁为空。因此，在这个特定的零依赖锁政策下，未来只要观察到任一 `Requires-Dist` occurrence，就必须在 marker activation 求值前 fail closed；活跃、inactive、platform-conditional 或 extra-conditional 都不能绕过。这样可防止把“目标上暂时不活跃”误当成未锁依赖的长期来源授权。该规则只适用于当前 SUMO 独立空锁，不是 39-wheel 科学计算环境的通用 inactive-requirement 规则。若未来确需 SUMO 依赖，必须先在 successor 中建立单独、精确的 SUMO 依赖锁，再解析和逐项记录；不得借用科学环境的 39-wheel 锁或 36 条边。SUMO wheel 内 direct URL 一律拒绝。

## 精确目标环境与 marker HOLD 边界

目标解释器固定为 CPython：

```text
python_version                  = 3.11
python_full_version             = 3.11.15
implementation_name            = cpython
implementation_version         = 3.11.15
platform_python_implementation = CPython
os_name                         = posix
sys_platform                    = linux
platform_system                = Linux
platform_machine               = x86_64
```

`platform_release` 与 `platform_version` 尚未冻结，合同中的值为 `null`。任何 marker 一旦引用二者之一，必须在求值前给出 `HOLD_BEFORE_EVALUATION`；不得用当前开发机、执行机、跳板机或 ambient Python 的值补齐。未知 marker variable 直接 fail closed。

`extra` 不是全局常量，只能来自对应 distribution 的 extras fixpoint 上下文。项目可选 extra `pinn` 只用于冻结根需求选择，不能错误地作为所有 wheel 的 `extra == "pinn"` 求值上下文。

## 原始元数据与逐 occurrence 证据

未来 successor 必须先对每个原始 header field 做 SHA-256，再进行 unfolding 或语义解析。哈希输入是从字段名开始、包含冒号、原始值、所有 continuation line 和终止行尾的精确字节。元数据必须严格 UTF-8 解码；解析后的文本必须是 NFC。字段顺序与每个 occurrence 的 ordinal 必须保留，重复 occurrence 不得被字典化或静默去重。

每个 wheel receipt 的顶层投影必须记录 artifact ID、冻结 wheel 文件名与 SHA-256、dependency domain、精确 `METADATA` member path 与原始 SHA-256、`Metadata-Version`、raw/normalized `Name`、raw/canonical `Version`、`Requires-Python`、`Provides-Extra`、`Requires-Dist` 和最终判定。随后至少覆盖：

- `Metadata-Version`：必须恰好一次，记录原文字段 hash、原值、规范化值和判定；
- `Requires-Python`：允许零或一次；若存在，记录原文字段 hash、原值、规范化 specifier、目标 `3.11.15` 及是否满足；目标不满足即 fail closed；
- `Provides-Extra`：逐 occurrence 记录 ordinal、原文字段 hash、原值、规范化 extra 和判定；规范化碰撞或歧义 fail closed；
- `Requires-Dist`：逐 occurrence 记录 ordinal、原文字段 hash、完整 raw value、规范化 distribution name、请求 extras、specifier、direct URL、raw/normalized/canonical marker、marker 是否缺失、marker variables、实际求值 contexts、activation、锁定版本、版本满足性、闭包域与最终判定。marker 缺失必须显式序列化为 `marker_absent=true`，三个 marker 文本字段为 `null`，variables 为空数组，不能与解析失败混淆。

`Metadata-Version` 或 `Requires-Python` 的重复属于 single-use field 攻击并 fail closed。缺失或不支持的元数据语义不得通过宽松解析或 ambient library fallback 猜测。

## extras fixpoint 与 39-wheel 闭包

科学环境始终求值 base context（`extra` 为空字符串）。由某条已活跃 dependency requirement 请求的 extras 只传播到它所指向的 distribution；随后仅为该 distribution 增加相应 extra contexts。重复此过程直至没有新增 extra activation，并受合同中 10,000 次 activation 上限约束。未声明 extra、规范化冲突、歧义或超限均 fail closed。

一条 requirement 只要在本 distribution 的 base context 或任一已激活 extra context 中为真，就构成 active requirement。每条 active requirement 必须同时满足：

1. 规范化 dependency name 存在于 39-wheel 精确锁；
2. 锁定版本满足规范化 specifier；
3. marker 与 extra 求值没有 HOLD 或错误；
4. 求出的 active `(required_by, dependency)` 集合与运行时合同中的 36 条边精确相等；
5. eclipse-sumo 与两个 tar archive 均未进入该集合。

inactive occurrence 仍须保留在 receipt 中，不能因为不生成 active edge 而丢弃原始 hash、marker variables 或求值过程。

## direct URL 政策

wheel 内部 `Requires-Dist` 的 direct URL 默认全部 fail closed。唯一单列的 URL 政策是冻结根需求中的 torch artifact：

```text
torch-2.6.0+cu118-cp311-cp311-linux_x86_64.whl
sha256=3e73419aab6dbcd888a3cc6a00d1f52f5950d918d7289ea6aeae751346613edc
```

该例外只证明根需求 authority 指向精确冻结制品，不授权任何 wheel 内部 direct URL。文件名、digest、位置或来源语义漂移均 fail closed。

## future successor 的独立 parser TCB

v0.2 明确禁止从 ambient site-packages 导入 `packaging`。未来 parser successor 必须：

- 将 PyPA `packaging` 固定为独立 vendored copy，并使用隔离 namespace；
- 在实现 parser 前，通过 successor contract 固定精确版本、上游 source archive SHA-256、vendored tree SHA-256、TCB manifest 与许可证；
- 只使用固定的 `Metadata`、`Requirement`、`Marker`、`SpecifierSet`、`Version` 与 `canonicalize_name` 组件；元数据入口固定为 vendored `packaging.metadata.Metadata.from_email(data, validate=True)`，校验错误必须成为结构化失败而非警告后继续；
- 在 import 前验证源与 vendored tree 的 hash；
- 禁止 ambient `sys.path` 搜索、fallback parser、monkeypatch、运行时下载和 alternate parser 自动降级。

本设计没有选择或声称验证某个 `packaging` 版本；相应 TCB 仍是明确阻断项。合同本身没有可执行 parser entrypoint。

## 攻击负测与资源上限

successor 至少必须覆盖合同列出的 27 个负测。重点包括：ambient `packaging` fallback、畸形 requirement/marker、未知或未冻结 marker variable、single-use metadata 重复、UTF-8/NFC 漂移、规范化 name/extra 碰撞、occurrence 静默去重、extras fixpoint 不终止、内部 direct URL、torch 根 URL 漂移、active 未锁依赖、版本 specifier 不满足、36-edge 集合漂移、SUMO 域泄漏与 SUMO 非空未锁依赖。

两项未冻结 platform variable 攻击必须得到 HOLD；其余列出的攻击必须 fail closed。任何负测结果都不得改变全 false 的授权状态。

主要硬资源上限包括：单 wheel `METADATA` 8 MiB、单 wheel 4,096 条 `Requires-Dist`、40 wheels 合计 65,536 条、8,192 个 header、单 requirement 65,536 UTF-8 bytes、marker 4,096 tokens、8,192 AST nodes、深度 64、单 requirement 256 个 extras，以及最多 10,000 次 fixpoint activation。任一上限越界必须在闭包比较和任何授权判定前 fail closed。

## 证据状态

当前 synthetic 状态仅为“合同结构与政策测试已定义”；parser 实现不存在，requirement/marker 语义没有被 synthetic corpus 执行。production 状态为 `NOT_COLLECTED`：真实 42 件 bundle、eclipse-sumo 元数据和 vendored parser TCB 均未重放或验证。

只有后续 successor 同时完成固定 TCB、充分的合成良性/恶意语料、真实 39-wheel 36-edge 精确闭包、SUMO 独立闭包与生产 receipt 重放，才有资格进入下一阶段审查；即使这些检查通过，本 v0.2 合同也不能自行转化为科研执行或正式准入授权。

## 规范依据

本设计只以官方 PyPA 与 Python Enhancement Proposals 页面作为语义依据：

- [PyPA Core Metadata Specification](https://packaging.python.org/en/latest/specifications/core-metadata/)
- [PyPA Dependency Specifiers Specification](https://packaging.python.org/en/latest/specifications/dependency-specifiers/)
- [PyPA Version Specifiers Specification](https://packaging.python.org/en/latest/specifications/version-specifiers/)
- [PEP 508 — Dependency specification for Python Software Packages](https://peps.python.org/pep-0508/)
- [PyPA `packaging.metadata` API](https://packaging.pypa.io/en/stable/metadata.html)

最后一项 stable API 文档仅用于说明 `Metadata.from_email(..., validate=True)` 的未来设计入口，不构成 TCB 版本 authority。v0.2 尚未选择 `packaging` 版本；successor 必须在固定精确版本后，把相应版本的官方 API 文档定位、上游 source archive SHA-256 与 vendored tree SHA-256 一并写入新合同，不能把 stable 页面或 ambient installation 当成版本锁。
