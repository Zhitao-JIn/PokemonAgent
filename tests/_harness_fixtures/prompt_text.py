"""通过公共网关读取素材，测试不依赖 world/memory 的旧排版方法。"""

import json

from pydantic import BaseModel

from _harness_fixtures.memory import memory_node
from pokemon_agent.direct.judge_prompt_params import memory_tree_records
from pokemon_agent.prompt import JudgeParams, PromptGateway, SummarizeTaskParams
from pokemon_agent.schemas.memory import (
    ActMemory,
    EpisodeMemory,
    MemoryTreeNode,
    RunMemory,
    TaskMemory,
)


def index_text(item: MemoryTreeNode | TaskMemory | EpisodeMemory | RunMemory) -> str:
    """通过活动共享片段渲染一条折叠索引行；裸记忆先包成折叠树节点。"""
    node = item if isinstance(item, MemoryTreeNode) else memory_node(item)
    gateway = PromptGateway(None)
    fragment = gateway._units["memory_tree"]
    params = fragment.params_type(nodes=memory_tree_records([node]))
    return gateway._compose("memory_tree", params)


def record_text(memory: ActMemory | TaskMemory | EpisodeMemory) -> str:
    """直接取活动 memory_records 的 plain 正文，不依赖任务的编号与标题。"""
    gateway = PromptGateway(None)
    fragment = gateway._units["memory_records"]
    params = fragment.params_type.model_validate(
        {"mode": "plain", "entries": [memory.model_dump(mode="json")], "serialized": True}
    )
    return json.loads(gateway._compose("memory_records", params))[0]


def observation_text(observation: BaseModel) -> str:
    """经判定任务取完整当前观测文本。"""
    params = JudgeParams.model_validate(
        {
            "layer": "task",
            "goal": {"goal": "g", "success_criteria": "c"},
            "observation": observation.model_dump(mode="json"),
        }
    )
    return (
        PromptGateway(None)
        .render_history("judge_success", params)[-1]
        .removeprefix("## 当前画面\n")
    )


def sequence_text(entries: list[ActMemory]) -> list[str]:
    """经task蒸馏取相邻快照去重后的素材列表。"""
    params = SummarizeTaskParams.model_validate(
        {
            "goal": {"goal": "g", "success_criteria": ""},
            "task_id": "t",
            "entries": [entry.model_dump(mode="json") for entry in entries],
            "verdicts": [],
            "knowledge": "",
            "task_background": [],
            "termination": "",
            "success": False,
            "steps_used": len(entries),
            "max_steps": max(1, len(entries)),
        }
    )
    return [
        block.split("\n", 1)[1]
        for block in PromptGateway(None).render_history("summarize_task", params)
    ]
