import json
import sys
from pathlib import Path

root = Path.cwd()
sys.path.insert(0, str(root))


def _load_project_dependencies() -> tuple[object, ...]:
    from experiment.mid_verify.verify import CountingConsole, snapshot
    from pokemon_agent.world.pyboy_world import PyBoyWorld
    from pokemon_agent.world.ram import W_BATTLE_MON_HP

    return (
        CountingConsole,
        snapshot,
        PyBoyWorld,
        W_BATTLE_MON_HP,
    )


(
    CountingConsole,
    snapshot,
    PyBoyWorld,
    W_BATTLE_MON_HP,
) = _load_project_dependencies()

p = (
    root
    / "evals/agent_goal_run/dataset/v20261021_retest5/states/knowledge_catch_weaken_target.state"
)
w = PyBoyWorld(str(root / "assets/rom"), state_path=str(p), speed=0)
w.reset(task_id="probe-redraw", goal="x", success_criteria="x", max_steps=100)
c = CountingConsole(w)
try:
    before = snapshot(c)
    mem = c.memory
    mem[0xD16D] = 17
    mem[W_BATTLE_MON_HP] = 0
    mem[W_BATTLE_MON_HP + 1] = 17
    set17 = snapshot(c)
    fight = c.run_script("battle_fight", {"move": "TACKLE"})
    after = snapshot(c)
    print(
        json.dumps(
            {
                "before": before,
                "set17": set17,
                "fight": {
                    "ok": fight.ok,
                    "code": fight.code,
                    "data": fight.data,
                    "observations": [x.model_dump(mode="json") for x in fight.observations],
                },
                "after": after,
                "keys": c.keypresses,
            },
            ensure_ascii=False,
        )
    )
finally:
    w._pyboy.stop(False)
