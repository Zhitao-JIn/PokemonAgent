"""Direct PyBoy oracle route from the cold-start bedroom to Viridian City."""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from pokemon_agent.world.items import item_name  # noqa: E402
from pokemon_agent.world.pyboy_world import PyBoyWorld  # noqa: E402
from pokemon_agent.world.readout import read_bag, read_money, read_party  # noqa: E402
from pokemon_agent.world.scene import W_IS_IN_BATTLE  # noqa: E402
from pokemon_agent.world.scripts.console_adapter import WorldConsoleAdapter  # noqa: E402
from pokemon_agent.world.scripts.scenes.battle import battle_view  # noqa: E402

ROM = ROOT / "assets" / "rom"
START_STATE = ROOT / "experiment" / "long_verify" / "states" / "new_game_bedroom.state"
STATE_DIR = ROOT / "experiment" / "long_verify" / "states"
OUT = ROOT / "experiment" / "long_verify" / "route.json"


def jsonable(value: object) -> object:
    if hasattr(value, "model_dump"):
        return value.model_dump(mode="json")
    if isinstance(value, dict):
        return {str(key): jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [jsonable(item) for item in value]
    if hasattr(value, "__dict__"):
        return jsonable(vars(value))
    return value


def snapshot(console: CountingConsole) -> dict[str, Any]:
    text = console.read()
    return {
        "scene": console.scene(),
        "map_id": console.map_id(),
        "x": int(console.memory[0xD362]),
        "y": int(console.memory[0xD361]),
        "dialog_text": text.dialog_text,
        "screen": text.screen,
        "options": list(text.options),
        "cursor": text.cursor,
        "party": [
            {
                "species_id": mon.species,
                "species": {153: "BULBASAUR", 36: "PIDGEY"}.get(
                    mon.species, f"internal-{mon.species}"
                ),
                "level": mon.level,
                "hp": mon.hp,
                "max_hp": mon.max_hp,
                "status": mon.status,
            }
            for mon in read_party(console.memory)
        ],
        "bag": [
            {"item_id": entry.item_id, "item": item_name(entry.item_id), "quantity": entry.quantity}
            for entry in read_bag(console.memory)
        ],
        "money": read_money(console.memory),
        "in_battle": int(console.memory[W_IS_IN_BATTLE]),
    }


class CountingConsole(WorldConsoleAdapter):
    def __init__(self, world: PyBoyWorld) -> None:
        super().__init__(world)
        self.frames = 1
        self.keys: list[dict[str, Any]] = []
        self.calls: list[dict[str, Any]] = []
        self.script_call_count = 0

    def press(self, key: str) -> None:
        self.keys.append({"key": key, "frame_before": self.frames})
        super().press(key)

    def tick(self, frames: int) -> None:
        self.frames += frames
        super().tick(frames)

    def run_script(self, name: str, args: dict[str, str | int]) -> object:
        self.script_call_count += 1
        row: dict[str, Any] = {
            "index": self.script_call_count,
            "name": name,
            "args": dict(args),
            "frame_start": self.frames,
            "key_start": len(self.keys),
            "before": snapshot(self),
        }
        self.calls.append(row)
        result = super().run_script(name, args)
        row.update(
            {
                "ok": result.ok,
                "code": result.code,
                "data": jsonable(result.data),
                "observations": [jsonable(item) for item in result.observations],
                "frame_end": self.frames,
                "frames": self.frames - row["frame_start"],
                "keys": self.keys[row["key_start"] :],
                "after": snapshot(self),
            }
        )
        return result


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    world = PyBoyWorld(str(ROM), state_path=str(START_STATE), speed=0)
    world.reset(
        task_id="long-start-to-viridian",
        goal="Leave Pallet Town and reach Viridian City",
        success_criteria="wCurMap == 1",
        max_steps=2000,
    )
    console = CountingConsole(world)
    milestones: list[dict[str, Any]] = []
    wild_battles: list[dict[str, Any]] = []

    def mark(name: str) -> None:
        save_path = STATE_DIR / f"{name}.state"
        save_bytes = world.save_state()
        save_path.write_bytes(save_bytes)
        milestones.append(
            {
                "name": name,
                "oracle_steps": console.script_call_count + len(console.keys),
                "script_calls": console.script_call_count,
                "keypresses": len(console.keys),
                "frames": console.frames,
                "state": snapshot(console),
                "state_file": save_path.relative_to(ROOT).as_posix(),
                "state_sha256": hashlib.sha256(save_bytes).hexdigest(),
            }
        )

    def raw_press(key: str, frames: int = 60) -> None:
        console.press(key)
        console.tick(frames)

    try:
        mark("bedroom_start")
        result = console.run_script("walk_to", {"x": 7, "y": 1, "max_steps": 80})
        if console.map_id() != 37:
            raise RuntimeError(
                f"bedroom stair did not reach map 37: {result.code} {snapshot(console)}"
            )
        mark("downstairs_map_37")

        result = console.run_script("walk_to", {"x": 2, "y": 7, "max_steps": 80})
        if result.code != "ok":
            raise RuntimeError(f"could not reach downstairs exit: {result.code} {result.data}")
        raw_press("down", 30)
        raw_press("down", 30)
        if console.map_id() != 0:
            raise RuntimeError(f"house front door did not reach map 0: {snapshot(console)}")
        mark("pallet_town_outside")

        console.run_script("walk_to", {"x": 8, "y": 2, "max_steps": 100})
        oak_intercept = console.run_script("walk_to", {"x": 8, "y": 0, "max_steps": 100})
        if console.scene() == "dialog":
            mark("oak_intercepts_on_route_1_approach")
            console.run_script("advance_dialog", {"max_presses": 30})
        if console.map_id() != 40:
            raise RuntimeError(
                f"Oak did not lead to lab map 40: {oak_intercept.code} {snapshot(console)}"
            )
        mark("oak_leads_to_lab")

        lab_intro = console.run_script("walk_to", {"x": 5, "y": 10, "max_steps": 60})
        if console.scene() == "dialog":
            mark("blue_and_oak_lab_dialogue")
            console.run_script("advance_dialog", {"max_presses": 30})
        if console.scene() != "walk":
            raise RuntimeError(
                f"lab intro did not return to walk: {lab_intro.code} {snapshot(console)}"
            )
        mark("starter_choice_available")

        console.run_script("walk_to", {"x": 8, "y": 4, "max_steps": 30})
        console.run_script("face_direction", {"direction": "north"})
        info_pages = []
        for _ in range(3):
            result = console.run_script("interact_facing", {})
            info_pages.append(
                {"code": result.code, "scene": console.scene(), "text": console.read().dialog_text}
            )
        if console.scene() != "dialog":
            raise RuntimeError(f"Bulbasaur ball did not present confirmation: {info_pages}")
        console.run_script("advance_dialog", {"max_presses": 1})
        if console.read().options != ["YES", "NO"] or console.read().cursor != "YES":
            raise RuntimeError(f"starter confirmation was unexpected: {snapshot(console)}")
        raw_press("a")
        nickname = console.run_script("advance_dialog", {"max_presses": 30})
        if console.read().options != ["YES", "NO"]:
            raise RuntimeError(
                f"nickname choice was not offered: {nickname.code} {snapshot(console)}"
            )
        raw_press("down", 10)
        raw_press("a")
        console.tick(360)
        console.run_script("advance_dialog", {"max_presses": 30})
        mark("bulbasaur_selected_no_nickname")

        _ = console.run_script("walk_to", {"x": 4, "y": 11, "max_steps": 100})
        if console.scene() == "dialog":
            mark("blue_challenge_dialogue")
            console.run_script("advance_dialog", {"max_presses": 30})
        if console.scene() == "walk":
            console.run_script("walk_to", {"x": 4, "y": 11, "max_steps": 100})
        if console.scene() == "transition":
            pass
        for _ in range(30):
            if console.scene() == "battle_menu":
                break
            raw_press("a")
        if console.scene() != "battle_menu":
            raise RuntimeError(f"rival battle menu did not appear: {snapshot(console)}")
        mark("mandatory_rival_battle_start")

        battle_log: list[dict[str, Any]] = []
        for turn in range(30):
            if console.scene() != "battle_menu":
                raise RuntimeError(
                    f"unexpected rival battle scene before turn {turn + 1}: {snapshot(console)}"
                )
            before = jsonable(battle_view(console.memory))
            result = console.run_script("battle_fight", {"move": "TACKLE"})
            battle_log.append(
                {
                    "turn": turn + 1,
                    "code": result.code,
                    "summary": result.data.get("summary"),
                    "before": before,
                    "after": jsonable(battle_view(console.memory)),
                    "scene": console.scene(),
                    "dialog_text": console.read().dialog_text,
                }
            )
            if int(console.memory[W_IS_IN_BATTLE]) == 0:
                break
        if int(console.memory[W_IS_IN_BATTLE]) != 0:
            raise RuntimeError("rival battle loop exceeded 30 attacks")
        if console.scene() == "dialog":
            console.run_script("advance_dialog", {"max_presses": 30})
        mark("mandatory_rival_battle_complete")

        console.run_script("walk_to", {"x": 5, "y": 8, "max_steps": 80})
        lab_exit_approach = console.run_script("walk_to", {"x": 5, "y": 9, "max_steps": 80})
        if lab_exit_approach.code != "ok":
            raise RuntimeError(
                f"could not route to lab exit corridor: {lab_exit_approach.code} "
                f"{lab_exit_approach.data}"
            )
        lab_exit = console.run_script("exit_map", {"target_warp": -1})
        if console.map_id() != 0:
            raise RuntimeError(
                f"lab exit did not return to Pallet Town: {lab_exit.code} "
                f"{lab_exit.data} {snapshot(console)}"
            )
        mark("lab_exit_to_pallet")

        pallet_north = console.run_script("walk_to", {"x": 8, "y": 0, "max_steps": 150})
        if console.map_id() != 12:
            raise RuntimeError(
                f"Pallet north route did not reach Route 1: {pallet_north.code} "
                f"{pallet_north.data} {snapshot(console)}"
            )
        mark("route_1_entry")

        route_north = None
        for _ in range(20):
            if console.map_id() == 1:
                break
            if console.memory[W_IS_IN_BATTLE] != 0:
                for _ in range(40):
                    if console.scene() == "battle_menu":
                        break
                    raw_press("a")
                if console.scene() != "battle_menu":
                    raise RuntimeError(f"wild battle menu did not appear: {snapshot(console)}")
                wild = battle_view(console.memory)
                if wild is not None and wild.trainer:
                    raise RuntimeError("unexpected trainer battle on Route 1")
                before_run = jsonable(wild)
                run_result = console.run_script("battle_run", {})
                if console.memory[W_IS_IN_BATTLE] != 0:
                    raise RuntimeError(
                        f"wild encounter did not end with run: {run_result.code} {run_result.data}"
                    )
                wild_battles.append(
                    {
                        "before": before_run,
                        "run_code": run_result.code,
                        "run_data": jsonable(run_result.data),
                        "after": snapshot(console),
                    }
                )
                continue
            route_north = console.run_script("walk_to", {"x": 13, "y": 0, "max_steps": 180})
            if console.map_id() == 1:
                break
            if console.memory[W_IS_IN_BATTLE] != 0:
                continue
            if route_north.code not in {"ok", "map_changed"}:
                raise RuntimeError(
                    f"Route 1 path did not progress: {route_north.code} "
                    f"{route_north.data} {snapshot(console)}"
                )
        if console.map_id() != 1:
            raise RuntimeError(
                f"Route 1 north route did not reach map 1: {route_north} {snapshot(console)}"
            )
        mark("viridian_city_arrival")

        result = {
            "milestones": milestones,
            "calls": console.calls,
            "keypresses": console.keys,
            "battle": battle_log,
            "wild_battles": wild_battles,
            "route_north_result": jsonable(route_north) if route_north is not None else None,
            "totals": {
                "oracle_steps": console.script_call_count + len(console.keys),
                "script_calls_including_nested": console.script_call_count,
                "keypresses": len(console.keys),
                "simulated_frames_after_load": console.frames,
            },
            "final": snapshot(console),
        }
        OUT.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(
            json.dumps(
                {
                    "milestones": milestones,
                    "battle": battle_log,
                    "wild_battles": wild_battles,
                    "totals": result["totals"],
                    "final": result["final"],
                },
                ensure_ascii=False,
                indent=2,
            )
        )
    except Exception as exc:
        partial = {
            "error": f"{type(exc).__name__}: {exc}",
            "milestones": milestones,
            "calls": console.calls,
            "keypresses": console.keys,
            "wild_battles": wild_battles,
            "totals": {
                "oracle_steps": console.script_call_count + len(console.keys),
                "script_calls_including_nested": console.script_call_count,
                "keypresses": len(console.keys),
                "simulated_frames_after_load": console.frames,
            },
            "final": snapshot(console),
        }
        OUT.write_text(json.dumps(partial, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(
            json.dumps(
                {
                    "error": partial["error"],
                    "milestones": milestones,
                    "wild_battles": wild_battles,
                    "totals": partial["totals"],
                    "final": partial["final"],
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        raise
    finally:
        world._pyboy.stop(False)


if __name__ == "__main__":
    main()
