"""同层判定与总结共享规则和材料：历史之前逐字节相同，差异只在角色块之后。"""

import pytest
from _harness_fixtures.app_config import DEFAULT_PROMPT_REGISTRY
from pydantic import BaseModel

from pokemon_agent.prompt import (
    JudgeParams,
    PromptGateway,
    SummarizeParams,
    SummarizeRunParams,
    SummarizeTaskParams,
)
from tests._doubles.prompt_examples.layout_examples import (
    details_data,
    episode_index_data,
    observation_data,
    plan_data,
    run_index_data,
    task_data,
    task_index_data,
)

GOAL = {"goal": "读取招牌", "success_criteria": "取得招牌文字"}
KNOWLEDGE = "知识甲全文。\n知识乙末句。"
SUMMARIES = {"task": "summarize_task", "episode": "summarize", "run": "summarize_run"}


def _acts() -> list[dict[str, object]]:
    """逐键记录：两帧相同也算一条，动作结果与代表帧齐全。"""
    return [
        {
            "episode_id": "e",
            "task_id": "t",
            "step": 1,
            "before": observation_data(),
            "after": observation_data(),
            "action": "a",
            "observations": [],
            "outcome": None,
            "result": "动作完整结果",
        }
    ]


def _raw(layer: str) -> dict[str, object]:
    """三层各自的实际素材；judge 与 summarize 拿同一份。"""
    common: dict[str, object] = {"goal": dict(GOAL), "knowledge": KNOWLEDGE}
    if layer == "task":
        return {**common, "act_memories": _acts(), "task_background": task_index_data()}
    if layer == "episode":
        return {
            **common,
            "task_memories": [task_data()],
            "episode_background": episode_index_data(),
            "observation": observation_data(),
        }
    return {
        **common,
        "episode_memories": details_data(),
        "run_background": run_index_data(),
        "observation": observation_data(),
    }


def _judge(layer: str) -> JudgeParams:
    """层由调用方给定，不从素材推断。"""
    return JudgeParams.model_validate({**_raw(layer), "layer": layer})


def _summary(layer: str) -> BaseModel:
    """同层总结：素材与判定同源，目标换成含判据的定义。"""
    raw = _raw(layer)
    if layer == "task":
        return SummarizeTaskParams.model_validate(
            {
                "goal": dict(GOAL),
                "task_id": "t",
                "entries": raw["act_memories"],
                "knowledge": KNOWLEDGE,
                "task_background": raw["task_background"],
                "termination": "goal_done",
                "success": True,
                "judge_reason": "完整判定依据。",
                "steps_used": 1,
                "max_steps": 3,
            }
        )
    if layer == "episode":
        return SummarizeParams.model_validate(
            {
                "goal": dict(GOAL),
                "entries": raw["task_memories"],
                "knowledge": KNOWLEDGE,
                "episode_background": raw["episode_background"],
                "termination": "goal_done",
                "success": True,
                "judge_reason": "完整判定依据。",
                "steps": 1,
                "max_steps": 3,
            }
        )
    return SummarizeRunParams.model_validate(
        {
            "run_goal": dict(GOAL),
            "goals": plan_data(),
            "episode_memories": raw["episode_memories"],
            "knowledge": KNOWLEDGE,
            "run_background": raw["run_background"],
            "termination": "budget_exhausted",
            "judge_reason": "完整判定依据。",
            "episodes": 1,
            "succeeded": 1,
            "acts_used": 2,
            "max_episodes": 3,
        }
    )


def _prefix(text: str) -> str:
    """从开头到「本次任务」块之前。"""
    return text.split("\n## 本次任务\n", 1)[0]


def _rules(text: str) -> str:
    """规则块：布局插在规则之后的「本次输入」之前。"""
    return text.split("\n## 本次输入\n", 1)[0]


@pytest.mark.parametrize("layer", sorted(SUMMARIES))
def test_same_layer_judge_and_summary_share_bytes_through_history(layer: str) -> None:
    gateway = PromptGateway(DEFAULT_PROMPT_REGISTRY)
    judge = gateway.render("judge_success", _judge(layer)).text
    summary = gateway.render(SUMMARIES[layer], _summary(layer)).text

    assert _prefix(judge) == _prefix(summary)
    history = judge.index("\n## 本层历史\n")
    role = judge.index("\n## 本次任务\n")
    assert history < role
    assert not any(
        title in judge[history:role]
        for title in ("## 地图交互事实", "## 状态与反馈", "## 当前现场", "## 预算与进度")
    )
    assert "\n## 本次任务\n\n本次任务：判定" in judge
    assert "\n## 本次任务\n\n本次任务：总结" in summary


@pytest.mark.parametrize("layer", sorted(SUMMARIES))
def test_scope_rules_render_the_same_bytes_for_the_same_layer(layer: str) -> None:
    gateway = PromptGateway(DEFAULT_PROMPT_REGISTRY)
    params = gateway._units["scope_rules"].params_type.model_validate({"layer": layer})

    first = gateway._compose("scope_rules", params)
    second = gateway._compose("scope_rules", params)

    assert first == second
    assert first.count("## 判定任务") == 1 and first.count("## 总结任务") == 1


@pytest.mark.parametrize(
    ("layer", "interrupt", "ram"),
    [("task", True, False), ("episode", False, False), ("run", False, True)],
)
def test_the_rule_sections_follow_the_layer_not_the_material(
    layer: str, interrupt: bool, ram: bool
) -> None:
    gateway = PromptGateway(DEFAULT_PROMPT_REGISTRY)
    full = gateway.render("judge_success", _judge(layer)).text
    empty = gateway.render(
        "judge_success", JudgeParams.model_validate({"layer": layer, "goal": dict(GOAL)})
    ).text

    assert _rules(full) == _rules(empty)
    assert ("#### task 意外打断" in full) is interrupt
    ram_rule = (
        "#### 当前 RAM 读数怎么读\n"
        "这是当前时刻的一份 RAM 读数，不含历史；它不保证覆盖相关存储范围。\n"
        "读数只反映当前状态，不能证明早先发生过或没发生过某个变化。\n"
        "只有存储范围与摘要所述对象对应时，读数才可支持或反驳摘要；不同存储范围不能互相替代。\n"
        "不要求摘要中的所有结果都由当前读数再次证明。"
    )
    assert (ram_rule in full) is ram
    assert (ram_rule in empty) is ram
    assert "\n### 当前 RAM 读数\n\n" not in empty


def test_the_shared_history_block_carries_every_layer_record_type() -> None:
    """本层历史只按层取记录：task 是逐键、episode 是 task、run 是局。"""
    gateway = PromptGateway(DEFAULT_PROMPT_REGISTRY)
    text = gateway.render("judge_success", _judge("run")).text
    history = text.split("\n## 本层历史\n", 1)[1].split("\n## 本次任务\n", 1)[0]

    assert "记录类型：本次执行摘要与结算。" in history and "## 局 " in history
    assert "记录类型：原始操作记录。" not in history


def test_knowledge_block_stays_before_the_goal_and_history() -> None:
    gateway = PromptGateway(DEFAULT_PROMPT_REGISTRY)
    text = gateway.render("judge_success", _judge("task")).text

    assert text.index("\n## 检索知识\n") < text.index("\n## 目标\n") < text.index("\n## 本层历史\n")
    assert KNOWLEDGE in text
