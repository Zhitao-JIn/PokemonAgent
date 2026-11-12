"""调用账与 harness 直报 warning 的事件渲染用法。"""

from pokemon_agent.direct.trace import CONTENT_MODELS, render_request
from pokemon_agent.schemas.harness import (
    ModelCall,
    TraceKind,
)
from pokemon_agent.schemas.harness.communication import (
    FromHarnessToTraceToolAppendCallReq,
    FromHarnessToTraceToolAppendWarningReq,
)
from pokemon_agent.trace import EventType


def test_model_call_warnings_are_sorted_and_rendered_as_error_events() -> None:
    payload = {
        "ok": True,
        "prompt": "choose",
        "warn_summary_extra_fields": "filename",
        "warn_output_truncated": 7,
        "warn_images_not_sent": 2,
        "started_at": 0.0,
        "ended_at": 0.0,
    }
    req = FromHarnessToTraceToolAppendCallReq(
        kind=TraceKind.CHOOSE_CALL,
        meta={"source": "choose", "episode_id": "ep", "task_id": "task", "step": 1},
        calls=[ModelCall(payload=payload)],
    )

    rendered = render_request(req)

    assert [event.kind for event in rendered] == [
        TraceKind.CHOOSE_CALL,
        TraceKind.WARNING,
        TraceKind.WARNING,
        TraceKind.WARNING,
    ]
    assert rendered[0].content == {
        **payload,
        "ok": "true",
        "warn_output_truncated": "7",
        "warn_images_not_sent": "2",
    }
    assert [(event.type, event.content) for event in rendered[1:]] == [
        (EventType.ERROR, {"link": "choose", "code": "images_not_sent", "detail": "2"}),
        (EventType.ERROR, {"link": "choose", "code": "output_truncated", "detail": "7"}),
        (
            EventType.ERROR,
            {"link": "choose", "code": "summary_extra_fields", "detail": "filename"},
        ),
    ]
    assert set(CONTENT_MODELS[TraceKind.WARNING].model_fields) == {"link", "code", "detail"}


def test_harness_warning_request_renders_source_as_link() -> None:
    req = FromHarnessToTraceToolAppendWarningReq(
        kind=TraceKind.WARNING,
        meta={"source": "task.act", "episode_id": "ep", "task_id": "task", "step": 2},
        warning_code="observation_unsettled",
        warning_detail="3,4",
    )

    rendered = render_request(req)[0]

    assert rendered.type == EventType.ERROR
    assert rendered.kind == TraceKind.WARNING
    assert rendered.content == {
        "link": "task.act",
        "code": "observation_unsettled",
        "detail": "3,4",
    }
