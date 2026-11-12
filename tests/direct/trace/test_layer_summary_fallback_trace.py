"""Episode and run summary fallback events round-trip through the strict trace parser."""

from pathlib import Path

from pokemon_agent.direct.trace import TraceTool, parse
from pokemon_agent.direct.trace.content import (
    EpisodeSummaryFallbackContent,
    RunSummaryFallbackContent,
)
from pokemon_agent.schemas.harness import (
    TraceKind,
)
from pokemon_agent.schemas.harness.communication import (
    FromHarnessToTraceToolAppendEpisodeFallbackReq,
    FromHarnessToTraceToolAppendRunFallbackReq,
)


def test_episode_and_run_summary_fallback_events_parse_strictly(tmp_path: Path) -> None:
    trace = TraceTool.build(run_id="run-1", trace_root=tmp_path)
    common = {"source": "fallback_test", "episode_id": "episode-1", "task_id": "", "step": 1}
    requests = [
        FromHarnessToTraceToolAppendEpisodeFallbackReq(
            kind=TraceKind.EPISODE_SUMMARY_FALLBACK,
            meta=common,
            fallback_episode_id="episode-1",
            fallback_task_count=2,
            fallback_summary_source="mechanical",
            fallback_cause="summary_retries_exhausted",
            fallback_write_result="success",
        ),
        FromHarnessToTraceToolAppendRunFallbackReq(
            kind=TraceKind.RUN_SUMMARY_FALLBACK,
            meta={**common, "episode_id": "run-1", "task_id": "run-1"},
            fallback_run_id="run-1",
            fallback_episode_count=1,
            fallback_summary_source="fallback_empty",
            fallback_cause="no_material",
            fallback_write_result="existing",
        ),
        FromHarnessToTraceToolAppendEpisodeFallbackReq(
            kind=TraceKind.EPISODE_SUMMARY_FALLBACK,
            meta={**common, "source": "episode_error"},
            fallback_episode_id="episode-1",
            fallback_task_count=0,
            fallback_summary_source="fallback_empty",
            fallback_cause="graph_error",
            fallback_write_result="failure",
            fallback_failure_type="OSError",
        ),
    ]
    for request in requests:
        trace.append(request)

    events = [parse(event) for event in trace.read_events({})]

    assert isinstance(events[0].content, EpisodeSummaryFallbackContent)
    assert events[0].content.task_count == 2
    assert events[0].content.write_result == "success"
    assert isinstance(events[1].content, RunSummaryFallbackContent)
    assert events[1].content.episode_count == 1
    assert events[1].content.write_result == "existing"
    assert isinstance(events[2].content, EpisodeSummaryFallbackContent)
    assert events[2].content.write_result == "failure"
    assert events[2].content.failure_type == "OSError"
