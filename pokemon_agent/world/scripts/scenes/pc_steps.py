"""PC 菜单的共用推进与列表判定，包括首屏没有 CANCEL 的长列表。"""

from collections.abc import Callable

from ...interface import ScreenText
from ..engine import ScriptRun
from .common import choose


def _open(run: ScriptRun, which: int, menu: tuple[str, ...]) -> None:
    """主菜单选第 `which` 台 PC，推完 "Accessed …"，等它的菜单出现。"""
    choose(run, run.screen().options[which])
    run.wait_for(
        lambda t: menu[0] in t.options,
        expect=f"{menu[0]} 菜单出现",
        advance=lambda t: bool(t.dialog_text) and menu[0] not in t.options,
    )


def _back_to(menu_option: str) -> Callable[[ScreenText], bool]:
    return lambda t: menu_option in t.options and t.has_cursor


def _list_open(text: ScreenText) -> bool:
    lines = text.screen.splitlines()
    scrolling = (
        len(lines) > 12
        and len(lines[2]) > 4
        and len(lines[12]) > 4
        and lines[2][4] == "┌"
        and lines[12][4] == "└"
    )
    return text.has_cursor and ("CANCEL" in text.options or scrolling) and not text.quantity_box
