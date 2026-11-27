"""无网络的 v3 MCP 替身，检索脚本按作用域或预置笔记键取原文。"""

import re
from collections.abc import Sequence
from contextlib import AbstractContextManager, nullcontext
from pathlib import Path
from uuid import uuid4

import pytest

from evals.common.memlab_instance import MemlabInstance
from pokemon_agent.knowledge.atom_format import render_search_text
from pokemon_agent.mcpclient.memlab_events import scope_values
from pokemon_agent.mcpclient.memlab_notes import compose_note
from pokemon_agent.mcpclient.memlab_tool import (
    IngestResult,
    KnowledgeChunkHit,
    KnowledgeSearchUnavailable,
    MemoryEvent,
    NoteCommit,
    NoteText,
    Rejection,
    RetrieveResult,
)
from pokemon_agent.schemas.memory.datastore.knowledge_atom import SearchHeader


def knowledge_chunk(
    atom_uuid: str, title: str, body: str = "", *, topic: str = "guide", score: float = 1.0
) -> KnowledgeChunkHit:
    """Build a fake wire hit from one canonical Markdown section."""
    header = SearchHeader(title=title, topic=topic, scene=[], overlay=[], action=[], evidence=[])
    return KnowledgeChunkHit(
        id=f"{atom_uuid}:{score}",
        source_path=f"{atom_uuid}.md",
        topic=atom_uuid,
        section=title,
        text=render_search_text(header) + "\n\n" + body,
        score=score,
        source_type="static",
    )


class FakeMemlabMcpTool:
    def __init__(
        self,
        script: Sequence[str] = (),
        notes: dict[str, NoteText] | None = None,
        *,
        knowledge_hits: Sequence[KnowledgeChunkHit] = (),
        knowledge_error: KnowledgeSearchUnavailable | None = None,
    ) -> None:
        self.script = list(script)
        self.notes = dict(notes or {})
        self.commit = "0"
        self.knowledge_hits = list(knowledge_hits)
        self.knowledge_error = knowledge_error
        self.knowledge_queries: list[tuple[str, int]] = []
        self._events: dict[str, MemoryEvent] = {}
        self._steps: dict[str, int] = {}

    @property
    def events(self) -> list[MemoryEvent]:
        def key(event: MemoryEvent) -> tuple[tuple[str | int, ...], int]:
            parts = tuple(
                int(part) if index % 2 else part
                for index, part in enumerate(re.split(r"(\d+)", event.scope))
            )
            return parts, event.seq

        return sorted(self._events.values(), key=key)

    def events_ingest(self, events: list[MemoryEvent]) -> IngestResult:
        stored = existing = 0
        rejected = []
        for event in events:
            prior = self._events.get(event.id)
            if prior == event:
                existing += 1
                continue
            try:
                if len(scope_values(event.scope)) != 4:
                    raise ValueError("expected leaf scope")
                if prior is not None:
                    raise ValueError("different content for same id")
                if event.seq < self._steps.get(event.scope, event.seq):
                    raise ValueError("seq decreased")
            except ValueError as error:
                rejected.append(
                    Rejection(
                        id=event.id,
                        code="event_conflict" if prior else "event_rejected",
                        message=str(error),
                    )
                )
                continue
            self._steps[event.scope] = event.seq
            self._events[event.id] = event.model_copy(deep=True)
            stored += 1
        return IngestResult(stored=stored, existing=existing, rejected=rejected)

    def events_list(
        self, scope: str, after_seq: int | None = None, limit: int = 100
    ) -> list[MemoryEvent]:
        """Return matching events in natural leaf order, then sequence order."""
        scope_values(scope)
        matches = [
            event.model_copy(deep=True)
            for event in self.events
            if (event.scope == scope or event.scope.startswith(scope + "/"))
            and (after_seq is None or event.seq > after_seq)
        ]
        return matches[:limit]

    def units_note(
        self, scope: str, description: str, body: str, stamp: dict[str, str] | None = None
    ) -> NoteCommit:
        scope_values(scope)
        text = compose_note(description, stamp or {}, body)
        title = next(
            (s[2:] for s in body.splitlines() if s.startswith("# ")),
            next(iter(body.splitlines()), ""),
        )
        prior = self.notes.get(scope)
        if prior is not None and prior.text == text:
            return NoteCommit(commit=self.commit)
        self.notes[scope] = NoteText(
            id=prior.id if prior else uuid4().hex,
            scope=scope,
            title=title[:80],
            description=description[:100],
            text=text,
        )
        self.commit = uuid4().hex
        return NoteCommit(commit=self.commit)

    def agent_retrieve(self, task: str, instructions: str = "") -> RetrieveResult:
        missing = [key for key in self.script if key not in self.notes]
        return RetrieveResult(
            commit=self.commit,
            notes=[self.notes[k].model_copy(deep=True) for k in self.script if k in self.notes],
            reason="script",
            usage={"input_tokens": 0, "output_tokens": 0},
            error="missing: " + ", ".join(missing) if missing else None,
        )

    def knowledge_import(self, source_dir: str) -> int:
        """Count each Markdown file as one chunk."""
        return sum(1 for path in Path(source_dir).rglob("*.md") if path.is_file())

    def knowledge_search(self, query: str, limit: int) -> list[KnowledgeChunkHit]:
        """Return the configured hits in the preset response order."""
        self.knowledge_queries.append((query, limit))
        if self.knowledge_error is not None:
            raise self.knowledge_error
        return self.knowledge_hits[:limit]


def stub_eval_memlab(monkeypatch: pytest.MonkeyPatch) -> None:
    """Isolate worker wiring from process launch in tests focused on the worker."""

    def instance(
        _base: Path, work: Path, **_options: object
    ) -> AbstractContextManager[MemlabInstance]:
        token = uuid4().hex
        return nullcontext(MemlabInstance("http://memlab.fake:8710", token, work / token))

    monkeypatch.setattr("evals.agent_goal_run.solver.run_process.memlab_instance", instance)
