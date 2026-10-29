"""执行方桥 provider 与人工交互命令的合成用法。"""

from __future__ import annotations

import base64
import json
import sys
import threading
import time
from pathlib import Path

import pytest

from pokemon_agent.brain.errors import ToolTimeout
from pokemon_agent.brain.providers import ExecutorBridgeProvider, provider_for
from pokemon_agent.brain.schemas import LlmCompleteReq, VisionDescribeReq


def _provider(
    monkeypatch: pytest.MonkeyPatch, root: Path, timeout: str = "1"
) -> ExecutorBridgeProvider:
    monkeypatch.setenv("EXECUTOR_BRIDGE_DIR", str(root))
    monkeypatch.setenv("EXECUTOR_BRIDGE_TIMEOUT_S", timeout)
    return provider_for("executor-bridge", temperature=0.2)  # type: ignore[return-value]


def _answer_next(root: Path, answer: str, seen: list[dict[str, object]]) -> None:
    requests = root / "requests"
    deadline = time.monotonic() + 2
    while time.monotonic() < deadline:
        paths = sorted(requests.glob("*.json")) if requests.exists() else []
        unanswered = [
            path
            for path in paths
            if not (root / "responses" / f"{path.name.split('-', 1)[0]}.json").exists()
        ]
        if unanswered:
            request = json.loads(unanswered[0].read_text(encoding="utf-8"))
            seen.append(request)
            response = root / "responses" / f"{request['sequence']}.json"
            response.parent.mkdir(parents=True, exist_ok=True)
            response.write_text(json.dumps({"text": answer}), encoding="utf-8")
            return
        time.sleep(0.01)
    raise TimeoutError("bridge request did not appear")


def test_complete_and_describe_exchange_prompt_images_and_monotonic_sequence(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    provider = _provider(monkeypatch, tmp_path)
    seen: list[dict[str, object]] = []
    worker = threading.Thread(target=_answer_next, args=(tmp_path, '{"action":"a"}', seen))
    worker.start()
    completion = provider.complete(
        LlmCompleteReq(prompt="choose exactly", thinking=True), timeout_s=0.001
    )
    worker.join()

    png = b"\x89PNG\r\n\x1a\nsynthetic"
    encoded = "data:image/png;base64," + base64.b64encode(png).decode("ascii")
    worker = threading.Thread(target=_answer_next, args=(tmp_path, "seen frame", seen))
    worker.start()
    description = provider.describe(
        VisionDescribeReq(images=[encoded], prompt="describe frame"), timeout_s=0.001
    )
    worker.join()

    assert completion.text == '{"action":"a"}'
    assert completion.prompt_tokens == completion.completion_tokens == 0
    assert completion.truncated is False
    assert description.text == "seen frame"
    assert description.input_tokens == description.output_tokens == 0
    assert description.truncated is False
    assert [request["sequence"] for request in seen] == [1, 2]
    assert seen[0]["thinking"] is True
    assert seen[0]["prompt"] == "choose exactly"
    assert seen[1]["images"] == ["2-0.png"]
    assert (tmp_path / "images" / "2-0.png").read_bytes() == png
    assert len((tmp_path / "log.jsonl").read_text(encoding="utf-8").splitlines()) == 2


def test_timeout_ignores_callers_timeout_and_unknown_role_is_written(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    provider = _provider(monkeypatch, tmp_path, "0.03")

    with pytest.raises(ToolTimeout, match="序号 1"):
        provider.complete(LlmCompleteReq(prompt="wait"), timeout_s=1000)

    request = json.loads(next((tmp_path / "requests").glob("*.json")).read_text(encoding="utf-8"))
    assert request["role"] == "unknown"


def test_an_out_of_order_reply_does_not_satisfy_the_current_request(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    provider = _provider(monkeypatch, tmp_path)
    (tmp_path / "responses").mkdir()
    (tmp_path / "responses" / "2.json").write_text('{"text":"later"}', encoding="utf-8")
    seen: list[dict[str, object]] = []
    worker = threading.Thread(target=_answer_next, args=(tmp_path, "current", seen))
    worker.start()

    response = provider.complete(LlmCompleteReq(prompt="first"))
    worker.join()

    assert response.text == "current"
    assert seen[0]["sequence"] == 1


def test_missing_bridge_directory_is_an_explicit_error(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("EXECUTOR_BRIDGE_DIR", raising=False)

    with pytest.raises(RuntimeError, match="EXECUTOR_BRIDGE_DIR 未设置"):
        provider_for("executor", temperature=0.0)


def test_provider_for_selects_executor_prefix(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    provider = _provider(monkeypatch, tmp_path)

    assert isinstance(provider, ExecutorBridgeProvider)
    assert provider.multimodal is True


def test_bridge_commands_print_request_and_atomically_reject_duplicate_reply(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    root = tmp_path / "bridge"
    request_dir = root / "requests"
    request_dir.mkdir(parents=True)
    (root / "images").mkdir()
    (root / "images" / "1-0.png").write_bytes(b"png")
    (request_dir / "1-unknown.json").write_text(
        json.dumps(
            {
                "sequence": 1,
                "role": "unknown",
                "type": "describe",
                "prompt": "Read this sign exactly.",
                "images": ["1-0.png"],
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setenv("EXECUTOR_BRIDGE_DIR", str(root))
    monkeypatch.setattr(sys, "argv", ["bridge_next.py", "--timeout", "0.2"])

    from scripts import bridge_next, bridge_reply

    assert bridge_next.main() == 0
    output = capsys.readouterr().out
    assert "序号：1  角色：unknown  类型：describe" in output
    assert "Read this sign exactly." in output
    assert str((root / "images" / "1-0.png").resolve()) in output

    monkeypatch.setattr(sys, "argv", ["bridge_reply.py", "1", "--text", "sign text"])
    assert bridge_reply.main() == 0
    reply = root / "responses" / "1.json"
    assert json.loads(reply.read_text(encoding="utf-8")) == {"text": "sign text"}
    assert not list((root / "responses").glob("*.tmp"))
    assert "已回复序号 1。" in capsys.readouterr().out

    with pytest.raises(SystemExit):
        bridge_reply.main()

    source = root / "answer.txt"
    source.write_text("from file", encoding="utf-8")
    request = request_dir / "2-unknown.json"
    request.write_text('{"sequence":2}', encoding="utf-8")
    monkeypatch.setattr(sys, "argv", ["bridge_reply.py", "2", "--file", str(source)])
    assert bridge_reply.main() == 0
    assert json.loads((root / "responses" / "2.json").read_text(encoding="utf-8")) == {
        "text": "from file"
    }


def test_reply_command_rejects_unknown_sequence(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("EXECUTOR_BRIDGE_DIR", str(tmp_path))
    monkeypatch.setattr(sys, "argv", ["bridge_reply.py", "7", "--text", "no request"])
    from scripts import bridge_reply

    with pytest.raises(SystemExit):
        bridge_reply.main()


def test_bridge_next_exits_when_harness_pid_is_missing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("EXECUTOR_BRIDGE_DIR", str(tmp_path))
    monkeypatch.setattr(sys, "argv", ["bridge_next.py", "--harness-pid", "2147483647"])
    from scripts import bridge_next

    assert bridge_next.main() == 0
