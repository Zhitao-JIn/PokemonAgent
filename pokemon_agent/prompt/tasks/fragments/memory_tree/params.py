"""部分展开记忆树的独立原料。"""

from pydantic import BaseModel, Field

from ....records import TreeNodeRecord


class MemoryTreeParams(BaseModel):
    nodes: list[TreeNodeRecord] = Field(default_factory=list)
