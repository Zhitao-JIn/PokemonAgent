"""记忆层：动态记录存储与 Meilisearch 静态知识检索。

- `KnowledgeStorePort` 提供带分数的静态知识搜索和源记录读取。
- `MeilisearchKnowledgeStore` 首次搜索时同步索引，正文始终读取本地 Markdown。

- `ports.py`：本层的对外契约（`MemoryStorePort`）——写入 / 等值过滤检索 /
  语义检索 / 删除。**与实现同住一包**：拷走 `memory/` 就同时拿到契约、
  实现与算法，不需要回头翻本项目的 `interfaces/`（0910 拍板，见 ROADMAP 第 24 条）。
- `store.py`：统一记录存储（`LocalMemoryStore`）——一条记录一个 `<uuid>.json/.md`
  文件 + 每文件夹倒排索引（`index.json` 快照和 `index.jsonl` 增量，派生物、可重建）+ 向量
  sidecar。四类动态记忆（step_memory / task_memory / episode_memory / run_memory）
  共用一个 `memory/` 根，各占一个子文件夹；
  全项目不按 run 分层，`run_id` 是 metadata 里的普通过滤字段（0910 重构）。
- `retrieval.py`：语义检索用的混合检索纯函数（BM25 bigram + embedding
  余弦 + RRF + reranker 精排），只认字符串，不认任何记忆类型。**这五个函数不在
  本包的出口上**——它们只被 `store.py` 的 `rank()` 串联调用，而"要不要把它们逐个
  暴露出去"对消费方没有意义（要排序就调 `MemoryStorePort.search` / `rank`）。
- `embedding_provider.py` / `reranker_provider.py`：本层依赖的两个模型协议
  （`EmbeddingProviderPort` / `RerankerProviderPort`），2026-09-13 从
  `providers/interface/` 搬来——它们只被本层的检索链路消费。协议挨着实现，
  跟 `MemoryStorePort` 同住一包；**拷走 `memory/` 就拿到完整可复用的一块**。
- `fastembed_text.py` / `fastembed_reranker.py`：上面两个协议的**本地实现**
  （`LocalEmbeddingProvider` / `LocalRerankerProvider`），同批从顶层 `providers/` 搬来
  ——那个包 0913 整个解散（`openai_compatible.py` 去了 `brain/providers.py`）。
  **协议 + 实现都在本包**，拷走即得，不再需要外挂一个 `providers/`。

## 命名规矩（0916 起，与 `trace/` 同形）

- **协议一律带 `Port` 后缀**：`MemoryStorePort` / `EmbeddingProviderPort` /
  `RerankerProviderPort`（对应 `trace/` 的 `TracePort`）。
- **本包自带的实现一律带 `Local` 前缀**：`LocalMemoryStore` /
  `LocalEmbeddingProvider` / `LocalRerankerProvider`（对应 `LocalTrace`）。
  将来换远程实现就平行地叫 `HttpEmbeddingProvider` / `OpenAIXxx`，不必把技术名
  挤进同一个名字里——"角色 + 本地性"由类名说，"具体后端是哪家"由模块名说
  （`fastembed_text.py` / `fastembed_reranker.py`）。

**`MemoryStorePort` 完全不透明**：`put`/`get_many`/`filter`
这一整套协议只认 `metadata: dict[str, str]` + `payload: dict` 两个裸字段，
`store.py` 的实现同理，从来不 import、不需要知道 `ActMemory`/
`EpisodeMemory` 等跨层数据模型具体长什么样。按"数据形状只有在
某个模块的 Port/实现真的需要构造或消费它的具体样子时，才归那个模块自己"
这条边界，这些模型因此**不在**这个包里——它们是 `schemas.memory` 的东西
（本项目自己的跨层契约层），"发生了什么、影响了谁"的语义判定/组装分别在
tool 层（`mcpclient/memory_local.py`）完成，见 `pokemon_agent/schemas/memory/
__init__.py` 的说明。


本文件是统一出口：**对外契约 + 实现类 + 两个注入协议**都从这里 re-export，
消费方写 `from pokemon_agent.memory import X`，不深到子目录的模块文件。
`retrieval.py` 的纯函数等实现细节**不在这里**——
要对它们做单测就地 `from pokemon_agent.memory.retrieval import …`。
"""

__all__ = [
    "EmbeddingProviderPort",
    "LocalEmbeddingProvider",
    "IndexMetadata",
    "HuggingFaceEmbedder",
    "KnowledgeBackendUnavailable",
    "KnowledgeDocument",
    "KnowledgeHit",
    "KnowledgeIndexSettings",
    "KnowledgeSourceRecord",
    "KnowledgeStorePort",
    "LocalMemoryStore",
    "LocalRerankerProvider",
    "MeilisearchClient",
    "MeilisearchKnowledgeStore",
    "MemoryRecordParseError",
    "MemoryStorePort",
    "RerankerProviderPort",
    "knowledge_index_uid",
    "load_knowledge_document",
]
from .embedding_provider import EmbeddingProviderPort
from .errors import KnowledgeBackendUnavailable, MemoryRecordParseError
from .fastembed_reranker import LocalRerankerProvider
from .fastembed_text import LocalEmbeddingProvider
from .index_metadata import IndexMetadata
from .meilisearch_client import MeilisearchClient
from .meilisearch_documents import (
    HuggingFaceEmbedder,
    KnowledgeDocument,
    KnowledgeIndexSettings,
    knowledge_index_uid,
    load_knowledge_document,
)
from .meilisearch_store import MeilisearchKnowledgeStore
from .ports import KnowledgeHit, KnowledgeSourceRecord, KnowledgeStorePort, MemoryStorePort
from .reranker_provider import RerankerProviderPort
from .store import LocalMemoryStore
