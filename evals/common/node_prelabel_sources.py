"""Recover legacy case locators, labels, and frame facts from baseline runs."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from pathlib import PurePath

from .node_case import NodeCase
from .node_prelabel_choose_c0 import c0_label_and_evidence
from .node_prelabel_frames import event_frame_summary
from .node_prelabel_models import Candidate
from .node_scan_models import RunInput
from .node_trace import NodeCallPair, RunTrace, TraceEvent, pair_node_calls, read_run_trace

_UNKNOWN = {"", "unknown"}


class BaselineIndex:
    """Locate a legacy source event among the baseline runs already identified."""

    def __init__(self, traces: Mapping[tuple[str, int], RunTrace]) -> None:
        self._traces = dict(traces)
        self._by_uuid = {
            event.uuid: (trace, event) for trace in self._traces.values() for event in trace.events
        }
        self._pairs: dict[str, NodeCallPair] = {}

    @classmethod
    def from_specs(cls, specs: Sequence[RunInput], wanted: set[tuple[str, int]]) -> BaselineIndex:
        """Read only the runs a legacy case actually points at."""
        traces = {
            (spec.sample_id, spec.time_index): read_run_trace(spec.directory, progress=False)
            for spec in specs
            if (spec.sample_id, spec.time_index) in wanted
        }
        return cls(traces)

    def locate(self, case: NodeCase) -> tuple[RunTrace, TraceEvent] | None:
        """Find the original call by trace file or uuid, never by position alone."""
        if (case.source.sample_id, case.source.time_index) not in self._traces:
            return None
        for uuid in self._candidate_uuids(case):
            found = self._by_uuid.get(uuid)
            if found is not None:
                return found
        return None

    def locate_pair(self, case: NodeCase) -> NodeCallPair | None:
        """Find the paired model call and action result for a located legacy case."""
        found = self.locate(case)
        if found is None:
            return None
        trace, event = found
        if not self._pairs:
            paired = pair_node_calls(trace)
            self._pairs = {
                pair.call.uuid: pair for pair in [*paired.choose_calls, *paired.judge_calls]
            }
        return self._pairs.get(event.uuid)

    def _candidate_uuids(self, case: NodeCase) -> list[str]:
        values = [case.source.trace_uuid]
        if case.source.trace_uuid in _UNKNOWN and case.source.trace_file not in _UNKNOWN:
            values.append(PurePath(case.source.trace_file).stem)
        return [value for value in values if value and value not in _UNKNOWN]


def missing_source_fields(case: NodeCase) -> list[str]:
    """List the locator fields a frozen case still lacks."""
    source = case.source
    missing: list[str] = []
    if source.trace_uuid in _UNKNOWN:
        missing.append("trace_uuid")
    if source.trace_file in _UNKNOWN:
        missing.append("trace_file")
    if source.task_id in _UNKNOWN and case.layer == "task":
        missing.append("task_id")
    if source.trace_seq == 0:
        missing.append("trace_seq")
    if "unknown" in {case.prompt.task, case.prompt.version, case.prompt.hash}:
        missing.append("prompt_identity")
    if not case.prompt.text:
        missing.append("prompt_text")
    if not case.baseline_output:
        missing.append("baseline_output")
    return missing


def apply_source_evidence(candidates: Sequence[Candidate], index: BaselineIndex) -> list[Candidate]:
    """Fill recoverable legacy locators, re-judge choose labels, and attach frame facts."""
    return [_apply_one(item, index) for item in candidates]


def _apply_one(candidate: Candidate, index: BaselineIndex) -> Candidate:
    if "legacy" not in candidate.case.tags:
        return candidate
    updated = _with_c0_label(candidate, index)
    found = index.locate(updated.case)
    notes = [note for note in updated.notes if not note.startswith("same_frame:")]
    notes.append(
        f"same_frame:{event_frame_summary(found[0], found[1])}"
        if found is not None
        else "same_frame:same-frame sense_frame unavailable"
    )
    case, recovered = _recovered_case(updated.case, found[1]) if found else (updated.case, [])
    notes.extend(f"source_recovered:{name} from trace meta" for name in recovered)
    if found is not None:
        notes.extend(_step_note(notes, found[1]))
    return updated.model_copy(update={"case": _retagged(case), "notes": notes})


def _step_note(notes: Sequence[str], event: TraceEvent) -> list[str]:
    """Record the trace step of a located legacy call when the case lacks one."""
    if any(note.startswith("trace_step:") for note in notes):
        return []
    try:
        return [f"trace_step:{int(event.meta.step)}"] if event.meta.step is not None else []
    except (TypeError, ValueError):
        return []


def _retagged(case: NodeCase) -> NodeCase:
    """Recompute the source_incomplete marker from the case's current fields."""
    tags = [tag for tag in case.tags if tag != "source_incomplete"]
    if missing_source_fields(case) or "trace_missing" in tags:
        tags.append("source_incomplete")
    return case.model_copy(update={"tags": sorted(set(tags))})


def _with_c0_label(candidate: Candidate, index: BaselineIndex) -> Candidate:
    if candidate.case.node != "choose":
        return candidate
    pair = index.locate_pair(candidate.case)
    if pair is None:
        return candidate
    hit = c0_label_and_evidence(pair)
    if hit is None:
        return candidate
    label, evidence, _ = hit
    case = candidate.case
    tags = {tag for tag in case.tags if tag != "fails_new_rules"} | {"rule_C0"}
    relabelled = case.model_copy(
        update={
            "label": label,
            "label_review": case.label_review.model_copy(update={"evidence": list(evidence)}),
            "tags": sorted(tags),
        }
    )
    relabelled.assert_prompt_is_unleaked()
    notes = [note for note in candidate.notes if not note.startswith("fails_new_rules:")] + [
        "rule_change:C0 re-judgement replaced the frozen legacy predicate"
    ]
    return Candidate(
        case=relabelled,
        rule_id="C0",
        proposed=label,
        needs_human_check=False,
        notes=notes,
    )


def _recovered_case(case: NodeCase, event: TraceEvent) -> tuple[NodeCase, list[str]]:
    source = case.source
    updates: dict[str, object] = {}
    recovered: list[str] = []
    if source.task_id in _UNKNOWN and event.meta.task_id:
        updates["task_id"] = event.meta.task_id
        recovered.append("task_id")
    if source.trace_uuid in _UNKNOWN:
        updates["trace_uuid"] = event.uuid
        recovered.append("trace_uuid")
    if source.trace_file in _UNKNOWN:
        updates["trace_file"] = event.file
        recovered.append("trace_file")
    if source.trace_seq == 0 and event.seq:
        updates["trace_seq"] = event.seq
        recovered.append("trace_seq")
    return case.model_copy(update={"source": source.model_copy(update=updates)}), recovered


__all__ = ["BaselineIndex", "apply_source_evidence", "missing_source_fields"]
