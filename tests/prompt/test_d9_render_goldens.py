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
    "summarize_task": "53f628850939d122eef8b856b12bb7c47e5e4ec8e97acc9be62b5b3cd0eb036d",
    "summarize": "09e549187ee5676828784e0e02916c6e6352755fd6671d306e47408e76007aab",
    "summarize_run": "034d82e8d1bdf9f76fd400f93e57c94725ab61790c329c67e4e0726cc9c542b4",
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
