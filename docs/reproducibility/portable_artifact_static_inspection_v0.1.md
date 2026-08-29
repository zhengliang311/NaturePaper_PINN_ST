# 便携运行时制品 Phase A0 静态归档检查（v0.1 候选）

> 这是内部复现与安全审计档案，不是论文正文或电子补充材料。版本号、阶段、门槛、回执和阻断项等内部语言不进入论文。当前仅完成合成良性/恶意归档验证；没有连接服务器、下载真实制品、解包制品或执行任何制品。

## 结论边界

本候选把 42 个锁定制品逐字节重新计算 SHA-256，并对两个 `tar.gz` 和 40 个 wheel/ZIP 做只读静态枚举。检查器不解包、不把任何成员写到磁盘、不执行归档内文件，不启动子进程，不联网，不调用动态加载器或 `ldd`，不导入科学计算包，也不运行 SUMO、TraCI、PINN 训练或推理。唯一允许产生的新文件是调用者明确指定的静态检查回执与私有操作回执。

通过静态检查只表示“在本策略与解析器下未发现被禁止的归档结构”。它不证明可安全解包，不证明发布者身份或可复现构建，不证明 ELF 依赖闭包、CUDA/驱动兼容性、SUMO 可运行性或科研结果有效性，不能转化为正式运行准入或科研执行授权。

当前检查器会核对 wheel 文件名、版本、标签、`METADATA`/`WHEEL` 身份与
`RECORD` 完整性，但尚未把每个 wheel 的 `Requires-Dist`（含 environment
marker 求值）重新投影为依赖图并与便携运行时合同逐边比较。因此，现有静态
检查通过不能证明依赖闭包语义已经独立重放；在真实 42 制品 bundle 的正式
运行时准入之前，必须补充该项检查并保持 formal/research 授权为 false。

## 精确输入绑定

- Phase A0 合同：`configs/environments/portable_artifact_static_inspection_contract_v0.1.json`
- Phase A0 合同原始 SHA-256：`640c57f51308563773f28a5b4d9d20a6ae2826aef7f9b2f04fe7bf0ec1186a2d`
- 固定 inspector 源码 SHA-256：`1cdb30b58be5054cce891dbf0f11f442074202b4a43a4a52f0764da821a1f6c7`
- 便携运行时合同原始 SHA-256：`164f6ccbe231ae82a56ee37a3ae0ac1d19536b5d94ea462913aa4b6cb59f5786`
- 规范化阶段清单 SHA-256：`84710197aa93a21b43f4bb3c2016889f54dcc3e39ab4448cd89f7b4597004ac4`
- 清单制品数：42；清单中实际最大制品为 848,725,913 bytes，低于合同的 2,147,483,648-byte 单制品上限。
- 真实运行还必须由调用者分别提供 bundle receipt 与先前独立 bundle verification report 的外部期望 SHA-256；仅相信文件内自报哈希会失败关闭。

## 静态检查面

所有归档路径必须是 NFC、相对路径，且不得含 NUL、反斜杠、空组件、`.` 或 `..` 组件；规范化路径不得重复。链接必须解析到归档内部已声明成员；tar hardlink 还必须指向归档内 regular member。设备、FIFO、socket、setuid/setgid、GNU sparse、危险 PAX/xattr/ACL 元数据均被拒绝；`SCHILY.filetype` 无论声明 `sparse`、`socket` 或其他值均失败关闭。

压缩流在归档解析前完整消费并设置解压总量与膨胀比上限；拼接压缩流、物理尾随字节和 tar 结束标记后的非零解压字节会失败。tar 结构头以 512-byte 记录预扫描，从而在 `tarfile` 读取扩展头之前限制 PAX/GNU longname 元数据；随后逐成员迭代，避免先调用无界 `getmembers()`。

wheel/ZIP 在构造 `ZipFile` 前检查物理 EOF 处的 EOCD，将成员数限制为 200,000、中央目录限制为 67,108,864 bytes；这个上限是候选操作限界，真实 42 件 bundle 尚未运行，因此真实兼容性仍需由首次检查确认。中央目录逐字节重放后、任何 local header、raw-DEFLATE 或 payload 重放前，检查器先对全部 `ZipInfo` 完成纯元数据预检：加密位、压缩方法、成员与压缩尺寸、单成员与总载荷膨胀率、成员类型、规范化路径、重复路径、set-id 以及 metadata/symlink 捕获尺寸必须全部通过；任一资源限额失败时三类后续重放调用数均为零。随后结构化解析 local header 与 extra fields，拒绝 ZIP64、中央/局部名称、方法、CRC 或大小漂移、隐藏间隙、成员/归档注释和尾随伪中央目录。每个 DEFLATED 成员还独立流式重放声明的原始压缩字节，要求 raw-DEFLATE 恰好在 `compressed_size` 末端到达 EOF，且 `unused_data` 与 `unconsumed_tail` 均为空。每个 payload 仅流式读取，重新计算 CRC-32 与 SHA-256。

wheel 必须只有一个与文件名一致的 `.dist-info` 根；`METADATA` 的 Name/Version、`WHEEL` 的标签集合以及文件名展开标签必须一致。`RECORD` 必须恰好覆盖全部非目录成员；除 RECORD 自身的空 hash/size 外，每行必须具有规范 `sha256=` base64url 摘要和精确字节数。以 `0x7fELF` 开头的成员只记录为 ELF candidate，绝不加载或执行。

## 文件系统与不同机器配置

真实检查只允许在 Linux 上运行，并要求 `O_NOFOLLOW|O_NONBLOCK`。每个输入先验证物理父目录，再打开父目录描述符并以 `dir_fd` 相对打开最终文件；这使 FIFO 能在 `fstat` 前无阻塞打开并立即按非 regular file 拒绝，也缩小父目录路径置换窗口。bundle 目录必须是当前用户拥有的物理目录、模式 `0700`；制品必须是 owner-owned、link count 1、模式 `0400` 的 regular file。每个制品在散列和归档遍历前后比较稳定 `fstat` 字段；bundle 控制文件与目录树也做同类重放。输出使用 `O_CREAT|O_EXCL|O_NOFOLLOW`、模式 `0600`，拒绝覆盖预存在 regular file、symlink 或 hardlink，且输出必须位于被检 bundle 之外。

不同机器的 CPU、内核、glibc、Python 标准库实现、文件系统和权限状态可能影响“操作能否通过”以及未来的运行性能/数值结果。因此私有操作回执记录 Python、内核/架构、文件身份、权限和稳定性，跨机器必须各自产生并比较证据，不能把一台机器的通过外推到另一台机器。相反，确定性静态检查回执只由锁定字节、外部哈希和静态成员内容导出，不包含主机路径或硬件信息；本候选仍明确将“配置无关性已经证明”保持为 false。未来涉及 ELF、驱动、CUDA、SUMO 或 PINN 的机器差异必须进入单独的运行准入与科研重复性审核。

## 只读调用与同实现锁定复验

以下接口不下载任何内容。调用前必须已经有受控形成的 42 件 bundle 及外部保存的 bundle receipt/report；两个输出路径必须不存在：

```text
python3 scripts/remote/inspect_portable_artifact_archives_v01.py \
  --inspection-contract configs/environments/portable_artifact_static_inspection_contract_v0.1.json \
  --portable-contract configs/environments/common_linux_portable_runtime_lock_v0.2.json \
  --stage-manifest /ABS/manifest.canonical.json \
  --bundle-receipt /ABS/bundle_receipt.canonical.json \
  --expected-bundle-receipt-sha256 <EXTERNAL_SHA256> \
  --bundle-verification-report /ABS/bundle_verification.canonical.json \
  --expected-bundle-verification-report-sha256 <EXTERNAL_SHA256> \
  --bundle-dir /ABS/locked_bundle \
  --inspection-receipt-output /ABS/new_static_inspection.canonical.json \
  --operation-receipt-output /ABS/new_private_operation.canonical.json
```

`verify_portable_artifact_static_inspection_v01.py` 在编译或执行相邻 inspector 源码前，先把源码 SHA-256 与 verifier 内固定的期望值比较；随后接收相同输入及两个回执的外部期望 SHA-256，重新遍历全部 42 件制品并要求确定性回执和私有操作回执逐字节一致，只把规范化复验报告输出到 stdout。这是 `SAME_PINNED_INSPECTOR_IMPLEMENTATION` 重放，不是独立解析器实现；报告显式保持 `independent_parser_implementation_replay_passed: false`。即使复验通过，formal/research 标志仍为 false，并保留“未独立证明无执行/无落盘”“未证明机器配置无关性”等阻断边界。

## 当前验证状态

当前只运行本地合成测试，覆盖路径穿越、别名/重复路径、逃逸链接、特殊文件、set-id、`SCHILY.filetype`、PAX/GNU sparse、压缩炸弹、拼接流、尾随字节、raw-DEFLATE 结束标记后的声明区间隐藏字节、ZIP EOCD/中央目录/local header 漂移、ZIP64、加密位、CRC 损坏、wheel identity/tag/RECORD 漂移、元数据资源限额失败时 local/raw/payload 重放调用数均为零，以及输出覆盖攻击。未使用任何真实服务器、下载或真实 42 件 bundle，因此 `REAL_42_ARTIFACT_BUNDLE_NOT_INSPECTED` 在候选合同中继续作为阻断项；当前测试结果必须以本次实际复验输出为准，不沿用旧 39 件合同的历史测试计数。
