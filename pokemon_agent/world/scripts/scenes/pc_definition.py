"""PC 菜单脚本的声明工厂；只组装本模块的值与步骤契约。"""

from ...interface import ActionEntry, ScriptParam, TaskScene
from ..definitions import Check, Execute, ScriptDefinition
from .policy import menu_policy


def _def(
    name: str,
    params: list[ScriptParam],
    description: str,
    check: Check,
    execute: Execute,
    rewind: bool = True,
) -> ScriptDefinition:
    return ScriptDefinition(
        policy=menu_policy(rewind_after=rewind),
        spec=ActionEntry(kind="script", name=name, params=params, description=description),
        scene=TaskScene.PC,
        check=check,
        execute=execute,
    )
