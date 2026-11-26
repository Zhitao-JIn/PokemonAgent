"""Harness 静态知识检索响应。"""

from pydantic import BaseModel


class KnowledgeHit(BaseModel):
    atom_uuid: str
    topic: str
    title: str
    text: str
    score: float


class FromHarnessToMemlabToolKnowledgeSearchResp(BaseModel):
    hits: list[KnowledgeHit]
