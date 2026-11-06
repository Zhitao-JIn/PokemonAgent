"""记忆树共享片段的固定文本与四个新任务版本的块级兼容性。"""

from __future__ import annotations

import json
from pathlib import Path
from typing import get_args

import pytest
from pydantic import BaseModel

from pokemon_agent.prompt import (
    DecideActionParams,
    DecomposeParams,
    JudgeParams,
    PromptGateway,
    RunPlanParams,
)

from .layout_examples import observation_data

TreeNodeRecord = get_args(DecideActionParams.model_fields["task_background"].annotation)[0]
PROMPT_ROOT = Path(__file__).resolve().parents[2] / "pokemon_agent" / "prompt"
NEW_VERSIONS = {
    "decide_action": "v18",
    "judge_success": "v14",
    "decompose": "v16",
    "run_plan": "v11",
    "memory_tree": "v1",
}
OLD_VERSIONS = {
    "decide_action": "v17",
    "judge_success": "v13",
    "decompose": "v15",
    "run_plan": "v10",
}


def _body(kind: str, identifier: str, **overrides: object) -> dict[str, object]:
    common: dict[str, object] = {
        "goal": f"{identifier} 目标",
        "termination": "goal_done",
        "summary": "",
        "quality_score": 0.5,
        "quality_rationale": "不进入树正文",
        "tags": ["不进入树正文"],
        "markdown": "不进入树正文",
    }
    if kind == "task":
        common.update(
            run_id="run-a",
            episode_id="episode-a",
            task_id=identifier,
            steps_used=2,
            total_acts=2,
        )
    elif kind == "episode":
        common.update(
            run_id="run-a",
            episode_id=identifier,
            steps=3,
            acts_used=4,
        )
    else:
        common.update(run_id=identifier, run_goal=f"{identifier} 总目标", episodes=2, succeeded=1)
    common.update(overrides)
    return common


def _node(
    kind: str,
    identifier: str,
    *,
    stamp: dict[str, object],
    index: dict[str, object] | None = None,
    child_count: int = 0,
    body: dict[str, object] | None = None,
    children: list[TreeNodeRecord] | None = None,
) -> TreeNodeRecord:
    return TreeNodeRecord(
        kind=kind,
        id=identifier,
        goal=f"{identifier} 目标",
        child_count=child_count,
        has_detail=True,
        index=index or {"headline": "", "keys": [], "evidence": []},
        stamp=stamp,
        body=body,
        children=children or [],
    )


def _task(
    identifier: str = "task-a",
    *,
    termination: str = "goal_done",
    steps: int = 2,
    child_count: int = 0,
    body: dict[str, object] | None = None,
) -> TreeNodeRecord:
    return _node(
        "task",
        identifier,
        stamp={"termination": termination, "steps_used": steps, "total_acts": steps},
        index={"headline": "任务线索", "keys": ["NPC"], "evidence": ["对话"]},
        child_count=child_count,
        body=body,
    )


def _episode(
    identifier: str = "episode-a",
    *,
    termination: str = "budget_exhausted",
    child_count: int = 0,
    body: dict[str, object] | None = None,
    children: list[TreeNodeRecord] | None = None,
) -> TreeNodeRecord:
    return _node(
        "episode",
        identifier,
        stamp={"termination": termination, "steps": 3, "acts_used": 12},
        child_count=child_count,
        body=body,
        children=children,
    )


def _run(
    *,
    body: dict[str, object] | None = None,
    children: list[TreeNodeRecord] | None = None,
) -> TreeNodeRecord:
    return _node(
        "run",
        "run-a",
        stamp={"termination": "goal_done", "episodes": 3, "succeeded": 2},
        child_count=1 if children else 0,
        body=body,
        children=children,
    )


def _unused_compose(name: str, params: BaseModel) -> str:
    raise AssertionError(f"memory_tree must not compose {name}: {params}")


def _render(nodes: list[TreeNodeRecord], gateway: PromptGateway) -> str:
    unit = gateway._units["memory_tree"]
    return unit.assemble(unit.params_type(nodes=nodes), _unused_compose)


FOLDED = [
    _task(termination="budget_exhausted", steps=12),
    _episode(child_count=2),
    _run(),
]
EXPANDED = _task(
    body=_body(
        "task",
        "task-a",
        reason="到达门口后结算",
        summary="先接近门口，再读取招牌。",
        reusable_patterns=["先看地标"],
        critical_decisions=["改为面向招牌"],
        failure_points=["第一次朝向错误"],
    )
)
WITH_FOLDED_CHILD = _episode(
    body=_body("episode", "episode-a", summary="局摘要"),
    child_count=1,
    children=[_task("task-child", termination="goal_done", steps=1)],
)
DEPTH_TWO = _run(
    body=_body("run", "run-a", summary="run 摘要"),
    children=[
        _episode(
            "episode-child",
            termination="goal_done",
            body=_body(
                "episode",
                "episode-child",
                reason="子局已完成",
                failure_points=["曾走错一次"],
            ),
            children=[_task("task-grandchild", termination="goal_done", steps=4)],
        )
    ],
)


@pytest.mark.parametrize(
    ("nodes", "expected"),
    [
        ([], ""),
        (
            FOLDED,
            "- task-a｜task-a 目标｜未成功｜budget_exhausted｜12 键｜"
            "任务线索（keys：NPC；含：对话）\n"
            "- episode-a｜episode-a 目标｜未成功｜budget_exhausted｜3 步｜12 键｜"
            "（无正文）｜子项 2 个未展开\n"
            "- run-a｜run-a 目标｜2/3 局成功｜goal_done｜（无正文）",
        ),
        (
            [EXPANDED],
            "- task-a｜task-a 目标｜成功｜goal_done｜2 键｜任务线索（keys：NPC；含：对话）\n"
            "  结论：到达门口后结算\n"
            "  摘要：先接近门口，再读取招牌。\n"
            "  可复用做法：\n"
            "    - 先看地标\n"
            "  关键决策：\n"
            "    - 改为面向招牌\n"
            "  失败点：\n"
            "    - 第一次朝向错误",
        ),
        (
            [WITH_FOLDED_CHILD],
            "- episode-a｜episode-a 目标｜未成功｜budget_exhausted｜3 步｜12 键｜（无正文）\n"
            "  摘要：局摘要\n"
            "  - task-child｜task-child 目标｜成功｜goal_done｜1 键｜"
            "任务线索（keys：NPC；含：对话）",
        ),
        (
            [DEPTH_TWO],
            "- run-a｜run-a 目标｜2/3 局成功｜goal_done｜（无正文）\n"
            "  摘要：run 摘要\n"
            "  - episode-child｜episode-child 目标｜成功｜goal_done｜3 步｜12 键｜（无正文）\n"
            "    结论：子局已完成\n"
            "    失败点：\n"
            "      - 曾走错一次\n"
            "    - task-grandchild｜task-grandchild 目标｜成功｜goal_done｜4 键｜"
            "任务线索（keys：NPC；含：对话）",
        ),
    ],
    ids=("empty", "folded", "expanded", "folded-child", "depth-two"),
)
def test_memory_tree_render_is_byte_fixed(
    nodes: list[TreeNodeRecord],
    expected: str,
    gateways: tuple[PromptGateway, PromptGateway],
) -> None:
    assert _render(nodes, gateways[1]) == expected


def test_same_deep_tree_renders_identically_twice(
    gateways: tuple[PromptGateway, PromptGateway],
) -> None:
    assert _render([DEPTH_TWO], gateways[1]) == _render([DEPTH_TWO], gateways[1])


def test_memory_tree_rejects_act_and_folded_children(
    gateways: tuple[PromptGateway, PromptGateway],
) -> None:
    act = _task().model_copy(update={"kind": "act"})
    folded_with_child = _task().model_copy(update={"children": [_task("task-child")]})

    with pytest.raises(AssertionError, match="cannot render act"):
        _render([act], gateways[1])
    with pytest.raises(AssertionError, match="folded nodes"):
        _render([folded_with_child], gateways[1])


@pytest.fixture(scope="module")
def gateways(tmp_path_factory: pytest.TempPathFactory) -> tuple[PromptGateway, PromptGateway]:
    """旧注册表不动；临时新注册表仅用于测试未激活版本。"""
    root = tmp_path_factory.mktemp("memory_tree_versions")
    original = json.loads((PROMPT_ROOT / "registry.json").read_bytes())
    old_path = root / "old.json"
    old = json.loads(json.dumps(original))
    for name, version in OLD_VERSIONS.items():
        old["tasks"][name] = {"active": version}
    old_path.write_text(json.dumps(old), encoding="utf-8")
    updated = json.loads(json.dumps(original))
    for name, version in NEW_VERSIONS.items():
        updated["tasks"][name] = {"active": version}
    new_path = root / "new.json"
    new_path.write_text(json.dumps(updated), encoding="utf-8")
    return PromptGateway(old_path), PromptGateway(new_path)


def _expanded_nodes(kind: str) -> list[TreeNodeRecord]:
    if kind == "task":
        return [_task(body=_body("task", "task-a", summary="task 背景正文"))]
    if kind == "episode":
        return [_episode(body=_body("episode", "episode-a", summary="episode 背景正文"))]
    return [_run(body=_body("run", "run-a", summary="run 背景正文"))]


def _params_pair(
    params_type: type[BaseModel],
    data: dict[str, object],
    background_fields: tuple[str, ...],
) -> tuple[BaseModel, BaseModel]:
    new = params_type.model_validate(data)
    old_data = dict(new.__dict__)
    for field in background_fields:
        old_data[field] = [node.body for node in getattr(new, field)]
    if params_type is DecideActionParams:
        old_params = params_type.model_construct(**old_data)
        object.__setattr__(old_params, "task_directory", [])
        return old_params, new
    return params_type.model_construct(**old_data), new


def _without_index(text: str, next_block: str) -> str:
    before, rest = text.split("## 背景索引\n\n", 1)
    _index, after = rest.split(f"\n## {next_block}\n\n", 1)
    return before + f"## {next_block}\n\n" + after


DECOMPOSE_REWORDING = (
    "背景索引是同目标的过往局，不是本局完成的证据；",
    "背景索引是同一父级下此前的单元（目标可能与当前不同），不是本局完成的证据；",
)
"""decompose v16 在 CP3 授权后替换的背景说明（旧句, 新句）。"""

RUN_PLAN_REWORDING = (
    "背景索引是过往 run，一行一条，不是本 run 的经历；",
    "背景索引是过往 run 的折叠行，每条一个单元；"
    "被展开的单元在其下缩进列出结论、摘要、做法与子项。背景不是本 run 的经历；",
)
"""run_plan v11 在 CP3 授权后替换的折叠行说明（旧句, 新句）。"""


@pytest.mark.parametrize(
    ("task", "params_type", "data", "background_fields", "next_block", "rewordings"),
    [
        (
            "decide_action",
            DecideActionParams,
            {
                "goals": [{"goal": "当前目标", "success_criteria": "判据"}],
                "observation": observation_data(),
                "space": {"names": ["a"]},
                "task_background": _expanded_nodes("task"),
                "max_segments": 3,
                "terrain_meanings": {".": "可走"},
            },
            ("task_background",),
            "当前操作接口",
            (),
        ),
        (
            "judge_success",
            JudgeParams,
            {
                "layer": "task",
                "goal": {"goal": "当前目标", "success_criteria": "判据"},
                "task_memories": [_body("task", "task-current")],
                "task_background": _expanded_nodes("task"),
                "episode_background": _expanded_nodes("episode"),
                "run_background": _expanded_nodes("run"),
            },
            ("task_background", "episode_background", "run_background"),
            "本层历史",
            (),
        ),
        (
            "decompose",
            DecomposeParams,
            {
                "goal": {"goal": "当前目标", "success_criteria": "判据"},
                "observation": observation_data(),
                "task_memories": [_body("task", "task-current")],
                "episode_background": _expanded_nodes("episode"),
                "max_tasks": 2,
                "terrain_meanings": {".": "可走"},
            },
            ("episode_background",),
            "本层历史",
            (DECOMPOSE_REWORDING,),
        ),
        (
            "run_plan",
            RunPlanParams,
            {
                "run_goal": {"goal": "当前目标", "success_criteria": "判据"},
                "episode_memories": [_body("episode", "episode-current")],
                "run_background": _expanded_nodes("run"),
                "max_push": 2,
            },
            ("run_background",),
            "本层历史",
            (RUN_PLAN_REWORDING,),
        ),
    ],
)
def test_new_versions_change_only_the_index_block(
    task: str,
    params_type: type[BaseModel],
    data: dict[str, object],
    background_fields: tuple[str, ...],
    next_block: str,
    rewordings: tuple[tuple[str, str], ...],
    gateways: tuple[PromptGateway, PromptGateway],
) -> None:
    old_gateway, new_gateway = gateways
    old_params, new_params = _params_pair(params_type, data, background_fields)

    old = old_gateway.render(task, old_params)
    new = new_gateway.render(task, new_params)

    assert new.version == NEW_VERSIONS[task]
    assert old.text != new.text
    normalized = new.text
    for before, after in rewordings:
        assert after in normalized
        normalized = normalized.replace(after, before)
    assert _without_index(old.text, next_block) == _without_index(normalized, next_block)


def test_decompose_v16_prompt_md_only_rewords_the_background_sentence() -> None:
    old = (PROMPT_ROOT / "tasks" / "decompose" / "v15" / "prompt.md").read_text(encoding="utf-8")
    new = (PROMPT_ROOT / "tasks" / "decompose" / "v16" / "prompt.md").read_text(encoding="utf-8")
    before, after = DECOMPOSE_REWORDING

    assert len(new.splitlines()) == len(old.splitlines())
    assert after in new and before not in new
    assert new.replace(after, before) == old
