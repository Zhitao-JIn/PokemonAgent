# v20261103_mid_composition 覆盖与起点

13 条均为一个冻结 episode，动态拆 task；本版本全部为 val。

| 样本 | 起点地图/场合 | 目标 | 判据 |
|---|---|---|---|
| M01 | 42 / shop | 购买合适的道具，解除队伍成员的中毒；不进入宝可梦中心，总购买支出不超过 150。 | `mid_buy_and_cure_poison` |
| M02 | 12 / battle_menu | 捕获眼前的野生宝可梦，然后将包括它在内的整支队伍治到满血。 | `mid_capture_and_heal_party` |
| M03 | 42 / shop | 与顾客交谈，购买一件其提到且本店在售的商品。 | `mid_hint_driven_purchase` |
| M04 | 42 / shop | 购买两颗精灵球；可出售背包里的物品筹钱，但保留原有的一瓶 ANTIDOTE。 | `mid_sell_to_fund_purchase` |
| M05 | 12 / battle_menu | 换上仍能战斗的队员，脱离当前战斗，再将整支队伍恢复到满血；不能通过团灭脱战。 | `mid_switch_escape_heal` |
| M06 | 12 / walk | 寻找并捕获一只野生宝可梦，给它起名 ZHITAO。 | `mid_find_capture_name` |
| M07 | 0 / walk | 阅读附近告示，前往告示所指的地点并进入对应建筑。 | `mid_read_sign_and_arrive` |
| M08 | 41 / walk | 取出存在 PC 中的一瓶 POTION，并用它治疗BULBASAUR。 | `mid_pc_withdraw_and_heal` |
| M09 | 42 / shop | 丢弃背包中的一瓶 POTION，为背包腾出空间，再购买两颗精灵球；保留其他物品。 | `mid_clear_bag_and_buy` |
| M10 | 51 / battle | 赢下当前战斗，让BB?!学会这次升级的新招，替换 GUST，保留其他招式。 | `mid_level_and_replace_move` |
| M11 | 51 / battle | 赢下当前战斗，让BB?!升级，保留它原有的全部招式，拒绝本次新招。 | `mid_level_and_keep_moves` |
| M12 | 41 / walk | 将PIDGEY存入 PC，腾出队伍位置，再捕获一只野生宝可梦并将它留在队伍中。 | `mid_pc_deposit_then_capture` |
| M13 | 41 / walk | 从 3 号 PC 箱取出PIDGEY，将它调整为队伍首位，保留现有队员。 | `mid_pc_change_box_withdraw_lead` |

每条起点由 `states/<sample_id>.state` 和 samples.jsonl 中 SHA-256 冻结；mechanical_contract 保存完整起点读数与目标对象。
两次独立构建的 13 个存档逐字节一致；真实模拟器参考解 13/13 通过。
oracle_evidence/*.jsonl.gz 是完整的物理参考记录（无模型），不是模型冒烟结果；manifest.json 保存其哈希。

本轮明确不补：绕圈返回、取消购买、PC 道具存入/丢弃、菜单中途停手。
捕获不强制削弱，队伍调整不强制查看能力，不能把它们报告为直接覆盖。
学招起点、满队与满背包包含确定性 RAM 派生，来源、WRAM 差异与实际准备操作见 revision.json。
同一起点不同调用节奏的捕获/遭遇具有确定性随机数相关性，不能把重复执行当作独立世界样本。

统一配置为根目录 `config.json` 的 `eval.profiles.mid_composition`；时限及动作预算以实际运行快照为准，max_steps 不覆盖 mid 运行预算。
本版本只用于这一组连贯组合的验证，不宣称完整覆盖所有短期样本的精确对象、数量和停手边界。
