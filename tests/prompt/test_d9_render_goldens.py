"""D9 参数改名必须保留所有提示词任务的渲染字节。"""

import hashlib

from pokemon_agent.prompt import PromptGateway

from .distillation_examples import examples as distillation_examples
from .judge_layout_examples import params as judge_examples
from .layout_examples import examples as planning_examples

SNAPSHOTS = {
    "run_plan": "23911df104ef7383c21f6ad6a36b09278a74ac6dc9892939eaa7ab01d642ca1f",
    "decompose": "bf9f27d8e0b99b711522c9ff0babdcbc7269b4c3febab548bcb97849824b3ede",
    "decide_action": "a4a8bd944bb126084be80e4ecbcc0bbebc54fa369d0231643ef30c930a50fded",
    "judge_task": "ddd323ad1c552619f6d1d1750cf12220441aa5552a681034e09ccc999bc72999",
    "judge_episode": "3dbefd9508989ad836362b624c6282320674016228612f0f62c0a2644ecd928f",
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
