"""静态知识检索能力。"""

from typing import Any

from .ports import KnowledgeStorePort


class MemoryCapability:
    """查询知识后端并返回源记录。"""

    def __init__(self, *, knowledge_store: KnowledgeStorePort) -> None:
        self._knowledge_store = knowledge_store

    def recall(
        self,
        query: str,
        limit: int | None = None,
    ) -> list[dict[str, Any]]:
        """只对 knowledge 做语义检索，返回 items：`[{kind, uuid, score, content, payload}]`。

        query 必须非空；limit 为 None 时不截断，给定正整数时限制返回数量。
        """
        assert query.strip(), "knowledge recall requires a non-empty query"
        assert limit is None or limit > 0, "limit must be positive or None"
        retrieval_limit = 10**6 if limit is None else limit
        return self._recall_knowledge(query, retrieval_limit)

    def _recall_knowledge(self, query: str, limit: int) -> list[dict[str, Any]]:
        """按知识后端的顺序和分数返回仍有 Markdown 源文件的命中。"""
        items: list[dict[str, Any]] = []
        for hit in self._knowledge_store.search(query, limit):
            item = self._knowledge_item(hit.uuid, hit.score)
            if item is not None:
                items.append(item)
        return items

    def _knowledge_item(self, uuid_: str, score: float | None) -> dict[str, Any] | None:
        """把静态知识来源转成 知识召回的返回形状。"""
        source = self._knowledge_store.get(uuid_)
        if source is None:
            return None
        return {
            "kind": "knowledge",
            "uuid": uuid_,
            "score": score,
            "content": source.text,
            "payload": {"source": source.metadata.get("source", ""), "text": source.text},
        }
