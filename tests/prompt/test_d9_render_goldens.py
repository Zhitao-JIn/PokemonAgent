"""D9 参数改名必须保留所有提示词任务的渲染字节。"""

import hashlib

from pokemon_agent.prompt import PromptGateway

from .distillation_examples import examples as distillation_examples
from .judge_layout_examples import params as judge_examples
from .layout_examples import examples as planning_examples

SNAPSHOTS = {
    "run_plan": "23911df104ef7383c21f6ad6a36b09278a74ac6dc9892939eaa7ab01d642ca1f",
    "decompose": "f8ecc508f9fa592d574a2059c1b9eac9ba0cb0f125f78825337e5e827ddaa0ce",
    "decide_action": "f8d16b33a92c5168a658df451bc63da63cc0aa37d59b86638ec53fe052e64880",
    "judge_task": "180282b14f60dd37b248bb04c9dde8fc9ea9ec52235c7084312afb4f55a7ccde",
    "judge_episode": "9e7649190cd558300d533bf50652936be7e7f78f9d44791de5e13d7a17c95c78",
    "judge_run": "75f1038eb7eeb08087a1ddcddcb294771e2c2d49c48edb6e34f90e163eaa7439",
    # summarize_task moved to v11 / summarize to v9; both judge each key against the task outcome.
    "summarize_task": "eb75555a964106ba694ade2a92c75303f4c35713c2f64f142b2be51ca75d6854",
    "summarize": "b926ac99e94f1710d495a48df691d70a485ff21b5745e0ad445208f42600626b",
    "summarize_run": "2b1b02c5ff26c80d1b1a29b2eb88aa1d0c6307cd263cccd206c66eb09408600c",
}


def test_d9_parameter_renames_keep_rendered_prompt_snapshots() -> None:
    gateway = PromptGateway(None)
    examples = {
        **planning_examples(),
        **{f"judge_{layer}": value for layer, value in judge_examples().items()},
        **distillation_examples(),
    }
    task_names = {
        "judge_task": "judge_success",
        "judge_episode": "judge_success",
        "judge_run": "judge_success",
    }
    actual = {
        name: hashlib.sha256(
            gateway.render(task_names.get(name, name), params).text.encode("utf-8")
        ).hexdigest()
        for name, params in examples.items()
    }

    assert actual == SNAPSHOTS
