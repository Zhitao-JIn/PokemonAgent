"""工具正文投影保留结构化观测的全部字段。"""

import json

from pokemon_agent.harness.task.act.model_report import model_report


def test_model_report_preserves_evaluation_truth_in_both_envelopes() -> None:
    payload = {"data": {"observations": [{"ram": {"money": 100, "evaluation": {"box_number": 3}}}]}}
    report = {
        "structuredContent": payload,
        "content": [{"type": "text", "text": json.dumps(payload)}],
    }

    projected = model_report(report)

    assert "evaluation" in json.dumps(projected)
    assert projected["structuredContent"]["data"]["observations"][0]["ram"]["money"] == 100
    assert projected["structuredContent"]["data"]["observations"][0]["ram"]["evaluation"] == {
        "box_number": 3
    }
    assert report["structuredContent"]["data"]["observations"][0]["ram"]["evaluation"] == {
        "box_number": 3
    }
