"""D9 参数改名必须保留所有提示词任务的渲染字节。"""

import hashlib

from pokemon_agent.prompt import PromptGateway

from .distillation_examples import examples as distillation_examples
from .judge_layout_examples import params as judge_examples
from .layout_examples import examples as planning_examples

SNAPSHOTS = {
    "run_plan": "e3ea61ba49e82ff2a3f1529102d7c7372ed6a0016f6194d72140e31496a02b00",
    "decompose": "7a385e99c2c4a6feb1ec815b3cc370a98fb0c0e7e80a39598cb6a9027f21b9c2",
    "decide_action": "4d1713f6bfd0b95697e3bfde82880330e7e093f009948c76c78266b02f9b0dab",
    "judge_task": "578cdc67cd698ad26933463e3f9b31ce1f3137f18688fe693abebf54df8ce22d",
    "judge_episode": "e720b999e9db27f96e1d69df19ed52eb0080e08d4b251b7bbef2bff89d2010d2",
    "judge_run": "49162f6b85d0df933167d2bbc6ae4ec5c37f4e6aed004795efe81e331300db91",
    "summarize_task": "2daae9ee9dd61201300d1ddd816b93b16efa8281cceb81149d7722b6de075bc8",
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
