"""act_call 渲染两形：脚本形（script + args）与按键形（key）。"""

from __future__ import annotations

from typing import Any

from pokemon_agent.brain.interface import Action
from pokemon_agent.schemas.harness.communication import (
    FromHarnessToTraceToolAppendActCallReq,
)

# ---- 5. act_call 渲染两形 ----


def _trace_req(action: Action, report: dict[str, Any] | None = None):
    from pokemon_agent.direct.trace import render
    from pokemon_agent.schemas.harness import (
        TraceKind,
    )

    return render, FromHarnessToTraceToolAppendActCallReq(
        kind=TraceKind.ACT_CALL,
        meta={
            "run_id": "r",
            "branch": "main",
            "source": "act",
            "episode_id": "ep",
            "task_id": "t",
            "step": 1,
        },
        action=action,
        report=report,
    )


def test_act_call_script_form_carries_report() -> None:
    from pokemon_agent.brain.interface import ScriptCall

    render, req = _trace_req(
        Action(script=ScriptCall(name="walk_to", args={"x": 5, "y": 2})),
        report={
            "content": [{"type": "text", "text": "script result"}],
            "isError": False,
            "structuredContent": {
                "ok": True,
                "code": "ok",
                "data": {
                    "ok": True,
                    "code": "ok",
                    "final_pos": {"map_id": 1, "x": 5, "y": 2},
                    "calls": [],
                    "observations": [],
                },
                "error": None,
            },
        },
    )
    rendered = render.act_call(req)
    assert rendered.kind == "act_call"
    assert rendered.content["script"] == "walk_to"
    assert rendered.content["args"] == {"x": 5, "y": 2}
    assert rendered.content["ok"] == "true"  # 账本布尔 = 小写字符串
    assert rendered.content["code"] == "ok"
    assert rendered.content["data"]["final_pos"] == {"map_id": 1, "x": 5, "y": 2}
    assert "sequence" not in rendered.content
    assert "events" not in rendered.content and "dialog" not in rendered.content


def test_act_call_key_form_is_a_key_string() -> None:
    render, req = _trace_req(Action(key="up"))
    rendered = render.act_call(req)
    assert rendered.content == {"key": "up"}
    assert "script" not in rendered.content


def test_act_call_script_form_omits_legacy_event_and_dialog_fields() -> None:
    """新写的脚本调用账只含终态、业务数据与逐键观察。"""
    from pokemon_agent.brain.interface import ScriptCall

    render, req = _trace_req(
        Action(script=ScriptCall(name="advance_dialog", args={"max_presses": 10})),
        report={
            "content": [{"type": "text", "text": "script result"}],
            "isError": False,
            "structuredContent": {
                "ok": True,
                "code": "ok",
                "data": {"ok": True, "code": "ok", "presses": 3, "calls": []},
                "error": None,
            },
        },
    )
    rendered = render.act_call(req)

    assert "events" not in rendered.content and "dialog" not in rendered.content
