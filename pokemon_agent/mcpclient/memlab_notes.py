"""三层单元总结与 memlab v3 笔记文本的双向转换。"""

import json
import re
from collections.abc import Sequence
from typing import Any

from pokemon_agent.schemas.memory import EpisodeMemory, RunMemory, TaskMemory

from .memlab_events import scope_path, scope_values

UnitMemory = TaskMemory | EpisodeMemory | RunMemory
TASK_STAMP = ("termination", "summary_source", "steps_used", "total_acts")
EPISODE_STAMP = ("termination", "summary_source", "steps", "acts_used")
RUN_STAMP = ("termination", "summary_source", "episodes", "succeeded", "acts_used")
LAYOUT = {
    "task": (TaskMemory, TASK_STAMP, ("goal", "task_goal_id")),
    "episode": (EpisodeMemory, EPISODE_STAMP, ("goal", "episode_goal_id", "run_goal")),
    "run": (RunMemory, RUN_STAMP, ("run_goal",)),
}
LIST_FIELDS = {
    "可复用模式": "reusable_patterns",
    "关键决策": "critical_decisions",
    "失败点": "failure_points",
    "适用场景": "applicable_scenes",
    "标签": "tags",
}
HEADINGS = (
    "目标",
    "结论说明",
    "总结",
    "可复用模式",
    "关键决策",
    "失败点",
    "质量",
    "适用场景",
    "标签",
    "检索键",
    "正文",
)
STAMP_BEGIN = "<!-- stamp:begin -->"
STAMP_END = "<!-- stamp:end -->"


def unit_scope(memory: UnitMemory, campaign_id: str) -> str:
    if isinstance(memory, TaskMemory):
        return scope_path(campaign_id, memory.run_id, memory.episode_id, memory.task_id)
    if isinstance(memory, EpisodeMemory):
        return scope_path(campaign_id, memory.run_id, memory.episode_id)
    assert memory.campaign_id == campaign_id
    return scope_path(campaign_id, memory.run_id)


def _line(text: str) -> str:
    """把任意字符串编码为可逆的单行文本。"""
    return json.dumps(text, ensure_ascii=False)[1:-1]


def _read_line(text: str) -> str:
    return json.loads('"' + text + '"')


def _items(values: Sequence[str]) -> str:
    return "\n".join("- " + _line(item) for item in values)


def _read_items(text: str) -> list[str]:
    if not text:
        return []
    lines = text.split("\n")
    if any(not line.startswith("- ") for line in lines):
        raise ValueError("列表项缺少前缀")
    return [_read_line(line[2:]) for line in lines]


def render_unit_note(memory: UnitMemory) -> tuple[str, dict[str, str], str]:
    """生成描述、机械戳块和固定节序正文，省略代表帧与 pointers。"""
    level = next(name for name, (cls, _, _) in LAYOUT.items() if isinstance(memory, cls))
    _, keys, goals = LAYOUT[level]
    target = getattr(memory, goals[0])
    title = memory.index.headline or target
    first_sentence = re.split(r"(?<=[。！？.!?])|[\r\n]", memory.summary.strip(), maxsplit=1)[0]
    description = next(
        (" ".join(s.split()) for s in (memory.index.headline, target, first_sentence) if s.strip()),
        "",
    )
    if not description:
        raise ValueError("单元总结缺少描述")
    stamp = {key: str(getattr(memory, key)) for key in keys}
    if any("\n" in v or "\r" in v for v in stamp.values()):
        raise ValueError("stamp_tampered")
    goal_lines = [f"{key}: {_line(getattr(memory, key))}" for key in goals]
    if isinstance(memory, TaskMemory):
        goal_lines.extend("fact: " + fact.model_dump_json() for fact in memory.facts)
    index_lines = ["headline: " + _line(memory.index.headline)]
    for key, values in memory.index.model_dump(exclude={"headline"}).items():
        index_lines.extend(f"{key}: " + _line(item) for item in values)
    sections = {
        "目标": "\n".join(goal_lines),
        "结论说明": _line(memory.reason),
        "总结": _line(memory.summary),
        "质量": f"{memory.quality_score!r}\n{_line(memory.quality_rationale)}",
        "检索键": "\n".join(index_lines),
        "正文": memory.markdown,
    }
    sections.update({name: _items(getattr(memory, key, [])) for name, key in LIST_FIELDS.items()})
    body = (
        "# "
        + _line(title)
        + "\n\n"
        + "\n\n".join(f"## {name}\n{sections[name]}" for name in HEADINGS)
    )
    return description[:100], stamp, body


def compose_note(description: str, stamp: dict[str, str], body: str) -> str:
    """按 v3 格式拼描述行、可选戳块及原样正文。"""
    if not description.strip() or "\n" in description or "\r" in description:
        raise ValueError("description must be a nonempty line")
    lines = [f"<!-- description: {description[:100]} -->"]
    if stamp:
        if any("\r" in v or "\n" in v for v in stamp.values()):
            raise ValueError("stamp_tampered")
        lines.extend([STAMP_BEGIN, *(f"{k}: {v}" for k, v in stamp.items()), STAMP_END])
    return "\n".join([*lines, body])


def _sections(body: str) -> dict[str, str]:
    title, separator, remainder = body.partition("\n\n")
    if not title.startswith("# ") or not separator:
        raise ValueError("单元总结缺少标题")
    sections = {}
    for position, name in enumerate(HEADINGS):
        prefix = f"## {name}\n"
        if not remainder.startswith(prefix):
            raise ValueError(f"缺少章节 {name}")
        content = remainder[len(prefix) :]
        if position == len(HEADINGS) - 1:
            sections[name] = content
            break
        boundary = f"\n\n## {HEADINGS[position + 1]}\n"
        value, separator, rest = content.partition(boundary)
        if not separator:
            raise ValueError(f"章节 {name} 缺少结束标记")
        sections[name], remainder = value, boundary[2:] + rest
    return sections


def _field(line: str) -> tuple[str, str]:
    key, separator, value = line.partition(": ")
    if not key or not separator:
        raise ValueError(f"字段行格式错误 {line!r}")
    return key, value


def parse_unit_note(text: str, scope: str) -> UnitMemory:
    """还原单元总结，作用域、戳块或正文不符合约定时抛 ValueError。"""
    values = scope_values(scope)
    level = scope.split("/")[-2]
    if level not in LAYOUT:
        raise ValueError(f"无法识别总结层级 {level}")
    model, keys, goals = LAYOUT[level]
    description, _, rest = text.partition("\n")
    if not re.fullmatch(r"<!-- description: .+ -->", description):
        raise ValueError("缺少描述行")
    header, delimiter, body = rest.partition("\n" + STAMP_END + "\n")
    if not delimiter or not header.startswith(STAMP_BEGIN + "\n"):
        raise ValueError("缺少机械戳块")
    fields: dict[str, Any] = dict(_field(line) for line in header.split("\n")[1:])
    if fields.keys() != set(keys):
        raise ValueError("戳块字段与作用域不一致")
    ids = dict(zip(("campaign_id", "run_id", "episode_id", "task_id"), values, strict=False))
    if level != "run":
        ids.pop("campaign_id")
    sections = _sections(body)
    fields.update(
        ids,
        pointers=[],
        markdown=sections["正文"],
        reason=_read_line(sections["结论说明"]),
        summary=_read_line(sections["总结"]),
    )
    goal_lines = list(map(_field, sections["目标"].split("\n")))
    if tuple(k for k, _ in goal_lines[: len(goals)]) != goals:
        raise ValueError("目标字段与作用域不一致")
    fields.update({k: _read_line(v) for k, v in goal_lines[: len(goals)]})
    facts = goal_lines[len(goals) :]
    if any(k != "fact" for k, _ in facts) or (level != "task" and facts):
        raise ValueError("未知目标字段")
    if level == "task":
        fields["facts"] = [json.loads(v) for _, v in facts]
    score, rationale = sections["质量"].split("\n", 1)
    fields.update(quality_score=float(score), quality_rationale=_read_line(rationale))
    fields["index"] = _read_index(sections["检索键"])
    for name, key in LIST_FIELDS.items():
        if key in model.model_fields:
            fields[key] = _read_items(sections[name])
    return model.model_validate(fields)


def _read_index(content: str) -> dict[str, Any]:
    lines = list(map(_field, content.split("\n")))
    if lines[0][0] != "headline":
        raise ValueError("检索键缺少标题")
    index: dict[str, Any] = {"headline": _read_line(lines[0][1])}
    for key, value in lines[1:]:
        if key == "headline":
            raise ValueError("检索标题重复")
        index.setdefault(key, []).append(_read_line(value))
    return index
