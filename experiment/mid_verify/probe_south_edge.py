import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))


def _load_project_dependencies() -> tuple[object, ...]:
    from pokemon_agent.world.pyboy_world import PyBoyWorld
    from pokemon_agent.world.scripts.console_adapter import WorldConsoleAdapter
    from pokemon_agent.world.scripts.engine import ScriptRun

    return (
        PyBoyWorld,
        WorldConsoleAdapter,
        ScriptRun,
    )


(
    PyBoyWorld,
    WorldConsoleAdapter,
    ScriptRun,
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
    w.evolve(7)

    def flee() -> object:
        for _ in range(40):
            if c.scene() == "battle_menu":
                break
            ScriptRun(c, budget=1, start_map_id=c.map_id(), start_pos=c.pos()).press("a")
        print("menu", c.scene())
        print("run", c.run_script("battle_run", {}).code, c.scene())
        print(
            "wait",
            c.run_script("wait_until_scene", {"scene": "walk", "timeout_s": 10}).code,
            c.scene(),
        )

    def route(x: object, y: object) -> object:
        for _ in range(10):
            r = c.run_script("walk_to", {"x": x, "y": y, "max_steps": 200})
            print("walk", x, y, r.code, c.pos().model_dump())
            if r.code == "battle_started":
                flee()
                continue
            return r

    for x, y in [(21, 36), (15, 20), (15, 26), (11, 26)]:
        route(x, y)
    print("terrain at edge", c.pos().model_dump(), c.terrain().cells)
    for x, y in [(11, 33), (13, 33), (14, 33), (15, 33), (14, 34), (15, 34)]:
        route(x, y)
        print("at", c.pos().model_dump(), "terrain", c.terrain().cells)
        r = c.run_script("exit_map", {"target_warp": 1})
        print("exit", r.code, c.pos().model_dump())
        if c.map_id() == 0:
            break
finally:
    w._pyboy.stop(False)
