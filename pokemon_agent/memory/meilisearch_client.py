"""Typed synchronous HTTP calls for the static knowledge index."""

from __future__ import annotations

import time
from typing import Literal, TypeVar

import httpx
from pydantic import BaseModel, Field, TypeAdapter, ValidationError

from .errors import KnowledgeBackendUnavailable
from .meilisearch_documents import KnowledgeDocument, KnowledgeIndexSettings
from .ports import KnowledgeHit


class CreateIndex(BaseModel):
    uid: str
    primaryKey: Literal["id"] = "id"


class TaskReceipt(BaseModel):
    taskUid: int = Field(ge=0)


class TaskError(BaseModel):
    message: str


class TaskStatus(BaseModel):
    status: Literal["enqueued", "processing", "succeeded", "failed", "canceled"]
    error: TaskError | None = None


class IndexStats(BaseModel):
    numberOfDocuments: int = Field(ge=0)


class HybridSearch(BaseModel):
    semanticRatio: float
    embedder: Literal["default"] = "default"


class SearchRequest(BaseModel):
    q: str
    hybrid: HybridSearch
    limit: int
    rankingScoreThreshold: float
    showRankingScore: Literal[True] = True
    attributesToRetrieve: tuple[str, str] = ("id", "source")


class SearchHit(BaseModel):
    id: str
    score: float = Field(alias="_rankingScore", ge=0, le=1)


class SearchResponse(BaseModel):
    hits: list[SearchHit]


ResponseModel = TypeVar("ResponseModel", bound=BaseModel)
_POLL_INTERVAL_S = 0.1


class MeilisearchClient:
    """Make one HTTP attempt per request, with bounded polling of write tasks."""

    def __init__(
        self,
        url: str,
        api_key: str,
        request_timeout_s: float,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        assert url and api_key and request_timeout_s > 0
        self._url = url
        self._timeout = request_timeout_s
        self._http = httpx.Client(
            base_url=url,
            headers={"Authorization": f"Bearer {api_key}"},
            timeout=request_timeout_s,
            transport=transport,
            trust_env=False,
        )

    def index_exists(self, uid: str, deadline: float) -> bool:
        """Return whether the index exists; only HTTP 404 denotes absence."""
        return (
            self._request(
                "GET", f"/indexes/{uid}", deadline=deadline, allow_missing=True
            ).status_code
            != 404
        )

    def create_index(self, uid: str, deadline: float) -> None:
        """Create one index and wait until the task succeeds."""
        self._write("POST", "/indexes", deadline, CreateIndex(uid=uid).model_dump_json())

    def delete_index(self, uid: str, deadline: float) -> None:
        """Delete one existing index and wait until the task succeeds."""
        self._write("DELETE", f"/indexes/{uid}", deadline)

    def update_settings(self, uid: str, settings: KnowledgeIndexSettings, deadline: float) -> None:
        """Apply index settings and wait until the task succeeds."""
        self._write("PATCH", f"/indexes/{uid}/settings", deadline, settings.model_dump_json())

    def add_documents(self, uid: str, documents: list[KnowledgeDocument], deadline: float) -> None:
        """Write the complete document batch and wait until the task succeeds."""
        payload = TypeAdapter(list[KnowledgeDocument]).dump_json(documents)
        self._write("POST", f"/indexes/{uid}/documents?primaryKey=id", deadline, payload)

    def document_count(self, uid: str, deadline: float) -> int:
        """Read the number of documents indexed under the given UID."""
        response = self._request("GET", f"/indexes/{uid}/stats", deadline=deadline)
        return self._decode(response, IndexStats).numberOfDocuments

    def search(self, uid: str, request: SearchRequest) -> list[KnowledgeHit]:
        """Return ranked knowledge hits for one search request."""
        response = self._request("POST", f"/indexes/{uid}/search", request.model_dump_json())
        return [
            KnowledgeHit(hit.id, hit.score) for hit in self._decode(response, SearchResponse).hits
        ]

    def _write(
        self, method: str, path: str, deadline: float, content: str | bytes | None = None
    ) -> None:
        response = self._request(method, path, content, deadline=deadline)
        if response.status_code != 202:
            raise KnowledgeBackendUnavailable(self._url, f"{method} {path}: expected HTTP 202")
        self._wait_task(self._decode(response, TaskReceipt).taskUid, deadline)

    def _wait_task(self, task_uid: int, deadline: float) -> None:
        path = f"/tasks/{task_uid}"
        while True:
            response = self._request("GET", path, deadline=deadline)
            task = self._decode(response, TaskStatus)
            if task.status == "succeeded":
                return
            if task.status in ("failed", "canceled"):
                reason = f": {task.error.message}" if task.error else ""
                raise KnowledgeBackendUnavailable(
                    self._url, f"task {task_uid} {task.status}{reason}"
                )
            time.sleep(min(_POLL_INTERVAL_S, self._remaining(deadline)))

    def _remaining(self, deadline: float) -> float:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise KnowledgeBackendUnavailable(self._url, "index synchronization timed out")
        return remaining

    def _request(
        self,
        method: str,
        path: str,
        content: str | bytes | None = None,
        *,
        deadline: float | None = None,
        allow_missing: bool = False,
    ) -> httpx.Response:
        timeout = (
            self._timeout if deadline is None else min(self._timeout, self._remaining(deadline))
        )
        headers = {"Content-Type": "application/json"} if content is not None else None
        try:
            response = self._http.request(
                method, path, content=content, headers=headers, timeout=timeout
            )
            if not (allow_missing and response.status_code == 404):
                response.raise_for_status()
        except (httpx.HTTPError, httpx.InvalidURL) as exc:
            raise KnowledgeBackendUnavailable(self._url, f"{method} {path}: {exc}") from exc
        if deadline is not None:
            self._remaining(deadline)
        return response

    def _decode(self, response: httpx.Response, model: type[ResponseModel]) -> ResponseModel:
        try:
            return model.model_validate_json(response.content)
        except ValidationError as exc:
            reason = f"{response.request.url.path}: invalid {model.__name__} response: {exc}"
            raise KnowledgeBackendUnavailable(self._url, reason) from exc
