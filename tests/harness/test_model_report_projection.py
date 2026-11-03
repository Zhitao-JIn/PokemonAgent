"""世界评测真值可落 trace，但不能通过两份工具正文泄露给模型。"""

import json

from pokemon_agent.harness.task.act.model_report import model_report


def test_evaluation_truth_is_removed_from_both_model_report_envelopes() -> None:
    payload = {"data": {"observations": [{"ram": {"money": 100, "evaluation": {"box_number": 3}}}]}}
    report = {
        "structuredContent": payload,
        "content": [{"type": "text", "text": json.dumps(payload)}],
    }

    projected = model_report(report)

    assert "evaluation" not in json.dumps(projected)
    assert projected["structuredContent"]["data"]["observations"][0]["ram"]["money"] == 100
    assert report["structuredContent"]["data"]["observations"][0]["ram"]["evaluation"] == {
        "box_number": 3
    }
