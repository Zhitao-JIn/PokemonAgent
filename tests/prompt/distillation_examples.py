"""三层蒸馏的离线全文原料与旧版本注册表。"""

from pokemon_agent.prompt import (
    SummarizeParams,
    SummarizeRunParams,
    SummarizeTaskParams,
)

from .layout_examples import (
    details_data,
    episode_index_data,
    observation_data,
    plan_data,
    run_index_data,
    task_data,
    task_index_data,
)

Material = SummarizeTaskParams | SummarizeParams | SummarizeRunParams
NEW_VERSIONS = {"summarize_task": "v12", "summarize": "v10", "summarize_run": "v8"}
GOAL = {"goal": "读取招牌", "success_criteria": "取得招牌文字"}
KNOWLEDGE = "知识甲全文。\n知识乙末句。"


def task_example() -> SummarizeTaskParams:
    """相邻动作共享一帧，先后顺序与完整对话均可核对。"""
    before = observation_data()
    after = {**before, "step": 3, "facts": {"overlay": "dialog", "dialog_text": "完整对话末句。"}}
    entries = [
        {
            "episode_id": "e",
            "task_id": "t",
            "step": 0,
            "before": before,
            "after": after,
            "action": "a",
            "observations": [],
            "outcome": None,
            "before_frame": "A",
            "after_frame": "B",
        },
        {
            "episode_id": "e",
            "task_id": "t",
            "step": 1,
            "before": after,
            "after": before,
            "action": "b",
            "observations": [],
            "outcome": None,
            "before_frame": "B",
            "after_frame": "C",
        },
    ]
    return SummarizeTaskParams.model_validate(
        {
            "goal": dict(GOAL),
            "task_id": "t",
            "entries": entries,
            "knowledge": KNOWLEDGE,
            "task_background": task_index_data(),
            "termination": "goal_done",
            "success": True,
            "judge_reason": "完整判定依据。",
            "steps_used": 2,
            "max_steps": 5,
        }
    )


def episode_example() -> SummarizeParams:
    """两条 task 的首末图有重复边界，摘要及经验全文必须保留。"""
    first = {**task_data(), "first_frame": "A", "last_frame": "B"}
    second = {
        **first,
        "task_id": "t2",
        "total_acts": 4,
        "summary": "第二任务首句。\n第二任务全文末句。",
        "first_frame": "B",
        "last_frame": "C",
        "reason": "任务决定性依据全文。",
        "reusable_patterns": ["任务完整经验"],
        "failure_points": ["任务完整教训"],
    }
    return SummarizeParams.model_validate(
        {
            "goal": dict(GOAL),
            "entries": [first, second],
            "knowledge": KNOWLEDGE,
            "episode_background": episode_index_data(),
            "termination": "goal_done",
            "success": True,
            "judge_reason": "完整判定依据。",
            "steps": 2,
            "max_steps": 4,
        }
    )


def run_example() -> SummarizeRunParams:
    """机器成功与人审最终推翻同时出现，不能丢失两者的差异。"""
    first = {**details_data()[0], "termination": "goal_done", "first_frame": "A", "last_frame": "B"}
    second = {
        **first,
        "episode_id": "e2",
        "summary": "第二局首句。\n第二局全文末句。",
        "first_frame": "B",
        "last_frame": "C",
        "reason": "局决定性依据全文。",
        "reusable_patterns": ["局完整经验"],
        "failure_points": ["局完整教训"],
    }
    goals = plan_data()
    goals[0].update(status="failed", note="人审推翻的完整理由。", overturned=True)
    return SummarizeRunParams.model_validate(
        {
            "run_goal": dict(GOAL),
            "goals": goals,
            "knowledge": KNOWLEDGE,
            "run_background": run_index_data(),
            "episode_memories": [first, second],
            "termination": "budget_exhausted",
            "judge_reason": "完整判定依据。",
            "episodes": 2,
            "succeeded": 1,
            "acts_used": 7,
            "max_episodes": 3,
        }
    )


def examples() -> dict[str, Material]:
    """通过公开任务 Params 构造可独立渲染的三个样例。"""
    return {
        "summarize_task": task_example(),
        "summarize": episode_example(),
        "summarize_run": run_example(),
    }
