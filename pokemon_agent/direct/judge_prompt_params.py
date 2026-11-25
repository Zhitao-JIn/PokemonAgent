"""判定请求与记忆树在 tool 边界转成 prompt 自有的文字契约。"""

from collections.abc import Sequence

from pokemon_agent.prompt import BackgroundNoteRecord, BackgroundRecord, JudgeParams
from pokemon_agent.schemas.harness import FromHarnessToBrainToolJudgeReq
from pokemon_agent.schemas.harness.communication import RetrievedNote


def memory_tree_records(nodes: Sequence[RetrievedNote]) -> list[BackgroundRecord]:
    """将检索返回的笔记转换为提示词素材。"""
    return [_note_record(note) for note in nodes]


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
