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

    def go(n: object, **a: object) -> object:
        r = c.run_script(n, a)
        print(n, r.code, c.pos().model_dump(), c.scene(), r.data.get("final_pos"))
        if r.code == "battle_started":
            k = 0
            while c.scene() != "battle_menu" and k < 40:
                s = ScriptRun(c, budget=1, start_map_id=c.map_id(), start_pos=c.pos())
                s.press("a")
                k += 1
            b = c.run_script("battle_run", {})
            print("battle_run", b.code, b.ok, "intro_keys", k)
            q = c.run_script("wait_until_scene", {"scene": "walk", "timeout_s": 10})
            print("settle", q.code)
            return False
        return r.code in ("ok", "map_changed")

    for p in [(21, 36), (15, 20), (15, 26), (11, 26)]:
        while not go("walk_to", x=p[0], y=p[1], max_steps=180):
            pass
    go("exit_map", target_warp=1)
    r = c.run_script("walk_to", {"x": 12, "y": 11, "max_steps": 180})
    print("LAB", r.code, r.data, c.pos().model_dump(), c.scene())
finally:
    w._pyboy.stop(False)
