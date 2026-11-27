"""D9 参数改名必须保留所有提示词任务的渲染字节。"""

import hashlib

from _harness_fixtures.app_config import DEFAULT_PROMPT_REGISTRY

from pokemon_agent.prompt import PromptGateway
from tests._doubles.prompt_examples.distillation_examples import examples as distillation_examples
from tests._doubles.prompt_examples.judge_layout_examples import params as judge_examples
from tests._doubles.prompt_examples.layout_examples import examples as planning_examples

SNAPSHOTS = {
    "run_plan": "2fc5d24eb3cdd8403bf1865e26cce0a90aada3becb4b6465e9adaa57b2622446",
    "decompose": "9c472f94078945afc172c88ccffc120bf94d81f2f454b57d9a21780ce54e63d0",
    "decide_action": "0482e4d593541b2d2a190f2503764501ea65168a39925b529369417dcadf507a",
    "judge_task": "0d83b5c6c3a7072935516814780caf0c3f13ab703b9aae4eb630703ec0c53c76",
    "judge_episode": "6d8b9a707bbfbd188e8c0d55a0e4a77cb751c44b7b5947c61804dfeb3345803f",
    "judge_run": "a81a6a6c039b0af0532fa9342de5433b2ced6a5b2fc16606d824715b24431cf2",
    # summarize_task v12 / summarize v10 / summarize_run v8：与同层判定共用规则与材料。
    "summarize_task": "f8f563b2dcc8bfc51d19ca395397e9987f9ad9ed6cf8d648d5001e6d795d2c0e",
    "summarize": "73414eb9438977d05ff9f3973418f2c8dbf933df1b7b6314ce715659d401c178",
    "summarize_run": "fcfb0cf161676948b90c2ab6e002dec7f4897db8131c7118a65a61aa74485d00",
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
