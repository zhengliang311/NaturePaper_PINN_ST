# NDW VILD DBF 内容预检结果

## 结论

官方 VILD 6.13.A 压缩包可以由 v0.3 元数据探针按真实 DBF 结构解析，并能构造一个由 9,768
个正式链点组成的闭合有向 successor 图。该结果只解决静态位置参考的技术可用性；没有获取
NDW 动态产品，没有读取交通流量或速度，也不构成事件、传播、恢复、交通信控韧性或 PINN
性能证据。六个前瞻时点尚未运行。

## 服务器预检

- ZIP 含 38 个文件；唯一主库为 `VILD6.13.A.dbf`，解压大小 3,463,464 bytes，共 11,939
  条 active records，DBF version byte 为 3，language-driver byte 为 87，采用 `cp1252`。
- `LOC_NR` 11,939 个值均非空且唯一。内部版本记录为
  `LOC_NR=0, LOC_TYPE=V1.0, FIRST_NAME=6.13.A`，三个相关引用字段均为 `0`。
- WGS84/RD 下的 `vild_point.dbf` 仅含 `LOC_NR`，按官方手册只作为几何属性表，不参与主拓扑
  解析。
- 实际出现 25 种 P 类型。依据官方 VILD 6 手册，冻结其中 23 种为链节点；`P3.7` 与 `P3.8`
  是浮动点位，共 76 条，不进入 successor 图。
- 23 种正式链点共 9,768 条。正向和负向各有 1,435 个 `0` 后继；两方向的空白后继、未解析
  非零后继和指向非链类型的后继均为 0。
- 9,768 条正式链点的 `LIN_REF` 均非空、非零并可解析，只指向已观察到的 L 类型。正式解析
  入口再次读取同一 ZIP 后成功得到 9,768 节点的闭合图。

预检输出为 `schema-content-r2.json`（38,099 bytes），图验证输出为
`graph-validation.json`（334 bytes）；本地只拉取这两个紧凑 JSON。41 MB 临时 ZIP 在完成图验证
后已从服务器临时目录删除，未拉到本地。

## 实现修正

预检关闭了三个会改变解析决定的问题：

1. 不再把 DBF version byte 3 误称为 dBase IV，实际产物统一称为 DBF；
2. `LOC_NR=0` 的版本记录与 successor 的 `0` 空值被明确区分；
3. successor 不只验证“指向任意位置”，还验证目标必须属于冻结的正式 P 类型。

配置同时冻结主库成员、字段描述、内部版本身份、23 种链点、两种浮动点、`0` 空后继和点行
非空 `LIN_REF`。正式解析遇到未审查的新 P 类型会停止，不自动纳入。

## 非数据验证

单时点 runner focused tests 为 24 passed，六时点调度 tests 为 8 passed。联合既有 NDW
current-event、legacy-direction 和 structured-linkability 回归后共 70 passed。所有测试均未
发起网络请求、未读取交通值，也未运行交通演化。

官方依据为 NDW 的 [VILD 产品页](https://docs.ndw.nu/producten/vild/) 与
[VILD 6 技术手册](https://docs.ndw.nu/blob/TechnischHandboekVILD620191101.pdf)，重点为
§2.4–2.5、§4.1–4.2.6、§4.6、§5.2.5–5.2.6、§7.2 与附录 C。

## 下一步与边界

按已固定的六个 UTC 时点部署 metadata-only 调度。每个时点仍先选择第一名事件再做 episode
去重，不换次名事件，不因首次阳性提前停止，不补做漏失时点。v0.3 全程禁止读取交通值。
技术状态只在同一时点的 300 s 窗口内最多尝试 3 次、间隔 30 s；未解决时停止且不跨时点。
只有最终状态唯一固定一个方向、一条 successor 路径以及两个不同拓扑位置的测点，后续才可
另行提出历史分钟值研究；单事件联结成功也只说明数据链可行。
