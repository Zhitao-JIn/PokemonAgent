"""模型拒绝和重试的调用账、错误账必须都能落盘并读回。"""

from pathlib import Path

from pokemon_agent.direct.trace import TraceTool, parse
from pokemon_agent.schemas.harness import (
    ModelCall,
    TraceKind,
)
from pokemon_agent.schemas.harness.communication import (
    FromHarnessToTraceToolAppendJudgeCallReq,
)


def test_rejected_judge_call_without_a_result_preserves_the_model_and_error_events(
    tmp_path: Path,
) -> None:
    trace = TraceTool.build(run_id="probe", trace_root=tmp_path)
    call = ModelCall(
        payload={
            "ok": False,
            "prompt": "judge this",
            "raw": "",
            "started_at": 0.0,
            "ended_at": 0.0,
        },
        error_kind="ProviderRejected",
        error="HTTP 402: Insufficient Balance",
    )

    trace.append(
        FromHarnessToTraceToolAppendJudgeCallReq(
            kind=TraceKind.JUDGE_CALL,
            calls=[call],
            meta={"source": "judge", "episode_id": "ep", "task_id": "task", "step": 1},
        )
    )

    events = [parse(event) for event in trace.read_events()]
    assert [event.kind for event in events] == [TraceKind.JUDGE_CALL, TraceKind.CALL_FAILED]
    assert events[0].content.prompt == call.payload["prompt"]
    assert not events[0].content.ok
    assert events[1].content.exception == "ProviderRejected"
    assert events[1].content.reason == call.error
