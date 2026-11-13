"""记忆索引中单条记录的过滤字段。"""

from pydantic import BaseModel, ConfigDict


class IndexMetadata(BaseModel):
    """通过 UUID 读取的索引字段；字段值均为字符串。"""

    model_config = ConfigDict(extra="forbid", frozen=True)

    values: dict[str, str]
    verified: bool
