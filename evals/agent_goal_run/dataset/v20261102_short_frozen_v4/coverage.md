# v20261102_short_frozen_v4 覆盖表

保留原 19 条短期样本，新增 20 条最小操作样本。每个新增样本涉及一个脚本；商店退出、背包/队伍/PC 关闭采用两个脚本的短序列。全部样本为 `val`。新增样本的判据核对 trace 中对应脚本成功；`exit_map` 还核对发生换图。原购买样本 `knowledge_shop_confirm_purchase` 的 `shop_bought` 判据也核对 `buy_item` 成功。

| 类别 | 新增数 | 样本 |
|---|---:|---|
| battle | 1 | script_switch_send_out |
| interaction | 1 | script_interact_facing |
| inventory | 2 | script_bag_use, script_bag_toss_and_close |
| learn_move | 2 | script_learn_forget, script_learn_skip |
| menu | 1 | script_open_menu_to |
| movement | 2 | script_circle_walk, script_exit_map |
| naming | 1 | script_naming_enter_name |
| party | 2 | script_party_switch_and_close, script_party_stats |
| pc | 6 | script_pc_withdraw_item_and_log_off, script_pc_deposit_item_and_log_off, script_pc_toss_item_and_log_off, script_pc_withdraw_pokemon_and_log_off, script_pc_deposit_pokemon_and_log_off, script_pc_change_box_and_log_off |
| shop | 2 | script_buy_item, script_sell_item_and_quit |

买卖任务从商店店内起点开始。`buy_item` / `sell_item` 本身负责走到店员、打开菜单和完成交易；`sell_item` 样本随后调用 `shop_quit`。交易脚本会对账钱和背包变化。`shop_buy` / `shop_sell` 为内部组合调用，不独立暴露给模型。

暂未补：`wait_until_scene`（转场瞬态起点）与 `party_field_move`（没有已确认可用场外招式的成功起点）。

候选存档来源、预处理键和准备步骤记录在 `freeze_steps.json`；样本引用的起点字节及哈希是本版本冻结真源。

本版本仅明确五条 PC 操作样本的完成信号：主体操作完成且 PC 菜单关闭、回到行走场景；冻结 task 数、动作预算、起点及机械脚本判据保持不变。
