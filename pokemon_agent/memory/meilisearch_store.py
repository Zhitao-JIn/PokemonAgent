"""Static knowledge search backed by Meilisearch and local Markdown."""

from __future__ import annotations

import re
import threading
import time
from pathlib import Path

from .meilisearch_client import HybridSearch, MeilisearchClient, SearchRequest
from .meilisearch_documents import (
    KnowledgeDocument,
    KnowledgeIndexSettings,
    knowledge_index_uid,
    load_knowledge_document,
    load_knowledge_source,
)
from .ports import KnowledgeHit, KnowledgeSourceRecord


class MeilisearchKnowledgeStore:
    """Synchronize one immutable corpus per store instance on its first search."""

    def __init__(
        self,
        knowledge_dir: Path,
        client: MeilisearchClient,
        settings: KnowledgeIndexSettings,
        *,
        index_prefix: str,
        sync_timeout_s: float,
        semantic_ratio: float,
        ranking_score_threshold: float,
    ) -> None:
        assert index_prefix and sync_timeout_s > 0
        assert 0 <= semantic_ratio <= 1 and 0 <= ranking_score_threshold <= 1
        self._directory = knowledge_dir
        self._client = client
        self._settings = settings
        self._index_prefix = index_prefix
        self._sync_timeout_s = sync_timeout_s
        self._hybrid = HybridSearch(semanticRatio=semantic_ratio)
        self._ranking_score_threshold = ranking_score_threshold
        self._lock = threading.Lock()
        self._synchronized = False
        self._uid: str | None = None

    def refresh_changed(self) -> None:
        """Synchronize once; a failed attempt leaves the next call able to retry."""
        with self._lock:
            if self._synchronized:
                return
            documents = [
                load_knowledge_document(path) for path in sorted(self._directory.glob("*.md"))
            ]
            if documents:
                uid = knowledge_index_uid(self._index_prefix, self._settings, documents)
                deadline = time.monotonic() + self._sync_timeout_s
                if self._client.index_exists(uid, deadline):
                    if self._client.document_count(uid, deadline) != len(documents):
                        self._client.delete_index(uid, deadline)
                        self._build_index(uid, documents, deadline)
                else:
                    self._build_index(uid, documents, deadline)
                self._uid = uid
            self._synchronized = True

    def search(self, query: str, limit: int) -> list[KnowledgeHit]:
        """Search with a nonblank query and positive limit; return hits in backend order."""
        assert query.strip() and limit > 0
        self.refresh_changed()
        if self._uid is None:
            return []
        hits = self._client.search(
            self._uid,
            SearchRequest(
                q=query,
                hybrid=self._hybrid,
                limit=limit,
                rankingScoreThreshold=self._ranking_score_threshold,
            ),
        )
        return hits[:limit]

    def get(self, uuid: str) -> KnowledgeSourceRecord | None:
        """Read the Markdown source by UUID without connecting to Meilisearch."""
        assert uuid
        if not re.fullmatch(r"[0-9a-f]{32}", uuid):
            return None
        return load_knowledge_source(self._directory / f"{uuid}.md")

    def count(self) -> int:
        """Count local Markdown records without connecting to Meilisearch."""
        return sum(1 for _ in self._directory.glob("*.md"))

    def _build_index(self, uid: str, documents: list[KnowledgeDocument], deadline: float) -> None:
        self._client.create_index(uid, deadline)
        self._client.update_settings(uid, self._settings, deadline)
        self._client.add_documents(uid, documents, deadline)
