import json
from pathlib import Path

from pyboy import PyBoy

from pokemon_agent.world.ram import W_BATTLE_MON_HP, W_BATTLE_MON_MAX_HP
from pokemon_agent.world.screen_text import read_screen_text, read_tiles

root = Path.cwd()
rom = str(root / "assets/rom")
for name in ["knowledge_catch_weaken_target.state", "m3_bulbasaur_half_hp_battle.state"]:
    p = (
        root / "evals/agent_goal_run/dataset/v20261021_retest5/states" / name
        if name.startswith("knowledge_")
        else root / "evals/agent_goal_run/dataset/v20261028_mid/states" / name
    )
    e = PyBoy(rom, window="null", sound_emulated=False)
    try:
        with p.open("rb") as f:
            e.load_state(f)
        e.tick(1)
        m = e.memory
        t = read_screen_text(m)
        tiles = read_tiles(m)
        print(
            json.dumps(
                {
                    "name": name,
                    "screen": t.screen,
                    "minehp": [m[W_BATTLE_MON_HP], m[W_BATTLE_MON_HP + 1], m[W_BATTLE_MON_MAX_HP]],
                    "hud_rows": [
                        {"r": r, "tiles": tiles[r], "hex": [f"{x:02X}" for x in tiles[r]]}
                        for r in range(7, 12)
                    ],
                },
                ensure_ascii=False,
            )
        )
    finally:
        e.stop(save=False)
