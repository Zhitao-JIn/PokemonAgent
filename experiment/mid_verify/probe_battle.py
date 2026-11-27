import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))


def _load_project_dependencies() -> tuple[object, ...]:
    from pokemon_agent.world.pyboy_world import PyBoyWorld
    from pokemon_agent.world.scripts.console_adapter import WorldConsoleAdapter
    from pokemon_agent.world.scripts.engine import ScriptRun
    from pokemon_agent.world.scripts.movement import walk_to

    return (
        PyBoyWorld,
        WorldConsoleAdapter,
        ScriptRun,
        walk_to,
    )


(
    PyBoyWorld,
    WorldConsoleAdapter,
    ScriptRun,
    walk_to,
) = _load_project_dependencies()

ROM = ROOT / "assets/rom"
STATE = (
    ROOT
    / "evals/agent_goal_run/dataset/v20261021_retest5/states/knowledge_pokemon_center_enter.state"
)
w = PyBoyWorld(str(ROM), state_path=str(STATE), speed=0)
try:
    w.reset(task_id="p", goal="p", success_criteria="p", max_steps=1000)
    c = WorldConsoleAdapter(w)
    walk_to(c, 21, 36, 120)
    walk_to(c, 15, 20, 120)
    for i in range(30):
        q = ScriptRun(c, budget=1, start_map_id=c.map_id(), start_pos=c.pos())
        q.press("a")
        if c.scene() == "battle_menu":
            print("MENU", i, c.read().options, c.read().cursor, repr(c.read().screen[-90:]))
            break
        if i in (5, 10, 15, 20, 25, 29):
            print(i, c.scene(), c.read().options, c.read().cursor, repr(c.read().screen[-90:]))
finally:
    w._pyboy.stop(False)
