import json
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
    rs = []

    def call(n: object, **a: object) -> object:
        r = c.run_script(n, a)
        rs.append(
            {
                "name": n,
                "args": a,
                "code": r.code,
                "ok": r.ok,
                "data": r.data,
                "pos": c.pos().model_dump(),
                "scene": c.scene(),
            }
        )
        return r

    def flee() -> object:
        k = 0
        while c.scene() != "battle_menu" and k < 30:
            q = ScriptRun(c, budget=1, start_map_id=c.map_id(), start_pos=c.pos())
            q.press("a")
            k += 1
        b = call("battle_run")
        t = call("wait_until_scene", scene="walk", timeout_s=10)
        return k, b.code, t.code

    def walk(x: object, y: object) -> object:
        for _ in range(12):
            r = call("walk_to", x=x, y=y, max_steps=180)
            if r.code == "battle_started":
                rs.append({"flee": flee()})
                continue
            if r.code in ("ok", "map_changed"):
                return r
            return r
        return None

    walk(21, 36)
    walk(15, 20)
    walk(15, 26)
    walk(11, 26)
    ex = call("exit_map", target_warp=1)
    print(
        json.dumps(
            {
                "records": rs,
                "final": c.pos().model_dump(),
                "scene": c.scene(),
                "terrain": c.terrain().model_dump(mode="json"),
            },
            ensure_ascii=True,
            indent=2,
        )
    )
finally:
    w._pyboy.stop(False)
