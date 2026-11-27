"""活动摘要版本会呈现任务终局与失败动作判据。"""

from __future__ import annotations

import pytest
from _harness_fixtures.app_config import DEFAULT_PROMPT_REGISTRY

from pokemon_agent.prompt import PromptGateway
from tests._doubles.prompt_examples.distillation_examples import examples

VERSIONS = {"summarize_task": "v12", "summarize": "v10"}

OUTCOME_LINE = "终止类别：goal_done"
REASON_LINE = "判定依据：完整判定依据。"

SENTENCE = {
    "summarize_task": (
        "判每一键之前，先读本次 task 的终局：“最近判定”里的终止类别与判定依据，以及 goal。"
        "一个键即使让快照发生了变化，只要它把执行带进了随后被整段序列证明是死路的分支"
        "（进入之后不得不退出的界面，或选错对象、此后的键都在补救），就判为负样本，"
        "并写进 failure_points；critical_decisions 不得把这类键写成正确的决策。"
        "终止类别是 goal_done 时，也只有真正促成目标达成的键才算正样本。"
    ),
    "summarize": (
        "task 总结里已列为失败点或教训的动作，不得在这里写成“方向正确”或可复用做法；"
        "即使该动作让画面发生了变化，只要被 task 总结证明把执行带进了死路，同样属于教训。"
    ),
}


def _active_material(task: str):
    return examples()[task]


@pytest.mark.parametrize("task", sorted(VERSIONS))
def test_active_render_includes_outcome_and_rule(task: str) -> None:
    material = _active_material(task)
    text = PromptGateway(DEFAULT_PROMPT_REGISTRY).render(task, material).text

    assert OUTCOME_LINE in text, task
    assert REASON_LINE in text, task
    assert SENTENCE[task] in text, task
