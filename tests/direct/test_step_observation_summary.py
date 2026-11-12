"""摘要索引保留字段结构校验，不因内容表达方式拒收。"""

import json

import pytest
from _doubles.llm import ScriptedJudge, text_reply
from _harness_fixtures.app_config import DEFAULT_PROMPT_REGISTRY, call_policy

from pokemon_agent.brain import Brain
from pokemon_agent.direct.brain_tool import RunSummarizer, Summarizer, TaskSummarizer
from pokemon_agent.prompt import PromptGateway
from pokemon_agent.schemas.harness import (
    FromHarnessToBrainToolSummarizeReq,
    FromHarnessToBrainToolSummarizeRunReq,
    FromHarnessToBrainToolSummarizeTaskReq,
)
from tests.prompt.distillation_examples import examples


def _strict_data(layer: str) -> dict[str, object]:
    data = examples()[layer].model_dump(mode="json")
    goal = data.pop("goal", None) or data.pop("run_goal", None)
    if goal is not None:
        data["goal"] = goal["goal"]
        data["success_criteria"] = goal["success_criteria"]
    for name in ("task_background", "episode_background", "run_background"):
        if name in data:
            data[name] = []
    if layer == "summarize_task":
        for entry in data["entries"]:
            entry["observations"] = []
            entry["outcome"] = None
            entry["task_goal_id"] = "task-goal"
            entry["run_id"] = "r"
            entry["task_id"] = "t"
    elif layer == "summarize":
        for entry in data["entries"]:
            entry["facts"] = []
            entry["pointers"] = []
            entry["task_goal_id"] = "task-goal"
            entry["episode_goal_id"] = "episode-goal"
            entry["summary_source"] = "llm"
    else:
        for entry in data["episode_memories"]:
            entry["pointers"] = []
            entry["episode_goal_id"] = "episode-goal"
            entry["summary_source"] = "llm"
    return data


def reply(key: object, *, headline: object = "探索", evidence: object = "对话原文") -> str:
    return json.dumps(
        {
            "summary": "经过",
            "reason": "原因",
            "reusable_patterns": [],
            "critical_decisions": [],
            "failure_points": [],
            "quality_score": 0.5,
            "quality_rationale": "依据",
            "applicable_scenes": [],
            "tags": [],
            "markdown": "",
            "index": {
                "headline": headline,
                "keys": key if isinstance(key, list) else [key],
                "evidence": [evidence],
            },
        },
        ensure_ascii=False,
    )


def test_task_summary_renders_map_id_and_name_from_act_observation() -> None:
    data = _strict_data("summarize_task")
    data.update(run_id="r", episode_id="e", task_goal_id="entry", run_goal="总目标")
    data["termination"] = "goal_done"
    for entry in data["entries"]:
        entry["before_frame"] = entry["after_frame"] = None
        for side in ("before", "after"):
            entry[side]["place"] = {"map_id": 39, "x": 2, "y": 7}
            entry[side]["facts"]["map_id"] = 39
    request = FromHarnessToBrainToolSummarizeTaskReq.model_validate(data)
    provider = ScriptedJudge(text_reply(reply("探索")))
    tool = TaskSummarizer(
        Brain(summary_llm=provider),
        policy=call_policy(),
        prompt_gateway=PromptGateway(DEFAULT_PROMPT_REGISTRY),
    )

    tool.summarize_task(request)

    assert "39 BLUES_HOUSE" in provider.requests[0].prompt


@pytest.mark.parametrize("layer", ["summarize_task", "summarize", "summarize_run"])
def test_summary_accepts_semantically_reworded_keywords_for_each_layer(layer: str) -> None:
    data = _strict_data(layer)
    data.update(run_id="r", episode_id="e", task_goal_id="entry", run_goal="总目标")
    if layer == "summarize_task":
        for entry in data["entries"]:
            entry["task_goal_id"] = "task-goal"
            entry["run_id"] = "r"
            entry["task_id"] = "t"
            entry["before_frame"] = entry["after_frame"] = None
            entry["before"]["facts"]["screen"] = "上楼梯"
        data["termination"] = "goal_done"
        request = FromHarnessToBrainToolSummarizeTaskReq.model_validate(data)
        kind, accepted = TaskSummarizer, "爬上楼梯"
    elif layer == "summarize":
        for entry in data["entries"]:
            entry["first_frame"] = entry["last_frame"] = None
            entry["index"] = {"headline": "下层", "keys": ["任务目标"], "evidence": []}
        request = FromHarnessToBrainToolSummarizeReq.model_validate(data)
        kind, accepted = Summarizer, "任务目的"
    else:
        for entry in data["episode_memories"]:
            entry["first_frame"] = entry["last_frame"] = None
            entry["index"] = {
                "headline": "下层",
                "keys": ["离开房间"],
                "evidence": [],
            }
        request = FromHarnessToBrainToolSummarizeRunReq.model_validate(data)
        kind, accepted = RunSummarizer, "走出房间"
    provider = ScriptedJudge(text_reply(reply(accepted)))
    brain = Brain(summary_llm=provider)
    tool = kind(brain, policy=call_policy(), prompt_gateway=PromptGateway(DEFAULT_PROMPT_REGISTRY))

    result = getattr(tool, layer)(request)

    assert len(provider.requests) == len(result.calls) == 1
    assert result.summary.index.keys == [accepted]
    memory = getattr(
        result,
        {"summarize_task": "memory", "summarize": "episode_memory", "summarize_run": "run_memory"}[
            layer
        ],
    )
    if layer == "summarize_task":
        assert memory.summary_source == "llm"
        assert memory.pointers == [
            f"{request.entries[0].before.step}-{request.entries[-1].after.step}"
        ]
    elif layer == "summarize":
        assert memory.pointers == [item.task_id for item in request.entries]
    else:
        assert memory.pointers == [item.episode_id for item in request.episode_memories]
    assert ("facts" in type(memory).model_fields) == (layer == "summarize_task")


def test_non_string_index_key_uses_existing_retry() -> None:
    data = _strict_data("summarize_task")
    data.update(run_id="r", episode_id="e", task_goal_id="entry", termination="goal_done")
    for entry in data["entries"]:
        entry["task_goal_id"] = "task-goal"
        entry["run_id"] = "r"
        entry["task_id"] = "t"
        entry["before_frame"] = entry["after_frame"] = None
    request = FromHarnessToBrainToolSummarizeTaskReq.model_validate(data)
    provider = ScriptedJudge(text_reply(reply([42])), text_reply(reply("合法改写")))
    tool = TaskSummarizer(
        Brain(summary_llm=provider),
        policy=call_policy(),
        prompt_gateway=PromptGateway(DEFAULT_PROMPT_REGISTRY),
    )

    result = tool.summarize_task(request)

    assert len(result.calls) == 2
    assert result.calls[0].error_kind == "ParseFailure"
    assert result.summary.index.keys == ["合法改写"]


@pytest.mark.parametrize("bad", [{"headline": 42}, {"evidence": None}])
def test_non_string_index_fields_use_existing_retry(bad: dict[str, object]) -> None:
    data = _strict_data("summarize_task")
    data.update(run_id="r", episode_id="e", task_goal_id="entry", termination="goal_done")
    for entry in data["entries"]:
        entry["task_goal_id"] = "task-goal"
        entry["run_id"] = "r"
        entry["task_id"] = "t"
        entry["before_frame"] = entry["after_frame"] = None
        entry["before"]["facts"]["screen"] = "标牌"
    request = FromHarnessToBrainToolSummarizeTaskReq.model_validate(data)
    provider = ScriptedJudge(text_reply(reply("标牌", **bad)), text_reply(reply("标牌")))
    tool = TaskSummarizer(
        Brain(summary_llm=provider),
        policy=call_policy(),
        prompt_gateway=PromptGateway(DEFAULT_PROMPT_REGISTRY),
    )

    result = tool.summarize_task(request)

    assert len(result.calls) == 2
    assert result.calls[0].error_kind == "ParseFailure"


@pytest.mark.parametrize(
    "termination,headline,key,evidence",
    [
        ("goal_done", "失败后学到的新线索", "walk_to(x=5, y=3)", "任意新短语"),
        ("stalled", "成功地确认出口受阻", "重复尝试", "观察到状态变化"),
    ],
)
def test_index_content_is_not_rejected_by_semantic_rules(
    termination: str, headline: str, key: str, evidence: str
) -> None:
    data = _strict_data("summarize_task")
    data.update(run_id="r", episode_id="e", task_goal_id="entry", termination=termination)
    for entry in data["entries"]:
        entry["task_goal_id"] = "task-goal"
        entry["run_id"] = "r"
        entry["task_id"] = "t"
        entry["before_frame"] = entry["after_frame"] = None
        entry["before"]["facts"]["screen"] = "标牌"
    request = FromHarnessToBrainToolSummarizeTaskReq.model_validate(data)
    provider = ScriptedJudge(text_reply(reply(key, headline=headline, evidence=evidence)))
    tool = TaskSummarizer(
        Brain(summary_llm=provider),
        policy=call_policy(),
        prompt_gateway=PromptGateway(DEFAULT_PROMPT_REGISTRY),
    )

    result = tool.summarize_task(request)

    assert len(result.calls) == 1
    assert result.summary.index.headline == headline
    assert result.summary.index.keys == [key]
    assert result.summary.index.evidence == [evidence]


def test_missing_headline_defaults_without_retry() -> None:
    data = _strict_data("summarize_task")
    data.update(run_id="r", episode_id="e", task_goal_id="entry", termination="goal_done")
    for entry in data["entries"]:
        entry["task_goal_id"] = "task-goal"
        entry["run_id"] = "r"
        entry["task_id"] = "t"
        entry["before_frame"] = entry["after_frame"] = None
        entry["before"]["facts"]["screen"] = "探索依据"
    request = FromHarnessToBrainToolSummarizeTaskReq.model_validate(data)
    response = json.loads(reply("探索依据"))
    del response["index"]["headline"]
    provider = ScriptedJudge(text_reply(json.dumps(response, ensure_ascii=False)))
    result = TaskSummarizer(
        Brain(summary_llm=provider),
        policy=call_policy(),
        prompt_gateway=PromptGateway(DEFAULT_PROMPT_REGISTRY),
    ).summarize_task(request)

    assert len(result.calls) == 1
    assert result.summary.index.headline == ""
