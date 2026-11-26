"""Build a Meilisearch index description from the source Markdown records."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from pydantic import BaseModel

from pokemon_agent.knowledge.atom_format import read_atom

from .errors import MemoryRecordParseError
from .ports import KnowledgeSourceRecord


class KnowledgeDocument(BaseModel):
    """One flattened knowledge atom sent to Meilisearch."""

    id: str
    source: str
    topic: str
    title: str
    body: str
    tags_text: str
    verified: str
    content_hash: str


class HuggingFaceEmbedder(BaseModel):
    """Configured embedding model and template for knowledge documents."""

    model: str
    revision: str
    pooling: str
    source: str = "huggingFace"
    documentTemplate: str = "{{doc.title}}\n{{doc.tags_text}}\n{{doc.body}}"


class KnowledgeIndexSettings(BaseModel):
    """Meilisearch settings that determine the index fingerprint."""

    searchableAttributes: tuple[str, ...] = ("title", "tags_text", "body")
    filterableAttributes: tuple[str, ...] = ("topic", "verified")
    embedders: dict[str, HuggingFaceEmbedder]


def load_knowledge_source(path: Path) -> KnowledgeSourceRecord | None:
    """Read the static atom, or return None when its Markdown is absent."""
    try:
        atom = read_atom(path).atom
    except (OSError, ValueError) as exc:
        if isinstance(exc, FileNotFoundError) and exc.filename == str(path):
            return None
        raise MemoryRecordParseError("knowledge", path.name, str(exc)) from exc
    metadata = atom.model_dump(exclude={"uuid", "title", "body"})
    return KnowledgeSourceRecord(metadata, {}, atom.prompt_text.replace("\r\n", "\n").strip())


def load_knowledge_document(path: Path) -> KnowledgeDocument:
    """Read one paired atom or raise MemoryRecordParseError with its filename."""
    try:
        files = read_atom(path)
    except (OSError, ValueError) as exc:
        raise MemoryRecordParseError("knowledge", path.name, str(exc)) from exc
    atom = files.atom
    return KnowledgeDocument(
        id=atom.uuid,
        source=atom.source,
        topic=atom.topic,
        title=atom.title,
        body=atom.prompt_text.replace("\r\n", "\n").strip(),
        tags_text=" ".join((*atom.scene, *atom.overlay, *atom.action, *atom.evidence)),
        verified=atom.verified,
        content_hash=files.sha256,
    )


def knowledge_index_uid(
    prefix: str, settings: KnowledgeIndexSettings, documents: list[KnowledgeDocument]
) -> str:
    """Return a deterministic UID for the complete index settings and corpus."""
    settings_json = json.dumps(settings.model_dump(mode="json"), sort_keys=True)
    corpus_json = json.dumps(sorted((document.id, document.content_hash) for document in documents))
    settings_hash = hashlib.sha256(settings_json.encode()).hexdigest()[:12]
    corpus_hash = hashlib.sha256(corpus_json.encode()).hexdigest()[:12]
    return f"{prefix}-{settings_hash}-{corpus_hash}"
