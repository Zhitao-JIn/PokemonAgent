"""`LocalTrace.read_events` 对坏文件的边界：解析失败报错，`.tmp` 与同名目录不扫描。

**为什么这个文件值钱**：进程被 kill 可能留下半个 JSON；原子写的 `.tmp` 可能没 rename
掉。这些情况都要避免被静默跳过：JSON 解析失败必须报错，`.tmp` 不进入扫描。

**错误边界**：解析失败抛具名异常；**读不动**（权限、IO）原样抛出，静默少一条会让读端以为那一笔从来没发生
（G8 是这条边界唯一被钉住的反例）。

**离线**：坏文件都是手写的，落盘根一律 `tmp_path`；"无读权限"用替换
`pathlib.Path.read_text` 模拟（Windows 上 `chmod` 不生效）。
"""

from __future__ import annotations

import json
import pathlib
import re
from typing import Any

import pytest
from _doubles.trace import signed_meta

from pokemon_agent.trace import LocalTrace, TraceEventParseError


def _good_event(root: pathlib.Path) -> str:
    """先落一笔好账——后面每条都要证明坏文件没把它带下水。"""
    return LocalTrace(root=root).append("lifecycle", "advance_step", signed_meta(), {"ok": True})


def _record(**overrides: Any) -> dict[str, Any]:
    """一份形状合法的落盘记录（`uuid` 故意与好账不同，方便断言"没混进来"）。"""
    record: dict[str, Any] = {
        "uuid": "00000000-0000-7000-8000-000000000000",
        "seq": 999,
        "kind": "advance_step",
        "type": "lifecycle",
        "started_at": 1.0,
        "ended_at": 2.0,
        "meta": json.dumps(signed_meta(step=9), ensure_ascii=False),
        "content": "{}",
    }
    record.update(overrides)
    return record


def _write(root: pathlib.Path, name: str, text: str) -> pathlib.Path:
    path = root / name
    path.write_text(text, encoding="utf-8")
    return path


def test_a_truncated_json_file_raises_a_pathful_parse_error(tmp_path: pathlib.Path) -> None:
    """半截 JSON 不能被静默跳过，具名异常带上坏文件路径。"""
    path = _write(
        tmp_path, "truncated.json", '{"uuid": "00000000-0000-7000-8000-000000000000", "seq": 9'
    )

    with pytest.raises(TraceEventParseError, match=re.escape(str(path))):
        LocalTrace(root=tmp_path).read_events()


def test_a_file_missing_a_required_envelope_field_raises(tmp_path: pathlib.Path) -> None:
    """缺少当前必填封套字段的记录立即报错。"""
    pre_seq = _record()
    del pre_seq["seq"]
    path = _write(tmp_path, "incomplete.json", json.dumps(pre_seq, ensure_ascii=False))

    with pytest.raises(TraceEventParseError, match=re.escape(str(path))):
        LocalTrace(root=tmp_path).read_events()


def test_a_leftover_tmp_file_is_ignored(tmp_path: pathlib.Path) -> None:
    """原子写中断留下的 `.json.tmp`：内容就算合法也不许被当成事件。"""
    good = _good_event(tmp_path)
    leftover = _record(uuid="00000000-0000-7000-8000-000000000001")
    _write(tmp_path, "leftover.json.tmp", json.dumps(leftover, ensure_ascii=False))

    assert [event.uuid for event in LocalTrace(root=tmp_path).read_events()] == [good]


def test_a_file_with_unknown_extra_fields_is_rejected(tmp_path: pathlib.Path) -> None:
    """事件封套拒绝未声明字段。"""
    path = _write(
        tmp_path,
        "extra.json",
        json.dumps(_record(extra_field="unexpected"), ensure_ascii=False),
    )

    with pytest.raises(TraceEventParseError, match=re.escape(str(path))):
        LocalTrace(root=tmp_path).read_events()


def test_a_file_whose_meta_is_not_an_object_matches_no_condition(tmp_path: pathlib.Path) -> None:
    """`meta` 不是 dict（解出来是个 list）：不筛选时列得出来，任何非空筛选都不命中。"""
    good = _good_event(tmp_path)
    _write(tmp_path, "list-meta.json", json.dumps(_record(meta="[1, 2]"), ensure_ascii=False))

    store = LocalTrace(root=tmp_path)

    assert len(store.read_events()) == 2, "不筛选时它仍是一条可读事件"
    assert len(store.read_events({})) == 2
    assert [event.uuid for event in store.read_events({"run_id": "run-1"})] == [good]
    assert [event.uuid for event in store.read_events({"step": 9})] == []


def test_a_file_with_invalid_utf8_raises_a_pathful_parse_error(tmp_path: pathlib.Path) -> None:
    """无法解码的 JSON 文件也以带路径的具名异常失败。"""
    path = tmp_path / "latin1.json"
    path.write_bytes(b'{"uuid": "\xff\xfe", "seq": 1}')

    with pytest.raises(TraceEventParseError, match=re.escape(str(path))):
        LocalTrace(root=tmp_path).read_events()


def test_a_directory_named_like_an_event_file_is_skipped(tmp_path: pathlib.Path) -> None:
    """根下躺着个叫 `dir.json` 的目录（人丢进来的）：跳过，不许把它当事件读。"""
    good = _good_event(tmp_path)
    (tmp_path / "dir.json").mkdir()

    assert [event.uuid for event in LocalTrace(root=tmp_path).read_events()] == [good]


def test_an_unreadable_event_file_makes_read_events_raise_instead_of_hiding_it(
    tmp_path: pathlib.Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """读不动（权限/IO）不是"残文件"：`read_events` 要原样抛出，不许静默少一条。

    "少一条"是读端最难发现的错——少了的那笔看起来像从来没发生过。所以这一类的
    边界钉在**抛不抛**上，而不是"跳过还是列出来"。
    """
    _good_event(tmp_path)
    unreadable = _write(tmp_path, "unreadable.json", json.dumps(_record(), ensure_ascii=False))
    original = pathlib.Path.read_text

    def read_text(path: pathlib.Path, *args: Any, **kwargs: Any) -> str:
        if path == unreadable:
            raise PermissionError(13, "Permission denied", str(path))
        return original(path, *args, **kwargs)

    monkeypatch.setattr(pathlib.Path, "read_text", read_text)

    with pytest.raises(PermissionError):
        LocalTrace(root=tmp_path).read_events()
