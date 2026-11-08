"""Typed inputs, candidates, accumulations, and reports for the node scan."""

from __future__ import annotations

from collections import Counter
from pathlib import Path
from typing import Literal, NamedTuple

from pydantic import BaseModel, ConfigDict, Field

from .node_trace import TraceParseFailure


class Attempt(BaseModel):
    model_config = ConfigDict(extra="ignore")
    baseline: str
    sample_id: str
    time_index: int
    mechanical_outcome: str | None
    run_status: str


class Composition(BaseModel):
    old_reused_samples: list[str]
    post_fix_target_samples: list[str]


class RunMetadata(BaseModel):
    model_config = ConfigDict(extra="allow")
    run_id: str


class RunInput(NamedTuple):
    baseline: str
    tier: str
    sample_id: str
    time_index: int
    directory: Path


class Candidate(BaseModel):
    node: Literal["choose", "judge"]
    rule: str
    tier: str
    sample_id: str
    time_index: int
    run_id: str
    task_id: str
    layer: str
    scene: str
    mechanical_outcome: str
    call_uuid: str
    trace_seq: int
    trace_step: int | None
    trace_file: str
    action: str | None = None
    args: dict[str, object] = Field(default_factory=dict)
    evidence_code: str | None = None
    stall_count: int | None = None


class QuotaLine(BaseModel):
    quota: int
    legacy: int
    baseline_needed: int
    coarse_candidates: int | None
    remaining: int | None
    status: str


class ImageAudit(BaseModel):
    call_uuid: str
    run_id: str
    node: str
    layer: str
    step: int | None
    image_count: int
    sha256_prefixes: list[str]


class LegacyTraceAudit(BaseModel):
    case_file: str
    trace_uuid: str
    trace_seq: int
    event_kind: str
    status: Literal["found", "missing", "mismatch"]
    location: str | None
    event_matches: bool


class ScanReport(BaseModel):
    git_commit: str
    baseline_roots: dict[str, str]
    run_counts_by_baseline: dict[str, int]
    trace_file_count: int
    parsed_event_count: int
    parse_failures: list[TraceParseFailure]
    run_metadata_failures: list[str]
    missing_attempts: list[str]
    calls_by_layer: dict[str, dict[str, int]]
    calls_by_scene: dict[str, dict[str, int]]
    calls_by_outcome: dict[str, dict[str, int]]
    choose_rule_hits: dict[str, int]
    c2_substitute_refusal_codes: dict[str, int]
    judge_false_achieved_by_layer: dict[str, int]
    terminal_consistency: dict[str, int]
    run_status_error_count: int
    judge_error_run_excluded_by_layer: dict[str, int]
    pairing_missing: dict[str, int]
    image_audits: list[ImageAudit]
    structured_prompt_params: dict[str, object]
    legacy_trace_audit: list[LegacyTraceAudit]
    quotas: dict[str, QuotaLine]
    choose_candidates: list[Candidate]
    judge_candidates: list[Candidate]


class ScanAccumulation(NamedTuple):
    specs: list[RunInput]
    counts: Counter[str]
    candidates: list[Candidate]
    failures: list[TraceParseFailure]
    metadata_failures: list[str]
    missing_attempts: list[str]
    image_audits: list[ImageAudit]
