"""部分展开记忆树的独立原料。"""

from pydantic import BaseModel, Field

from ....records import BackgroundRecord


class MemoryTreeParams(BaseModel):
    nodes: list[BackgroundRecord] = Field(default_factory=list)
