"""追加式索引增量，记录文件仍是可重建的唯一真相。"""

from pathlib import Path

from pydantic import BaseModel, ConfigDict


class IndexDelta(BaseModel):
    """一次新增记录对应的可重放索引素材。"""

    model_config = ConfigDict(extra="forbid")

    record_id: str
    metadata: dict[str, str]
    mtime: float
    tokens: list[str]
    digest: str | None
    verified: bool


class IndexSnapshot(BaseModel):
    """可重建倒排索引快照及已校验记录。"""

    model_config = ConfigDict(extra="forbid")

    kind: str
    count: int
    verified: list[str]
    inverted: dict[str, dict[str, list[str]]]
    mtimes: dict[str, float]
    corpus: dict[str, list[str]]
    hashes: dict[str, str]


def append_delta(path: Path, delta: IndexDelta) -> None:
    """追加单条索引增量；写入失败向调用方传播。"""
    with path.open("a", encoding="utf-8", newline="\n") as stream:
        stream.write(delta.model_dump_json() + "\n")


def read_deltas(path: Path) -> list[IndexDelta]:
    """按顺序读取增量；缺失返回空列表，损坏时抛出校验错误。"""
    if not path.exists():
        return []
    with path.open(encoding="utf-8") as stream:
        return [IndexDelta.model_validate_json(line) for line in stream if line.strip()]
