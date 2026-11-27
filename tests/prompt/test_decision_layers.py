"""动作接口前置、历史只追加及证据保留。"""

import json

from _harness_fixtures.app_config import DEFAULT_PROMPT_REGISTRY

from pokemon_agent.prompt import PromptGateway
from tests._doubles.prompt_examples.layout_examples import examples


def test_decision_keeps_rules_generic_and_puts_knowledge_and_interface_before_history() -> None:
    params = examples()["decide_action"]

    text = PromptGateway(DEFAULT_PROMPT_REGISTRY).render("decide_action", params).text

    headings = [line for line in text.splitlines() if line.startswith("## ")]
    assert headings == [
        "## 规则",
        "## 本次输入",
        "## 检索知识",
        "## 目标",
        "## 背景索引",
        "## 当前操作接口",
        "## 本层历史",
        "## 当前现场",
        "## 预算与进度",
    ]
    prefix = text.split("## 本次输入", 1)[0]
    assert "当前帧只读 RAM" not in text
    assert "方向键、a、b 在所有场合都可用" not in text
    assert "既未推进状态、也未增加信息" in prefix
    assert "不必从已有候选中强选" in prefix
    assert "向上走一格" not in prefix and "地图字段读法" not in prefix
    assert "y=-2 #.....#.GG" not in text
    assert "## 目标" not in prefix


def test_latest_result_stays_in_history_without_duplication_or_material_mutation() -> None:
    params = examples()["decide_action"]
    earlier = type(params.memories[0]).Outcome(
        content=[{"type": "text", "text": '{"code":"exit_required","target_cell":"D"}'}]
    )
    latest = type(params.memories[0]).Outcome(
        content=[
            {
                "type": "text",
                "text": json.dumps(
                    {"code": "target_required", "data": {"visible_exits": [{"to_map": 7}]}}
                ),
            }
        ]
    )
    record = params.memories[0]
    params.memories = [
        record.model_copy(update={"step": 1, "outcome": earlier}),
        record.model_copy(update={"step": 2, "outcome": latest}),
    ]
    params.last_outcome = latest
    before = params.model_dump(mode="json")

    text = PromptGateway(DEFAULT_PROMPT_REGISTRY).render("decide_action", params).text

    assert text.count('"visible_exits"') == 1
    history = text.split("## 本层历史\n", 1)[1].split("## 当前现场\n", 1)[0]
    assert '"exit_required"' in history and '"target_cell"' in history
    assert '"visible_exits"' in history
    assert "本次工具结果见" not in text
    assert "## 上一个 MCP 工具结果" not in text
    assert text.index("## 当前操作接口") < text.index("## 本层历史")
    assert params.model_dump(mode="json") == before


def test_a_distinct_last_result_does_not_remove_the_history_result() -> None:
    params = examples()["decide_action"]
    params.memories[0].outcome = type(params.memories[0]).Outcome(
        content=[{"type": "text", "text": "EARLIER_EVIDENCE"}]
    )
    params.last_outcome = type(params.memories[0]).Outcome(
        content=[{"type": "text", "text": "LATEST_EVIDENCE"}]
    )

    text = PromptGateway(DEFAULT_PROMPT_REGISTRY).render("decide_action", params).text

    assert text.count("EARLIER_EVIDENCE") == text.count("LATEST_EVIDENCE") == 1
    assert "本次工具结果见" not in text


def test_adding_a_step_preserves_the_entire_previous_history_prefix() -> None:
    params = examples()["decide_action"]
    record = params.memories[0]
    first_result = type(record).Outcome(content=[{"type": "text", "text": "FIRST_RESULT"}])
    second_result = type(record).Outcome(content=[{"type": "text", "text": "SECOND_RESULT"}])
    first = record.model_copy(update={"step": 1, "outcome": first_result})
    second = record.model_copy(update={"step": 2, "before": first.after, "outcome": second_result})
    earlier = params.model_copy(update={"memories": [first], "last_outcome": first_result})
    later = params.model_copy(update={"memories": [first, second], "last_outcome": second_result})
    gateway = PromptGateway(DEFAULT_PROMPT_REGISTRY)

    first_text = gateway.render("decide_action", earlier).text
    second_text = gateway.render("decide_action", later).text

    assert second_text.startswith(first_text.split("\n## 当前现场\n", 1)[0])
    assert second_text.count("FIRST_RESULT") == second_text.count("SECOND_RESULT") == 1


def test_changing_the_goal_preserves_the_knowledge_prefix() -> None:
    params = examples()["decide_action"]
    changed = params.model_copy(deep=True)
    changed.goals = [goal.model_copy(update={"goal": "另一个目标"}) for goal in params.goals]
    gateway = PromptGateway(DEFAULT_PROMPT_REGISTRY)

    first_text = gateway.render("decide_action", params).text
    second_text = gateway.render("decide_action", changed).text

    prefix = first_text.split("\n## 目标\n", 1)[0]
    assert "知识甲全文" in prefix
    assert second_text.startswith(prefix)
