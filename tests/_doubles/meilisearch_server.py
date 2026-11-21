"""In-memory Meilisearch REST double using HTTPX MockTransport."""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

import httpx

from pokemon_agent.memory import (
    HuggingFaceEmbedder,
    KnowledgeDocument,
    KnowledgeIndexSettings,
    MeilisearchClient,
    MeilisearchKnowledgeStore,
)


@dataclass
class FakeIndex:
    settings: KnowledgeIndexSettings | None = None
    documents: list[KnowledgeDocument] = field(default_factory=list)


def _bigrams(text: str) -> set[str]:
    folded = text.casefold()
    return {folded[index : index + 2] for index in range(len(folded) - 1)}


class FakeMeilisearch:
    """Handle the knowledge REST endpoints and record every request."""

    def __init__(self) -> None:
        self.requests: list[httpx.Request] = []
        self.indexes: dict[str, FakeIndex] = {}
        self.tasks: dict[int, str] = {}
        self.next_task_states: list[str] = []
        self.task_states: dict[int, list[str]] = {}
        self.fail_next: (
            Literal["connection", "timeout", "unauthorized", "failed", "canceled"] | None
        ) = None
        self.transport = httpx.MockTransport(self._handle)

    def _handle(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        failure = self.fail_next
        if failure in ("connection", "timeout", "unauthorized"):
            self.fail_next = None
            if failure == "connection":
                raise httpx.ConnectError("injected connection failure", request=request)
            if failure == "timeout":
                raise httpx.ReadTimeout("injected request timeout", request=request)
            return httpx.Response(401, json={"message": "injected invalid API key"})

        method = request.method
        parts = request.url.path.strip("/").split("/")
        if parts[0] == "tasks" and len(parts) == 2 and method == "GET":
            return self._task_status(int(parts[1]))
        if parts == ["indexes"] and method == "POST":
            data = json.loads(request.content)
            return self._apply(lambda: self.indexes.__setitem__(data["uid"], FakeIndex()))
        if parts[0] == "indexes" and len(parts) >= 2:
            return self._index_request(request, parts[1], parts[2:])
        raise AssertionError(f"unexpected Meilisearch request: {method} {request.url}")

    def _index_request(self, request: httpx.Request, uid: str, suffix: list[str]) -> httpx.Response:
        index = self.indexes.get(uid)
        if index is None:
            return httpx.Response(404, json={"message": "index not found"})
        method = request.method
        if not suffix and method == "GET":
            return httpx.Response(200, json={"uid": uid, "primaryKey": "id"})
        if suffix == ["stats"] and method == "GET":
            return httpx.Response(200, json={"numberOfDocuments": len(index.documents)})
        if not suffix and method == "DELETE":
            return self._apply(lambda: self.indexes.pop(uid))
        if suffix == ["settings"] and method == "PATCH":
            settings = KnowledgeIndexSettings.model_validate_json(request.content)
            return self._apply(lambda: setattr(index, "settings", settings))
        if suffix == ["documents"] and method == "POST":
            documents = [
                KnowledgeDocument.model_validate(item) for item in json.loads(request.content)
            ]
            return self._apply(lambda: index.documents.extend(documents))
        if suffix == ["search"] and method == "POST":
            return self._search(index, request)
        raise AssertionError(f"unexpected Meilisearch request: {method} {request.url}")

    def _apply(self, operation: Callable[[], object]) -> httpx.Response:
        receipt = self._enqueue()
        if self.tasks[len(self.tasks) - 1] == "succeeded":
            operation()
        return receipt

    def _enqueue(self) -> httpx.Response:
        task_uid = len(self.tasks)
        self.tasks[task_uid] = (
            self.fail_next if self.fail_next in ("failed", "canceled") else "succeeded"
        )
        self.fail_next = None
        self.task_states[task_uid], self.next_task_states = self.next_task_states, []
        return httpx.Response(202, json={"taskUid": task_uid})

    def _task_status(self, task_uid: int) -> httpx.Response:
        states = self.task_states[task_uid]
        status = states.pop(0) if states else self.tasks[task_uid]
        error = {"message": "injected task failure"} if status in ("failed", "canceled") else None
        return httpx.Response(200, json={"status": status, "error": error})

    def _search(self, index: FakeIndex, request: httpx.Request) -> httpx.Response:
        search = json.loads(request.content)
        query = _bigrams(search["q"])
        ranked = sorted(
            (
                (
                    len(query & _bigrams(" ".join((doc.title, doc.tags_text, doc.body))))
                    / max(len(query), 1),
                    doc,
                )
                for doc in index.documents
            ),
            key=lambda item: (-item[0], item[1].id),
        )
        hits = [
            {"id": doc.id, "source": doc.source, "_rankingScore": score}
            for score, doc in ranked
            if score >= search["rankingScoreThreshold"]
        ][: search["limit"]]
        return httpx.Response(200, json={"hits": hits})


def fake_knowledge_store(
    root: Path,
    fake: FakeMeilisearch | None = None,
    *,
    threshold: float = 0.5,
    sync_timeout_s: float = 2,
) -> MeilisearchKnowledgeStore:
    """Wire a real knowledge store to the REST double at a test memory root."""
    server = fake if fake is not None else FakeMeilisearch()
    client = MeilisearchClient("http://meilisearch.test", "test-key", 1, transport=server.transport)
    return MeilisearchKnowledgeStore(
        root / "knowledge_memory",
        client,
        KnowledgeIndexSettings(
            embedders={
                "default": HuggingFaceEmbedder(
                    model="test-model", revision="test", pooling="useModel"
                )
            }
        ),
        index_prefix="pokemon-knowledge",
        sync_timeout_s=sync_timeout_s,
        semantic_ratio=0.5,
        ranking_score_threshold=threshold,
    )
