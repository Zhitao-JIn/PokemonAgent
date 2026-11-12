"""index + expand 工作集读取保持目录顺序，并校验库内一致性。"""

from types import SimpleNamespace

import pytest

from pokemon_agent.harness.memory_reads import read_working_set
from pokemon_agent.schemas.harness import (
    FromHarnessToMemoryToolExpandResp,
    FromHarnessToMemoryToolRecallItem,
)


def test_working_set_expands_all_rows_in_catalog_order() -> None:
    class Memory:
        def index(self, req):
            assert req.scope == {"run_id": "r1"}
            return SimpleNamespace(
                rows=[
                    SimpleNamespace(id="b", run_id="r1"),
                    SimpleNamespace(id="a", run_id="r1"),
                ]
            )

        def expand(self, req):
            return FromHarnessToMemoryToolExpandResp(
                items=[
                    FromHarnessToMemoryToolRecallItem(
                        kind="episode", uuid=identifier, content=identifier, payload={}
                    )
                    for identifier in req.ids
                ],
                missing=[],
            )

    assert [item.uuid for item in read_working_set(Memory(), {"run_id": "r1"}, run_id="r1")] == [
        "b",
        "a",
    ]


def test_working_set_rejects_a_catalog_row_missing_during_expansion() -> None:
    class Memory:
        def index(self, _req):
            return SimpleNamespace(rows=[SimpleNamespace(id="missing", run_id="r1")])

        def expand(self, _req):
            return FromHarnessToMemoryToolExpandResp(items=[], missing=["missing"])

    with pytest.raises(AssertionError, match="missing"):
        read_working_set(Memory(), {"run_id": "r1"}, run_id="r1")
