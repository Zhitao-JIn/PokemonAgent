# FM-063 商品名大小写不匹配导致 buy_item 拒绝在售道具

- 分类：W 世界·观测与脚本 / 世界脚本/商品解析
- 日期：2026-11-04
- 状态：实现已修复；M01 单次真实模型重跑通过。
- 来源：`.tmp/mid_samples_20261104/mid_buy_and_cure_poison/` 的运行 trace；冻结 oracle `evals/agent_goal_run/dataset/v20261103_mid_composition/oracle_evidence/M01.jsonl.gz`。

## 现象

M01 起点位于地图 42（VIRIDIAN_MART）。模型调用 `buy_item(item="Antidote", count=1)`，工具返回 `not_sold_here`。同一商店的在售表含 `ANTIDOTE`，价格 100；冻结 oracle 使用 `item="ANTIDOTE"` 成功购买，花费 100 并增加一瓶。

## 根因

`buy_item` 先用传入字符串直接查询在售字典，匹配区分大小写；道具名称解析 `item_id()` 本身支持大小写不敏感，但原逻辑在调用它前已拒绝了 `Antidote`。失败未改变模拟器状态，随后 episode/run 因无法继续规划而终止。

## 修正与边界

购买入口现在先将请求名和在售表名称解析为道具 ID，再用在售表中的规范名称执行价格、库存、购买和对账。未知或非在售名称仍返回 `not_sold_here`。历史 M01 结果保留；修复后的独立重跑以 `buy_item(ANTIDOTE)` 返回 `ok`，花费 100、背包增加 1，机械结果 pass、score C 结束。单次重跑确认了此缺陷修复，不代表总体成功率变化。
