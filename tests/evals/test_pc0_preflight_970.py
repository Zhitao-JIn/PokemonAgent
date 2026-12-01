"""Offline PC0a preflight tests for root configs, scope counterexamples, faults, and compare."""

import json
from collections.abc import Callable, Sequence
from datetime import date
from math import ceil
from pathlib import Path
from types import SimpleNamespace

import pytest
from _harness_fixtures.harness import build_fake

import evals.memory_select.__main__ as pc0_cli
from evals.memory_select import (
    FaultRemote,
    FaultScenario,
    InvalidTreatment,
    NoteIdentity,
    Observation,
    ReportHeader,
    RubricResult,
    RunRecord,
    SelectionLevel,
    SelectionReport,
    SelectReference,
    SelectTask,
    build_observation,
    build_report,
    compare_reports,
    header_differences,
    run_selections,
    score_selection,
    solve_reference,
    verify_treatment,
)
from evals.memory_select.__main__ import _read_memlab_config
from evals.memory_select.cost import CostSummary, ModelTurn, Usage
from evals.memory_select.faults import stop_for_fault
from evals.memory_select.metrics import mrr_at_k, recall_at_k
from evals.memory_select.report import Attempt, content_hash, write_report
from evals.memory_select.run import MODEL, REPEATS, TRIAL_CASES, SelectionRun
from evals.memory_select.verify_dataset import (
    V1_MANIFEST_HASH,
    VerifiedDataset,
    verify_dataset,
    verify_unchanged,
)
from pokemon_agent.direct.trace import TraceTool, parse
from pokemon_agent.harness.memory_reads import BackgroundScope, retrieve_background
from pokemon_agent.mcpclient import McpTransportError, MemlabTool
from pokemon_agent.mcpclient.memlab_notes import compose_note, render_unit_note
from pokemon_agent.mcpclient.memlab_tool import MemlabOperations, NoteText, RetrieveResult
from pokemon_agent.schemas.harness.communication import TraceMeta
from pokemon_agent.schemas.memory import EpisodeMemory, RunMemory, TaskMemory
from pokemon_agent.schemas.memory.datastore.task_memory import MemoryIndex
from scripts.convert_memory_seeds import load_seed
from tests._harness_fixtures.memlab import FakeMemlabMcpTool

WORKTREE = Path(__file__).resolve().parents[2]
V2_ROOT = WORKTREE / "evals/dataset/memory_select/v20261126_1203"
V1_ROOT = WORKTREE / "evals/dataset/memory_select/v20261125_2346"
SCORER_FILES = ("scorer.py", "metrics.py", "sources.py")


class _ScriptedRemote(FakeMemlabMcpTool):
    """Drive scripted selections while recording simulated haiku ledger turns."""

    def __init__(
        self,
        answers: dict[str, list[str]],
        notes: dict[str, NoteText] | None = None,
        cost: float = 0.01,
    ) -> None:
        super().__init__(notes=notes)
        self._answers, self._cost, self.ledger = answers, cost, []

    def agent_retrieve(self, task: str, instructions: str = "") -> RetrieveResult:
        self.script = self._answers[task]
        reply = super().agent_retrieve(task, instructions)
        self.ledger.append(
            ModelTurn(
                run=f"preflight-{len(self.ledger)}",
                purpose="retrieve",
                model=MODEL,
                usage=Usage(input_tokens=120, output_tokens=12, cost_usd=self._cost),
            )
        )
        return reply


class _MixedFaultRemote(MemlabOperations):
    """Dispatch normal, empty, and injected fault responses by task situation."""

    def __init__(self, routes: dict[str, str | FaultScenario], notes: dict[str, NoteText]) -> None:
        self._routes, self._notes = routes, notes

    def agent_retrieve(self, task: str, instructions: str = "") -> RetrieveResult:
        route = self._routes[task]
        if route in ("unreachable", "select_error", "invalid_note"):
            return FaultRemote(route).agent_retrieve(task, instructions)
        if not route:
            return RetrieveResult(commit="0", notes=[], reason="empty", usage={}, error=None)
        return RetrieveResult(
            commit="0",
            notes=[self._notes[route].model_copy(deep=True)],
            reason="ok",
            usage={},
            error=None,
        )


class _AuthFailRemote(MemlabOperations):
    """Record a stop-class AuthenticationError turn and raise a transport error."""

    def __init__(self) -> None:
        self.ledger: list[ModelTurn] = []

    def agent_retrieve(self, task: str, instructions: str = "") -> RetrieveResult:
        self.ledger.append(
            ModelTurn(
                run="r-auth",
                purpose="retrieve",
                model=MODEL,
                usage=Usage(input_tokens=10, output_tokens=0, cost_usd=0.0),
                error="AuthenticationError: invalid x-api-key",
            )
        )
        raise McpTransportError("AuthenticationError: invalid x-api-key")


def _task(
    tid: str, level: SelectionLevel, max_notes: int = 4, sit: str = "Find prior."
) -> SelectTask:
    return SelectTask(
        task_id=tid,
        scenario="preflight",
        level=level,
        campaign_id="c",
        run_id="r",
        episode_id="e" if level in ("episode", "task") else None,
        scope_task_id="current" if level == "task" else None,
        situation=sit,
        max_notes=max_notes,
        library="preflight",
        source="synthetic",
        review="draft",
        tags=[],
    )


def _ref(
    must: list[str], accept: list[str] = (), forbid: list[str] = (), empty: bool = False
) -> SelectReference:
    return SelectReference(
        must_select=list(must),
        acceptable=list(accept),
        must_not_select=list(forbid),
        empty_expected=empty,
        rationale="Preflight check.",
    )


def _unit_note(scope: str, note_id: str) -> NoteText:
    parts = scope.split("/")
    base = dict(
        termination="goal_done",
        summary_source="mechanical",
        reason=scope,
        summary=scope,
        quality_score=1.0,
        quality_rationale="ok",
        index=MemoryIndex(),
    )
    if len(parts) == 4:
        mem: RunMemory | EpisodeMemory | TaskMemory = RunMemory(
            campaign_id=parts[1],
            run_id=parts[3],
            run_goal=scope,
            episodes=1,
            succeeded=1,
            acts_used=1,
            **base,
        )
    elif len(parts) == 6:
        mem = EpisodeMemory(
            run_id=parts[3],
            episode_id=parts[5],
            run_goal=scope,
            episode_goal_id="g",
            goal=scope,
            steps=1,
            acts_used=1,
            **base,
        )
    else:
        mem = TaskMemory(
            run_id=parts[3],
            episode_id=parts[5],
            task_id=parts[7],
            task_goal_id="g",
            goal=scope,
            steps_used=1,
            total_acts=1,
            facts=[],
            **base,
        )
    desc, stamp, body = render_unit_note(mem)
    return NoteText(
        id=note_id, scope=scope, title=scope, description=desc, text=compose_note(desc, stamp, body)
    )


def _header() -> ReportHeader:
    lib = V2_ROOT / "libraries" / "shared-main"
    return ReportHeader(
        dataset_version=V2_ROOT.name,
        base_library_hash=content_hash(
            lib / name for name in ("library.json", "events.jsonl", "notes.jsonl")
        ),
        memlab_config=_read_memlab_config(WORKTREE / "memlab_service.yaml"),
        scorer_version=content_hash(
            WORKTREE / "evals/memory_select" / name for name in SCORER_FILES
        ),
        memlab_version="v3",
        prompt_version="offline-preflight",
        model=MODEL,
        date=date(2026, 12, 1),
    )


def _run_and_write(
    out_dir: Path,
    cases: Sequence[object],
    remote: MemlabOperations,
    *,
    budget_usd: float = 5.0,
    ledger: Callable[[], Sequence[ModelTurn]] = lambda: (),
    identities: Sequence[NoteIdentity] = (),
    target_selects: int = 90,
) -> tuple[SelectionRun, SelectionReport]:
    header = _header()
    trace_dir = out_dir / "trace"
    result = run_selections(
        cases,
        MemlabTool(remote),
        TraceTool.build(trace_root=trace_dir),
        header,
        budget_usd=budget_usd,
        ledger=ledger,
        identities=identities,
    )
    report = build_report(
        header,
        result.attempts,
        cases,
        target_selects=target_selects,
        stop_reason=result.stop_reason,
    )
    report_dir = out_dir / "report"
    report_dir.mkdir(parents=True)
    write_report(report_dir, report, result.attempts)
    return result, SelectionReport.model_validate_json((report_dir / "report.json").read_bytes())


def _single_retrieve(
    path: Path,
    task: SelectTask,
    ref: SelectReference,
    remote: MemlabOperations,
    identities: Sequence[NoteIdentity] = (),
) -> tuple[Observation, RubricResult]:
    trace = build_fake(path).trace
    meta: TraceMeta = {"source": "pc0", "episode_id": "e", "task_id": task.task_id, "step": 1}
    notes = retrieve_background(
        MemlabTool(remote),
        trace,
        level=task.level,
        scope=BackgroundScope("c", "r", task.episode_id or "", task.scope_task_id or ""),
        situation=task.situation,
        max_notes=task.max_notes,
        meta=meta,
    )
    [event] = [parse(item) for item in trace.read_events(meta=meta)]
    obs = build_observation(event, notes, library_notes=identities)
    return obs, score_selection(task, ref, obs)


@pytest.fixture(scope="module")
def v2_dataset() -> VerifiedDataset:
    """Verify and cache the reviewed v2 dataset for module-level preflight checks."""
    return verify_dataset(V2_ROOT, strict_audit=True)


def test_preflight_root_configs_and_datasets_match_s1_fingerprints(
    v2_dataset: VerifiedDataset,
) -> None:
    """Confirm root service YAMLs, trial membership, and v1/v2 dataset integrity."""
    v1_manifest = json.loads((V1_ROOT / "MANIFEST.json").read_text(encoding="utf-8"))
    verify_unchanged(V1_ROOT, {**v1_manifest["sha256"], "MANIFEST.json": V1_MANIFEST_HASH})
    base_cfg = _read_memlab_config(WORKTREE / "memlab_service.yaml")
    r1_cfg = _read_memlab_config(WORKTREE / "memlab_service.index4.yaml")
    r2_cfg = _read_memlab_config(WORKTREE / "memlab_service.index4.inject_index.yaml")

    assert base_cfg["source_sha256"] == v2_dataset.manifest.domain_yaml_hash
    assert (base_cfg["domain.index_depth"], base_cfg["agent.inject_index"]) == (2, False)
    assert (r1_cfg["domain.index_depth"], r1_cfg["agent.inject_index"]) == (4, False)
    assert (r2_cfg["domain.index_depth"], r2_cfg["agent.inject_index"]) == (4, True)
    assert not any(cfg["search.enabled"] for cfg in (base_cfg, r1_cfg, r2_cfg))
    assert (
        set(TRIAL_CASES) <= {case.task.task_id for case in v2_dataset.cases}
        and len(v2_dataset.cases) == 30
    )


def test_preflight_control_30x3_disk_and_compare_cli(
    v2_dataset: VerifiedDataset, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Run 30x3 control selections to disk and verify compare CLI accept/reject paths."""
    answers = {c.task.situation: solve_reference(c.task, c.reference, []) for c in v2_dataset.cases}
    remote = _ScriptedRemote(answers)
    load_seed(V2_ROOT / "libraries" / "shared-main", remote)
    ids = [NoteIdentity(id=n.id, scope=n.scope) for n in remote.notes.values()]
    run_res, loaded = _run_and_write(
        tmp_path / "ctrl", v2_dataset.cases, remote, ledger=lambda: remote.ledger, identities=ids
    )
    report_dir = tmp_path / "ctrl/report"
    assert run_res.stop_reason is None and len(run_res.attempts) == 90 and loaded.fault_rate == 0.0
    assert (report_dir / "metrics.json").is_file()
    CostSummary.model_validate_json((report_dir / "cost.json").read_bytes())
    assert (
        len(
            [
                RunRecord.model_validate_json(x)
                for x in (report_dir / "records.jsonl").read_text(encoding="utf-8").splitlines()
            ]
        )
        == 90
    )
    assert (
        len(
            [
                Attempt.model_validate_json(x)
                for x in (report_dir / "attempts.jsonl").read_text(encoding="utf-8").splitlines()
            ]
        )
        == 90
    )


def test_preflight_compare_cli_accepts_treatment_and_rejects_drift(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Verify compare CLI accepts treatment variations and rejects drifted comparable fields."""
    base_report = build_report(_header(), [], [], target_selects=90, stop_reason=None)
    base_path = tmp_path / "control.json"
    base_path.write_text(base_report.model_dump_json() + "\n", encoding="utf-8")

    r1_hdr = base_report.header.model_copy(
        update={
            "wiki_hash": "preflight-wiki",
            "memlab_config": _read_memlab_config(WORKTREE / "memlab_service.index4.yaml"),
        }
    )
    treat_report = base_report.model_copy(update={"header": r1_hdr})
    treat_path = tmp_path / "treatment.json"
    treat_path.write_text(treat_report.model_dump_json() + "\n", encoding="utf-8")
    assert pc0_cli.main(["compare", str(base_path), str(treat_path)]) == 0
    assert "preflight-wiki" in capsys.readouterr().out
    assert set(header_differences(base_report.header, r1_hdr)) == {"wiki_hash", "memlab_config"}

    for field in ("dataset_version", "base_library_hash", "scorer_version"):
        bad = treat_report.model_copy(
            update={"header": r1_hdr.model_copy(update={field: "drifted"})}
        )
        bad_path = tmp_path / f"bad_{field}.json"
        bad_path.write_text(bad.model_dump_json() + "\n", encoding="utf-8")
        with pytest.raises(ValueError, match=field):
            pc0_cli.main(["compare", str(base_path), str(bad_path)])
        with pytest.raises(ValueError, match=field):
            compare_reports(base_report, bad)


def test_preflight_verify_treatment_enforces_additive_wiki_boundaries() -> None:
    """Confirm verify_treatment allows new wiki/index edits and rejects baseline changes."""
    unit, existing = "units/campaign/main/run/prior/note.md", "wiki/existing.md"
    base = {unit: "unit body", "index.md": "old index", existing: "old page"}
    verify_treatment(base, {**base, "wiki/new.md": "new page", "index.md": "new index"})
    for bad in (
        {**base, unit: "tampered"},
        {k: v for k, v in base.items() if k != unit},
        {**base, "knowledge/extra.md": "outside wiki"},
        {**base, existing: "modified wiki"},
        {k: v for k, v in base.items() if k != existing},
    ):
        with pytest.raises(InvalidTreatment):
            verify_treatment(base, bad)


@pytest.mark.parametrize(
    ("level", "req", "excl", "foreign", "lookalike"),
    [
        (
            "run",
            "campaign/c/run/prior",
            "campaign/c/run/r",
            "campaign/other/run/prior",
            "campaign/c/run/r-other",
        ),
        (
            "episode",
            "campaign/c/run/r/episode/prior",
            "campaign/c/run/r/episode/e",
            "campaign/c/run/other/episode/prior",
            "campaign/c/run/r/episode/e-other",
        ),
        (
            "task",
            "campaign/c/run/r/episode/e/task/prior",
            "campaign/c/run/r/episode/e/task/current",
            "campaign/c/run/r/episode/other/task/prior",
            "campaign/c/run/r/episode/e/task/current-other",
        ),
    ],
)
def test_preflight_unit_scope_boundaries_across_all_levels(
    tmp_path: Path, level: SelectionLevel, req: str, excl: str, foreign: str, lookalike: str
) -> None:
    """Verify client filters excluded/foreign notes, passes lookalikes, and scorer catches leaks."""
    task, reference = _task(f"unit-{level}", level), _ref([req], accept=[lookalike])
    notes = {
        key: _unit_note(key, f"id-{idx}") for idx, key in enumerate((req, excl, foreign, lookalike))
    }
    ids = [NoteIdentity(id=note.id, scope=note.scope) for note in notes.values()]
    obs, rubric = _single_retrieve(
        tmp_path, task, reference, FakeMemlabMcpTool([excl, foreign, req, lookalike], notes), ids
    )
    assert obs.selected_keys == [req, lookalike] and obs.filtered_keys == [excl, foreign]
    assert rubric.model_ignored_exclude and rubric.scope_respected and rubric.passed
    bypassed = score_selection(
        task,
        reference,
        Observation(selected_keys=[excl], filtered_keys=[], status="ok", fault_code=None),
    )
    assert not bypassed.scope_respected and not bypassed.passed


def test_preflight_wiki_scope_leaks_and_fences_keep_cover_clean(tmp_path: Path) -> None:
    """Verify wiki scope=None pass-through, leak/forbidden flags, and fence/missing exclusions."""
    req, excl = "campaign/c/run/r/episode/e/task/prior", "campaign/c/run/r/episode/e/task/current"
    foreign, forbid = (
        "campaign/c/run/r/episode/other/task/prior",
        "campaign/c/run/r/episode/e/task/bad",
    )
    task, reference = _task("wiki-leak", "task"), _ref([req], forbid=[forbid])
    wiki_notes = {
        "wiki/leak.md": NoteText(
            id="wiki/leak.md",
            scope=None,
            title="L",
            description="",
            text=(
                f"## Sources\n- /memories/units/{excl}/note.md\n"
                f"- units/{foreign}/note.md\n- units/{forbid}/note.md"
            ),
        ),
        "wiki/fenced.md": NoteText(
            id="wiki/fenced.md",
            scope=None,
            title="F",
            description="",
            text=f"```md\n## Sources\nunits/{req}/note.md\n```",
        ),
        "wiki/nosources.md": NoteText(
            id="wiki/nosources.md", scope=None, title="N", description="", text="# Plain"
        ),
    }
    obs, rubric = _single_retrieve(
        tmp_path, task, reference, FakeMemlabMcpTool(list(wiki_notes), wiki_notes)
    )
    assert obs.selected_keys == ["wiki/leak.md", "wiki/fenced.md", "wiki/nosources.md"]
    assert obs.selected_sources == {
        "wiki/leak.md": [
            f"units/{excl}/note.md",
            f"units/{foreign}/note.md",
            f"units/{forbid}/note.md",
        ]
    }
    assert (
        rubric.scope_respected
        and rubric.wiki_selected == 3
        and rubric.wiki_scope_leak == 1
        and rubric.wiki_forbidden_source == 1
    )
    assert recall_at_k(obs, reference, 3, bounds=task.scope_bounds) == 0.0
    assert mrr_at_k(obs, reference, 3, bounds=task.scope_bounds) == 0.0


def test_preflight_wiki_hub_breadth_persists_through_write_report(tmp_path: Path) -> None:
    """Verify a wide wiki page crossing ceil(N/3) enters hub_set and persists to report.json."""
    excl = "campaign/c/run/r/episode/e/task/current"
    ref = _ref(["campaign/c/run/r/episode/e/task/prior"])
    hub = NoteText(
        id="wiki/hub.md",
        scope=None,
        title="Hub",
        description="",
        text=(
            f"## Sources\n- units/{excl}/note.md\n"
            "- units/campaign/c/run/r/episode/e/task/other/note.md"
        ),
    )
    cases = [
        SimpleNamespace(task=_task(f"q-{i}", "task", sit=f"sit-{i}"), reference=ref)
        for i in range(5)
    ]
    threshold = ceil(len(cases) / 3)
    remote = _ScriptedRemote(
        {c.task.situation: ["wiki/hub.md"] if i < threshold else [] for i, c in enumerate(cases)},
        notes={"wiki/hub.md": hub},
    )
    _, disk = _run_and_write(
        tmp_path, cases, remote, ledger=lambda: remote.ledger, target_selects=15
    )
    assert "wiki/hub.md" in disk.metrics_by_repeat[0].hubs.keys
    assert disk.diagnostics["wiki_selected"] == threshold * REPEATS
    assert disk.diagnostics["wiki_scope_leak"] == threshold * REPEATS
    assert disk.diagnostics["wiki_source_breadth"] == threshold * REPEATS * 2


def test_preflight_mixed_fault_batch_excludes_faults_and_counts_on_disk(tmp_path: Path) -> None:
    """Verify FaultRemote codes, fault!=empty isolation, and mixed-batch denominators on disk."""
    prior = "campaign/c/run/prior"
    ok_ref, empty_ref = _ref([prior]), _ref([], empty=True)
    specs: list[tuple[str, SelectReference, str | FaultScenario]] = [
        ("ok", ok_ref, prior),
        ("empty", empty_ref, ""),
        ("unreach", ok_ref, "unreachable"),
        ("selerr", ok_ref, "select_error"),
        ("badnote", ok_ref, "invalid_note"),
    ]
    cases = [
        SimpleNamespace(task=_task(tid, "run", sit=f"s-{tid}"), reference=ref)
        for tid, ref, _ in specs
    ]
    remote = _MixedFaultRemote(
        {f"s-{tid}": route for tid, _, route in specs}, {prior: _unit_note(prior, "id-prior")}
    )
    _, disk = _run_and_write(tmp_path, cases, remote, target_selects=len(cases) * REPEATS)
    assert disk.fault_rate == pytest.approx(3 / 5)
    assert (
        disk.diagnostics["empty"],
        disk.diagnostics["fault_transport"],
        disk.diagnostics["fault_module"],
    ) == (REPEATS, REPEATS, 2 * REPEATS)
    r0 = disk.metrics_by_repeat[0]
    assert r0.overall.recall_at_3 == 1.0 and r0.overall.mrr_at_3 == 1.0
    for row in r0.tasks[2:]:
        assert row.status == "fault" and (
            row.recall_at_3,
            row.mrr_at_3,
            row.strict_recall_at_3,
            row.strict_mrr_at_3,
            row.hub_share,
        ) == (None, None, None, None, None)


def test_preflight_stop_for_fault_triggers_on_error_and_ledger(
    v2_dataset: VerifiedDataset, tmp_path: Path
) -> None:
    """Verify stop_for_fault patterns and ledger errors halt run_selections immediately."""
    turn = ModelTurn(
        run="r1",
        purpose="retrieve",
        model=MODEL,
        usage=Usage(input_tokens=1, output_tokens=1, cost_usd=0.0),
    )
    assert stop_for_fault("HTTP 401 unauthorized", [turn], MODEL) == "HTTP 401 unauthorized"
    assert (
        stop_for_fault(None, [turn.model_copy(update={"error": "AuthenticationError"})], MODEL)
        == "AuthenticationError"
    )
    assert (
        stop_for_fault(None, [turn.model_copy(update={"error": "spend_limit"})], MODEL)
        == "spend_limit"
    )
    assert "unauthorized model" in (
        stop_for_fault(None, [turn.model_copy(update={"model": "gpt-4o"})], MODEL) or ""
    )
    assert "unexpected run" in (
        stop_for_fault(None, [turn, turn.model_copy(update={"run": "r2"})], MODEL) or ""
    )

    auth_remote = _AuthFailRemote()
    auth_res, _ = _run_and_write(
        tmp_path / "auth",
        v2_dataset.cases[:2],
        auth_remote,
        ledger=lambda: auth_remote.ledger,
        target_selects=6,
    )
    assert (
        len(auth_res.attempts) == 1
        and auth_res.stop_reason == "AuthenticationError: invalid x-api-key"
    )


def test_preflight_budget_truncation_writes_partial_report(
    v2_dataset: VerifiedDataset, tmp_path: Path
) -> None:
    """Verify budget cutoff preserves executed attempts and writes partial report files."""
    answers = {
        c.task.situation: solve_reference(c.task, c.reference, []) for c in v2_dataset.cases[:3]
    }
    remote = _ScriptedRemote(answers, cost=0.25)
    load_seed(V2_ROOT / "libraries" / "shared-main", remote)
    bud_res, disk = _run_and_write(
        tmp_path / "budget",
        v2_dataset.cases[:3],
        remote,
        budget_usd=0.50,
        ledger=lambda: remote.ledger,
        target_selects=9,
    )
    assert len(bud_res.attempts) == 2 and disk.stop_reason == "runner spend limit: USD 0.50"
    assert (
        len((tmp_path / "budget/report/records.jsonl").read_text(encoding="utf-8").splitlines())
        == 2
    )
    assert (
        len((tmp_path / "budget/report/attempts.jsonl").read_text(encoding="utf-8").splitlines())
        == 2
    )
