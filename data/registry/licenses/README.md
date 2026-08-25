# 外部资产许可证与导入 Gate

本目录只保存可审查的许可证/权利元数据，不保存原始交通数据、仿真结果或凭据。当前 `Nature_SignalControl` 资产均未获得本项目导入许可；源目录中“存在 LICENSE 文件”只表示有待审查材料，不表示其条款覆盖目标文件，也不表示允许复制、修改、服务器处理、公开 Source Data 或再分发。

## 默认规则

1. `license_status` 为 `UNKNOWN`、`UNRESOLVED`、`PRESENT_NOT_REVIEWED`、`MIXED` 或 `TBD` 时，决定一律为 `NO_IMPORT`。
2. 法律/许可可导入不等于科学上可确认。`DEVELOPMENT_ONLY / CONTAMINATED_FOR_CONFIRMATION` 是科学用途上限，补齐许可证和哈希也不能升级。
3. 禁止复制整个外部仓库、隐藏目录、Git 元数据、缓存、日志、结果目录或未列入 allowlist 的旁文件。
4. 禁止复制、读取、打印或登记密码、私钥、token、cookie、连接串、账户配置以及可能携带这些内容的日志。凭据扫描记录只能包含 `PASS/FAIL`、扫描器版本和时间；不得保存命中值。
5. 原始资产不进入 Git。本目录可保存许可证允许保存的文本或权威链接快照、署名文本、条款审查记录和哈希。

## 每个资产所需的许可记录

正式记录应按 `asset_id` 建立，至少包含：

- `asset_id` 和 `source_id`；
- 上游项目/数据集名称、权利人和权威来源 URL；
- 许可证名称、SPDX 标识（如适用）、版本、许可证原文或不可变快照的 SHA-256；
- 访问日期和条款生效日期；
- 条款覆盖的精确文件/目录范围；
- 是否允许研究使用、改作、在远程服务器处理、生成派生物、发表聚合结果、公开逐图 Source Data、公开原始/转换数据和再分发；
- 所需署名、引用、NOTICE、share-alike、非商业或地域/账户限制；
- 数据隐私、个人信息、地图/交通基础设施敏感性和伦理审查结论；
- 审查人、第二复核人、决定日期和 `APPROVED / RESTRICTED / REJECTED` 结论。

如果一个 bundle 混合多个上游来源，必须拆分到可分别许可的最小资产；不得用某个顶层 LICENSE 推定所有嵌套数据均受其覆盖。

## 受控导入 Gate

导入顺序不可颠倒：

1. `IG-0 来源冻结`：数据保管人生成显式 allowlist、源相对路径、文件大小、逐文件 SHA-256 和按排序清单计算的 bundle SHA-256。外部源仓 dirty 时，源 commit 只能作为观察上下文，不能替代内容哈希。
2. `IG-1 许可与署名`：完成上述权利审查并由两人复核。任何不明条款立即停止。
3. `IG-2 凭据/敏感性`：在源侧对 allowlist 做扫描和排除；本项目只接收扫描结论及不含秘密值的排除清单。发现凭据载体则拒绝整个 bundle，清理后重新生成全部哈希。
4. `IG-3 污染`：核对 `data/registry/contamination_ledger.csv`。确认性用途必须有独立性证据；开发资产即使通过本 Gate 也只能用于开发。
5. `IG-4 协议冻结`：对于 LIS/RIO，城市角色、终点、事件、统计模型、排除和失败规则的冻结时间与哈希必须早于任何结局访问。
6. `IG-5 转换`：从只读入站区用当前项目版本化脚本转换；记录脚本 commit、环境锁、输入/输出哈希、结构 QA 和所有丢弃记录。禁止手工修改。
7. `IG-6 解封`：两名独立复核人核对清单、许可、扫描、污染、freeze chronology 与哈希闭环，签发最小权限和用途限定决定。

任一 Gate 失败都不得通过“换路径复制”“先跑后补登记”或只记录压缩包哈希来绕过。上游内容发生一字节变化即视为新版本，重新走全部 Gate。

## 推荐的 provenance 字段

每个获准 bundle 至少记录：

```yaml
asset_id: "TBD"
source_id: "SRC-NATURE-SIGNALCONTROL"
source_observed_commit: "2e00eb999fc6231dfb3adaa2012fc417e05bd775"
source_relative_paths: []
source_worktree_clean: false
allowlist_manifest_sha256: "TBD"
content_bundle_sha256: "TBD"
license_record_sha256: "TBD"
credential_scan: "TBD_PASS_OR_FAIL_ONLY"
sensitivity_class: "TBD"
contamination_ledger_id: "TBD"
allowed_role: "TBD"
transform_script_commit: "TBD"
environment_lock_sha256: "TBD"
derived_bundle_sha256: "TBD"
reviewed_by: []
approved_at_utc: "TBD"
```

模板中的 `TBD` 不构成批准。所有必填值、双人签字和对应证据齐备前，`external_sources.yaml` 中的 `import_decision` 必须保持 `BLOCKED`。
