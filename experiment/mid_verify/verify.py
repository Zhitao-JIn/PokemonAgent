"""One-off, no-model simulator verification for the five mid-task proposals."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from pokemon_agent.world.items import item_id, item_name  # noqa: E402
from pokemon_agent.world.pyboy_world import PyBoyWorld  # noqa: E402
from pokemon_agent.world.ram import (  # noqa: E402
    W_ENEMY_MON_HP,
    W_ENEMY_MON_LEVEL,
    W_ENEMY_MON_MAX_HP,
    W_X_COORD,
    W_Y_COORD,
)
from pokemon_agent.world.readout import read_bag, read_money, read_party  # noqa: E402
from pokemon_agent.world.scene import W_IS_IN_BATTLE  # noqa: E402
from pokemon_agent.world.scripts.console_adapter import WorldConsoleAdapter  # noqa: E402

OUT = ROOT / "experiment" / "mid_verify"
STATE_ROOT = ROOT / "evals" / "agent_goal_run" / "dataset" / "v20261021_retest5" / "states"
ROM = ROOT / "assets" / "rom"


def _json(value: object) -> object:
    if hasattr(value, "model_dump"):
        return value.model_dump(mode="json")
    if hasattr(value, "__dict__"):
        return vars(value)
    return repr(value)


def snapshot(console: WorldConsoleAdapter) -> dict[str, Any]:
    text = console.read()
    party = read_party(console.memory)
    bag = read_bag(console.memory)
    return {
        "screen": text.screen,
        "dialog_text": text.dialog_text,
        "options": text.options,
        "cursor": text.cursor,
        "map_id": console.map_id(),
        "x": int(console.memory[W_X_COORD]),
        "y": int(console.memory[W_Y_COORD]),
        "scene": console.scene(),
        "money": read_money(console.memory),
        "bag": {item_name(entry.item_id): entry.quantity for entry in bag},
        "bag_raw": [(entry.item_id, entry.quantity) for entry in bag],
        "party": [
            {
                "species_id": mon.species,
                "level": mon.level,
                "hp": mon.hp,
                "max_hp": mon.max_hp,
                "status": mon.status,
            }
            for mon in party
        ],
        "in_battle": bool(console.memory[W_IS_IN_BATTLE]),
        "enemy_hp": (int(console.memory[W_ENEMY_MON_HP]) << 8)
        | int(console.memory[W_ENEMY_MON_HP + 1]),
        "enemy_max_hp": (int(console.memory[W_ENEMY_MON_MAX_HP]) << 8)
        | int(console.memory[W_ENEMY_MON_MAX_HP + 1]),
        "enemy_hp_bytes": [
            int(console.memory[W_ENEMY_MON_HP]),
            int(console.memory[W_ENEMY_MON_HP + 1]),
        ],
        "enemy_max_hp_bytes": [
            int(console.memory[W_ENEMY_MON_MAX_HP]),
            int(console.memory[W_ENEMY_MON_MAX_HP + 1]),
        ],
        "enemy_level": int(console.memory[W_ENEMY_MON_LEVEL]),
    }


def dialog_lines(call: dict[str, Any]) -> list[str]:
    return list(
        dict.fromkeys(
            observation["dialog_text"]
            for observation in call.get("observations", [])
            if observation.get("dialog_text")
        )
    )


class CountingConsole(WorldConsoleAdapter):
    """Count script dispatches (including nested scripts) and physical button presses."""

    def __init__(self, world: PyBoyWorld) -> None:
        super().__init__(world)
        self.keypresses: list[str] = []
        self.script_calls: list[dict[str, Any]] = []

    def press(self, key: str) -> None:
        self.keypresses.append(key)
        super().press(key)

    def run_script(self, name: str, args: dict[str, str | int]) -> object:
        call = {"name": name, "args": dict(args), "keypress_start": len(self.keypresses)}
        self.script_calls.append(call)
        result = super().run_script(name, args)
        call.update(
            ok=result.ok,
            code=result.code,
            data=result.data,
            observations=[
                observation.model_dump(mode="json") for observation in result.observations
            ],
            keypress_end=len(self.keypresses),
        )
        return result


class Session:
    def __init__(self, state_name: str, run_id: str) -> None:
        self.world = PyBoyWorld(str(ROM), state_path=str(STATE_ROOT / state_name), speed=0)
        self.world.reset(
            task_id=run_id,
            goal="mid verification oracle",
            success_criteria="intent predicate",
            max_steps=1000,
        )
        self.console = CountingConsole(self.world)
        self.base = self.console
        self.run_id = run_id
        self.calls: list[dict[str, Any]] = []

    def observe(self) -> dict[str, Any]:
        return snapshot(self.base)

    def call(self, name: str, **args: str | int) -> dict[str, Any]:
        before = self.observe()
        call_start = len(self.console.script_calls)
        key_start = len(self.console.keypresses)
        result = self.console.run_script(name, args)
        record = {
            "name": name,
            "args": args,
            "before": before,
            "after": self.observe(),
            "ok": result.ok,
            "code": result.code,
            "data": result.data,
            "observations": [
                observation.model_dump(mode="json") for observation in result.observations
            ],
            "dialog": [
                observation.dialog_text
                for observation in result.observations
                if observation.dialog_text
            ],
            "calls": [_json(call) for call in result.calls],
            "script_calls_including_nested": len(self.console.script_calls) - call_start,
            "keypresses": self.console.keypresses[key_start:],
        }
        self.calls.append(record)
        return record

    @property
    def oracle_steps(self) -> int:
        return len(self.console.script_calls) + len(self.console.keypresses)

    def result(self) -> dict[str, Any]:
        return {
            "run_id": self.run_id,
            "calls": self.calls,
            "script_calls": self.console.script_calls,
            "keypresses": self.console.keypresses,
            "script_call_count": len(self.console.script_calls),
            "internal_keypress_count": len(self.console.keypresses),
            "oracle_steps": self.oracle_steps,
            "final": self.observe(),
        }

    def close(self) -> None:
        self.world._pyboy.stop(False)


def run_v1_probe() -> dict[str, Any]:
    entry_session = Session("knowledge_pokemon_center_enter.state", "M1-V1-auto-parcel")
    try:
        start = entry_session.observe()
        if 70 in [item_id(name) for name in start["bag"]]:
            raise RuntimeError("V1 precondition failed: item 70 already in starting bag")
        entry_session.call("walk_to", x=29, y=19, max_steps=120)
        after_entry = entry_session.observe()
        if after_entry["map_id"] != 42:
            raise RuntimeError(f"V1 stopped: expected map 42, observed {after_entry['map_id']}")
        entry_wait = None
        if after_entry["scene"] != "dialog":
            entry_wait = entry_session.call("wait_until_scene", scene="dialog", timeout_s=10)
        entry_dialog = entry_session.observe()
        entry_transcript: list[str] = []
        if entry_dialog["scene"] == "dialog":
            advance = entry_session.call("advance_dialog", max_presses=30)
            entry_transcript = dialog_lines(advance)
        entry_final = entry_session.observe()
        auto_item70 = any(item_id(name) == 70 for name in entry_final["bag"])
        auto_dialog = bool(entry_transcript)
        entry_run = entry_session.result()
    finally:
        entry_session.close()

    manual_session = Session("knowledge_pokemon_center_enter.state", "M1-V1-manual-clerk")
    try:
        manual_start = manual_session.observe()
        manual_session.call("walk_to", x=29, y=19, max_steps=120)
        manual_session.call("walk_to", x=2, y=5, max_steps=40)
        manual_session.call("face_direction", direction="west")
        interact = manual_session.call("interact_facing")
        manual_dialog_start = manual_session.observe()
        manual_transcript = dialog_lines(interact)
        dialog_finish = None
        if manual_dialog_start["scene"] == "dialog":
            dialog_finish = manual_session.call("advance_dialog", max_presses=30)
            manual_transcript.extend(dialog_lines(dialog_finish))
        manual_final = manual_session.observe()
        manual_item70 = any(item_id(name) == 70 for name in manual_final["bag"])
        manual_run = manual_session.result()
    finally:
        manual_session.close()

    return {
        "status": "v1_auto_trigger_false" if not auto_item70 else "v1_auto_trigger_observed",
        "start": start,
        "entry": after_entry,
        "entry_wait": entry_wait,
        "entry_dialog_frame": entry_dialog,
        "entry_transcript": entry_transcript,
        "entry_final": entry_final,
        "auto_dialog_observed": auto_dialog,
        "auto_item70_observed": auto_item70,
        "entry_run": entry_run,
        "manual_start": manual_start,
        "manual_dialog_start": manual_dialog_start,
        "manual_transcript": manual_transcript,
        "manual_dialog_finish": dialog_finish,
        "manual_final": manual_final,
        "manual_item70_observed": manual_item70,
        "manual_run": manual_run,
    }


def write_partial_reports(data: dict[str, Any]) -> None:
    """Persist V1 evidence and the mandatory stop disposition for unrun items."""
    entry = data["entry"]
    entry_final = data["entry_final"]
    manual_start = data["manual_start"]
    manual_dialog = data["manual_dialog_start"]
    manual_final = data["manual_final"]
    results = {
        "status": "stopped_after_v1_premise_failure",
        "stop_reason": (
            "V1 预期的入店自动托付没有发生；M1 后续交付依赖 item 70。按 verification_spec "
            "停止，不继续其他验证。"
        ),
        "items": {
            "V1": {
                "status": "不成立",
                "finding": (
                    "从地图 1 进地图 42 后未自动出现托付对话，也未取得 item 70；600 "
                    "帧现行脚本等待后仍为 shop "
                    "场景。显式到店员柜台交互则出现普通商店菜单问候，没有包裹。"
                ),
                "entry_evidence": {
                    "start": {
                        key: data["start"][key]
                        for key in (
                            "map_id",
                            "x",
                            "y",
                            "screen",
                            "money",
                            "bag",
                            "bag_raw",
                            "party",
                        )
                    },
                    "arrival": {
                        key: entry[key]
                        for key in (
                            "map_id",
                            "x",
                            "y",
                            "scene",
                            "screen",
                            "money",
                            "bag",
                            "bag_raw",
                            "party",
                        )
                    },
                    "wait": data["entry_wait"],
                    "after_wait": {
                        key: entry_final[key]
                        for key in (
                            "map_id",
                            "x",
                            "y",
                            "scene",
                            "screen",
                            "money",
                            "bag",
                            "bag_raw",
                            "party",
                        )
                    },
                    "transcript": data["entry_transcript"],
                    "item70": data["auto_item70_observed"],
                    "oracle_steps": data["entry_run"]["oracle_steps"],
                    "script_calls": data["entry_run"]["script_call_count"],
                    "keypresses": data["entry_run"]["internal_keypress_count"],
                },
                "manual_counter_evidence": {
                    "before_interaction": {
                        key: manual_start[key]
                        for key in ("map_id", "x", "y", "scene", "money", "bag", "bag_raw", "party")
                    },
                    "interaction_frame": {
                        key: manual_dialog[key]
                        for key in (
                            "map_id",
                            "x",
                            "y",
                            "scene",
                            "screen",
                            "dialog_text",
                            "options",
                            "money",
                            "bag",
                            "bag_raw",
                            "party",
                        )
                    },
                    "transcript": data["manual_transcript"],
                    "after": {
                        key: manual_final[key]
                        for key in (
                            "map_id",
                            "x",
                            "y",
                            "scene",
                            "screen",
                            "money",
                            "bag",
                            "bag_raw",
                            "party",
                        )
                    },
                    "item70": data["manual_item70_observed"],
                    "oracle_steps": data["manual_run"]["oracle_steps"],
                    "script_calls": data["manual_run"]["script_call_count"],
                    "keypresses": data["manual_run"]["internal_keypress_count"],
                    "script_results": [
                        {"name": call["name"], "code": call["code"], "data": call["data"]}
                        for call in data["manual_run"]["calls"]
                    ],
                },
                "impact": (
                    "M1 的包裹获得与后续研究所交付前提未验证成立，故不构造 M1 完整 oracle；V2–V7 "
                    "按停止条件未执行。"
                ),
                "minimal_suggestion": (
                    "先核实起点存档中的包裹事件标志；确认其未置位且游戏实际触发条件后，再由设计侧决"
                    "定 M1 起点/托付步骤。执行方未改 intent 或判据。"
                ),
            },
            **{
                f"V{index}": {
                    "status": "无法判断",
                    "finding": "因 V1 前提不成立触发停止条件，本次未运行。",
                }
                for index in range(2, 8)
            },
        },
        "oracles": {
            f"M{index}": {
                "status": "未运行",
                "oracle_steps": None,
                "internal_keypresses": None,
                "natural_episode_boundaries": [],
                "reason": "V1 前提未成立，按停止条件停止。",
            }
            for index in range(1, 6)
        },
        "randomness": {
            "status": "未采样",
            "reason": "V1 自动托付前提未成立，未进入后续随机战斗、伤害与捕获采样。",
        },
        "derived_states": [],
        "estimates": {
            "M1": "完整必要下限无法对照；仅实测到起点至商店门 16 次按键，地图 1→42 一次换图。",
            "M2-M5": "未运行，无法对照 intent 估算。",
        },
        "budgets": "未给建议；没有五条完整 oracle 数据。",
        "settle_rule": (
            "本次仅执行 "
            "V1。结果基于现行等待；世界侧改动合入后需用最终参数复核战斗与治疗段的步数与自然"
            " episode 边界。"
        ),
    }
    (OUT / "results.json").write_text(
        json.dumps(results, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    report = (
        "# 中期任务模拟器核实（提前停止）\n"
        "\n"
        "## 结论\n"
        "\n"
        "V1 不成立：从起点进商店后没有自动托付对话，也没有 item 70。按 "
        "verification_spec 停止，M1 交付及 V2–V7 未继续。\n"
        "\n"
        "## V1–V7 状态\n"
        "\n"
        "| 项 | 状态 | 证据 |\n"
        "|---|---|---|\n"
        "| V1 入店托付 | 不成立 | 地图 1 (20,26) 到地图 42 (3,7)，scene=`shop`；600 "
        "帧等待后仍无对话、背包无 item 70。显式交互柜台后为普通 BUY/SELL/QUIT 菜单。 |\n"
        "| V2 研究所交付 | 无法判断 | V1 未取得包裹，依停止条件未运行。 |\n"
        "| V3 顾客台词/店员事件 | 无法判断 | 停止前未加载 M4 起点或对顾客交互。 |\n"
        "| V4 中毒 | 无法判断 | 未派生存档或运行药物测试。 |\n"
        "| V5 抓捕/治疗 | 无法判断 | 未进行随机采样或完整 oracle。 |\n"
        "| V6 M2 oracle | 无法判断 | 未运行。 |\n"
        "| V7 估算对照 | 无法判断 | 没有五条完整 oracle 的测量数据。 |\n"
        "\n"
        "## V1 证据\n"
        "\n"
        "起点（`knowledge_pokemon_center_enter.state`）：地图 1 `(20,26)`，现金 "
        "2000，背包 POTION ×1、POKé BALL ×4；队伍 species 153/L7 为 25/25、species "
        '36/L3 为 15/15。起点与到店后屏幕解码均为空字符串（`screen=""`），地图/场景由 '
        "RAM 读数可用。\n"
        "\n"
        "进店路径：`walk_to(29,19)` 用 16 次内部按键，换到地图 42 `(3,7)`；此时 "
        "`scene=shop`，背包仍为 POTION ×1、POKé BALL ×4。`wait_until_scene(dialog, "
        "10s)` 超时，实际等待 600 帧；之后仍在 "
        "`(42,3,7)`、scene=`shop`、屏幕为空、背包不变。该分支共 2 次脚本调用、16 "
        "次内部按键、`oracle_steps=18`。\n"
        "\n"
        "柜台对照：从相同起点进店，走到地图 42 `(2,5)` 并朝西执行 "
        "`interact_facing`。终态 `scene=shop_items`，逐字解码文本：`Hi there! May I "
        "help you?`，菜单为 `BUY / SELL / QUIT`；未见 `PROF. OAK`、`PALLET TOWN` 或 "
        "OAK's PARCEL，背包仍无 item 70。此分支 4 次脚本调用、22 "
        "次内部按键、`oracle_steps=26`。完整逐步帧与 script observations 在 "
        "[v1_probe.json](v1_probe.json)。\n"
        "\n"
        "## 影响与最小建议\n"
        "\n"
        "M1 "
        "依赖从该起点获得包裹，当前前提不成立。仅建议设计侧先核实起点的包裹事件标志与实"
        "际触发条件，再决定是否调整起点或托付步骤；本实验没有修改 intent 或判据。\n"
        "\n"
        "## Oracle、估算与预算\n"
        "\n"
        "五条完整 oracle 均未运行，故 oracle_steps、内部按键总数、自然 episode "
        "边界、随机性分布和预算建议均无数据。已测的 M1 到商店门段为 16 "
        "次按键、一次换图；不能据此替代完整任务估算。\n"
        "\n"
        "本次结果基于现行等待；世界侧改动合入后需用最终参数复核战斗与治疗段的步数与自然"
        " episode 边界。\n"
        "\n"
        "## 变更范围\n"
        "\n"
        "实验脚本与产物仅写入 `experiment/mid_verify/`。模拟器实例均使用 "
        "`_pyboy.stop(False)` "
        "关闭；未调用真实模型。执行前后发现的其他工作区改动由他处产生/来源不明，本实验"
        "未触碰或恢复。\n"
    )
    (OUT / "report.md").write_text(report, encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--stage", choices=("v1",), default="v1")
    args = parser.parse_args()
    result = run_v1_probe() if args.stage == "v1" else {}
    (OUT / "v1_probe.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2, default=_json) + "\n", encoding="utf-8"
    )
    write_partial_reports(result)
    print(
        json.dumps(
            {
                "status": result["status"],
                "entry_oracle_steps": result["entry_run"]["oracle_steps"],
                "manual_oracle_steps": result["manual_run"]["oracle_steps"],
            },
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
