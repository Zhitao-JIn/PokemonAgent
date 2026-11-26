"""Meilisearch knowledge synchronization and retrieval over a fake HTTP transport."""

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from pokemon_agent.memory import KnowledgeBackendUnavailable, KnowledgeHit, KnowledgeSourceRecord
from pokemon_agent.schemas.memory import KnowledgeRecord
from tests._doubles.knowledge import seed_knowledge
from tests._doubles.meilisearch_server import FakeMeilisearch, fake_knowledge_store


def _seed(root: Path, text: str, source: str = "guide.md") -> str:
    return seed_knowledge(
        root,
        KnowledgeRecord(topic="guide", text=text, source=source, run_id="", episode_id=""),
    )


def test_first_search_synchronizes_and_sends_the_full_rest_contract(tmp_path: Path) -> None:
    record_id = _seed(tmp_path, "## Train Pokemon\nTrain Pokemon before the gym.")
    backend = FakeMeilisearch()
    backend.next_task_states = ["enqueued", "processing"]
    store = fake_knowledge_store(tmp_path, backend)
    assert backend.requests == []

    hits = store.search("Train Pokemon", 3)

    (uid,) = backend.indexes.keys()
    requests = backend.requests
    assert [(req.method, req.url.path) for req in requests] == [
        ("GET", f"/indexes/{uid}"),
        ("POST", "/indexes"),
        ("GET", "/tasks/0"),
        ("GET", "/tasks/0"),
        ("GET", "/tasks/0"),
        ("PATCH", f"/indexes/{uid}/settings"),
        ("GET", "/tasks/1"),
        ("POST", f"/indexes/{uid}/documents"),
        ("GET", "/tasks/2"),
        ("POST", f"/indexes/{uid}/search"),
    ]
    assert all(req.headers["Authorization"] == "Bearer test-key" for req in requests)
    assert json.loads(requests[1].content) == {"uid": uid, "primaryKey": "id"}
    assert json.loads(requests[5].content) == {
        "searchableAttributes": ["title", "tags_text", "body"],
        "filterableAttributes": ["topic", "verified"],
        "embedders": {
            "default": {
                "source": "huggingFace",
                "model": "test-model",
                "revision": "test",
                "pooling": "useModel",
                "documentTemplate": "{{doc.title}}\n{{doc.tags_text}}\n{{doc.body}}",
            }
        },
    }
    assert requests[7].url.params["primaryKey"] == "id"
    (document,) = json.loads(requests[7].content)
    assert document["id"] == record_id
    assert document["title"] == "Train Pokemon"
    assert json.loads(requests[-1].content) == {
        "q": "Train Pokemon",
        "hybrid": {"embedder": "default", "semanticRatio": 0.5},
        "limit": 3,
        "rankingScoreThreshold": 0.5,
        "showRankingScore": True,
        "attributesToRetrieve": ["id", "source"],
    }
    assert hits == [KnowledgeHit(record_id, 1.0)]


def test_refresh_reuses_index_when_count_matches_and_only_synchronizes_once(tmp_path: Path) -> None:
    record_id = _seed(tmp_path, "train")
    backend = FakeMeilisearch()
    fake_knowledge_store(tmp_path, backend).refresh_changed()
    (uid,) = backend.indexes.keys()
    request_start = len(backend.requests)
    store = fake_knowledge_store(tmp_path, backend)

    store.refresh_changed()
    _seed(tmp_path, "battle")
    store.refresh_changed()
    hits = store.search("train", 1)

    assert hits == [KnowledgeHit(record_id, 1.0)]
    assert [(req.method, req.url.path) for req in backend.requests[request_start:]] == [
        ("GET", f"/indexes/{uid}"),
        ("GET", f"/indexes/{uid}/stats"),
        ("POST", f"/indexes/{uid}/search"),
    ]


def test_refresh_rebuilds_an_incomplete_index(tmp_path: Path) -> None:
    record_id = _seed(tmp_path, "train")
    backend = FakeMeilisearch()
    fake_knowledge_store(tmp_path, backend).refresh_changed()
    (uid,) = backend.indexes.keys()
    backend.indexes[uid].documents.clear()
    request_start = len(backend.requests)

    hits = fake_knowledge_store(tmp_path, backend).search("train", 1)

    assert [(req.method, req.url.path) for req in backend.requests[request_start:]][:5] == [
        ("GET", f"/indexes/{uid}"),
        ("GET", f"/indexes/{uid}/stats"),
        ("DELETE", f"/indexes/{uid}"),
        ("GET", "/tasks/3"),
        ("POST", "/indexes"),
    ]
    assert hits == [KnowledgeHit(record_id, 1.0)]


@pytest.mark.parametrize("create_directory", [False, True])
def test_empty_or_missing_corpus_never_calls_backend(
    tmp_path: Path, create_directory: bool
) -> None:
    backend = FakeMeilisearch()
    if create_directory:
        (tmp_path / "knowledge_memory").mkdir()
    store = fake_knowledge_store(tmp_path, backend)

    store.refresh_changed()

    assert store.count() == 0
    assert store.search("train", 5) == []
    assert backend.requests == []


def test_search_preserves_backend_order_and_threshold_can_remove_every_hit(tmp_path: Path) -> None:
    partial = _seed(tmp_path, "train")
    exact = _seed(tmp_path, "train Pokemon")
    store = fake_knowledge_store(tmp_path, threshold=0.3)

    hits = store.search("train Pokemon", 5)

    assert hits == [KnowledgeHit(exact, 1.0), KnowledgeHit(partial, 4 / 12)]
    assert store.search("train Pokemon", 1) == hits[:1]
    assert store.search("defeat gym leader", 5) == []


def test_get_reads_markdown_without_synchronizing_the_index(tmp_path: Path) -> None:
    record_id = _seed(tmp_path, "## Notes\nBody")
    backend = FakeMeilisearch()
    store = fake_knowledge_store(tmp_path, backend)

    source = store.get(record_id)

    assert source == KnowledgeSourceRecord(
        {
            "source": "guide.md",
            "topic": "guide",
            "scene": [],
            "overlay": [],
            "action": [],
            "evidence": [],
            "verified": "unverified",
            "origin": [],
        },
        {},
        "## Notes\nBody",
    )
    assert store.get("a" * 32) is None
    assert store.count() == 1
    assert backend.requests == []


@pytest.mark.parametrize(
    ("failure", "message"),
    [
        ("connection", "injected connection failure"),
        ("timeout", "injected request timeout"),
        ("unauthorized", "401"),
        ("failed", "task 0 failed"),
        ("canceled", "task 0 canceled"),
    ],
)
def test_backend_failure_has_context_and_next_search_retries(
    tmp_path: Path, failure: str, message: str
) -> None:
    record_id = _seed(tmp_path, "train")
    backend = FakeMeilisearch()
    backend.fail_next = failure
    store = fake_knowledge_store(tmp_path, backend)

    with pytest.raises(KnowledgeBackendUnavailable, match=message) as exc:
        store.search("train", 1)

    assert "http://meilisearch.test" in str(exc.value)
    assert store.search("train", 1) == [KnowledgeHit(record_id, 1.0)]


def test_pending_task_times_out_with_one_sync_budget(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    elapsed = 0.0

    def advance(seconds: float) -> None:
        nonlocal elapsed
        elapsed += seconds

    clock = SimpleNamespace(monotonic=lambda: elapsed, sleep=advance)
    monkeypatch.setattr("pokemon_agent.memory.meilisearch_client.time", clock)
    monkeypatch.setattr("pokemon_agent.memory.meilisearch_store.time", clock)
    record_id = _seed(tmp_path, "train")
    backend = FakeMeilisearch()
    backend.next_task_states = ["processing"]
    store = fake_knowledge_store(tmp_path, backend, sync_timeout_s=0.05)

    with pytest.raises(KnowledgeBackendUnavailable, match="index synchronization timed out"):
        store.refresh_changed()

    assert store.search("train", 1) == [KnowledgeHit(record_id, 1.0)]
