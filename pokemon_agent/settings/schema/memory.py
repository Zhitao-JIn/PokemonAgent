"""动态记忆和静态知识检索配置。"""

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
    """记忆读取与检索的实验旋钮。

    `scope_image_cap` 是 L0 / L1 / run 蒸馏的图片上限（保留最新）；
    `rrf_k` 是 BM25 + 向量融合的平滑常数；
    融合候选数 `fuse_top_k = max(limit * fuse_multiplier, fuse_floor)`；
    两个模型名交给本地 fastembed。
    """

    recall_limit: int = Field(gt=0)
    scope_image_cap: int = Field(gt=0)
    rrf_k: int = Field(gt=0)
    fuse_multiplier: int = Field(gt=0)
    fuse_floor: int = Field(gt=0)
    embedding_model: str = Field(min_length=1)
    reranker_model: str = Field(min_length=1)
    meilisearch: MeilisearchConfig
    embedder: KnowledgeEmbedderConfig
    semantic_ratio: float = Field(ge=0, le=1)
    ranking_score_threshold: float = Field(ge=0, le=1)
