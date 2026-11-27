import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))


def _load_project_dependencies() -> tuple[object, ...]:
    from pokemon_agent.world.pyboy_world import PyBoyWorld
    from pokemon_agent.world.scripts.console_adapter import WorldConsoleAdapter
    from pokemon_agent.world.scripts.movement import walk_to
    from pokemon_agent.world.scripts.navigation import exit_map

    return (
        PyBoyWorld,
        WorldConsoleAdapter,
        walk_to,
        exit_map,
    )


(
    PyBoyWorld,
    WorldConsoleAdapter,
    walk_to,
    exit_map,
) = _load_project_dependencies()

ROM = ROOT / "assets/rom"
STATE = (
    ROOT
    / "evals/agent_goal_run/dataset/v20261021_retest5/states/knowledge_pokemon_center_enter.state"
)
w = PyBoyWorld(str(ROM), state_path=str(STATE), speed=0)
try:
    w.reset(task_id="probe", goal="probe", success_criteria="map0", max_steps=1000)
    c = WorldConsoleAdapter(w)
    walk_to(c, 21, 36, 120)
    a = exit_map(c, target_warp=1)
    b = walk_to(c, 15, 20, 120)
    print(
        json.dumps(
            {
                "exit": {"ok": a.ok, "code": a.code, "data": a.data},
                "walk": {"ok": b.ok, "code": b.code, "data": b.data},
                "pos": c.pos().model_dump(),
                "terrain": c.terrain().model_dump(mode="json"),
            },
            indent=2,
            ensure_ascii=False,
        )
    )
finally:
    w._pyboy.stop(False)
