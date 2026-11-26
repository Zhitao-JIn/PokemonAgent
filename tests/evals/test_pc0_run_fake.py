"""Exercise every repetition through the actual background reader and local trace."""

from datetime import date
from pathlib import Path

import pytest

from evals.memory_select import solve_reference
from evals.memory_select.cost import ModelTurn, Usage
from evals.memory_select.report import ReportHeader, build_report
from evals.memory_select.run import MODEL, run_selections
from evals.memory_select.verify_dataset import VerifiedDataset, verify_dataset
from pokemon_agent.direct.trace import TraceTool
from pokemon_agent.mcpclient import MemlabTool
from pokemon_agent.mcpclient.memlab_tool import RetrieveResult
from scripts.convert_memory_seeds import load_seed
from tests._harness_fixtures.memlab import FakeMemlabMcpTool

ROOT = Path(__file__).resolve().parents[2] / "evals/dataset/memory_select/v20261126_1203"
HEADER = ReportHeader(
    dataset_version=ROOT.name,
    library_hash="fake-library",
    scorer_version="fake-scorer",
    memlab_version="v3",
    prompt_version="fake-prompt",
    model=MODEL,
    date=date(2026, 11, 26),
)


class ReferenceRemote(FakeMemlabMcpTool):
    def __init__(self, dataset: VerifiedDataset, cost: float) -> None:
        super().__init__()
        self.ledger: list[ModelTurn] = []
        self._cost = cost
        self._answers = {
            case.task.situation: solve_reference(case.task, case.reference, [])
            for case in dataset.cases
        }

    def agent_retrieve(self, task: str, instructions: str = "") -> RetrieveResult:
        self.script = self._answers[task]
        reply = super().agent_retrieve(task, instructions)
        self.ledger.append(
            ModelTurn(
                run=f"fake-{len(self.ledger)}",
                purpose="retrieve",
                model=MODEL,
                usage=Usage(input_tokens=10, output_tokens=3, cost_usd=self._cost),
            )
        )
        return reply


@pytest.fixture
def dataset() -> VerifiedDataset:
    return verify_dataset(ROOT, strict_audit=True)


def test_pc0_runner_preserves_all_reference_repeats(
    dataset: VerifiedDataset,
    tmp_path: Path,
) -> None:
    remote = ReferenceRemote(dataset, 0)
    load_seed(ROOT / "libraries" / "shared-main", remote)
    trace = TraceTool.build(trace_root=tmp_path)

    result = run_selections(
        dataset.cases,
        MemlabTool(remote),
        trace,
        HEADER,
        budget_usd=0.69,
        ledger=lambda: remote.ledger,
    )
    report = build_report(
        HEADER, result.attempts, dataset.cases, target_selects=90, stop_reason=result.stop_reason
    )

    assert result.stop_reason is None
    assert len(result.attempts) == len(dataset.cases) * 3 == len(trace.read_events())
    for index, attempt in enumerate(result.attempts):
        case = dataset.cases[index // 3]
        assert attempt.record.task_id == case.task.task_id
        assert attempt.record.repeat_index == index % 3
        assert attempt.record.selected_keys == case.reference.must_select
        assert attempt.record.status == ("ok" if case.reference.must_select else "empty")
    assert report.fault_rate == 0
    assert report.costs.observed.input_tokens == 900
    for metrics in report.metrics_by_repeat.values():
        assert metrics.overall.recall_at_3 == metrics.overall.mrr_at_3 == 1
        assert metrics.overall.hub_rate_at_3 == 0


def test_pc0_runner_stops_at_the_ledger_budget(
    dataset: VerifiedDataset,
    tmp_path: Path,
) -> None:
    remote = ReferenceRemote(dataset, 0.23)
    load_seed(ROOT / "libraries" / "shared-main", remote)

    result = run_selections(
        dataset.cases,
        MemlabTool(remote),
        TraceTool.build(trace_root=tmp_path),
        HEADER,
        budget_usd=0.69,
        ledger=lambda: remote.ledger,
    )
    report = build_report(
        HEADER, result.attempts, dataset.cases, target_selects=90, stop_reason=result.stop_reason
    )

    assert len(result.attempts) == len(remote.ledger) == 3
    assert report.stop_reason == "runner spend limit: USD 0.69"
    assert report.costs.observed.cost_usd == pytest.approx(0.69)
