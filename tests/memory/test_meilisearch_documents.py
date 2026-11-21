"""Source documents and index identifiers follow the static knowledge contract."""

import hashlib
import json
from pathlib import Path

import pytest

from pokemon_agent.memory import (
    HuggingFaceEmbedder,
    KnowledgeIndexSettings,
    MemoryRecordParseError,
    knowledge_index_uid,
    load_knowledge_document,
)


def _source(
    folder: Path,
    record_id: str,
    body: str,
    metadata: dict[str, str | list[str]],
    *,
    newline: bytes = b"\n",
) -> Path:
    path = folder / f"{record_id}.md"
    frontmatter = json.dumps({"uuid": record_id, "metadata": metadata, "payload": {}})
    path.write_bytes(f"---\n{frontmatter}\n---\n{body}\n".encode().replace(b"\n", newline))
    return path


def _settings(revision: str) -> KnowledgeIndexSettings:
    return KnowledgeIndexSettings(
        embedders={
            "default": HuggingFaceEmbedder(
                model="test-model", revision=revision, pooling="useModel"
            )
        }
    )


def test_document_uses_first_heading_metadata_and_normalized_content_hash(tmp_path: Path) -> None:
    source = _source(
        tmp_path,
        "a" * 32,
        "### Intro\n## First heading\n## Second heading\nbody",
        {
            "source": "guide.md",
            "topic": "guide",
            "scene": ["walk"],
            "overlay": ["dialog"],
            "action": ["talk", "confirm"],
            "evidence": ["text appears"],
            "verified": "world",
        },
        newline=b"\r\n",
    )

    document = load_knowledge_document(source)

    assert document.model_dump() == {
        "id": "a" * 32,
        "source": "guide.md",
        "topic": "guide",
        "title": "First heading",
        "body": "### Intro\n## First heading\n## Second heading\nbody",
        "tags_text": "walk dialog talk confirm text appears",
        "verified": "world",
        "content_hash": hashlib.sha256(source.read_bytes().replace(b"\r\n", b"\n")).hexdigest(),
    }


def test_document_accepts_missing_tags_heading_and_verification(tmp_path: Path) -> None:
    path = _source(tmp_path, "a" * 32, "Plain body.", {"source": "guide.md", "topic": "guide"})

    document = load_knowledge_document(path)

    assert (document.title, document.tags_text, document.verified) == ("", "", "unverified")


def test_uid_depends_on_settings_and_corpus_and_ignores_input_order(tmp_path: Path) -> None:
    metadata = {"source": "guide.md", "topic": "guide"}
    first = _source(tmp_path, "a" * 32, "First document", metadata)
    second = _source(tmp_path, "b" * 32, "Second document", metadata)
    documents = [load_knowledge_document(first), load_knowledge_document(second)]
    settings = _settings("first")

    uid = knowledge_index_uid("pokemon-knowledge", settings, documents)
    _source(tmp_path, "b" * 32, "Changed document", metadata)
    updated = [documents[0], load_knowledge_document(second)]

    assert uid == knowledge_index_uid("pokemon-knowledge", settings, documents[::-1])
    assert uid != knowledge_index_uid("pokemon-knowledge", _settings("second"), documents)
    assert uid != knowledge_index_uid("pokemon-knowledge", settings, updated)
    settings_hash = hashlib.sha256(
        json.dumps(settings.model_dump(mode="json"), sort_keys=True).encode()
    ).hexdigest()[:12]
    corpus_hash = hashlib.sha256(
        json.dumps([(doc.id, doc.content_hash) for doc in documents]).encode()
    ).hexdigest()[:12]
    assert uid == f"pokemon-knowledge-{settings_hash}-{corpus_hash}"


def test_document_reports_invalid_source_with_its_filename(tmp_path: Path) -> None:
    path = _source(tmp_path, "a" * 32, "Body", {"source": "guide.md", "topic": "guide"})
    mismatched = tmp_path / ("b" * 32 + ".md")
    mismatched.write_bytes(path.read_bytes())

    with pytest.raises(MemoryRecordParseError, match=mismatched.name):
        load_knowledge_document(mismatched)
