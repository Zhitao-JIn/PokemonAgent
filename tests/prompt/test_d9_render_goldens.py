"""D9 参数改名必须保留所有提示词任务的渲染字节。"""

import hashlib

from _harness_fixtures.app_config import DEFAULT_PROMPT_REGISTRY

from pokemon_agent.prompt import PromptGateway

from .distillation_examples import examples as distillation_examples
from .judge_layout_examples import params as judge_examples
from .layout_examples import examples as planning_examples

SNAPSHOTS = {
    "run_plan": "23911df104ef7383c21f6ad6a36b09278a74ac6dc9892939eaa7ab01d642ca1f",
    "decompose": "f8ecc508f9fa592d574a2059c1b9eac9ba0cb0f125f78825337e5e827ddaa0ce",
    "decide_action": "f8d16b33a92c5168a658df451bc63da63cc0aa37d59b86638ec53fe052e64880",
    "judge_task": "6d7b25569bd46f9bdebe9d9ae54ad56b22b811f3858af65671dc31e585cb8d91",
    "judge_episode": "7e7e9c7f2c02d2b7af990f8c062e34a6b698f34612816e621403be4bbbbcfffa",
    "judge_run": "b4cd46a374fc84fae24caad13830f37b0be5a4ad5362e5724629a1c225aa1776",
    # summarize_task v12 / summarize v10 / summarize_run v8：与同层判定共用规则与材料。
    "summarize_task": "174fbc7f6666df1be2bdc40967a896dfdfb2cbfd16d64d917016633493d461df",
    "summarize": "01ad11482c3e0ab9c24611e30e6cef49e7f347c18a1d7b445fce0f7e0d0628bc",
    "summarize_run": "96ba691c9a1d3dc523745d7c48a27178dc39faf8d6dba683324fd2c1051dea6b",
}


def test_d9_parameter_renames_keep_rendered_prompt_snapshots() -> None:
    gateway = PromptGateway(DEFAULT_PROMPT_REGISTRY)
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
