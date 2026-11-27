import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))


def _load_project_dependencies() -> tuple[object, ...]:
    from pokemon_agent.world.pyboy_world import PyBoyWorld
    from pokemon_agent.world.ram import W_NUM_WARPS, _entries
    from pokemon_agent.world.scripts.console_adapter import WorldConsoleAdapter
    from pokemon_agent.world.scripts.engine import ScriptRun

    return (
        PyBoyWorld,
        W_NUM_WARPS,
        _entries,
        WorldConsoleAdapter,
        ScriptRun,
    )


(
    PyBoyWorld,
    W_NUM_WARPS,
    _entries,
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
            {"name": n, "args": a, "code": r.code, "pos": c.pos().model_dump(), "scene": c.scene()}
        )
        return r

    def settle_battle() -> object:
        i = 0
        while c.scene() != "battle_menu" and i < 30:
            s = ScriptRun(c, budget=1, start_map_id=c.map_id(), start_pos=c.pos())
            s.press("a")
            i += 1
        if c.scene() != "battle_menu":
            return {"failed": "no battle menu", "keys": i}
        b = call("battle_run")
        t = call("wait_until_scene", scene="walk", timeout_s=10)
        return {"keys_before_menu": i, "battle_run": b.code, "wait": t.code}

    def walk_goal(x: object, y: object) -> object:
        for _ in range(12):
            r = call("walk_to", x=x, y=y, max_steps=180)
            if r.code == "battle_started":
                rs.append({"encounter": settle_battle()})
                continue
            return r
        return None

    walk_goal(21, 36)
    for p in [(15, 20), (15, 26), (11, 26)]:
        walk_goal(*p)
    call("exit_map", target_warp=1)
    print("WARP_COUNT", int(c.memory[W_NUM_WARPS]))
    print("WARP_ROWS", _entries(c.memory, W_NUM_WARPS, 4))
    print("PALLET", c.pos().model_dump(), c.terrain().model_dump(mode="json"))
    print("RECORDS", json.dumps(rs, ensure_ascii=True))
finally:
    w._pyboy.stop(False)
