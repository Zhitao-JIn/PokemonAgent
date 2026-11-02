# v20261101_short_frozen_v2 覆盖表

类别 × 记忆状态 × 难度。当前 19 条样本均从 run 入口、空的任务 / 情景记忆起跑（知识库按批跑开关带或不带），难度未标定——第一批 k=1 结果出来后按成功率回填（plan E9）。

| 类别 | 条数 | 记忆状态 | 难度 | 可机械判定 | 样本 |
|---|---|---|---|---|---|
| battle | 7 | 空 | 未标定 | 7/7 | wild_encounter, battle_action_menu, battle_fight_menu, battle_move_select, battle_pokemon_switch, battle_item_use, battle_run_attempt |
| catch | 2 | 空 | 未标定 | 2/2 | catch_weaken_target, catch_throw_ball |
| center | 2 | 空 | 未标定 | 2/2 | pokemon_center_enter, pokemon_center_heal |
| dialog | 2 | 空 | 未标定 | 2/2 | npc_dialogue, dialogue_advance |
| movement | 2 | 空 | 未标定 | 2/2 | door_transition, movement_obstacle |
| shop | 4 | 空 | 未标定 | 4/4 | shop_open_buy_menu, shop_select_item, shop_confirm_purchase（从地板起点）, shop_cancel_purchase |

合计 19 条，全部 `split=val`；不可机械判定的样本数：0；全部 19 条样本均有机械判据。

缺口：非空记忆起点（`recovered_episode`）、多目标长程 run、`test` 切分。


此版本从 `v20261101_short_frozen` 派生，移出 `knowledge_shop_interaction` 后保留 19 条短期样本，均为 `val`。移出的目标另以两局冻结目标表放入中期版本 `v20261101_mid_frozen_v2`；小集通过固定 sample ID 选择，不代表独立 held-out test 集。
