"""判定请求与记忆树在 tool 边界转成 prompt 自有的文字契约。"""

from collections.abc import Sequence

from pokemon_agent.prompt import BackgroundNoteRecord, BackgroundRecord, JudgeParams, TreeNodeRecord
from pokemon_agent.schemas.harness import FromHarnessToBrainToolJudgeReq
from pokemon_agent.schemas.harness.communication import RetrievedNote
from pokemon_agent.schemas.memory import MemoryTreeNode


def memory_tree_records(nodes: Sequence[MemoryTreeNode | RetrievedNote]) -> list[BackgroundRecord]:
    """Recursively flatten storage envelopes into the prompt's tree dialect."""
    records: list[BackgroundRecord] = []
    for node in nodes:
        if isinstance(node, RetrievedNote):
            records.append(_note_record(node))
            continue
        row = node.row
        records.append(
            TreeNodeRecord(
                kind=row.kind,
                id=getattr(row, f"{row.kind}_id"),
                goal=row.goal,
                child_count=row.child_count,
                index=row.index.model_dump(mode="json"),
                stamp=row.stamp.model_dump(mode="json"),
                body=node.body.model_dump(mode="json") if node.body is not None else None,
                children=memory_tree_records(node.children),
            )
        )
    return records


def _note_record(note: RetrievedNote) -> BackgroundNoteRecord:
    return BackgroundNoteRecord.model_validate(
        {
            "id": note.id,
            "title": note.title,
            "scope": note.scope,
            "text": note.text,
            "memory": note.memory.model_dump() if note.memory is not None else None,
        }
    )


def judge_prompt_params(request: FromHarnessToBrainToolJudgeReq) -> JudgeParams:
    """保留原判定素材，RAM 只序列化一次；空表不虚构任何观测。"""
    data = request.model_dump(mode="json")
    data["layer"] = request.layer
    for name in ("task_background", "episode_background", "run_background"):
        data[name] = memory_tree_records(getattr(request, name))
    data["ram"] = request.ram.model_dump_json() if request.ram is not None else None
    return JudgeParams.model_validate(data)
