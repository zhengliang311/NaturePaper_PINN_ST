# USDOT CV Pilot 公开样本 schema 探针

日期：2026-09-13
性质：`P1 DEVELOPMENT METADATA AUDIT / NO CITY ROLE / NO OUTCOME SELECTION`

## 问题与决定

本探针只判断 USDOT 当前公开的 Tampa BSM、TIM、SPaT 与 MAP 是否具有同一时间、同一
路侧设备的可联结样本，以及 NYC EVENT 是否保留精确事件时空、道路供给损失、信息可用
时间、清障恢复和独立路网级联端点。它不下载批量行级数据，不查看模型表现，不按交通结局
选择城市或事件。

Tampa 消息覆盖与 NYC EVENT 字段是两个独立可行性问题，严禁跨城市拼成一条证据链。
Tampa 的正时长共同 UTC 包络、全局共同 RSU 和公开 MAP 只是必要条件；即使同时出现，仍须
另做同一 RSU、同一固定时间箱的联合查询。NYC 的候选列名即使存在，也只进入非空性、精度、
语义和独立性人工复核。schema 本身不能建立事件真值或通过 G1/G2。必要条件缺失时，下一步
转为申请同窗完整数据及独立运营事件资料，不把不同日期或不同地点的消息强行拼接。

正式脚本只保存字段、许可、附件名、聚合计数/时间范围/RSU 标识、每种嵌套结构一条样本的
解析器结果和最终可联结性；不保存样本内容。实际探针在固定源码提交后于服务器执行，本文件
随后追加结果。

## 执行结果

源码提交 `15af3a6a41663081ea1b005cdc1dc52a83e2da21` 的 GPU2 首次执行保留于
`/home/erzhu419/NaturePaper_PINN_ST_runs/usdot_cvp_schema_15af3a6_gpu2/run_01`。首个
USDOT 元数据请求返回 HTTP 403；改用浏览器 User-Agent 后仍为 403，CPU1 的相同请求也被
拒绝。因此该次尝试是共享服务器出口的访问技术无效，不解释为数据源不可用，也不继续逐机
尝试。固定源码随后在可访问的本地环境完成；紧凑结果为 100,272 bytes，未保存行级 payload。

四个官方 SODA 样本均为公开可读。Tampa BSM 有 34,464 行，UTC 范围为
2021-03-19 00:17:15--06:59:43；TIM 有 4,926 行，范围为 2021-03-16
05:09:32--17:22:39；SPaT 有 82,392 行，范围为 2021-03-16
00:00:00--00:59:59。三者没有正时长共同时间包络，也没有全局共同 RSU；官方目录查询没有
发现 Tampa MAP-message 数据集。因此公开 Tampa 样本连必要联结条件都不满足。

NYC EVENT 的实时聚合计数为 10,533，其中 BSM 非空 10,533、MAP 与 SPaT 各 729、TIM 35。
schema 不含精确事件时间、精确位置、首次可用时间、车道供给损失、实际清障/开放或独立路网
级联端点字段；这些消息是警告触发前后的混淆记录，不能作为事故或容量损失真值。Tampa
SPaT/TIM 抽取的嵌套字符串不能统一按严格 JSON 解析，本次样本须用 Python literal 解析；NYC
四类嵌套消息样本可按严格 JSON 解析。这是实际数据接口约束，后续适配器必须按来源处理。

Tampa 三个样本标注为 CC BY-SA 4.0；NYC EVENT 标注 `SEE_TERMS_OF_USE`，须结合官方附件
单独审查。最终状态为 `SCHEMA_ACCESSIBLE_BUT_NO_LINKABLE_EVENT_NETWORK_CHAIN`。G1/G2
保持 `NOT_ASSESSED`，不指定城市角色。下一步是申请 Tampa 同一连续窗口的 BSM、TIM、SPaT、
MAP、RSU--intersection 映射、消息可用时间，以及独立的事故、封道、受影响车道、清障与恢复
记录；在获得这些资料前不启动现实事件建模。
