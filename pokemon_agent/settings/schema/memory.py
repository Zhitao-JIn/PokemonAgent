"""记忆读取配置。"""

from typing import Literal

from pydantic import Field

from .base import Section


class KnowledgeEmbedderConfig(Section):
    """Hugging Face model selection used by the remote knowledge index."""

    model: str = Field(min_length=1, pattern=r"\S")
    revision: str = Field(min_length=1, pattern=r"\S")
    pooling: Literal["useModel", "forceMean", "forceCls"]


class MemoryConfig(Section):
    """静态知识检索与蒸馏帧数配置。"""

    recall_limit: int = Field(gt=0)
    scope_image_cap: int = Field(gt=0)
    embedder: KnowledgeEmbedderConfig
    semantic_ratio: float = Field(ge=0, le=1)
    ranking_score_threshold: float = Field(ge=0, le=1)
