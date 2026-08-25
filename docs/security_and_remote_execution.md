# 远程算力与凭据安全合同

## 当前决定

服务器可以用于后续实验，但在以下条件满足前不启动正式运行：

1. 已披露密码完成轮换；
2. 使用项目专用 SSH 密钥和可信 host-key 指纹；
3. 本地代码有 Git commit，运行配置和数据均有哈希；
4. 每台服务器完成只读 preflight；
5. T0 CPU smoke test 在本地通过；
6. 远程运行目录、磁盘配额和结果拉回校验已定义。

## 禁止事项

- 不把密码放入 Git、YAML、`.env`、命令行、进程参数、shell history 或日志；
- 不使用 `StrictHostKeyChecking=no`；
- 不在服务器上直接修改用于正式主分析的代码；
- 不覆盖已有运行目录或只保留“成功的那次”；
- 不让 GPU/CPU 主机直接访问锁定盲测标签。

## 运行模型

每个远程作业必须绑定：

- `git_commit` 与 dirty 状态；
- 配置、数据、环境锁和容器 digest；
- 主机别名、GPU UUID/CPU、CUDA/驱动；
- 调度 ID、attempt、parent run、开始/结束 UTC；
- stdout/stderr、退出码、失败分类；
- checkpoint 和最终产物 SHA256。

基础设施失败最多按同配置重试两次；NaN/数值失败隔离并提交变更请求，不得自动改超参；科学失败必须进入 Gate verdict。

## 只读 preflight

在管理员通过独立渠道确认 host-key、密码已轮换且项目 SSH 密钥已安装后，先把**已提交且工作树干净**的 commit 部署到服务器，再在远端仓库根目录运行：

```text
python scripts/remote/read_only_preflight.py --repo . --host-alias <registered-alias> --role <cpu-or-gpu> --expected-commit <40-hex-commit>
```

该脚本只采集散列后的主机标识、平台/CPU、磁盘、固定软件包版本、Git commit/dirty 状态、SUMO 和 GPU 清单；不读取通用环境变量，不输出用户名、主目录、SSH 配置或凭据。GPU 角色必须实际看到 GPU，commit 不匹配、dirty、NumPy 缺失或磁盘不足均 fail closed。

preflight 输出还必须：

1. 保存到运行目录并登记 SHA-256；
2. 由独立人员核对 `compute_inventory.yaml` 的 alias 与预期硬件；
3. 明确保持 `confirmatory_compute_authorized=false`，直到 G0/GP0 和相应数据 Gate 独立通过；
4. 不把 preflight 通过解释为科学 Gate 或服务器安全认证本身。
