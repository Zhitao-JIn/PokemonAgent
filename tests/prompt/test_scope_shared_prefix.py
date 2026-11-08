"""同层判定与总结共享规则和材料：历史之前逐字节相同，差异只在角色块之后。"""

import json
from pathlib import Path

import pytest
from pydantic import BaseModel

from pokemon_agent.prompt import (
    JudgeParams,
    PromptGateway,
    SummarizeParams,
    SummarizeRunParams,
    SummarizeTaskParams,
)

from .layout_examples import (
    details_data,
    episode_index_data,
    examples,
    observation_data,
    plan_data,
    run_index_data,
    task_data,
    task_index_data,
)

REGISTRY = Path(__file__).resolve().parents[2] / "pokemon_agent/prompt/registry.json"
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
            "before_frame": "FRAME_FIRST",
            "after_frame": "FRAME_LAST",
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


def _gateway(tmp_path: Path, **active: str) -> PromptGateway:
    """按指定的活动版本造一个注册表（其余项照活动注册表）。"""
    data = json.loads(REGISTRY.read_text(encoding="utf-8"))
    for name, version in active.items():
        data["tasks"][name] = {"active": version}
    path = tmp_path / f"registry_{'_'.join(sorted(active.values()))}.json"
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return PromptGateway(path)


@pytest.mark.parametrize("layer", sorted(SUMMARIES))
def test_same_layer_judge_and_summary_share_bytes_through_history(layer: str) -> None:
    gateway = PromptGateway(None)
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
    gateway = PromptGateway(None)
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
    gateway = PromptGateway(None)
    full = gateway.render("judge_success", _judge(layer)).text
    empty = gateway.render(
        "judge_success", JudgeParams.model_validate({"layer": layer, "goal": dict(GOAL)})
    ).text

    assert _rules(full) == _rules(empty)
    assert ("#### task 意外打断" in full) is interrupt
    assert ("#### 最近 RAM 观测怎么读" in full) is ram
    assert ("#### 最近 RAM 观测怎么读" in empty) is ram
    assert "最近 RAM 观测（实际记录" not in empty


@pytest.mark.parametrize("task", ["decompose", "run_plan", "decide_action"])
def test_plan_tasks_render_identically_under_layout_v4_and_v5(tmp_path: Path, task: str) -> None:
    params = examples()[task]
    old = _gateway(tmp_path, prompt_layout="v4").render(task, params).text
    new = PromptGateway(None).render(task, params).text

    assert old == new
    assert "## 本次任务\n" not in new


def test_the_shared_history_block_carries_every_layer_record_type() -> None:
    """本层历史只按层取记录：task 是逐键、episode 是 task、run 是局。"""
    gateway = PromptGateway(None)
    text = gateway.render("judge_success", _judge("run")).text
    history = text.split("\n## 本层历史\n", 1)[1].split("\n## 本次任务\n", 1)[0]

    assert "记录类型：本次执行摘要与结算。" in history and "## 局 " in history
    assert "记录类型：原始操作记录。" not in history


def test_knowledge_block_stays_before_the_goal_and_history() -> None:
    gateway = PromptGateway(None)
    text = gateway.render("judge_success", _judge("task")).text

    assert text.index("\n## 检索知识\n") < text.index("\n## 目标\n") < text.index("\n## 本层历史\n")
    assert KNOWLEDGE in text
