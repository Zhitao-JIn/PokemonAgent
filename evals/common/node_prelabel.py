"""Mine node candidates, carry confirmed reviews forward, and write the round bundle."""

from __future__ import annotations

import argparse
from collections import Counter
from collections.abc import Mapping, Sequence
from pathlib import Path

from evals.choose_node.dataset.build.migrate import migrate_legacy_choose
from evals.common.node_prelabel_act_codes import (
    act_code_lines,
    classify_act_code,
    count_act_codes,
)
from evals.common.node_prelabel_bundle import write_candidate_bundle
from evals.common.node_prelabel_carry import ReviewLedger
from evals.common.node_prelabel_choose import build_choose_candidates
from evals.common.node_prelabel_judge import build_judge_candidates
from evals.common.node_prelabel_models import Candidate
from evals.common.node_prelabel_quota import audit_lines, quota_lines, select_candidates
from evals.common.node_prelabel_sources import BaselineIndex, apply_source_evidence
from evals.common.node_scan_collect import _load_inputs, _select_runs
from evals.common.node_scan_config import PROJECT_ROOT
from evals.common.node_scan_models import Attempt, RunInput
from evals.common.node_trace import pair_node_calls, read_run_trace
from evals.judge_node.dataset.build.migrate import migrate_legacy_judge


def main() -> int:
    """Run deterministic mining, keep rejected ids out, and write the pending bundle."""
    arguments = _parser().parse_args()
    ledger = _ledger(arguments.output)
    composition, attempts = _load_inputs()
    specs = _select_runs(composition)
    lookup = {(item.baseline, item.sample_id, item.time_index): item for item in attempts}
    choose_legacy = migrate_legacy_choose()
    judge_legacy = migrate_legacy_judge()
    index = _legacy_index(specs, [*choose_legacy, *judge_legacy])
    choose_mined, judge_mined, failures, codes = _scanned(specs, lookup)
    choose_legacy = apply_source_evidence(choose_legacy, index)
    judge_legacy = apply_source_evidence(judge_legacy, index)
    carried_choose = ledger.carried("choose")
    carried_judge = ledger.carried("judge")
    choose = select_candidates(
        _unrejected([*choose_legacy, *choose_mined], ledger.rejected),
        "choose",
        15,
        carried=carried_choose,
    )
    judge = select_candidates(
        _unrejected([*judge_legacy, *judge_mined], ledger.rejected),
        "judge",
        15,
        carried=carried_judge,
    )
    new_choose = _new_only(choose, carried_choose)
    new_judge = _new_only(judge, carried_judge)
    gaps = quota_lines(choose, judge, carried_choose, carried_judge, _rule_counts(new_choose))
    audits = audit_lines(new_choose, new_judge, failures, _code_summary(codes))
    write_candidate_bundle(
        arguments.output,
        new_choose,
        new_judge,
        carried_choose=carried_choose,
        carried_judge=carried_judge,
        rejected_count=len(ledger.rejected),
        gap_lines=gaps,
        audit_lines=audits,
        act_code_lines=act_code_lines(codes, len(specs)),
    )
    print(
        f"[node-prelabel] carried choose={len(carried_choose)} judge={len(carried_judge)}; "
        f"new choose={len(new_choose)} judge={len(new_judge)} "
        f"to {arguments.output.as_posix()}"
    )
    return 0


def _ledger(output: Path) -> ReviewLedger:
    canonical = output.parent / "review_result.json"
    decisions = canonical if canonical.exists() else output / "review_result.json"
    return ReviewLedger.load(decisions, [output / "choose.jsonl", output / "judge.jsonl"])


def _unrejected(candidates: Sequence[Candidate], rejected: set[str]) -> list[Candidate]:
    return [item for item in candidates if item.case.case_id not in rejected]


def _new_only(selected: Sequence[Candidate], carried: Sequence[Candidate]) -> list[Candidate]:
    carried_ids = {item.case.case_id for item in carried}
    return [item for item in selected if item.case.case_id not in carried_ids]


def _rule_counts(new_candidates: Sequence[Candidate]) -> Counter[str]:
    return Counter(item.rule_id for item in new_candidates)


def _scanned(
    specs: Sequence[RunInput], lookup: Mapping[tuple[str, str, int], Attempt]
) -> tuple[list[Candidate], list[Candidate], list[str], Counter[str]]:
    choose: list[Candidate] = []
    judge: list[Candidate] = []
    failures: list[str] = []
    codes: Counter[str] = Counter()
    for index, spec in enumerate(specs, start=1):
        trace = read_run_trace(spec.directory, progress=False)
        failures.extend(f"{failure.file}: {failure.error_type}" for failure in trace.parse_failures)
        pairs = pair_node_calls(trace)
        run_id = trace.run_id or spec.directory.name
        codes.update(count_act_codes(trace))
        choose.extend(build_choose_candidates(spec, run_id, trace, pairs.choose_calls))
        attempt = lookup.get((spec.baseline, spec.sample_id, spec.time_index))
        if attempt is not None:
            judge.extend(build_judge_candidates(spec, run_id, attempt, trace, pairs.judge_calls))
        if index % 20 == 0 or index == len(specs):
            print(f"[node-prelabel] {index}/{len(specs)} runs", flush=True)
    return choose, judge, failures, codes


def _legacy_index(specs: Sequence[RunInput], legacy: Sequence[Candidate]) -> BaselineIndex:
    wanted = {(item.case.source.sample_id, item.case.source.time_index) for item in legacy}
    return BaselineIndex.from_specs(specs, wanted)


def _code_summary(counts: Mapping[str, int]) -> str:
    classes: Counter[str] = Counter()
    for code, value in counts.items():
        if ":" not in code:
            classes[classify_act_code(code)] += value
    order = (
        "deterministic_rejection",
        "not_sampled",
        "needs_human_check",
        "execution_or_interrupt",
        "no_code",
    )
    return ", ".join(f"{name}={classes[name]}" for name in order)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Mine and migrate node case candidates")
    parser.add_argument(
        "--output",
        type=Path,
        default=PROJECT_ROOT / ".tmp" / "node_set" / "candidates",
        help="Candidate output directory",
    )
    return parser


__all__ = ["main"]


if __name__ == "__main__":
    raise SystemExit(main())
