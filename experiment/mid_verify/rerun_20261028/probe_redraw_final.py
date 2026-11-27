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
w.reset(task_id="probe-discard", goal="x", success_criteria="x", max_steps=100)
c = CountingConsole(w)
try:
    c.memory[0xD16D] = 17
    c.memory[W_BATTLE_MON_HP] = 0
    c.memory[W_BATTLE_MON_HP + 1] = 17
    before = w.perceive_task().observation.takeover.model_dump(mode="json")
    result = c.run_script("battle_fight", {"move": "TACKLE"})
    after = w.perceive_task().observation.takeover.model_dump(mode="json")
    print(
        json.dumps(
            {
                "before": before,
                "after": after,
                "summary": result.data.get("summary"),
                "scene": c.scene(),
                "party": snapshot(c)["party"],
                "enemy_hp": snapshot(c)["enemy_hp"],
                "screen_hp": [x for x in snapshot(c)["screen"].splitlines() if "/ 25" in x],
            },
            ensure_ascii=False,
        )
    )
finally:
    w._pyboy.stop(False)
