import json
import sys
from pathlib import Path

root = Path.cwd()
sys.path.insert(0, str(root))


def _load_project_dependencies() -> tuple[object, ...]:
    from pyboy import PyBoy

    from pokemon_agent.world.screen_text import read_screen_text, read_tiles

    return (
        PyBoy,
        read_screen_text,
        read_tiles,
    )


(
    PyBoy,
    read_screen_text,
    read_tiles,
) = _load_project_dependencies()

p = (
    root
    / "evals/agent_goal_run/dataset/v20261021_retest5/states/knowledge_catch_weaken_target.state"
)
e = PyBoy(str(root / "assets/rom"), window="null", sound_emulated=False)
try:
    with p.open("rb") as f:
        e.load_state(f)
    e.tick(1)
    m = e.memory
    m[0xD16D] = 12
    m[0xD015] = 0
    m[0xD016] = 12

    def dump(tag: object) -> object:
        t = read_screen_text(m)
        a = read_tiles(m)
        print(
            json.dumps(
                {
                    "tag": tag,
                    "screen": t.screen,
                    "rows": [[f"{x:02X}" for x in a[r]] for r in [9, 10]],
                    "hp": [m[0xD16D], m[0xD015], m[0xD016]],
                },
                ensure_ascii=False,
            )
        )

    dump("set12")
    e.button("a", delay=10)
    for _ in range(300):
        e.tick(1)
    dump("fightmenu")
    e.button("b", delay=10)
    for _ in range(300):
        e.tick(1)
    dump("back")
finally:
    e.stop(save=False)
