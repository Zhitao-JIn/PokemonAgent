"""探针后端：本地 embedder 与不做抽取的 LLM 客户端（实验注入，不进生产）。

- embedder 用项目同一型号 `BAAI/bge-small-zh-v1.5`（`pokemon_agent/memory/fastembed_text.py`
  的默认型号），保证正文语义召回可比。
- LLM 客户端指向一个不可达的本地端口：确定性阶段不应触发抽取，一旦触发会**响亮失败**，
  而不是静默伪造实体。真实抽取阶段（P5）单独记录 blocked。
"""

from __future__ import annotations

from collections.abc import Iterable

from graphiti_core.embedder.client import EmbedderClient
from graphiti_core.llm_client.config import LLMConfig
from graphiti_core.llm_client.openai_generic_client import OpenAIGenericClient

DEFAULT_EMBED_MODEL = "BAAI/bge-small-zh-v1.5"
UNREACHABLE_BASE_URL = "http://127.0.0.1:9/v1"  # 一旦真调 LLM 必然连接失败


class FastEmbedClient(EmbedderClient):
    """同步 fastembed 包一层 async 壳。"""

    def __init__(self, model_name: str = DEFAULT_EMBED_MODEL) -> None:
        from fastembed import TextEmbedding

        self._model_name = model_name
        self._model = TextEmbedding(model_name=model_name)

    @property
    def model_name(self) -> str:
        """型号名进 manifest。"""
        return self._model_name

    async def create(
        self, input_data: str | list[str] | Iterable[int] | Iterable[Iterable[int]]
    ) -> list[float]:
        text = input_data if isinstance(input_data, str) else " ".join(str(x) for x in input_data)
        return next(iter(self._model.embed([text]))).tolist()

    async def create_batch(self, input_data_list: list[str]) -> list[list[float]]:
        return [vec.tolist() for vec in self._model.embed(list(input_data_list))]


def build_llm_client() -> OpenAIGenericClient:
    """返回一个指向不可达地址的 LLM 客户端：确定性阶段不该被调到。"""
    return OpenAIGenericClient(
        config=LLMConfig(api_key="probe-dummy", model="probe-stub", base_url=UNREACHABLE_BASE_URL),
        cache=False,
    )


__all__ = ["DEFAULT_EMBED_MODEL", "FastEmbedClient", "UNREACHABLE_BASE_URL", "build_llm_client"]
