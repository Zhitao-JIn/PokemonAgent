"""Harness 静态知识检索请求。"""

from pydantic import BaseModel, Field


class FromHarnessToMemlabToolKnowledgeSearchReq(BaseModel):
    query: str
    limit: int = Field(gt=0)
    exclude_topics: frozenset[str] = frozenset()
