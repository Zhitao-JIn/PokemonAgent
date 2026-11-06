"""判定请求与记忆树在 tool 边界转成 prompt 自有的文字契约。"""

from collections.abc import Sequence

from pokemon_agent.prompt import JudgeParams, RamObservationRecord, TreeNodeRecord
from pokemon_agent.schemas.harness import FromHarnessToBrainToolJudgeReq
from pokemon_agent.schemas.memory import MemoryTreeNode


def memory_tree_records(nodes: Sequence[MemoryTreeNode]) -> list[TreeNodeRecord]:
    """Recursively flatten storage envelopes into the prompt's tree dialect."""
    records: list[TreeNodeRecord] = []
    for node in nodes:
        row = node.row
        records.append(
            TreeNodeRecord(
                kind=row.kind,
                id=getattr(row, f"{row.kind}_id"),
                goal=row.goal,
                child_count=row.child_count,
                has_detail=row.has_detail,
                index=row.index.model_dump(mode="json"),
                stamp=row.stamp.model_dump(mode="json"),
                body=node.body.model_dump(mode="json") if node.body is not None else None,
                children=memory_tree_records(node.children),
            )
        )
    return records


def judge_prompt_params(request: FromHarnessToBrainToolJudgeReq) -> JudgeParams:
    """保留原判定素材，RAM 只序列化一次；空表不虚构任何观测。"""
    data = request.model_dump(mode="json")
    data["layer"] = request.layer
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
