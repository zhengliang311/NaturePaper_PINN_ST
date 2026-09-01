# F-H1 GPU2 Linux canary 与独立重放审计（2026-09-01）

> **不可投稿的内部复现档案。** 本记录只用于追踪 F-H1 固定有限簇软件
> canary 的实现、失败修复和证据边界，不是论文正文、Methods 或电子补充材料。
> `GPU2` 仅为抽象计算角色；本文不记录服务器地址、账号、凭据、私有绝对路径或
> 可直接识别物理节点的信息。

## 审计结论

提交 `a474919ab88fd591d9ee6914770bcf4bf5308261` 的固定运行器已在 GPU2
Linux 环境完成并发布封闭结果包。运行器报告
`formal_admission=false`、`internal_consistency=true` 和
`raw_replay_complete=true`。这证明该次固定软件 canary 的原始记录能够内部重放，
不证明正式计算环境准入、科学结果复现、数值充分性、城市道路交通结论或机器无关性。

随后启动的独立 verifier 按设计 fail-closed：原始环境记录只有
`OS_INSTALLATION` 锚点，SMBIOS 锚点所在系统路径对普通用户不可读，因此
`physical_host_verifiable=false`。verifier 在 fresh replay 开始前终止；其指定
输出目录保持为空，没有独立重放凭证可以引用。故本次里程碑的最终分类为
**nonauthorizing software canary**，不能用于解锁正式实验、确认性推断、主张台账
或投稿叙事。

## 冻结实现与输入身份

| 对象 | 冻结身份 |
|---|---|
| Linux runtime-transition 修复提交 | `d7987e378d59276f92a32ae88247e0b46757d4d7` |
| clean-status 封闭读取修复及成功运行提交 | `a474919ab88fd591d9ee6914770bcf4bf5308261` |
| input manifest SHA-256 | `fd8f7b42666a969af412af95c6aad868beb84ff910ad6efd2cf8b66f4a3e2d28` |
| reference SHA-256 | `0536b2f892343a0d30cd6c30868f416c3db25ecd469ece748fa9e4d539dbda9e` |
| replay plan SHA-256 | `c6ec99077dcefddaf6a3567e8325cbdb4475b584f7699c0d9c3158eef4ec90c4` |
| runner bundle manifest SHA-256 | `9b8b1bbcca9cbdf87250105a369759f32229fb81734745f3750033330196d10e` |

这些摘要只绑定本次 canary 使用的字节对象。它们不把输入升级为城市道路交通观测，
不把 reference 升级为已验证科学真值，也不证明输出满足任何论文效应量、功效或外部
有效性要求。

## 保留的失败—修复链

所有失败尝试均保留其原始状态，后续尝试使用新的隔离目录和新提交副本；旧失败目录
从未被修补后复用。因此，成功结果不能覆盖、改写或追认此前失败。

1. `08ee1508504e95e405e199f71a29023e0e30781d` 建立固定有限簇服务器重放的
   exact-two-run 软件闭包。该提交是后续 canary 的实现起点，不代表服务器重放已经
   完成。
2. Linux CPython 重放暴露整数十进制转换上限未冻结；
   `2c625a783924c2414e6e7f780adb93746e3c1a03` 将有效上限固定为 4300，并把
   readback 纳入一致性检查。
3. Linux cgroup v2 环境中，cpuset 证据可能由祖先层级继承；
   `60f675387bbcd5e92496afd0f9c7f6c7ac25b430` 增加受约束的祖先读取语义，
   同时保持缺失、部分或空证据 fail-closed。该修复不把继承的 cpuset 证据解释成
   独占 allocation 或可验证的物理主机身份。
4. 在上述提交的 GPU2 尝试中，原始重放已完成，但环境 triplet 内部不一致：惰性
   runtime 探针在 PRE/POST 之间改变了 `sys.path` 快照，且主 Python 可执行文件
   没有被归类为 `python_runtime`。该次尝试失败，未作为成功证据。
   `d7987e378d59276f92a32ae88247e0b46757d4d7` 将路径快照置于可能触发惰性加载的
   探针之后，并采用完整 basename 匹配识别 Python runtime；子串伪装仍被拒绝。
5. 随后的封闭结果包读取暴露一个窄边界：clean Git 状态的 canonical
   `source_pre/status.raw` 和 `source_post/status.raw` 必须是空文件，而通用稳定
   文件读取器正确拒绝所有空文件。`a474919ab88fd591d9ee6914770bcf4bf5308261`
   只对这两个固定成员增加 no-follow、单链接、空 regular-file 和读前/读后 inode
   身份检查；其他空成员继续拒绝。GPU2 固定运行器随后成功。

这条链只说明软件证据闭包经过真实 Linux 环境反证后得到收窄修复。它不证明这些修复
涵盖所有 Linux 发行版、容器、调度器、文件系统、Python 构建或城市交通科学负载。

## GPU2 runner 结果解释

成功运行绑定了上表所列输入、reference、replay plan 和输出 bundle manifest。
运行器状态的允许解释如下：

| 状态 | 本次值 | 允许解释 |
|---|---:|---|
| `raw_replay_complete` | `true` | 固定软件运行及其原始记录完成；不能替代独立重放 |
| `internal_consistency` | `true` | PRE—workload—POST 内部一致性检查通过；不能认证物理主机 |
| `formal_admission` | `false` | 正式环境准入未成立；必须保持科学授权关闭 |

该结果没有运行或验证完整城市道路交通信号控制研究计划，也没有建立现实极端事件、
跨城市外推、PINN 训练优势、韧性效应或统计确认性结论。运行器成功不应写入论文结果，
也不增加母事件簇、城市、走廊、路口、随机种子或仿真重复的科学样本量。

## 独立 verifier 的 fail-closed 结果

独立 verifier 要求可验证的物理主机身份，至少需要满足其合同规定的独立锚点组。
本次普通用户进程可取得的证据只有 `OS_INSTALLATION`；SMBIOS 系统路径不可读，
所以原 runner 环境摘要中的 `physical_host_verifiable` 为 `false`。verifier 因此在
创建 fresh replay 之前拒绝继续，而不是降低合同要求或用 OS 安装身份冒充物理主机
身份。

可审计后果为：

- 没有 fresh replay 进程或 fresh replay 数值结果；
- verifier 输出目录为空；
- 没有独立 verifier receipt 或完成标记；
- runner bundle 仍是 nonauthorizing canary，不因 verifier 被调用而升级；
- 不得把该失败改写成“独立验证通过”，也不得事后补录不可验证的物理标识。

如要完成独立重放，必须在不削弱合同、不暴露原始硬件标识的前提下，由可读取并可信
哈希独立物理锚点的执行边界重新运行。任何新运行必须使用新的隔离目录、冻结提交和
输入摘要，并保留本次 fail-closed 记录。

## 跨机器隔离与科学边界

- GPU2、GPU1、CPU1、CPU2 和超算节点是不同计算环境；本次 GPU2 canary 不能
  替代其他机器的环境或重放证据。
- GPU2 与超算输出必须分层保存。除非预先规定的跨环境等价性与敏感性分析完成，
  不得先池化结果、不得把机器重复计为独立科学样本，也不得声称硬件无关性。
- 同一科学比较中的候选方法和比较器必须保持成对输入、预算、随机过程和环境边界；
  不得把方法差异与机器差异混合。
- 本记录不授权 SUMO/TraCI 城市道路交通仿真、PINN 训练、正式基线比较、现实事件
  分析、确认性统计推断或 Nature 投稿材料中的任何结果陈述。

## 后续闭合条件

1. 在具备合同要求的独立物理锚点证据的执行边界，重新运行独立 verifier，并保留
   fresh replay、机器等价性和完成凭证。
2. 将计算环境的重放闭包与科学工作负载的可证伪设计分开；只有实际城市道路交通
   信号控制实验、PINN/混合方法、预注册比较器和母事件簇级推断均通过后，才能更新
   科学主张状态。
3. 对每一台参与正式计算的机器分别建立身份、allocation、运行时、数值策略与结果
   敏感性记录；不得用本 canary 进行跨节点追认。

在这些条件满足前，本档案的唯一正面结论是：提交 `a474919` 的固定 F-H1 软件
runner 已在一次真实 GPU2 Linux 环境中完成内部一致的原始 canary；正式和独立科学
授权仍为关闭状态。
