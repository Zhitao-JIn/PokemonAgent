"""D9 参数改名必须保留所有提示词任务的渲染字节。"""

import hashlib

from pokemon_agent.prompt import PromptGateway

from .distillation_examples import examples as distillation_examples
from .judge_layout_examples import params as judge_examples
from .layout_examples import examples as planning_examples

SNAPSHOTS = {
    "run_plan": "e3ea61ba49e82ff2a3f1529102d7c7372ed6a0016f6194d72140e31496a02b00",
    "decompose": "6b19aa4db130049a335a70441165e6248f585eb1f01f7fd13eb0e69e7bd39b3a",
    "decide_action": "445b0db819719012297d4aef7f49ccd7bbaa4b5e9421482536853a9f41fb8ce0",
    "judge_task": "fcb19ef5b4e506623f4ecb1bda3d5887b910e55182886775ee8d23a8e64d23ed",
    "judge_episode": "47c162e4f6edc98ac83df1878f72e32f0bc86c41fe879d2acab796ad7d5b0473",
    "judge_run": "342698c0c9895e266e5046673741821e06743e7476109aa2bc436c237599a6bd",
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
