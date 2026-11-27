"""Assemble the experiment-only evidence summary from recorded JSON outputs."""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "experiment" / "mid_verify"
flags = json.loads((OUT / "event_flags.json").read_text(encoding="utf-8"))
v1b = json.loads((OUT / "v1b_result.json").read_text(encoding="utf-8"))
probes = json.loads((OUT / "independent_probes.json").read_text(encoding="utf-8"))
continued = json.loads((OUT / "continue_m3_m4.json").read_text(encoding="utf-8"))
m4_nonparcel = json.loads((OUT / "m4_nonparcel_verification.json").read_text(encoding="utf-8"))
m4_clerk_oracle = json.loads((OUT / "m4_clerk_oracle.json").read_text(encoding="utf-8"))

flag_rows = []
for item in flags["states"]:
    byte = bytes.fromhex(item["event_flags_hex"])[0xD74E - 0xD747]
    flag_rows.append(
        {
            "state": item["state"],
            "map_id": item["map_id"],
            "x": item["x"],
            "y": item["y"],
            "D74E": f"0x{byte:02X}",
            "bit1": int(bool(byte & 0x02)),
            "item70": item["item70"],
            "bag": item["bag"],
        }
    )

m2 = probes["V6_M2"]
m5 = probes["V4_M5"]
m3 = probes["V5_oracle"]
v5 = probes["V5_samples"]
capture_summary = {}
for sample in v5["capture_samples"]:
    key = str(sample["idle_frames"])
    rec = capture_summary.setdefault(key, {"caught": 0, "n": 0})
    rec["n"] += 1
    if "PIDGEY was caught!" in sample["result"].get("dialog", []):
        rec["caught"] += 1
damage_summary = {}
for sample in v5["damage_samples"]:
    key = str(sample["idle_frames"])
    raw_before = sample["before"]["enemy_hp_bytes"]
    raw_after = sample["after"]["enemy_hp_bytes"]
    dmg = (raw_before[0] * 256 + raw_before[1]) - (raw_after[0] * 256 + raw_after[1])
    damage_summary.setdefault(key, []).append(dmg)

statuses = {
    "V1b_diagnosis": "不成立（D74E bit1 清除后仍无自动托付，V2 暂缓）",
    "V2_delivery": "无法判断（仅在 V1 成立后继续）",
    "V3_customers": "顾客台词已核实；M4起点首次店员交互确认无包裹触发",
    "V4_poison_M5": "成立（PSN 显示；POTION 不治状态；ANTIDOTE 治愈；往返未倒下）",
    "V5_catch_heal_M3": "成立（抓捕、拒绝起名、回城治疗通过；回城路径 25 次无随机遇敌）",
    "V6_M2_oracle": "成立（满血、球 +2、钱 −400、回到起点）",
    "V7_estimates": "部分可判断；M2/M3/M4/M5 有完整 oracle，M1/V2 暂缺",
}

results = {
    "conclusion": (
        "按用户裁决继续了与包裹无关的顾客、中毒、抓捕/战斗和 M2 oracle；V1b "
        "未触发，因此 V2 暂缓。所有改写仅在 experiment/mid_verify/，模拟器均 "
        "stop(False)。"
    ),
    "items": statuses,
    "flag_diagnostic": {
        "ram_dump_range": flags["ram_dump_range"],
        "event_flag_range_assumed": flags["event_flag_range_assumed"],
        "candidate": {
            "address": "0xD74E",
            "bit": 1,
            "mask": "0x02",
            "dialogue_transition": "0x00→0x02; bag item 70 absent→present",
        },
        "states": flag_rows,
        "derived_v1b": v1b["derived_save"],
        "v1b_result": v1b["v1b"],
    },
    "V3_customer_evidence": probes["V3_customers"],
    "M3_M4_continuation": continued,
    "M4_nonparcel_start": m4_nonparcel,
    "M4_clerk_first_full_oracle": m4_clerk_oracle,
    "V4_poison_M5": {"derived": probes["V4_derived"], "menu": probes["V4_menu"], "oracle": m5},
    "V5_M3": {
        "samples": {
            "n_per_setting": 5,
            "idle_frame_settings": [0, 7, 13, 29, 53],
            "tackle_damage": damage_summary,
            "capture": capture_summary,
        },
        "oracle_attempt": m3,
    },
    "V6_M2": {"derived": probes["V6_derived"], "oracle": m2},
    "limitations": [
        "V2 未运行：V1 原始与清 bit1 派生路径都未取得 item 70。",
        "M4 起点首次店员交互已确认进入普通商店菜单且未触发包裹；移动顾客周期未测出。",
        (
            "M3 的最初 exit_map 北向尝试受阻；现有 walk_to(13,0) 能走 Route 1 北向出口，已完成 "
            "map12→1→41 治疗。"
        ),
    ],
    "raw_evidence_files": [
        "event_flags.json",
        "v1b_result.json",
        "independent_probes.json",
        "continue_m3_m4.json",
        "m4_nonparcel_verification.json",
        "m4_clerk_oracle.json",
    ],
    "settle_rule": (
        "此结果基于现行等待，世界侧改动合入后需用最终参数复核战斗与治疗段的步数与自然 "
        "episode 边界。"
    ),
}
(OUT / "results.json").write_text(
    json.dumps(results, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
)

lines = [
    "# 中期任务模拟器核实（按裁决继续）",
    "",
    "## 1. 结论",
    "",
    (
        "包裹 flag 差分定位到 `0xD74E` bit 1，但从 M1 "
        "派生起点只清该位后仍未触发托付；V2 因依赖 item 70 暂缓。V3/M4 "
        "起点首次店员交互确认未触发包裹，顾客—治疗—购买 oracle 通过；M3、M5、M2 oracle "
        "也通过。"
    ),
    "",
    "## 2. V1b–V7 总表",
    "",
    "| 项 | 状态 | 一句话证据 |",
    "|---|---|---|",
    (
        "| V1b 诊断 | 不成立 | `D74E` bit1 在托付对话完成时与 item 70 同步出现；清除后从 map 1 "
        "(20,26) 进 map 42 (3,7)，600 帧仍为 shop、无 item 70。 |"
    ),
    "| V2 交付 | 无法判断 | V1 未取得包裹，按用户裁决暂缓。 |",
    (
        "| V3 顾客 | M4 成立 | 两句台词、治疗和购买通过；M4 "
        "起点首次店员交互进入普通商店菜单，无 item 70。 |"
    ),
    (
        "| V4 中毒 / M5 | 成立 | 队伍显示 PSN；15→7 HP 往返未倒下；POTION 后仍 "
        "PSN，ANTIDOTE 后 `ok`。 |"
    ),
    "| V5 抓捕 / M3 | 成立 | 抓捕、拒绝起名、回城治疗完成；回城 25 次均无随机遇敌。 |",
    "| V6 M2 oracle | 成立 | 治疗、买 2 球、回 `(1,20,26)`；钱 2000→1600，球 4→6，队伍满血。 |",
    "| V7 估算对照 | 部分可判断 | M2/M3/M4/M5 有完整 oracle；M1/V2 暂缺。 |",
    "",
    "## 3. 不成立或意外前提：现象、证据、影响、最小建议",
    "",
    "### 包裹标志差分与 V1b",
    "",
    (
        f"从 `knowledge_dialogue_advance.state` 推完对话后，背包从 POTION×1 变为 "
        f"POTION×1、OAK's PARCEL×1；全量事件区 `0xD747–0xD886` 的差异含 `0xD74E: "
        f"0x00→0x02`（bit 1）。M1 起点 `0xD74E=0x03`，bit1 已置位。仅将它清除后保存派生 "
        f"state，sha256=`{v1b['derived_save']['sha256']}`；重新进店后 map42 "
        f"`(3,7)`、scene `shop`、屏幕解码为空、无托付台词、无 "
        f"item70；`wait_until_scene(dialog,10s)` 超时 600 帧。说明 bit1 "
        f"的单独状态不足以使该起点触发；不继续猜其他触发条件。最小建议：由设计侧审视 M1 "
        f"起点或触发步骤，当前不改判据。"
    ),
    "",
    "完整 22 个存档的候选位、地图坐标、背包与 item70：",
    "",
    "| 存档 | 地图 (x,y) | D74E | bit1 | item70 | 背包 |",
    "|---|---:|---:|---:|---|---|",
]
for row in flag_rows:
    bag = ", ".join(f"{k}×{v}" for k, v in row["bag"].items()) or "空"
    lines.append(
        f"| `{row['state']}` | {row['map_id']} ({row['x']},{row['y']}) | "
        f"{row['D74E']} | {row['bit1']} | "
        f"{('是' if row['item70'] else '否')} | {bag} |"
    )
lines += [
    "",
    "### M3 回城路径与起点 HP 读数",
    "",
    (
        "捕获后拒绝命名成功：对话 `give a nickname to PIDGEY?`，YES/NO 光标从 YES 按 "
        "`down, a`，解码帧回 `scene=walk`，`in_battle=false`，队伍第三只为 PIDGEY "
        "10/15。初次用 `exit_map` 北向只到 `(13,6)` 后 `blocked`；用现有 "
        "`walk_to(13,0)` 到达 map1 `(21,35)`，再 `walk_to(23,25)` 进入 "
        "map41，`heal_at_center` 通过，队伍全满。派生存档按 `injured_start.py` "
        "只改队伍 HP：队伍 RAM 显示 Bulbasaur 12/25，但同一 battle frame 画面显示 "
        "25/25，说明战斗缓存 HP 与队伍 HP "
        "起点不一致；本轮未改第二组地址。若设计要求战斗画面也呈现半血，应另核准 active "
        "battle HP 的注入方式；不影响本次终局满血判据。"
    ),
    "",
    (
        "V3 两句解码台词：固定顾客在玩家 `(3,4)` 朝北：`No! POTIONs are all sold "
        "out.`；移动顾客在玩家 `(5,6)` 朝南：`This shop sells many ANTIDOTEs.`。先 "
        "`walk_to(5,6)` 抵近、朝南交互，再按 A "
        "关闭台词画面后继续行动。`talk_to_adjacent_npc` 返回 `no_response`，但该调用 "
        "observation 解码出完整台词；机械判据据逐帧解码文本判断。移动周期未测出；空转 "
        "0–240 帧时 sprite id 4 坐标保持 `(5,7)`。M4 起点首次店员交互另行复核：从 "
        "map42 `(3,5)` 到 `(2,5)` 朝西执行 `interact_facing`，解码 `Hi there! May I "
        "help you?` 并进入 `shop_items`；`D74E=0x03` 不变，背包无 item 70。故该 M4 "
        "存档首次店员交互未触发包裹。"
    ),
    "",
    "## 4. Oracle 计数、自然边界与随机性",
    "",
    "| 任务 | 结果 | oracle_steps | 脚本调用 | 内部按键 | 自然边界 / 备注 |",
    "|---|---|---:|---:|---:|---|",
    (
        f"| M1 / V1b | 未通过 | {v1b['v1b']['oracle_steps']} | "
        f"{v1b['v1b']['script_call_count']} | "
        f"{v1b['v1b']['internal_keypress_count']} | map1→42；停于 shop；V2 "
        f"未跑。 |"
    ),
    (
        f"| M2 / V6 | 通过 | {m2['counts']['oracle_steps']} | "
        f"{m2['counts']['script_calls']} | {m2['counts']['keypresses']} | "
        f"map1→41→1→42→1；三个目标边界依次为治疗完成、购买完成、回到起点。 |"
    ),
    (
        f"| M3 / V5 | 通过 | "
        f"{continued['M3_retry']['counts']['oracle_steps']} | "
        f"{continued['M3_retry']['counts']['script_calls']} | "
        f"{continued['M3_retry']['counts']['keypresses']} | "
        f"map12→1→41；抓捕后拒绝起名，队伍治疗至满血。 |"
    ),
    (
        f"| M4 / V3 | 通过 | {m4_clerk_oracle['counts']['oracle_steps']} | "
        f"{m4_clerk_oracle['counts']['script_calls']} | "
        f"{m4_clerk_oracle['counts']['keypresses']} | 首先店员交互无包裹，后 "
        f"map42→1→41→1→42；两句台词、满血、ANTIDOTE +1、钱 −100。 |"
    ),
    (
        f"| M5 / V4 | 通过 | {m5['counts']['oracle_steps']} | "
        f"{m5['counts']['script_calls']} | {m5['counts']['keypresses']} | "
        f"map1→42→1；返回起点再用 POTION 与 ANTIDOTE；未进中心。 |"
    ),
    "",
    (
        "M3 随机取样（每个空转帧数 5 次）：对手 Pidgey L3，最大 HP 15；25 次 Tackle 的 "
        "RAM bytes 均 `[00,0F]→[00,0A]`，即 15→10、伤害 5；样本里回合反击令我方 "
        "Bulbasaur HP 12→22（20 次）或 12→21（5 次）。捕获以对话逐字出现 `PIDGEY was "
        "caught!` 计成功：空转 0 帧 5/5、7 帧 0/5、13 帧 0/5、29 帧 0/5、53 帧 "
        "5/5，总计 10/25。另对捕获后回城治疗路线按空转 0、7、13、29、53 帧各跑 5 "
        "次：25/25 完成，随机遇敌 0 次；每组 oracle_steps 分别均为 "
        "61、64、64、64、64。以上仅是固定起点与现行 RNG "
        "状态的样本频率，不外推为总体概率。"
    ),
    "",
    (
        "V4 中毒轨迹：M5 派生起点 Pidgey 15/15 PSN；去店地图42后 11/15，购买 ANTIDOTE 后仍 "
        "PSN；离店到 map1 10/15，回到起点 `(20,26)` 为 7/15，无倒下；POTION 后 15/15 但仍 "
        "PSN；ANTIDOTE 后 15/15 `ok`。购买花 ¥100，钱 2000→1900，未进入地图41。"
    ),
    "",
    "## 5. 派生存档",
    "",
    "| 路径 | SHA256 | RAM 改动 |",
    "|---|---|---|",
    (
        f"| `experiment/mid_verify/states/m1_parcel_flag_cleared.state` | "
        f"`{v1b['derived_save']['sha256']}` | `0xD74E` bit1：byte "
        f"`03→01`，bit `1→0`。 |"
    ),
    (
        f"| `experiment/mid_verify/states/m5_pidgey_poison.state` | "
        f"`{probes['V4_derived']['sha256']}` | "
        f"`0xD19B`：`00→08`（第二只队伍状态字节）。 |"
    ),
    (
        f"| `experiment/mid_verify/states/m2_bulbasaur_half_hp.state` | "
        f"`{probes['V6_derived']['sha256']}` | `0xD16D`：`19→0C`（HP "
        f"小端低字节，25→12）。 |"
    ),
    (
        f"| `experiment/mid_verify/states/m3_bulbasaur_half_hp.state` | "
        f"`{v5['derived']['sha256']}` | `0xD16D`：`19→0C`（HP 小端低字节，25→12）。 "
        f"|"
    ),
    "",
    "## 6. 与 intent 必要下限估算的偏差",
    "",
    (
        "- M1：估算 5 次换图、移动≥100步与店内/研究所对话；只测到入店 1 次换图、16 "
        "个按键，包裹任务其余无法对照。"
    ),
    (
        "- M2：估算 4 次换图、移动≥60步、对话菜单按键≥20；实测 4 次地图切换、74 内部按键、83 "
        "oracle_steps，回到精确起点。"
    ),
    (
        "- M3：估算 g1 约15–25个 agent 动作、g2 移动约20–30步；完整 oracle 为 61 steps / "
        "56 按键、2 次地图切换；回城样本 25 次均无遇敌。"
    ),
    (
        "- M4：估算 4 次换图、移动约35步、对话菜单按键≥25；含首次店员无包裹检查的完整 "
        "oracle 实测 4 次换图、108 steps / 88 按键。"
    ),
    (
        "- M5：估算 1–2 次换图、移动≥20步、购买/使用菜单按键≥12；实测 map1→42→1 "
        "共2次切换，去店16步、离店4步、返起点15步，最终 oracle 76 steps / 67按键。"
    ),
    "",
    "## 7. max_steps 与 run 预算取值依据",
    "",
    (
        "本轮仅报告实测数据，不代设计侧给预算值：M2 为 83 oracle_steps / 74 按键 / 4 "
        "地图切换；M3 为 61 / 56 / 2；M4 含首次店员交互检查为 108 / 88 / 4；M5 为 76 / "
        "67 / 2。M3 返程不同空转设置的 oracle_steps 范围为 61–64。M1 自动触发与 V2 "
        "无完整数值。"
    ),
    "",
    "## 8. 与指示有出入处",
    "",
    (
        "未调用真实模型；未改动已跟踪文件；未提交或使用 git add。模拟器实例均以 "
        "`world._pyboy.stop(False)` 关闭。V2 暂缓；V3 移动顾客周期未测出。"
    ),
    "",
    "所有结果基于现行等待；世界侧改动合入后需用最终参数复核战斗与治疗段的步数与自然 episode 边界。",
    "",
    "证据原始记录：`event_flags.json`、`v1b_result.json`、`independent_probes.json`、`continue_m3_m4.json`、`m4_nonparcel_verification.json`、`m4_clerk_oracle.json`。",
]
(OUT / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
print(
    json.dumps(
        {
            "results": str((OUT / "results.json").relative_to(ROOT)),
            "report": str((OUT / "report.md").relative_to(ROOT)),
            "flags": len(flag_rows),
            "capture": capture_summary,
        },
        ensure_ascii=False,
    )
)
