"""Provider 总时限、分块读取与实际超时回报的公开调用契约。"""

from __future__ import annotations

import json
import time

import pytest

from pokemon_agent.brain.errors import ToolTimeout
from pokemon_agent.brain.providers import QwenProvider
from pokemon_agent.brain.schemas import LlmCompleteReq, VisionDescribeReq


class ChunkedResponse:
    def __init__(self, chunks: list[bytes], delay_s: float = 0) -> None:
        self.chunks = list(chunks)
        self.delay_s = delay_s
        self.closed = False

    def __enter__(self) -> ChunkedResponse:
        return self

    def __exit__(self, *args: object) -> bool:
        self.closed = True
        return False

    def read1(self, size: int) -> bytes:
        del size
        if self.delay_s:
            time.sleep(self.delay_s)
        return self.chunks.pop(0) if self.chunks else b""


def test_a_slow_stream_times_out_and_closes_response(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DASHSCOPE_API_KEY", "test-key")
    response = ChunkedResponse([b"{"] * 20, delay_s=0.02)
    monkeypatch.setattr("urllib.request.urlopen", lambda req, timeout: response)
    provider = QwenProvider(temperature=0.0)

    with pytest.raises(ToolTimeout, match="总时限超时（0.05s）"):
        provider.complete(LlmCompleteReq(prompt="p"), timeout_s=0.05)

    assert response.closed


def test_chunked_json_is_joined_before_parsing(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DASHSCOPE_API_KEY", "test-key")
    payload = json.dumps({"choices": [{"message": {"content": "ok"}}]}).encode()
    response = ChunkedResponse([payload[:12], payload[12:]])
    monkeypatch.setattr("urllib.request.urlopen", lambda req, timeout: response)

    result = QwenProvider(temperature=0.0).complete(LlmCompleteReq(prompt="p"))

    assert result.text == "ok"


def test_a_non_json_response_is_a_transport_timeout(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DASHSCOPE_API_KEY", "test-key")
    response = ChunkedResponse([b"not json"])
    monkeypatch.setattr("urllib.request.urlopen", lambda req, timeout: response)

    with pytest.raises(ToolTimeout, match="不是合法 JSON"):
        QwenProvider(temperature=0.0).complete(LlmCompleteReq(prompt="p"))


def test_complete_and_describe_report_timeout_and_reasoning(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("DASHSCOPE_API_KEY", "test-key")
    payload = {
        "choices": [{"message": {"content": "ok", "reasoning_content": "thought"}}],
        "usage": {"prompt_tokens": 1000},
    }
    monkeypatch.setattr(
        "urllib.request.urlopen",
        lambda req, timeout: ChunkedResponse([json.dumps(payload).encode()]),
    )
    provider = QwenProvider(temperature=0.0, thinking=True)

    complete = provider.complete(LlmCompleteReq(prompt="p"), timeout_s=2.5)
    described = provider.describe(
        VisionDescribeReq(images=["data:image/png;base64,AA=="], prompt="p"), timeout_s=3.5
    )

    assert complete.timeout_s == 2.5
    assert described.timeout_s == 3.5
    assert described.reasoning_content == "thought"
