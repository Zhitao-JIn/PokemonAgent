"""CP3：摘要先读 task 终局，再判每一键的正负样本。

**越权守卫的口径**（沿用 CP2，spec C7）：只扫**本次新增或改写的行**——用
`difflib.SequenceMatcher` 取新版相对旧版的 opcodes，把 `replace` / `insert` 段的新侧
行拼起来再匹配。继承自旧版的既有文字不在守卫范围。

**匹配规则**：`\\bPC\\b`（大小写不敏感、按词边界——`NPC` 这类不算）、`RED's PC` /
`SOMEONE's PC` / `\\bBILL\\b`，以及样本名（`mid_pc_` 前缀）。

**不做的事**：摘要产出的质量属真实模型验证（CP5），这里只钉输入侧——终局字段确实进了
prompt，新判据句确实在指定位置，除此以外与旧版逐字相同。
"""

from __future__ import annotations

import difflib
import json
import re
from pathlib import Path

import pytest

from pokemon_agent.prompt import PromptGateway

from .distillation_examples import examples

PROMPT_ROOT = Path(__file__).resolve().parents[2] / "pokemon_agent" / "prompt"
REGISTRY = PROMPT_ROOT / "registry.json"

VERSIONS = {
    "summarize_task": ("v10", "v11"),
    "summarize": ("v8", "v9"),
}

OUTCOME_LINE = "终止类别：goal_done"
REASON_LINE = "判定依据：完整判定依据。"

SENTENCE = {
    "summarize_task": (
        "判每一键之前，先读本次 task 的终局：“最近判定”里的终止类别与判定依据，以及 goal。"
        "一个键即使让快照发生了变化，只要它把执行带进了随后被整段序列证明是死路的分支"
        "（进入之后不得不退出的界面，或选错对象、此后的键都在补救），就判为负样本，"
        "并写进 failure_points；critical_decisions 不得把这类键写成正确的决策。"
        "终止类别是 goal_done 时，也只有真正促成目标达成的键才算正样本。"
    ),
    "summarize": (
        "task 总结里已列为失败点或教训的动作，不得在这里写成“方向正确”或可复用做法；"
        "即使该动作让画面发生了变化，只要被 task 总结证明把执行带进了死路，同样属于教训。"
    ),
}
ANCHOR = {
    "summarize_task": "或方向与目标无关的是负样本。",
    "summarize": "没有推进或偏离的是教训。",
}

FORBIDDEN = (
    re.compile(r"\bPC\b", re.IGNORECASE),
    re.compile(r"RED's PC", re.IGNORECASE),
    re.compile(r"SOMEONE's PC", re.IGNORECASE),
    re.compile(r"\bBILL\b", re.IGNORECASE),
    re.compile(r"mid_pc_", re.IGNORECASE),
)


def _gateway(tmp_path: Path, **active: str) -> PromptGateway:
    """按指定的活动版本造一个注册表（其余项照活动注册表）。"""
    data = json.loads(REGISTRY.read_text(encoding="utf-8"))
    for name, version in active.items():
        data["tasks"][name] = {"active": version}
    path = tmp_path / f"registry_{'_'.join(sorted(active.values()))}.json"
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return PromptGateway(path)


def _prompt(task: str, version: str) -> str:
    return (PROMPT_ROOT / "tasks" / task / version / "prompt.md").read_text(encoding="utf-8")


def _legacy_material(task: str):
    """v10/v11 的目标是字符串；新版契约是 `GoalDefinition`，旧版渲染前还原旧形状。"""
    material = examples()[task]
    return material.model_construct(**{**material.__dict__, "goal": "读取招牌"})


def _edited_lines(old: str, new: str) -> list[str]:
    """新版相对旧版的新增/改写行（`replace` 与 `insert` 段的新侧）。"""
    old_lines, new_lines = old.splitlines(), new.splitlines()
    matcher = difflib.SequenceMatcher(None, old_lines, new_lines)
    lines: list[str] = []
    for tag, _i1, _i2, j1, j2 in matcher.get_opcodes():
        if tag in ("replace", "insert"):
            lines.extend(new_lines[j1:j2])
    return lines


@pytest.mark.parametrize("task", sorted(VERSIONS))
def test_outcome_fields_and_new_rule_are_rendered(tmp_path: Path, task: str) -> None:
    old_version, new_version = VERSIONS[task]
    material = _legacy_material(task)

    new_text = _gateway(tmp_path, **{task: new_version}).render(task, material).text

    assert OUTCOME_LINE in new_text, task
    assert REASON_LINE in new_text, task
    assert SENTENCE[task] in new_text, task


@pytest.mark.parametrize("task", sorted(VERSIONS))
def test_new_render_is_the_old_one_plus_this_sentence(tmp_path: Path, task: str) -> None:
    old_version, new_version = VERSIONS[task]
    material = _legacy_material(task)

    old_text = _gateway(tmp_path, **{task: old_version}).render(task, material).text
    new_text = _gateway(tmp_path, **{task: new_version}).render(task, material).text

    anchor = ANCHOR[task]
    assert anchor in old_text, task
    assert new_text == old_text.replace(anchor, anchor + SENTENCE[task], 1), task


def test_added_lines_have_no_sample_names_or_pc_vocabulary() -> None:
    for task, (old_version, new_version) in VERSIONS.items():
        added = _edited_lines(_prompt(task, old_version), _prompt(task, new_version))
        assert added, task
        for line in added:
            for pattern in FORBIDDEN:
                assert not pattern.search(line), f"{task}: {pattern.pattern!r} in {line!r}"
