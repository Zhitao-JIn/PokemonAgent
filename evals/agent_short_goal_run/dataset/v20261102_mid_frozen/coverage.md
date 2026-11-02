# v20261102_mid_frozen 覆盖表

所有样本均为一个冻结 episode，task 表留空；任务由模型拆解。预算和 times 读取统一评测配置。

| sample_id | episode 数 | task 数建议 | check_id |
|---|---:|---:|---|
| mid_walk_to_pallet | 1 | 6 | walk_to_pallet |
| mid_heal_buy_return | 1 | 6 | heal_buy_return |
| mid_catch_then_heal | 1 | 6 | catch_then_heal |
| mid_customers_hint_buy | 1 | 6 | customer_hint_any_purchase |
| mid_cure_poison_budget | 1 | 6 | cure_poison_budget |
| mid_shop_interaction | 1 | 6 | shop_two_customers_dialogue |
| mid_faint_switch_escape | 1 | 6 | faint_switch_escape |

这是一组执行与简单上下文组合任务，不据此认定跨 episode 记忆收益。商店顾客身份由两句不同台词验证。新版本不沿用历史 oracle 步数作为已验证基线。
