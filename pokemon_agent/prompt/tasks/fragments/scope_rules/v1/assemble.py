"""同层判定与总结共用一份前言：两段规则按层固定出现，不随本次素材增减。"""

import re
from pathlib import Path
from string import Template

from ....interfaces.assembly import Compose
from ..image_reading.params import ImageReadingParams
from ..judge_interrupt.params import JudgeInterruptParams
from ..read_screen.params import ReadScreenParams
from .params import ScopeRulesParams

_TEXT = Path(__file__).with_name("prompt.md").read_text(encoding="utf-8")
_HEAD, _REST = _TEXT.split("\n<!-- judge -->\n", 1)
_JUDGE, _REST = _REST.split("\n\n<!-- ram -->\n", 1)
_RAM, _ = _REST.split("\n\n<!-- summarize:task -->\n", 1)
_TEMPLATE = Template(_JUDGE)
_SUMMARY = {
    name: body.strip()
    for name, body in re.findall(
        r"<!-- summarize:(\w+) -->\n(.*?)(?=\n\n<!-- summarize:|\Z)", _TEXT, re.S
    )
}


def _demote(text: str) -> str:
    """整块正文还会被布局降一级标题；片段自带的标题先降，保持嵌套层级。"""
    return re.sub(r"^(#{1,5}) ", r"#\1 ", text, flags=re.MULTILINE)


def assemble(params: ScopeRulesParams, compose: Compose) -> str:
    """前置：层已给定；后置：两段规则只按层变化，同层两次调用逐字节相同。"""
    judge = _TEMPLATE.substitute(read_screen=compose("read_screen", ReadScreenParams())).rstrip()
    if params.layer == "run":
        judge += "\n\n" + _RAM.strip()
    elif params.layer == "task":
        judge += "\n\n" + _demote(compose("judge_interrupt", JudgeInterruptParams())).strip()
    summary = "\n\n".join(
        [
            _demote(compose("image_reading", ImageReadingParams(scope=params.layer))),
            _SUMMARY[params.layer],
        ]
    )
    return "\n\n".join([_HEAD.strip(), judge, "## 总结任务\n\n" + summary])
