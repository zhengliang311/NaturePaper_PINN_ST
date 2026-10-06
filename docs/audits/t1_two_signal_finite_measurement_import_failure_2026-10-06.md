# 两信号测量入口导入失败

原固定 a13bcd8 于 2026-10-06T10:01:02.358385Z 包装父实际退出 1；错误为父入口导入 `child_matches` 时解析到了 `scripts/run_t1_two_signal_supply_loss_reference.py`，而非同名 `scripts/remote` 辅助模块。通用入口插入 scripts 搜索路径导致此真实命名冲突。未创建 preflight、host-completion 或实验输出；七新连续候选、后验与独立核算实际均 NOT_RUN，不作科学阴性。

原 stage 的 launch.log、launch.json 和 parent-exit.json 保留。最小修复是在通用入口修改搜索路径之前导入 remote 辅助函数，并以独立新 Python 进程执行 `--help` 检测此入口冲突，不进行交通。科学配置、先验、输入、预算和容差不变；修复若通过，以新固定提交/隔离目录启动，不覆盖原失败目录。

新入口人工检查 1 passed（0.25 s）。Windows 缺少 Linux 的 resource 模块，测试仅用未被调用的导入占位；生产脚本没有兼容层，实际 Linux 环境仍须本次准入。
