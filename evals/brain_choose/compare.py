"""动作命中与合法性的纯函数；只消费冻结 matcher 与 world 给出的掩码。"""

from evals.dataset.brain_choose import ActionMatcher
from pokemon_agent.brain.interface import Action
from pokemon_agent.world import ActionSpace


def matches(action: Action, acceptable: list[ActionMatcher]) -> bool:
    """脚本按参数子集匹配；按键按名称匹配，不应用重复次数上限。"""
    if action.script is not None:
        return any(
            matcher.script == action.script.name
            and (
                matcher.args is None
                or all(
                    key in action.script.args and action.script.args[key] == value
                    for key, value in matcher.args.items()
                )
            )
            for matcher in acceptable
        )
    return action.key is not None and any(matcher.key == action.key for matcher in acceptable)


def is_legal(action: Action, space: ActionSpace) -> bool:
    """每个动作名必须在原始 mask 中 enabled；不重算、不补全或放宽掩码。"""
    if action.script is not None:
        return space.enabled(action.script.name)
    return action.key is not None and space.enabled(action.key)
