"""记忆读取配置。"""

from typing import Literal

from pydantic import Field, HttpUrl, TypeAdapter, field_validator

from .base import Section


class MeilisearchConfig(Section):
    """Static knowledge backend address, credentials reference, and time budgets."""

    url: str
    api_key_env: str = Field(pattern=r"^[A-Za-z_][A-Za-z0-9_]*$")
    index_prefix: str = Field(pattern=r"^[A-Za-z0-9_-]+$", max_length=485)
    request_timeout_s: float = Field(gt=0, allow_inf_nan=False)
    sync_timeout_s: float = Field(gt=0, allow_inf_nan=False)

    @field_validator("url")
    @classmethod
    def validate_url(cls, value: str) -> str:
        """Require an HTTP(S) base URL; credentials belong in the environment."""
        url = TypeAdapter(HttpUrl).validate_python(value)
        if url.username or url.password or url.query is not None or url.fragment is not None:
            raise ValueError("Meilisearch URL must be a base URL without credentials or query")
        return value


class KnowledgeEmbedderConfig(Section):
    """Hugging Face model selection used by the remote knowledge index."""

    model: str = Field(min_length=1, pattern=r"\S")
    revision: str = Field(min_length=1, pattern=r"\S")
    pooling: Literal["useModel", "forceMean", "forceCls"]


class MemoryConfig(Section):
    """静态知识检索与蒸馏帧数配置。"""

    recall_limit: int = Field(gt=0)
    scope_image_cap: int = Field(gt=0)
    meilisearch: MeilisearchConfig
    embedder: KnowledgeEmbedderConfig
    semantic_ratio: float = Field(ge=0, le=1)
    ranking_score_threshold: float = Field(ge=0, le=1)
