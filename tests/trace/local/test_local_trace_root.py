"""`LocalTrace` 的显式落盘根、路径归一、目录创建与跨实例读取。"""

from __future__ import annotations

import pathlib

import pytest
from _doubles.trace import signed_meta

from pokemon_agent.trace import LocalTrace


def test_root_is_required() -> None:
    """调用方必须明确提供落盘根。"""
    with pytest.raises(TypeError):
        LocalTrace()


def test_a_str_root_is_accepted(tmp_path: pathlib.Path) -> None:
    """`str` 与 `Path` 同等对待——命令行传进来的就是字符串，不归一就会 `TypeError`。"""
    root = tmp_path / "x"

    store = LocalTrace(root=str(root))
    store.append("lifecycle", "advance_step", signed_meta(), {})

    assert root.is_dir()
    assert [path.name for path in root.glob("*.json")] == [f"{store.read_events()[0].uuid}.json"]


def test_missing_root_directories_are_created_recursively(tmp_path: pathlib.Path) -> None:
    """多级不存在的根由构造器建好——调用方不必先 `mkdir -p`。"""
    root = tmp_path / "a" / "b" / "c"

    LocalTrace(root=root).append("lifecycle", "advance_step", signed_meta(), {})

    assert root.is_dir()
    assert len(list(root.glob("*.json"))) == 1


def test_events_written_earlier_are_visible_to_a_new_instance(tmp_path: pathlib.Path) -> None:
    """先写后建实例：新实例不扫盘、不缓存，照样读得到之前那笔账。"""
    event_uuid = LocalTrace(root=tmp_path).append("lifecycle", "advance_step", signed_meta(), {})

    assert [event.uuid for event in LocalTrace(root=tmp_path).read_events()] == [event_uuid]
