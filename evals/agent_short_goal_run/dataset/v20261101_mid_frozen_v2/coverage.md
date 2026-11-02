# v20261101_mid_frozen_v2 coverage

| sample_id | tier | episodes | check_id | start | oracle_steps | max_steps |
|---|---|---:|---|---|---:|---:|
| mid_walk_to_pallet | mid | 3 | walk_to_pallet | states/knowledge_pokemon_center_enter.state | 22 | 300 |
| mid_heal_buy_return | mid | 3 | heal_buy_return | states/m2_bulbasaur_half_hp.state | 83 | 250 |
| mid_catch_then_heal | mid | 2 | catch_then_heal | states/m3_bulbasaur_half_hp_battle.state | 61 | 190 |
| mid_customers_hint_buy | mid | 3 | customer_hint_any_purchase | states/knowledge_shop_interaction.state | 108 | 330 |
| mid_cure_poison_budget | mid | 2 | cure_poison_budget | states/m5_pidgey_poisoned.state | 76 | 230 |
| mid_faint_switch_escape | mid | 1 | faint_switch_escape | states/battle_faint_switch.state | 2 script calls (mechanical verification) | 15 |

| mid_shop_interaction | mid | 2 | shop_two_npcs_interacted | states/knowledge_shop_interaction.state | historical short result only | 30 |

`mid_shop_interaction` (formerly short sample `knowledge_shop_interaction`) freezes two episode goals, one customer per episode, each with a task budget of six; tasks are dynamically planned. `mid_customers_hint_buy` accepts either customer hint and a subsequent purchase of any one item. No mid-tier run has been recorded yet.
