"""Build a Meilisearch index description from the source Markdown records."""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, ValidationError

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


class SourceMetadata(BaseModel):
    """Metadata fields used by recall and indexing."""

    model_config = ConfigDict(extra="allow", strict=True)

    source: str
    topic: str
    scene: list[str] = Field(default_factory=list)
    overlay: list[str] = Field(default_factory=list)
    action: list[str] = Field(default_factory=list)
    evidence: list[str] = Field(default_factory=list)
    verified: str = "unverified"


class SourceFrontmatter(BaseModel):
    """Required JSON frontmatter fields of a knowledge record."""

    model_config = ConfigDict(strict=True)

    uuid: str = Field(pattern=r"^[0-9a-f]{32}$")
    metadata: SourceMetadata
    payload: dict[str, Any]


def _read_source(path: Path, raw: bytes) -> tuple[SourceFrontmatter, str, bytes]:
    normalized = raw.replace(b"\r\n", b"\n")
    try:
        text = normalized.decode("utf-8")
        frontmatter, separator, body = text[4:].partition("\n---\n")
        if not text.startswith("---\n") or not separator:
            raise ValueError("expected JSON between Markdown frontmatter delimiters")
        source = SourceFrontmatter.model_validate_json(frontmatter)
        if source.uuid != path.stem:
            raise ValueError("frontmatter uuid must match the filename")
    except (ValueError, ValidationError) as exc:
        raise MemoryRecordParseError("knowledge", path.name, str(exc)) from exc
    return source, body.strip(), normalized


def load_knowledge_source(path: Path) -> KnowledgeSourceRecord | None:
    """Read a source Markdown record, or return None when it is absent."""
    try:
        raw = path.read_bytes()
    except FileNotFoundError:
        return None
    except OSError as exc:
        raise MemoryRecordParseError("knowledge", path.name, str(exc)) from exc
    source, body, _ = _read_source(path, raw)
    return KnowledgeSourceRecord(
        source.metadata.model_dump(exclude_unset=True), source.payload, body
    )


def load_knowledge_document(path: Path) -> KnowledgeDocument:
    """Read one Markdown document or raise MemoryRecordParseError with its filename."""
    try:
        raw = path.read_bytes()
    except OSError as exc:
        raise MemoryRecordParseError("knowledge", path.name, str(exc)) from exc
    source, body, normalized = _read_source(path, raw)
    metadata = source.metadata
    heading = re.search(r"^## ([^\n]*)", body, flags=re.MULTILINE)
    return KnowledgeDocument(
        id=source.uuid,
        source=metadata.source,
        topic=metadata.topic,
        title=heading.group(1).strip() if heading else "",
        body=body,
        tags_text=" ".join(
            (*metadata.scene, *metadata.overlay, *metadata.action, *metadata.evidence)
        ),
        verified=metadata.verified,
        content_hash=hashlib.sha256(normalized).hexdigest(),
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
