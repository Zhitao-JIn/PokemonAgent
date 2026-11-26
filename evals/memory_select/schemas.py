"""Data contracts for memory-selection evaluation."""

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, JsonValue, model_validator

from pokemon_agent.mcpclient.memlab_events import ScopeValueInvalid, scope_path, scope_values

SelectionLevel = Literal["run", "episode", "task"]
SelectionStatus = Literal["ok", "empty", "fault"]
FaultCode = Literal["transport", "module"]
MemlabConfigValue = bool | int | str


@dataclass(frozen=True)
class LiveSettings:
    """Inputs for an isolated selection run and its report metadata."""

    dataset: Path
    base_config: Path
    output: Path
    memlab: Path
    dotenv: Path
    service_limit_usd: float
    runner_limit_usd: float
    trial: bool
    memlab_config: Mapping[str, MemlabConfigValue] | None = None
    treatment_files: Mapping[str, str] | None = None


class _Contract(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Library(_Contract):
    """Manifest metadata and the two converted seed files for a library snapshot."""

    id: str
    contract_version: str
    domain_yaml_hash: str
    events: Path
    notes: Path


class ScopeBounds(_Contract):
    allowed: str
    excluded: str

    def rejects(self, key: str) -> bool:
        """Reject scoped keys outside the allowed path or inside the excluded path."""
        try:
            scope_values(key)
        except ScopeValueInvalid:
            return False
        in_allowed = key == self.allowed or key.startswith(self.allowed + "/")
        in_excluded = key == self.excluded or key.startswith(self.excluded + "/")
        return not in_allowed or in_excluded


class SelectTask(_Contract):
    """One evaluation question. scope_task_id is the in-game task coordinate."""

    task_id: str
    scenario: str
    level: SelectionLevel
    campaign_id: str
    run_id: str
    episode_id: str | None
    scope_task_id: str | None
    situation: str
    max_notes: int = Field(ge=0)
    library: str
    source: Literal["synthetic", "replay", "regression"]
    review: Literal["draft", "reviewed", "retired"]
    tags: list[str]

    @model_validator(mode="after")
    def _check_scope(self) -> Self:
        _ = self.scope_bounds
        return self

    @property
    def scope_bounds(self) -> ScopeBounds:
        """Return the production reader's parent and current scope paths."""
        values = [self.campaign_id, self.run_id]
        if self.level in ("episode", "task"):
            if self.episode_id is None:
                raise ValueError("episode_id is required at episode and task levels")
            values.append(self.episode_id)
        if self.level == "task":
            if self.scope_task_id is None:
                raise ValueError("scope_task_id is required at task level")
            values.append(self.scope_task_id)
        return ScopeBounds(allowed=scope_path(*values[:-1]), excluded=scope_path(*values))


class SelectReference(_Contract):
    must_select: list[str]
    acceptable: list[str]
    must_not_select: list[str]
    empty_expected: bool
    rationale: str

    @model_validator(mode="after")
    def _check_empty_expectation(self) -> Self:
        if self.empty_expected and self.must_select:
            raise ValueError("empty_expected requires an empty must_select")
        return self


class NoteIdentity(_Contract):
    id: str
    scope: str | None

    @property
    def key(self) -> str:
        return self.scope or self.id


class Observation(_Contract):
    selected_keys: list[str]
    selected_sources: dict[str, list[str]] = Field(default_factory=dict)
    filtered_keys: list[str]
    status: SelectionStatus
    fault_code: FaultCode | None

    @model_validator(mode="after")
    def _check_fault_code(self) -> Self:
        if (self.status == "fault") != (self.fault_code is not None):
            raise ValueError("fault_code is required exactly when status is fault")
        return self


class SelectionCost(_Contract):
    rounds: int | None = Field(default=None, ge=0)
    tokens_in: int | None = Field(default=None, ge=0)
    tokens_out: int | None = Field(default=None, ge=0)
    latency_s: float | None = Field(default=None, ge=0)


class RubricResult(SelectionCost):
    recall_all_must: bool
    no_forbidden: bool
    scope_respected: bool
    empty_honoured: bool
    max_notes_respected: bool
    redundant_count: int = Field(ge=0)
    model_ignored_exclude: bool
    passed: bool
    wiki_selected: int = 0
    wiki_scope_leak: int = 0
    wiki_forbidden_source: int = 0
    wiki_source_breadth: int = 0


class RunRecord(Observation):
    task_id: str
    repeat_index: int = Field(ge=0)
    rubric_results: RubricResult
    usage: dict[str, JsonValue]
    latency_s: float = Field(ge=0)
    dataset_version: str
    scorer_version: str
    memlab_version: str
    prompt_version: str


class ScoredSelection(_Contract):
    task: SelectTask
    reference: SelectReference
    observation: Observation
    rubric: RubricResult


class SelectionCounts(_Contract):
    total: int
    passed: int
    faults: int
    required_notes: int
    recalled_notes: int
    selected_notes: int
    forbidden_notes: int
    redundant_notes: int
    selections_with_filtering: int
    wiki_selected: int = 0
    wiki_scope_leak: int = 0
    wiki_forbidden_source: int = 0
    wiki_source_breadth: int = 0

    @property
    def pass_rate(self) -> float | None:
        return self.passed / self.total if self.total else None

    @property
    def fault_rate(self) -> float | None:
        return self.faults / self.total if self.total else None

    @property
    def must_recall_rate(self) -> float | None:
        return self.recalled_notes / self.required_notes if self.required_notes else None

    @property
    def misselection_rate(self) -> float | None:
        return self.forbidden_notes / self.selected_notes if self.selected_notes else None


class SelectionSummary(_Contract):
    overall: SelectionCounts
    by_scenario: dict[str, SelectionCounts]
    by_level: dict[SelectionLevel, SelectionCounts]
    by_empty_expected: dict[bool, SelectionCounts]
