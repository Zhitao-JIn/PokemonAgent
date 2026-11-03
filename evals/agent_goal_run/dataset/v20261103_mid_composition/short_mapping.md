# 短期到中期的行为映射

基于短期 v20261102_short_frozen_v4 的 39 条样本。下表说明组合中涉及的行为，不把脚本执行、不同对象或不同边界当作原短期样本的完整复测。空缺为本轮有意不补。

| 短期样本 | 中期对应 |
|---|---|
| `knowledge_wild_encounter` | M06、M12 |
| `knowledge_door_transition` | M02、M05、M07、M12 |
| `knowledge_npc_dialogue` | M03 |
| `knowledge_movement_obstacle` | M07、M12（涉及导航，不单独归因绕障） |
| `knowledge_dialogue_advance` | M03、M07 |
| `knowledge_battle_action_menu` | M05（涉及 RUN；不覆盖移到后停手） |
| `knowledge_battle_fight_menu` | M10、M11 |
| `knowledge_battle_move_select` | M10、M11 |
| `knowledge_battle_pokemon_switch` | M05 |
| `knowledge_battle_item_use` | M02、M06、M12 |
| `knowledge_battle_run_attempt` | M05 |
| `knowledge_shop_open_buy_menu` | M01、M03、M04、M09 |
| `knowledge_shop_select_item` | M01、M03、M04、M09 |
| `knowledge_shop_confirm_purchase` | M01、M03、M04、M09 |
| `knowledge_shop_cancel_purchase` | 本轮不补 |
| `knowledge_catch_weaken_target` | 不强制（M10、M11 涉及攻击，不据此认定捕获前削弱） |
| `knowledge_catch_throw_ball` | M02、M06、M12 |
| `knowledge_pokemon_center_enter` | M02、M05 |
| `knowledge_pokemon_center_heal` | M02、M05 |
| `script_circle_walk` | 本轮不补 |
| `script_interact_facing` | M07 |
| `script_exit_map` | M02、M05、M07、M12 |
| `script_open_menu_to` | M08、M09、M13 |
| `script_buy_item` | M04、M09（数量为 2，与短期 1 颗不同） |
| `script_sell_item_and_quit` | M04 |
| `script_naming_enter_name` | M06（新捕获个体的昵称；不复刻旧起点） |
| `script_switch_send_out` | M05 |
| `script_bag_use` | M08（对象与短期不同） |
| `script_bag_toss_and_close` | M09（丢弃 POTION，不是两颗球） |
| `script_party_switch_and_close` | M13（对象与短期不同） |
| `script_party_stats` | 本轮不补 |
| `script_pc_withdraw_item_and_log_off` | M08 |
| `script_pc_deposit_item_and_log_off` | 本轮不补 |
| `script_pc_toss_item_and_log_off` | 本轮不补 |
| `script_pc_withdraw_pokemon_and_log_off` | M13 |
| `script_pc_deposit_pokemon_and_log_off` | M12 |
| `script_pc_change_box_and_log_off` | M13 |
| `script_learn_forget` | M10 |
| `script_learn_skip` | M11 |
