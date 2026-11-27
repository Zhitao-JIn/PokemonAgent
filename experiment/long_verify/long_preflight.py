"""Read existing saves and repeat a no-state Pokémon Red cold boot."""

from __future__ import annotations

import hashlib
import io
import json
import sys
from pathlib import Path
from typing import Any

from pyboy import PyBoy

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from pokemon_agent.world.items import item_name  # noqa: E402
from pokemon_agent.world.ram import W_CUR_MAP, W_X_COORD, W_Y_COORD  # noqa: E402
from pokemon_agent.world.readout import read_bag, read_money, read_party  # noqa: E402
from pokemon_agent.world.scene import classify_scene  # noqa: E402
from pokemon_agent.world.screen_text import read_screen_text  # noqa: E402

ROM = ROOT / "assets" / "rom"
DATASET_STATES = ROOT / "evals" / "agent_goal_run" / "dataset" / "v20261021_retest5" / "states"
OUTPUT = ROOT / "experiment" / "long_verify"
BEDROOM_STATE = OUTPUT / "states" / "new_game_bedroom.state"
SPECIES = {153: "BULBASAUR", 36: "PIDGEY"}


def make_pyboy() -> PyBoy:
    pyboy = PyBoy(str(ROM), window="null", sound_emulated=False)
    pyboy.set_emulation_speed(0)
    return pyboy


def snapshot(pyboy: PyBoy, frame: int) -> dict[str, Any]:
    memory = pyboy.memory
    text = read_screen_text(memory)
    lines = [line.strip() for line in text.screen.splitlines() if line.strip()]
    meaningful_line = next(
        (line for line in lines if any(char.isalpha() and char != "·" for char in line)),
        "",
    )
    return {
        "frame": frame,
        "scene": classify_scene(text, memory).value,
        "map_id": int(memory[W_CUR_MAP]),
        "x": int(memory[W_X_COORD]),
        "y": int(memory[W_Y_COORD]),
        "party": [
            {
                "species_id": mon.species,
                "species": SPECIES.get(mon.species, f"internal-{mon.species}"),
                "level": mon.level,
                "hp": mon.hp,
                "max_hp": mon.max_hp,
                "status": mon.status,
            }
            for mon in read_party(memory)
        ],
        "bag": [
            {"item_id": entry.item_id, "item": item_name(entry.item_id), "quantity": entry.quantity}
            for entry in read_bag(memory)
        ],
        "money": read_money(memory),
        "D74E": int(memory[0xD74E]),
        "screen_line": meaningful_line,
        "screen": text.screen,
        "dialog_text": text.dialog_text,
        "options": text.options,
        "cursor": text.cursor,
    }


def inventory_states() -> list[dict[str, Any]]:
    asset_paths = [
        ROOT / "assets" / name
        for name in ("rom.state", "rom_field.state", "rom_fight.state", "rom_indoor.state")
    ]
    paths = asset_paths + sorted(DATASET_STATES.glob("*.state"))
    pyboy = make_pyboy()
    records: list[dict[str, Any]] = []
    try:
        for path in paths:
            pyboy.load_state(io.BytesIO(path.read_bytes()))
            row = snapshot(pyboy, 0)
            row["state"] = path.relative_to(ROOT).as_posix()
            records.append(row)
    finally:
        pyboy.stop(False)
    return records


def cold_start(replica: int) -> dict[str, Any]:
    pyboy = make_pyboy()
    frame = 0
    keys: list[dict[str, Any]] = []
    events: list[dict[str, Any]] = []

    def tick(count: int) -> None:
        nonlocal frame
        for _ in range(count):
            pyboy.tick(1)
        frame += count

    def press(key: str, held_frames: int = 10) -> None:
        pyboy.button(key, delay=held_frames)
        tick(held_frames)
        keys.append({"key": key, "held_frames": held_frames, "frame": frame})

    def wait_for(predicate: object, limit: int = 2400) -> int:
        waited = 0
        while not predicate() and waited < limit:
            tick(10)
            waited += 10
        return waited

    def read_text() -> object:
        return read_screen_text(pyboy.memory)

    def current_scene() -> str:
        return classify_scene(read_text(), pyboy.memory).value

    def current() -> dict[str, Any]:
        return snapshot(pyboy, frame)

    try:
        tick(600)
        tick(2400)
        events.append({"event": "title_ready", "snapshot": current()})
        press("start", 60)
        wait_for(lambda: "NEW GAME" in read_text().options, 1800)
        menu = current()
        if "NEW GAME" not in menu["options"]:
            raise RuntimeError(f"title menu missing after START: {menu}")
        events.append({"event": "new_game_menu", "snapshot": menu})

        press("a")
        wait_for(lambda: current_scene() == "dialog")
        tick(180)

        def advance_to_name_choice(name: str) -> None:
            for index in range(40):
                observed = current()
                events.append({"event": f"intro_{name}", "index": index + 1, "snapshot": observed})
                if name in observed["options"]:
                    return
                if observed["scene"] != "dialog":
                    raise RuntimeError(
                        f"unexpected startup scene while waiting for {name}: {observed}"
                    )
                press("a")
                wait_for(lambda: current_scene() != "transition")
                tick(180)
            raise RuntimeError(f"name choice {name} was not reached")

        def select_default_name(name: str) -> None:
            menu_state = current()
            if name not in menu_state["options"]:
                raise RuntimeError(f"default name option missing: {menu_state}")
            press("down")
            selected = current()
            if selected["cursor"] != name:
                raise RuntimeError(f"default name cursor is not {name}: {selected}")
            events.append({"event": f"selected_default_{name}", "snapshot": selected})
            press("a")
            wait_for(lambda: current_scene() != "transition")
            tick(180)

        advance_to_name_choice("RED")
        select_default_name("RED")
        advance_to_name_choice("BLUE")
        select_default_name("BLUE")

        for index in range(50):
            observed = current()
            events.append({"event": "post_name_intro", "index": index + 1, "snapshot": observed})
            if observed["scene"] == "walk":
                break
            if observed["scene"] == "dialog":
                press("a")
                wait_for(lambda: current_scene() != "transition")
                tick(180)
            else:
                tick(30)
        else:
            raise RuntimeError("cold start did not reach a walkable map")

        final = current()
        if final["scene"] != "walk":
            raise RuntimeError(f"cold-start terminal state is not walkable: {final}")
        payload = io.BytesIO()
        pyboy.save_state(payload)
        state_bytes = payload.getvalue()
        digest = hashlib.sha256(state_bytes).hexdigest()
        if replica == 0:
            BEDROOM_STATE.parent.mkdir(parents=True, exist_ok=True)
            BEDROOM_STATE.write_bytes(state_bytes)
        return {
            "replica": replica + 1,
            "frames": frame,
            "keys": keys,
            "key_count": len(keys),
            "events": events,
            "final": final,
            "state_sha256": digest,
            "state_bytes": len(state_bytes),
        }
    finally:
        pyboy.stop(False)


def main() -> None:
    OUTPUT.mkdir(parents=True, exist_ok=True)
    inventory = inventory_states()
    runs = [cold_start(replica) for replica in range(5)]
    result = {
        "inventory": inventory,
        "cold_start_runs": runs,
        "state_hashes_equal": len({run["state_sha256"] for run in runs}) == 1,
        "same_key_sequence": all(run["keys"] == runs[0]["keys"] for run in runs[1:]),
        "bedroom_state": BEDROOM_STATE.relative_to(ROOT).as_posix(),
    }
    (OUTPUT / "long_preflight.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    for row in inventory:
        party = ", ".join(f"{mon['species']} L{mon['level']}" for mon in row["party"]) or "空"
        bag = ", ".join(f"{entry['item']}×{entry['quantity']}" for entry in row["bag"]) or "空"
        print(
            f"STATE {row['state']} map={row['map_id']} pos=({row['x']},{row['y']}) "
            f"party={party} bag={bag} D74E=0x{row['D74E']:02X} line={row['screen_line']!r}"
        )
    for run in runs:
        print(
            f"COLD {run['replica']} frames={run['frames']} keys={run['key_count']} "
            f"sha256={run['state_sha256']} final={run['final']['map_id']}"
            f":({run['final']['x']},{run['final']['y']}) party={len(run['final']['party'])}"
        )
    print("same_key_sequence=", result["same_key_sequence"])
    print("state_hashes_equal=", result["state_hashes_equal"])


if __name__ == "__main__":
    main()
