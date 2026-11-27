"""判定三层的离线原料和固定 v8 的临时注册表。"""

from pokemon_agent.direct.judge_prompt_params import judge_prompt_params
from pokemon_agent.prompt import JudgeParams
from pokemon_agent.schemas.harness import FromHarnessToBrainToolJudgeReq
from pokemon_agent.schemas.harness.communication import RetrievedNote
from pokemon_agent.world import RamReadout
from tests._doubles.prompt_examples.layout_examples import (
    details_data,
    examples,
    observation_data,
    task_data,
)


def reading(sequence: int) -> RamReadout:
    """完整的单帧 RAM 读数。"""
    return RamReadout(
        in_battle=False,
        evaluation=None,
        covered=True,
        text_source="decode",
        menu={"current_item": 0, "max_item": 0, "top_x": 0},
        money=100 + sequence,
        bag=[],
        party=[{"species": 1, "level": 7, "hp": 25, "max_hp": 25, "status": "ok"}],
        decoded={"dialog_text": "", "options": [], "cursor": ""},
    )


def _empty_note(memory_id: str) -> RetrievedNote:
    """旧树节点删除后，折叠背景等价于空索引（`scope` 为空时按 `text` 原样渲染）。"""
    return RetrievedNote(
        id=memory_id, scope=None, title="", description="", text="（无相关记忆）", memory=None
    )


def requests() -> dict[str, FromHarnessToBrainToolJudgeReq]:
    """真实请求契约造三层素材，不调用模型、模拟器或检索服务。"""
    plans = examples()
    choose = plans["decide_action"].model_dump(mode="json")
    episode = plans["decompose"].model_dump(mode="json")
    run = plans["run_plan"].model_dump(mode="json")
    base = {"goal": choose["goals"][-1], "knowledge": choose["knowledge"]}
    data = {
        "task": dict(
            base,
            act_memories=choose["memories"],
            task_background=[_empty_note("past-task")],
        ),
        "episode": dict(
            base,
            task_memories=[task_data()],
            task_table=episode["task_table"],
            episode_background=[_empty_note("past-episode")],
            observation=observation_data(),
        ),
        "run": dict(
            base,
            episode_memories=details_data(),
            goal_table=run["plan"],
            run_background=[_empty_note("past")],
            observation=observation_data(),
        ),
    }
    return {name: _request(name, values) for name, values in data.items()}


def _request(name: str, data: dict) -> FromHarnessToBrainToolJudgeReq:
    """三层请求均显式携带 RAM 字段；只有 run 层有当前读数。"""
    data["layer"] = name
    data["ram"] = None
    if "criteria" in data["goal"]:
        data["goal"]["success_criteria"] = data["goal"].pop("criteria")
    if name == "task":
        data["act_memories"] = [
            {
                **entry,
                "task_goal_id": entry.get("task_goal_id", "task-goal"),
                "observations": [],
                "outcome": None,
                "before_frame": entry.get("before_frame"),
                "after_frame": entry.get("after_frame"),
            }
            for entry in data["act_memories"]
        ]
    if name == "episode":
        data["task_memories"] = [
            {
                **entry,
                "task_goal_id": entry.get("task_goal_id", "task-goal"),
                "reason": entry.get("reason", ""),
                "summary_source": entry.get("summary_source", "llm"),
            }
            for entry in data["task_memories"]
        ]
    if name == "run":
        data["episode_memories"] = [
            {
                **entry,
                "run_goal": entry.get("run_goal", ""),
                "episode_goal_id": entry.get("episode_goal_id", "episode-goal"),
                "acts_used": entry.get("acts_used", 0),
                "termination": entry.get("termination", ""),
                "reason": entry.get("reason", ""),
                "summary_source": entry.get("summary_source", "llm"),
            }
            for entry in data["episode_memories"]
        ]
    if name == "run":
        data["ram"] = reading(1).model_dump(mode="json")
    return FromHarnessToBrainToolJudgeReq.model_validate(data)


def judge_params_for(layer: str, request: FromHarnessToBrainToolJudgeReq) -> JudgeParams:
    """层由信封带到（CP3 起必填）；转换走 tool 边界那一份，测试里不另写一遍。"""
    assert request.layer == layer, "用例层名与请求的 layer 不一致"
    return judge_prompt_params(request)


def params() -> dict[str, JudgeParams]:
    """三层各一份 layer 明确的判定参数。"""
    return {name: judge_params_for(name, request) for name, request in requests().items()}
