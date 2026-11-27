"""Read-only save-state event flag dump and parcel handoff differential."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from pokemon_agent.world.items import item_name  # noqa: E402
from pokemon_agent.world.pyboy_world import PyBoyWorld  # noqa: E402
from pokemon_agent.world.ram import W_CUR_MAP, W_X_COORD, W_Y_COORD  # noqa: E402
from pokemon_agent.world.readout import read_bag, read_money, read_party  # noqa: E402
from pokemon_agent.world.scripts.console_adapter import WorldConsoleAdapter  # noqa: E402

OUT = ROOT / "experiment" / "mid_verify"
STATE_ROOT = ROOT / "evals" / "agent_goal_run" / "dataset" / "v20261021_retest5" / "states"
ROM = ROOT / "assets" / "rom"
RAM_START = 0xD700
RAM_END = 0xD900
EVENT_START = 0xD747
EVENT_LENGTH = 0x140


def _snapshot(console: WorldConsoleAdapter) -> dict[str, Any]:
    text = console.read()
    bag = read_bag(console.memory)
    return {
        "screen": text.screen,
        "dialog_text": text.dialog_text,
        "options": text.options,
        "scene": console.scene(),
        "map_id": int(console.memory[W_CUR_MAP]),
        "x": int(console.memory[W_X_COORD]),
        "y": int(console.memory[W_Y_COORD]),
        "money": read_money(console.memory),
        "bag": {item_name(entry.item_id): entry.quantity for entry in bag},
        "bag_raw": [(entry.item_id, entry.quantity) for entry in bag],
        "item70": any(entry.item_id == 70 for entry in bag),
        "party": [
            {
                "species": mon.species,
                "level": mon.level,
                "hp": mon.hp,
                "max_hp": mon.max_hp,
                "status": mon.status,
            }
            for mon in read_party(console.memory)
        ],
    }


def _load_state(path: Path) -> tuple[PyBoyWorld, WorldConsoleAdapter]:
    world = PyBoyWorld(str(ROM), speed=0)
    world.load_state(path.read_bytes())
    return world, WorldConsoleAdapter(world)


def dump_all_states() -> list[dict[str, Any]]:
    rows = []
    states = sorted(STATE_ROOT.glob("*.state"))
    if len(states) != 22:
        raise RuntimeError(f"expected 22 state files, found {len(states)}")
    for path in states:
        world, console = _load_state(path)
        try:
            state = _snapshot(console)
            mem = console.memory
            raw = bytes(mem[RAM_START:RAM_END])
            event_raw = bytes(mem[EVENT_START : EVENT_START + EVENT_LENGTH])
            rows.append(
                {
                    "state": path.name,
                    **state,
                    "ram_dump_range": [f"0x{RAM_START:04X}", f"0x{RAM_END:04X}"],
                    "ram_dump_hex": raw.hex(),
                    "event_flags_range": [
                        f"0x{EVENT_START:04X}",
                        f"0x{EVENT_START + EVENT_LENGTH:04X}",
                    ],
                    "event_flags_hex": event_raw.hex(),
                }
            )
        finally:
            world._pyboy.stop(False)
    return rows


def parcel_handoff_diff() -> dict[str, Any]:
    path = STATE_ROOT / "knowledge_dialogue_advance.state"
    world, console = _load_state(path)
    try:
        before = _snapshot(console)
        flags_before = bytes(console.memory[RAM_START:RAM_END])
        result = console.run_script("advance_dialog", {"max_presses": 30})
        after = _snapshot(console)
        flags_after = bytes(console.memory[RAM_START:RAM_END])
        changes = []
        for offset, (left, right) in enumerate(zip(flags_before, flags_after, strict=True)):
            delta = left ^ right
            if not delta:
                continue
            changes.append(
                {
                    "address": f"0x{RAM_START + offset:04X}",
                    "before": f"0x{left:02X}",
                    "after": f"0x{right:02X}",
                    "changed_mask": f"0x{delta:02X}",
                    "changed_bits": [bit for bit in range(8) if delta & (1 << bit)],
                    "set_bits": [
                        bit for bit in range(8) if not left & (1 << bit) and right & (1 << bit)
                    ],
                    "cleared_bits": [
                        bit for bit in range(8) if left & (1 << bit) and not right & (1 << bit)
                    ],
                    "in_event_flag_range": EVENT_START
                    <= RAM_START + offset
                    < EVENT_START + EVENT_LENGTH,
                }
            )
        observations = [observation.model_dump(mode="json") for observation in result.observations]
        return {
            "state": path.name,
            "before": before,
            "after": after,
            "script": {
                "name": "advance_dialog",
                "ok": result.ok,
                "code": result.code,
                "data": result.data,
                "observations": observations,
                "calls": [
                    call.model_dump(mode="json") if hasattr(call, "model_dump") else repr(call)
                    for call in result.calls
                ],
                "keypresses": len(observations),
            },
            "ram_range": [f"0x{RAM_START:04X}", f"0x{RAM_END:04X}"],
            "before_hex": flags_before.hex(),
            "after_hex": flags_after.hex(),
            "byte_differences": changes,
        }
    finally:
        world._pyboy.stop(False)


def main() -> None:
    rows = dump_all_states()
    handoff = parcel_handoff_diff()
    candidate_bits = [
        {
            "address": item["address"],
            "before": item["before"],
            "after": item["after"],
            "set_bits": item["set_bits"],
            "cleared_bits": item["cleared_bits"],
        }
        for item in handoff["byte_differences"]
        if item["in_event_flag_range"]
    ]
    output = {
        "ram_dump_range": [f"0x{RAM_START:04X}", f"0x{RAM_END:04X}"],
        "event_flag_range_assumed": [f"0x{EVENT_START:04X}", f"0x{EVENT_START + EVENT_LENGTH:04X}"],
        "event_flag_range_note": (
            "按请求所给 wEventFlags 起点与长度，同时保留 0xD700–0xD900 全段供复核。"
        ),
        "states": rows,
        "parcel_handoff": handoff,
        "candidate_parcel_bits": candidate_bits,
    }
    path = OUT / "event_flags.json"
    path.write_text(json.dumps(output, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(
        json.dumps(
            {
                "states": len(rows),
                "dialog_before": handoff["before"]["dialog_text"],
                "bag_before": handoff["before"]["bag"],
                "dialog_after": handoff["after"]["dialog_text"],
                "bag_after": handoff["after"]["bag"],
                "candidate_parcel_bits": candidate_bits,
                "output": str(path),
            },
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
