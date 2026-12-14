# Binance PM 币本位条件单离线核对

[离线工具](../uta/pm_monitor.py) 只读取标准输入的两次合成或脱敏采集结果。它不联网，不读取密钥，不写账本，不接入模拟撮合或清算。范围限标准 PM 账户与 CM Algo 全量挂单。UM、旧 conditional、普通挂单和 PM Pro 不得混入。

## 复算

```bash
python -m uta.pm_monitor < tests/fixtures/pm_cm.json
```

[合成输入](../tests/fixtures/pm_cm.json) 中 BTCUSD_PERP 的 algoId 101 从一笔变为零笔。输出 REVIEW，退出码 1。工具按 symbol 和整数 algoId 核对，保留两种权益 90.00 和 100.00 及 uniMMR 1.25。金额为美元十进制字符串，原精度输出。actualEquity 未应用抵押率，不可直接替代 accountEquity。工具不推导阈值、负债、清算风险或保护覆盖率。

| 退出码 | 状态 | 处理 |
| --- | --- | --- |
| 0 | COMPARED | 未发现消失或状态变化，新增 ID 单列，不能据此确定账户安全 |
| 1 | REVIEW | ID 消失或 algoStatus 变化。按历史单、ALGO_UPDATE 和成交记录核对原因，不能直接判定撤单 |
| 2 | UNKNOWN | 不输出有效订单数。保留上次有效记录并告警，待重新取得完整数据 |

采集方提供同一匿名 account_key、同一时钟的毫秒时间 now_ms、最大允许年龄 max_age_ms 和每个响应的 captured_ms。前一轮所有采集必须早于后一轮。历史回放用回放时钟。采集方必须确认请求成功、数据新鲜且完整才标 complete=true。params 仅记录业务过滤条件，全量请求传空对象。不要传签名、请求头或身份信息。工具无法识别上游错误标注的完整性、缓存数据或两次请求间的并发成交。只有核对所需字段会被校验。

## 2026 年 12 月兼容性依据

- [11 月 28 日变更日志](https://developers.binance.com/en/docs/products/derivatives-trading-portfolio-margin/change-log) 计划 12 月 16 日启用 CM algo 与 ALGO_UPDATE，旧 conditional 标记弃用。启用时间及旧接口最终停用时间未实测。迁移时两套数据分别留存，禁止把旧 orderId 当作 algoId。
- [CM 查询文档](https://developers.binance.com/en/docs/catalog/advanced-trading-derivatives-trading-portfolio-margin/api/rest-api/trade) 列出指定单个 symbol 权重 1，省略 symbol 权重 40。[账户查询](https://developers.binance.com/en/docs/catalog/advanced-trading-derivatives-trading-portfolio-margin/api/rest-api/account) 权重 20。按这两项计算，一轮全量采集预留 60 IP 权重，另计其他请求与重试。
- [12 月 8 日维护延期公告](https://www.binance.com/en/support/announcement/detail/1339c9dd1c284d43b5a0a43d58d210f6) 涉及 12 月 18 日北京时间 15–18 时普通用户部分 Margin 订单。该范围应由杠杆订单流水另行核对，不能从 CM Algo 列表推断。

[测试](../tests/test_pm_monitor.py) 使用合成数据。未验证真实接口可用性、事件顺序或生产账户。
