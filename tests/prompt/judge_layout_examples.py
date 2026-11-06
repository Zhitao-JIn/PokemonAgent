"""判定三层的离线原料和固定 v8 的临时注册表。"""

from _harness_fixtures.memory import memory_node

from pokemon_agent.direct.judge_prompt_params import memory_tree_records
from pokemon_agent.prompt import JudgeParams, RamObservationRecord
from pokemon_agent.schemas.harness import FromHarnessToBrainToolJudgeReq
from pokemon_agent.schemas.harness.domain.ram_observation import RamObservation
from pokemon_agent.schemas.memory import EpisodeMemory, RunMemory, TaskMemory
from tests.prompt.layout_examples import (
    details_data,
    examples,
    observation_data,
    task_data,
)


def reading(sequence: int) -> RamObservation:
    """完整读数及每条独立来源标识。"""
    return RamObservation(
        event_id=f"ram-event-{sequence}",
        source="run.sense",
        episode_id="e",
        task_id="t",
        step=sequence,
        observed_at=100.0 + sequence,
        sequence=sequence,
        ram={
            "in_battle": False,
            "evaluation": None,
            "covered": True,
            "text_source": "decode",
            "menu": {"current_item": 0, "max_item": 0, "top_x": 0},
            "money": 100 + sequence,
            "bag": [],
            "party": [{"species": 1, "level": 7, "hp": 25, "max_hp": 25, "status": "ok"}],
            "decoded": {"dialog_text": "", "options": [], "cursor": ""},
        },
    )


def _task_memory() -> TaskMemory:
    return TaskMemory(
        run_id="r",
        episode_id="e",
        task_id="past-task",
        goal="读取招牌",
        termination="",
        steps_used=1,
        total_acts=1,
        summary="背景首句。",
        quality_score=0.5,
        quality_rationale="核验",
        facts=[],
        pointers=[],
        index={"headline": "", "keys": [], "evidence": []},
    )


def _episode_memory() -> EpisodeMemory:
    return EpisodeMemory(
        run_id="r",
        episode_id="past-episode",
        goal="读取招牌",
        steps=1,
        summary="背景首句。",
        quality_score=0.5,
        quality_rationale="核验",
        pointers=[],
        index={"headline": "", "keys": [], "evidence": []},
    )


def _run_memory() -> RunMemory:
    return RunMemory(
        run_id="past",
        run_goal="读取招牌",
        episodes=1,
        succeeded=1,
        summary="背景首句。",
        quality_score=0.5,
        quality_rationale="核验",
        pointers=[],
        index={"headline": "", "keys": [], "evidence": []},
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
            task_background=[memory_node(_task_memory())],
            allow_interrupt=True,
        ),
        "episode": dict(
            base,
            task_memories=[task_data()],
            task_table=episode["task_table"],
            episode_background=[memory_node(_episode_memory())],
            observation=observation_data(),
        ),
        "run": dict(
            base,
            episode_memories=details_data(),
            goal_table=run["plan"],
            run_background=[memory_node(_run_memory())],
            observation=observation_data(),
        ),
    }
    return {name: _request(name, values) for name, values in data.items()}


def _request(name: str, data: dict) -> FromHarnessToBrainToolJudgeReq:
    """两层规划保留全部四组字段；三层均显式填写 RAM 窗口。"""
    data["ram_observations"] = []
    if "criteria" in data["goal"]:
        data["goal"]["success_criteria"] = data["goal"].pop("criteria")
    if name == "task":
        data["act_memories"] = [
            {**entry, "observations": [], "outcome": None} for entry in data["act_memories"]
        ]
    if name != "task":
        data.update(
            latest_planning={
                "new_items": [
                    {
                        "goal": "读取完整结果",
                        "success_criteria": "取得完整原文",
                        "budget": {"limit": 2, "unit": "actions" if name == "episode" else "tasks"},
                    }
                ],
                "updates": [{"index": 0, "status": "pending", "note": "规划更新全文"}],
                "execution_order": ["existing:0", "new:0"],
                "why": "最新规划理由全文",
            },
            trigger="after_child",
            planning_round=2,
        )
    if name == "run":
        data["ram_observations"] = [reading(i).model_dump(mode="json") for i in range(1, 6)]
    return FromHarnessToBrainToolJudgeReq.model_validate(data)


def judge_params_for(layer: str, request: FromHarnessToBrainToolJudgeReq) -> JudgeParams:
    """信封还没有 layer（CP3 才接线）：这里按用例层名补上，其余转换与 tool 边界同源。"""
    data = request.model_dump(mode="json")
    data["layer"] = layer
    for name in ("task_background", "episode_background", "run_background"):
        data[name] = memory_tree_records(getattr(request, name))
    data["ram_observations"] = [
        RamObservationRecord(
            event_id=entry.event_id,
            source=entry.source,
            episode_id=entry.episode_id,
            task_id=entry.task_id,
            step=entry.step,
            observed_at=entry.observed_at,
            sequence=entry.sequence,
            ram_json=entry.ram.model_dump_json(),
        )
        for entry in request.ram_observations
    ]
    return JudgeParams.model_validate(data)


def params() -> dict[str, JudgeParams]:
    """三层各一份 layer 明确的判定参数。"""
    return {name: judge_params_for(name, request) for name, request in requests().items()}
