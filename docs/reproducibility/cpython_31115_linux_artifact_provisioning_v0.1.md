# CPython 3.11.15 Linux x86_64 候选构件锁定与未来部署规程 v0.1

> 状态：`DRAFT_NOT_PROVISIONED / HOLD`。这是内部复现与审计材料，不属于论文正文或补充材料。本文没有授权科研运行、二进制再分发或任何服务器变更，也不保存机器端点、账户、端口或凭据。

## 1. 结论

GPU1 与 GPU2 的统一解释器已有一个可严格标识的候选方案：Astral `python-build-standalone` 发布的 CPython 3.11.15、Linux x86_64 GNU、`install_only_stripped` 构件，发布标签为 `20260807`。该构件同时是 uv 0.12.7 冻结下载注册表中键 `cpython-3.11.15-linux-x86_64-gnu` 的精确映射，因此解释器构件与部署工具的内置注册表没有漂移。

但是，本地核验只能锁定公开下载字节和归档成员，不能代替两台 Linux 主机上的解包树、ELF、动态加载器、glibc 和许可证通知回执。当前仍为 `HOLD`，不得把本 DRAFT 原地改成 FINAL；未来证据齐备后必须产生新的版本化最终锁。

| 对象 | 锁定值 |
|---|---|
| CPython 构件 | `cpython-3.11.15+20260807-x86_64-unknown-linux-gnu-install_only_stripped.tar.gz` |
| 构件大小 | `30,939,767` bytes |
| 构件 SHA-256 | `69dfac9d0f15a0b9281a38486f212cbf76421609228c184dc0d34a0533d57ba6` |
| 目标/构建 | `x86_64-unknown-linux-gnu`; `pgo+lto`; stripped |
| 发布者最低 glibc | `2.17`；本项目采用更严格的 `2.28` |
| uv | `0.12.7`，Linux x86_64 GNU |
| uv 归档 SHA-256 | `788f18abea7c5f55d6216e4f5613fd89d4d59b631efeec117b2b07fe72f1da21` |
| uv 可执行文件 SHA-256 | `8264360c1b0a6f3df3d31620942216f57bba860179a2fc0916af1e5cf87c0d52` |
| uv 下载元数据 SHA-256 | `f32af0997e9fa2cafeb3efe2b74efa83c3f905da00115283ffc22109799ceb08` |

精确 URL、成员哈希、许可证材料和未来回执字段均以 [`cpython_31115_linux_artifact_lock_v0.1.json`](../../configs/environments/cpython_31115_linux_artifact_lock_v0.1.json) 为准。

## 2. Python 上游与第三方构建的信任边界

[Python 3.11.15 官方发布页](https://www.python.org/downloads/release/python-31115/)将其列为安全修复阶段的源码发布，并明确没有该版本的官方二进制安装器；Python 3.11 系列最后一个带官方二进制安装器的版本是 3.11.9。官方 `Python-3.11.15.tar.xz` 的 SHA-256 为 `272179ddd9a2e41a0fc8e42e33dfbdca0b3711aa5abf372d3f2d51543d09b625`。

该官方源码发布页还提供 Sigstore/GPG 核验入口，但本 DRAFT 没有完成源码签名或证明核验，也没有从该源码独立复现所选二进制。即使未来验证官方源码签名，也只能认证 Python 上游源码，不能给 Astral 的第三方预编译二进制提供虚假背书。

[uv 的 Python 安装指南](https://docs.astral.sh/uv/guides/install-python/)与[版本概念说明](https://docs.astral.sh/uv/concepts/python-versions/)说明，uv 使用 Astral `python-build-standalone` 提供的可分发 Python。由此必须明确区分：

- Python 语言运行时的上游源码和 PSF 许可证来自 Python Software Foundation；
- 选中的 Linux 二进制由 Astral 第三方构建，不是 `python.org` 发布或背书的官方二进制；
- SHA-256 能标识所审查的字节，但不能证明发布者身份，也不能替代签名或可复现构建；
- 本 DRAFT 没有从源码独立复现该二进制，也没有复现其全部传递构建输入。因此，这部分供应链信任必须在最终复现档案中如实保留。

这也是保留 `HOLD` 的实质原因之一，而不是文档上的形式状态。

## 3. 选择与哈希交叉核验

候选构件使用三个相互独立程度不同的证据通道交叉核验：

1. uv 0.12.7 标签下的 `download-metadata.json` 将注册表键精确映射到 `20260807`、同一 URL 和同一 SHA-256；
2. GitHub 发布资产 API 返回相同的资产大小和 SHA-256 digest；
3. 对公开发布资产进行独立下载后，本地重新计算的大小和 SHA-256 再次一致。

以上三个通道都得到 `69dfac...57ba6`。uv 归档则由 GitHub 发布资产 digest 与独立下载哈希双重一致确认。uv 元数据文件本身没有单独的上游签名声明，本锁记录的是固定标签原始文件的独立下载哈希，不能把它描述为签名验证。

uv 0.12.7 官方发布页声明其发布构件带 GitHub Artifact Attestations，并给出 `gh attestation verify` 核验路径；本 DRAFT 尚未执行该核验，因此锁中明确记录 `uv_artifact_attestation_verified_by_this_draft = false`。对 `python-build-standalone` 的 `20260807` 精确资产，本次没有可靠确认其 attestation 是否存在，状态只能是 `UNKNOWN_NOT_VERIFIED`，不能依据其他 Astral 项目或其他发布日期进行外推。

归档内直接检查 `_sysconfigdata__linux_x86_64-linux-gnu.py`，得到 `--build=x86_64-unknown-linux-gnu`、`--host=x86_64-unknown-linux-gnu`、`--enable-optimizations`、`--with-lto`、PGO 测试任务及 profile-use 标志。因此 `pgo+lto` 是归档内容证据，而不只是从 `install_only` 命名推断。

先前找到的 `20260718` 非 stripped 构件也有固定哈希，但它不是 uv 0.12.7 注册表选中的对象，故被明确拒绝。最新 Astral 发布已转向 CPython 3.11.16；不能把“最新版本”解析用于本研究所需的 3.11.15。

## 4. glibc、ELF 与机器配置影响

[`python-build-standalone` 运行说明](https://github.com/astral-sh/python-build-standalone/blob/main/docs/running.rst)将 `x86_64-unknown-linux-gnu` 作为 Linux 编译扩展的基线目标；其文档说明多数 Linux 目标需要 glibc 2.17 或更新版本。uv 的[平台支持政策](https://docs.astral.sh/uv/reference/policies/platforms/)将官方 x86_64 GNU/Linux uv 二进制对应到 `manylinux_2_17_x86_64`。本项目现有科学依赖闭包采用更严格的 glibc 2.28 下限。

“版本号达到下限”只是必要条件，并不足以证明两机等价。正式部署后，每台机器都必须保存：

- `python3.11`、`libpython3.11.so.1.0`、sysconfig 的实测哈希；
- ELF interpreter、`DT_NEEDED`、解析后的 realpath 与每个共享库字节哈希；
- ELF 要求的 glibc version-symbol 集合；
- 主机 glibc 版本、glibc 库哈希和动态加载器哈希；
- 解包后的全树内容哈希及符号链接清单哈希。

因此，不同机器配置确实可能影响结果。即使 Python 归档相同，glibc、动态加载器、BLAS/CUDA/驱动、CPU 指令分派或 GPU 硬件不同，也可能改变浮点舍入、内核选择和确定性表现。只有锁中所有“同字节字段”和外层 GPU 运行时锁的等价字段都一致，才可把 GPU1/GPU2 视为同环境重复；任一字段不一致，都必须标为跨机器敏感性分析，不能把样本当作可直接合并的独立重复。

## 5. 许可证与再分发边界

许可证核验分三层：

- CPython 运行时受 [PSF License Agreement 及历史许可证](https://docs.python.org/3.11/license.html)约束，并可能包含采用其他许可证的组件；
- `python-build-standalone` 构建工具源码以 MPL-2.0 发布，但这不等于整个二进制仅受 MPL-2.0 约束；
- uv 采用 `Apache-2.0 OR MIT` 双许可证。

选中构件包含 CPython `LICENSE.txt`，也包含 pip、setuptools 及其 vendored 组件的若干许可证文件；但 `install_only` 归档不包含完整的 `PYTHON.json` 构建元数据。为防止遗漏，本锁另外固定 `python-build-standalone` 的 `20260807` 源码标签归档：大小 `443,039` bytes，SHA-256 为 `7381b66fd6674fb1f2d2fe6b8240a474f1d9b4ac1135c458943657c9cc2318ae`。其中根级 `LICENSE*` 文件共 20 个、总计 143,993 bytes；按 UTF-8 文件名排序，并对 `relative_name NUL size NUL sha256 LF` 记录串计算的清单 SHA-256 为 `b96bd8a5fe152d9a06602aad6bd164809ae5d4d4f34b98b474514a4e34ab9533`。

正式再分发前必须将完整许可证/通知包与构件共同留存，保留所有通知，并完成适用场景的法律审查。本记录只是工程证据，不是法律意见或再分发批准。

## 6. 未来只允许的部署顺序

以下流程尚未执行。未来获得服务器写入授权且主机空闲时，每个角色必须独立执行相同步骤，并由只读比较器核验回执：

1. 预检 Linux、x86_64、glibc 不低于 2.28；不满足则停止。
2. 在新的角色隔离暂存区下载锁定的 uv 归档和 CPython 构件；下载未完成前不解包。
3. 先核验文件名、大小和 SHA-256，再解包 uv；核验 uv 可执行文件哈希及 `0.12.7` 版本读回，禁止自更新和未锁定后备解析。
4. 按 uv 官方发布说明核验 uv 构件的 GitHub Artifact Attestation，并保存去敏后的证明回执哈希；失败则停止。对精确的 `python-build-standalone` 构件先核实是否有可验证的 attestation：若有则验证并留存；若没有，必须在新版本最终风险评审中明确处理，不能静默跳过。
5. 确认 uv 内置注册表元数据字节/映射与本锁一致，再将 CPython 3.11.15 安装到新的逻辑角色根目录。若 uv 请求其他 URL、标签或哈希，立即失败。
6. 在原生 Linux 文件系统上计算规范化解包树、符号链接和可执行权限回执；不得以 Windows 上不完整的符号链接解包结果代替。
7. 使用 Linux ELF 工具获取 interpreter、`DT_NEEDED`、version symbols 和真实加载库闭包，并对全部库字节计算 SHA-256。
8. 创建独立科学虚拟环境，确认 `include-system-site-packages = false`，禁用用户 site；基础解释器随附的 pip 26.2.1 和 setuptools 82.0.1 不得满足科学依赖锁。
9. 科学依赖继续由 `pinn_gpu_runtime_lock_v0.1.json` 的 wheel 闭包治理；解释器锁不能替代 wheel、GPU、驱动、CUDA、数值策略和 canary 的外层核验。
10. 保存 GPU1、GPU2 的单机回执，再生成跨机比较回执。不得把观测值回填进本 DRAFT；应生成新版本锁并重新审查。

解包树规范算法按相对 POSIX 路径的 UTF-8 字节排序后，连接全部记录再计算 SHA-256：普通文件记录为 `F NUL path NUL size NUL sha256 LF`，符号链接记录为 `L NUL path NUL target LF`。符号链接另对 `path NUL target LF` 记录串计算清单摘要；普通文件权限另对 `path NUL mode_octal LF` 记录串计算摘要。时间戳、UID/GID 不进入内容身份，文件字节、链接目标及可执行权限都必须被回执约束。

## 7. HOLD 条件与验证方式

当前尚缺 GPU1/GPU2 的构件、uv、解包树、符号链接、ELF/glibc/加载器、许可证包和跨机同字节回执；uv Artifact Attestation 尚未验证，`python-build-standalone` 精确资产的 attestation 状态仍未知；第三方构建也未独立复现，再分发法律审查未完成。因此只能得到“候选身份已锁定”，不能得到“主机环境已经统一”或“可以执行正式实验”。

本地只读验证命令：

```text
python scripts/remote/verify_cpython_31115_artifact_lock_v01.py --repo .
python -m pytest -q tests/workflows/test_cpython_31115_artifact_lock_v01.py
python -m ruff check scripts/remote/verify_cpython_31115_artifact_lock_v01.py tests/workflows/test_cpython_31115_artifact_lock_v01.py
```

成功输出只能是 `PASS_DRAFT_ONLY`，且 `formal_eligible` 必须保持 `false`。
