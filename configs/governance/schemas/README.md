# 治理 schema 约定

- `TBD` 表示未解决的主字段；包含主字段 `TBD` 的阶段不得标为 `GATE_READY` 或 `PASSED`。
- 时间采用带时区的 ISO 8601 UTC；哈希采用小写 64 位 SHA256；仓库路径采用 POSIX 相对路径。
- 公共进度枚举：`NOT_STARTED/STARTED/PILOT_COMPLETE/GATE_READY/PASSED`。
- 公共决策枚举：`NOT_ASSESSED/PASSED/CONDITIONAL/FAILED`。
- `PASSED` 必须链接不可变 Gate 报告、输入/结果哈希和独立签字。
- `test_access_log.jsonl` 仅在第一次获授权的真实锁定测试访问时创建，之后只允许追加。
- 运行、主张、证据、配置和数据版本必须双向引用；失败和反证必须保留。
- 密码、用户名、私钥、token 和秘密值永不进入仓库或运行清单。

后续以 JSON Schema/Pydantic 实现机器校验；在实现前，本约定和 P0 检查器实行 fail-closed。
