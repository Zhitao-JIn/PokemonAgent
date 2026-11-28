"""Exercise every repetition through the actual background reader and local trace."""

from datetime import date
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace

import pytest

import evals.memory_select.__main__ as pc0_cli
from evals.memory_select import LiveSettings, RunRecord, solve_reference
from evals.memory_select.cost import ModelTurn, Usage
from evals.memory_select.report import ReportHeader, build_report
from evals.memory_select.run import MODEL, run_selections
from evals.memory_select.verify_dataset import VerifiedDataset, verify_dataset
from pokemon_agent.direct.trace import TraceTool
from pokemon_agent.mcpclient import MemlabTool
from pokemon_agent.mcpclient.memlab_tool import NoteText, RetrieveResult
from scripts.convert_memory_seeds import load_seed
from tests._harness_fixtures.memlab import FakeMemlabMcpTool

ROOT = Path(__file__).resolve().parents[2] / "evals/dataset/memory_select/v20261126_1203"
SERVICE_CONFIG = (
    "data_root: .tmp/memlab-data\n"
    "domain:\n"
    "  purpose: Test service\n"
    "  levels: [campaign, run, episode, task]\n"
    "  index_depth: 2\n"
    "search:\n"
    "  enabled: false\n"
    "llm:\n"
    "  model: claude-haiku-5-5\n"
)
HEADER = ReportHeader(
    dataset_version=ROOT.name,
    base_library_hash="fake-library",
    scorer_version="fake-scorer",
    memlab_version="v3",
    prompt_version="fake-prompt",
    model=MODEL,
    date=date(2026, 11, 26),
)


def _write_service_config(path: Path, content: str = SERVICE_CONFIG) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return path


def _capture_cli_settings(monkeypatch: pytest.MonkeyPatch, worktree: Path) -> list[LiveSettings]:
    received: list[LiveSettings] = []

    def capture(settings: LiveSettings) -> SimpleNamespace:
        received.append(settings)
        return SimpleNamespace(stop_reason=None)

    monkeypatch.setattr(pc0_cli, "WORKTREE", worktree)
    monkeypatch.setattr(pc0_cli, "run_live", capture)
    return received


def _assert_selected_config_metadata(settings: list[LiveSettings], paths: list[Path]) -> None:
    metadata = [setting.memlab_config for setting in settings]
    assert [value["source_file"] for value in metadata if value is not None] == [
        path.name for path in paths
    ]
    assert [value["source_sha256"] for value in metadata if value is not None] == [
        sha256(path.read_bytes()).hexdigest() for path in paths
    ]
    assert all(
        value is not None
        and set(value)
        == {
            "source_file",
            "source_sha256",
            "domain.index_depth",
            "agent.inject_index",
            "search.enabled",
        }
        and value["domain.index_depth"] == 2
        and value["agent.inject_index"] is False
        and value["search.enabled"] is False
        for value in metadata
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
        assert attempt.record.selected_sources == {}
        assert attempt.record.status == ("ok" if case.reference.must_select else "empty")
    legacy_record = result.attempts[0].record.model_dump(mode="json")
    legacy_record.pop("selected_sources")
    for name in (
        "wiki_selected",
        "wiki_scope_leak",
        "wiki_forbidden_source",
        "wiki_source_breadth",
    ):
        legacy_record["rubric_results"].pop(name)
    assert RunRecord.model_validate(legacy_record) == result.attempts[0].record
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


def test_pc0_runner_records_wiki_paths_and_scores_their_unit_keys(
    dataset: VerifiedDataset, tmp_path: Path
) -> None:
    case = next(case for case in dataset.cases if len(case.reference.must_select) == 1)
    (required,) = case.reference.must_select
    source = f"units/{required}/note.md"
    excluded = f"units/{case.task.scope_bounds.excluded}/note.md"
    key = "wiki/route.md"
    wiki = NoteText(
        id=key,
        scope=None,
        title="Route",
        description="Historical route",
        text=f"# Route\n\n## Sources\n- /memories/{source}\n- {excluded}",
    )
    remote = FakeMemlabMcpTool([key], {key: wiki})
    trace = TraceTool.build(trace_root=tmp_path)

    result = run_selections(
        [case],
        MemlabTool(remote),
        trace,
        HEADER,
        budget_usd=0.69,
        ledger=lambda: (),
    )
    report = build_report(
        HEADER, result.attempts, [case], target_selects=3, stop_reason=result.stop_reason
    )

    assert len(result.attempts) == 3
    for attempt in result.attempts:
        record = RunRecord.model_validate_json(attempt.record.model_dump_json())
        assert record.selected_keys == [key]
        assert record.selected_sources == {key: [source, excluded]}
        assert record.rubric_results.scope_respected
    assert report.metrics["overall"]["recall_at_3"].mean == 1
    assert report.metrics["overall"]["mrr_at_3"].mean == 1
    assert report.metrics["overall"]["strict_recall_at_3"].mean == 0
    assert report.metrics["overall"]["strict_mrr_at_3"].mean == 0
    assert report.diagnostics["wiki_selected"] == 3
    assert report.diagnostics["wiki_scope_leak"] == 3
    assert report.diagnostics["wiki_forbidden_source"] == 0
    assert report.diagnostics["wiki_source_breadth"] == 6


def test_pc0_cli_passes_default_worktree_relative_and_absolute_configs(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    default_config = _write_service_config(tmp_path / "memlab_service.yaml")
    relative_config = _write_service_config(tmp_path / "configs" / "relative.yaml")
    absolute_config = _write_service_config(tmp_path / "absolute.yaml")
    received = _capture_cli_settings(monkeypatch, tmp_path)

    assert pc0_cli.main(["trial"]) == 0
    assert pc0_cli.main(["trial", "--memlab-config", "configs/relative.yaml"]) == 0
    assert (
        pc0_cli.main(
            [
                "full",
                "--confirmed-by-user",
                "--budget-cny",
                "1",
                "--memlab-config",
                str(absolute_config),
            ]
        )
        == 0
    )

    assert [settings.base_config for settings in received] == [
        default_config.resolve(),
        relative_config.resolve(),
        absolute_config.resolve(),
    ]
    _assert_selected_config_metadata(received, [default_config, relative_config, absolute_config])


@pytest.mark.parametrize(
    "config_content",
    [
        None,
        "domain: [",
        "- not-a-mapping\n",
        SERVICE_CONFIG.replace("enabled: false", "enabled: true"),
    ],
    ids=["missing", "invalid_yaml", "root_not_mapping", "search_enabled"],
)
def test_pc0_cli_rejects_invalid_configs_before_running(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    config_content: str | None,
) -> None:
    config_path = tmp_path / "invalid.yaml"
    if config_content is not None:
        _write_service_config(config_path, config_content)
    received = _capture_cli_settings(monkeypatch, tmp_path)

    with pytest.raises(SystemExit) as result:
        pc0_cli.main(["trial", "--memlab-config", str(config_path)])

    assert result.value.code == 2
    assert received == []
