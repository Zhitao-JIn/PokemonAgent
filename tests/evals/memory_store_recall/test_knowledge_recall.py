"""以注入的内存检索回调演示知识检索评测。"""

from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml
from pydantic import ValidationError

import evals.common.memlab_instance as memlab_instance_module
from evals.memory_store_recall.knowledge_recall import (
    BlacklistEntry,
    DuplicateQueryId,
    KnowledgeQuery,
    KnowledgeRecallSolver,
    LibraryManifest,
    RecallHit,
    RecallReport,
    Relevance,
    SampleRef,
    UnknownAtomUUID,
    main,
    read_blacklist,
)
from evals.memory_store_recall.knowledge_retrieval import (
    DEFAULT_SCRATCH_ROOT,
    LibraryAtom,
    read_library,
    retrieve_queries,
)
from evals.paths import REPO_ROOT
from pokemon_agent.knowledge.atom_format import render_atom, render_search_text
from pokemon_agent.schemas.memory.datastore.knowledge_atom import Atom


def _example_queries() -> list[KnowledgeQuery]:
    """构造变长、无答案与语义改写的三条查询。"""
    return [
        KnowledgeQuery(
            query_id="find-exit",
            sample_ref=SampleRef(dataset="example", sample_id="exit", layer="run"),
            scene="walk",
            overlay="none",
            map_id=12,
            goal="走到出口",
            query_text="query for the exit",
            category="变长",
            relevant=[
                Relevance(atom_uuid="door", grade="must"),
                Relevance(atom_uuid="route", grade="must"),
                Relevance(atom_uuid="move", grade="helpful"),
            ],
            gaps=["如何辨认目的地的具体门口"],
            excluded_topics=[],
            note="带缺口的查询仍有库内金标。",
        ),
        KnowledgeQuery(
            query_id="use-medicine",
            sample_ref=SampleRef(dataset="example", sample_id="cure", layer="keyframe"),
            scene="walk",
            overlay="none",
            map_id=1,
            goal="用药解毒",
            query_text="query for medicine",
            category="无答案",
            relevant=[],
            gaps=["解毒药的使用方式"],
            excluded_topics=[],
            note="纯缺口不进入 Recall 或 MRR 分母。",
        ),
        KnowledgeQuery(
            query_id="read-route",
            sample_ref=SampleRef(dataset="example", sample_id="route", layer="task"),
            scene="walk",
            overlay="none",
            map_id=1,
            goal="找到南向路线",
            query_text="query for route",
            category="改写",
            relevant=[Relevance(atom_uuid="route", grade="must")],
            gaps=[],
            excluded_topics=[],
            note="存在库内金标但未命中，计零分。",
        ),
    ]


def test_recall_scores_must_atoms_and_reports_library_gaps_separately() -> None:
    queries = _example_queries()
    rankings = {
        "query for the exit": [
            RecallHit(atom_uuid="move", content="可以移动", score=0.8),
            RecallHit(atom_uuid="door", content="门", score=0.5),
        ],
        "query for medicine": [RecallHit(atom_uuid="move", content="移动", score=None)],
        "query for route": [],
    }

    def recall(query_text: str, limit: int) -> list[RecallHit]:
        """根据查询文本返回事先准备好的有序命中。"""
        assert limit == 5
        return rankings[query_text]

    topics = {"door": "travel", "route": "travel", "move": "movement"}

    ticks = iter([0.0, 0.010, 0.100, 0.120, 0.200, 0.230])
    report = KnowledgeRecallSolver(recall, clock=lambda: next(ticks)).evaluate(queries, topics)

    assert report.overall.scored_query_count == 2
    assert report.overall.recall_at_5 == 0.25
    assert report.overall.mrr == 0.25
    assert report.overall.mean_knowledge_chars == pytest.approx(7 / 3)
    assert report.overall.max_knowledge_chars == 5
    assert report.overall.hubs[0].atom_uuid == "move"
    assert report.overall.hubs[0].rate == pytest.approx(2 / 3)
    assert report.by_layer["run"].recall_at_5 == 0.5
    assert report.by_layer["task"].recall_at_5 == 0
    assert report.by_topic["travel"].recall_at_5 == 0.25
    assert report.by_topic["movement"].recall_at_5 is None
    assert report.overall.gap_query_count == report.overall.gap_count == 2
    assert [gap.query_id for gap in report.gaps] == ["find-exit", "use-medicine"]
    assert report.queries[1].recall_at_5 is None
    assert report.queries[0].hits[1].score == 0.5
    assert report.overall.mean_returned_count == 1
    assert report.overall.no_answer_empty_rate == 0
    assert report.overall.no_answer_false_returns == 1
    assert report.overall.latency_p50_ms == pytest.approx(20)
    assert report.overall.latency_p95_ms == pytest.approx(29)
    assert report.by_layer["keyframe"].latency_p95_ms == pytest.approx(20)
    assert report.by_category["无答案"].query_count == 1
    assert report.by_category["专名"].query_count == 0


def test_blacklist_excludes_scoped_gold_and_hits_before_scoring(tmp_path: Path) -> None:
    """通过公开加载器读取样本排除和全局排除。"""
    path = tmp_path / "blacklist.json"
    assert read_blacklist(path) == []
    path.write_text(
        '[{"atom_uuid":"route","reason":"sample overlap","sample_ids":["example/route"]},'
        '{"atom_uuid":"move","reason":"all samples","sample_ids":"*"}]',
        encoding="utf-8",
    )
    queries = _example_queries()
    hits = [RecallHit(atom_uuid=atom, content=atom, score=0.5) for atom in ("route", "move")]
    topics = {"door": "travel", "route": "travel", "move": "movement"}

    report = KnowledgeRecallSolver(lambda _text, _limit: hits).evaluate(
        queries, topics, read_blacklist(path)
    )

    assert report.blacklist.excluded_hits == 4
    assert report.blacklist.excluded_must == 1
    assert report.blacklist.affected_query_ids == [query.query_id for query in queries]
    assert report.queries[0].must == ["door", "route"]
    assert report.queries[0].helpful == []
    assert report.queries[0].recall_at_5 == 0.5
    assert report.queries[2].recall_at_5 is None
    assert report.queries[2].category == "改写"
    assert report.overall.scored_query_count == 1
    assert report.overall.no_answer_false_returns == 1


@pytest.mark.parametrize("category", ["无答案", "变长"])
def test_category_must_cardinality_is_validated(category: str) -> None:
    """无答案和变长均拒绝只有一个 must 的查询。"""
    fields = _example_queries()[2].model_dump()
    fields["category"] = category

    with pytest.raises(ValidationError, match="category_must_mismatch"):
        KnowledgeQuery.model_validate(fields)


def test_references_are_validated_before_recall() -> None:
    """非法查询批次在调用回调前报具名错误。"""
    queries = _example_queries()
    topics = {"door": "travel", "route": "travel", "move": "movement"}

    def recall(_text: str, _limit: int) -> list[RecallHit]:
        """校验失败时回调不可达。"""
        pytest.fail("unexpected recall")

    solver = KnowledgeRecallSolver(recall)
    with pytest.raises(DuplicateQueryId, match="find-exit"):
        solver.evaluate([queries[0], queries[0]], topics)
    with pytest.raises(UnknownAtomUUID, match="route"):
        solver.evaluate([queries[2]], {})
    with pytest.raises(UnknownAtomUUID, match="blacklist"):
        solver.evaluate(
            queries, topics, [BlacklistEntry(atom_uuid="unknown", reason="test", sample_ids="*")]
        )


class _FakeMcpClient:
    """只回放单条预设原子命中的最小 MCP 客户端。"""

    hit_payload: dict[str, object]

    def __init__(self, *_args: object, **_kwargs: object) -> None:
        pass

    def start(self) -> None:
        pass

    def stop(self) -> None:
        pass

    def call_tool_sync(self, name: str, arguments: dict[str, object]) -> dict[str, object]:
        assert name == "knowledge_search"
        assert arguments["limit"] > 0
        return {"hits": [self.hit_payload]}


def _write_retrieval_fixture(
    tmp_path: Path,
) -> tuple[Path, Path, dict[str, LibraryAtom], Atom, KnowledgeQuery]:
    """在 tmp_path 下构造最小合法知识库与冻结数据集。"""
    atom = Atom(
        uuid="0123456789abcdef0123456789abcdef",
        source="route.md",
        verified="world",
        origin=["world:test:route.state"],
        title="南向出口｜找到路线",
        topic="travel",
        scene=["walk"],
        overlay=["none"],
        action=["walk"],
        evidence=["沿路向南走"],
        body="确认门口位于南侧道路末端。",
    )
    library = tmp_path / "library"
    library.mkdir()
    markdown, sidecar = render_atom(atom)
    (library / f"{atom.uuid}.md").write_bytes(markdown)
    (library / f"{atom.uuid}.meta.json").write_bytes(sidecar)
    atoms = read_library(library)
    query = _example_queries()[2].model_copy(
        update={
            "query_id": "cli-read-route",
            "relevant": [Relevance(atom_uuid=atom.uuid, grade="must")],
        }
    )
    dataset = tmp_path / "dataset"
    dataset.mkdir()
    manifest = LibraryManifest(
        library_snapshot={uuid: entry.sha256 for uuid, entry in atoms.items()},
        built_at="2026-11-30T00:00:00Z",
        head="test",
    )
    (dataset / "manifest.json").write_text(manifest.model_dump_json(indent=2), encoding="utf-8")
    (dataset / "queries.jsonl").write_text(query.model_dump_json() + "\n", encoding="utf-8")
    (dataset / "blacklist.json").write_text("[]\n", encoding="utf-8")
    return library, dataset, atoms, atom, query


def _install_fake_memlab(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, atom: Atom
) -> list[tuple[Path, Path]]:
    """替换外部进程与 MCP 客户端边界，记录传入 memlab_instance 的 tmp_dir。"""
    recorded_dirs: list[tuple[Path, Path]] = []

    @contextmanager
    def fake_memlab_instance(base_config: Path, tmp_dir: Path, **_kwargs: object):
        recorded_dirs.append((base_config, tmp_dir))
        root = tmp_path / "fake_instances" / f"instance-{len(recorded_dirs)}"
        (root / "knowledge").mkdir(parents=True)
        (root / "data").mkdir()
        config = {"search": {"enabled": True, "knowledge_index": "knowledge-test"}}
        (root / "service.yaml").write_text(yaml.safe_dump(config), encoding="utf-8")
        yield SimpleNamespace(
            url="http://127.0.0.1:43210", token="fake-token", data_root=root / "data"
        )

    client_type = type(
        "BoundFakeMcpClient",
        (_FakeMcpClient,),
        {
            "hit_payload": {
                "id": "chunk-1",
                "source_path": f"{atom.uuid}.md",
                "topic": atom.topic,
                "section": "body",
                "text": render_search_text(atom) + "\n\n" + atom.body,
                "score": 0.9,
                "source_type": "atom",
            }
        },
    )
    monkeypatch.setattr("evals.common.memlab_instance.memlab_instance", fake_memlab_instance)
    monkeypatch.setattr("pokemon_agent.mcpclient.McpClient", client_type)
    return recorded_dirs


def test_retrieve_queries_uses_default_946_scratch_root(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """未传 scratch_root 时，默认向 memlab_instance 传入 REPO_ROOT/.tmp/946/knowledge-recall。"""
    library, _dataset, atoms, atom, query = _write_retrieval_fixture(tmp_path)
    recorded_dirs = _install_fake_memlab(monkeypatch, tmp_path, atom)
    runtime_metadata: dict[str, object] = {}

    rankings, latencies = retrieve_queries(
        [query], atoms, library, runtime_metadata=runtime_metadata
    )

    assert DEFAULT_SCRATCH_ROOT == REPO_ROOT / ".tmp" / "946" / "knowledge-recall"
    assert recorded_dirs == [(REPO_ROOT / "memlab_service.yaml", DEFAULT_SCRATCH_ROOT)]
    assert [hit.atom_uuid for hit in rankings[query.query_id]] == [atom.uuid]
    assert latencies[query.query_id] >= 0
    assert runtime_metadata["query_instance_count"] == 1


def test_retrieve_queries_resolves_custom_scratch_root_directly(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """传入相对或绝对 scratch_root 时直接解析并直传 memlab_instance，不追加子目录。"""
    library, _dataset, atoms, atom, query = _write_retrieval_fixture(tmp_path)
    recorded_dirs = _install_fake_memlab(monkeypatch, tmp_path, atom)
    absolute_scratch = tmp_path / "custom-scratch"

    retrieve_queries([query], atoms, library, scratch_root=Path(".tmp/964/knowledge-recall"))
    retrieve_queries([query], atoms, library, scratch_root=Path(".tmp/964"))
    retrieve_queries([query], atoms, library, scratch_root=absolute_scratch)

    assert [tmp_dir for _cfg, tmp_dir in recorded_dirs] == [
        REPO_ROOT / ".tmp" / "964" / "knowledge-recall",
        REPO_ROOT / ".tmp" / "964",
        absolute_scratch,
    ]


def test_knowledge_recall_cli_forwards_optional_scratch_root(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """CLI 缺省时走默认 946 scratch 根，传 --scratch-root 时原样透传到 memlab_instance。"""
    library, dataset, _atoms, atom, _query = _write_retrieval_fixture(tmp_path)
    recorded_dirs = _install_fake_memlab(monkeypatch, tmp_path, atom)
    monkeypatch.setattr("evals.memory_store_recall.knowledge_recall.load_env_file", lambda: False)
    default_output, custom_output = tmp_path / "default_recall.json", tmp_path / "964_recall.json"

    for extra_args, output in (
        ([], default_output),
        (["--scratch-root", ".tmp/964/knowledge-recall"], custom_output),
    ):
        argv = ["knowledge_recall", "--dataset", str(dataset), "--knowledge-source", str(library)]
        monkeypatch.setattr("sys.argv", [*argv, *extra_args, "--output", str(output)])
        main()

    assert [tmp_dir for _cfg, tmp_dir in recorded_dirs] == [
        REPO_ROOT / ".tmp" / "946" / "knowledge-recall",
        REPO_ROOT / ".tmp" / "964" / "knowledge-recall",
    ]
    report = RecallReport.model_validate_json(custom_output.read_text(encoding="utf-8"))
    assert report.overall.recall_at_5 == 1.0
    assert (tmp_path / "default_recall.runtime.json").is_file()
    assert (tmp_path / "964_recall.runtime.json").is_file()


def test_knowledge_recall_main_loads_env_before_memlab_instance(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """main() 在启动任何 memlab 实例之前先以默认参数调用 load_env_file()。"""
    library, dataset, _atoms, atom, _query = _write_retrieval_fixture(tmp_path)
    events: list[str] = []
    _install_fake_memlab(monkeypatch, tmp_path, atom)
    orig_fake_memlab = memlab_instance_module.memlab_instance

    def tracked_load_env_file(*args: object, **kwargs: object) -> bool:
        assert args == () and kwargs == {}
        events.append("load_env_file")
        return True

    @contextmanager
    def tracked_memlab_instance(base_config: Path, tmp_dir: Path, **kwargs: object):
        events.append("memlab_instance")
        with orig_fake_memlab(base_config, tmp_dir, **kwargs) as instance:
            yield instance

    monkeypatch.setattr(
        "evals.memory_store_recall.knowledge_recall.load_env_file", tracked_load_env_file
    )
    monkeypatch.setattr("evals.common.memlab_instance.memlab_instance", tracked_memlab_instance)
    output = tmp_path / "env_order_recall.json"
    argv = [
        "knowledge_recall",
        "--dataset",
        str(dataset),
        "--knowledge-source",
        str(library),
        "--output",
        str(output),
    ]
    monkeypatch.setattr("sys.argv", argv)

    main()

    assert events == ["load_env_file", "memlab_instance"]
