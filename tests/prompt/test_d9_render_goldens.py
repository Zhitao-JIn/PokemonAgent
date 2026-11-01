"""D9 参数改名必须保留所有提示词任务的渲染字节。"""

import hashlib

from pokemon_agent.prompt import PromptGateway

from .distillation_examples import examples as distillation_examples
from .judge_layout_examples import params as judge_examples
from .layout_examples import examples as planning_examples

SNAPSHOTS = {
    "run_plan": "e3ea61ba49e82ff2a3f1529102d7c7372ed6a0016f6194d72140e31496a02b00",
    "decompose": "7a385e99c2c4a6feb1ec815b3cc370a98fb0c0e7e80a39598cb6a9027f21b9c2",
    "decide_action": "000bcf4a44e50c65455480cb2d4773b22448708ab7f31fa035b5903dff071bb0",
    "judge_task": "03ee87896594d63ca54090a65a5b6a7af57accd1d7d28c765b5d7e513d696a5c",
    "judge_episode": "4ac1a3f765faa7039b8d04dff532c0ad50f81c52b9357eb5cc472462f8119f92",
    "judge_run": "2a8f3e29d3a368ca8a6bf6c2a6bf1315df83f4427d14a2427d317d2ff04c3262",
    # summarize_task active prompt moved to v10; its rendered text now has advisory index guidance.
    "summarize_task": "6d9d9ab8e51a08d5f3bdaf12270247a7c5e9308c5a7c84626512cdb1e89a9a0b",
    "summarize": "3b2420fe12d312c6bf13b9a8edb19cf58d3496eae43a75d9829ff984feb6a83d",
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
