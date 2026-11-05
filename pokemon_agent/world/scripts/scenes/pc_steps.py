"""PC 菜单的共用推进与列表判定，包括首屏没有 CANCEL 的长列表。"""

from collections.abc import Callable

from ...interface import ScreenText
from ...screen_text import overlay_of
from ..engine import Abort, ScriptRun
from ..execution_types import ScriptReason
from .common import choose


def _screen_state(run: ScriptRun) -> str:
    """排查用的当前画面：scene、overlay、dialog、options、cursor。"""
    text = run.screen()
    return (
        f"scene={run.scene_now().value} overlay={overlay_of(text).value} "
        f"dialog={text.dialog_text!r} options={text.options} cursor={text.cursor!r}"
    )


def _pending_selection_is_wanted(run: ScriptRun, which: int) -> bool:
    """入口是否已经挂着本脚本要开的那台 PC；返回 True 表示可以跳过 `choose()`。

    "Accessed …" 不是残留提示，是已经选中了某一台 PC 的确认页：光标停在选中的那一项上，
    再按一次 A 就进入它的子菜单。所以入口只接受"挂起的正是本脚本要开的那台"；
    其它认得出的叠层、休眠菜单、认不出的对话都不按键，直接失败。
    """
    text = run.screen()
    if not text.dialog_over_menu:
        if text.dialog_text:
            raise Abort(ScriptReason.UNEXPECTED_SCREEN, f"未知界面：{_screen_state(run)}")
        return False
    target = text.options[which] if which < len(text.options) else ""
    if not text.has_cursor:
        raise Abort(
            ScriptReason.UNEXPECTED_SCREEN,
            f"休眠菜单上没有挂起的 PC 选择；挂起的是 {text.cursor!r}，"
            f"本脚本要开的是 {target!r}；{_screen_state(run)}",
        )
    if text.cursor != target:
        raise Abort(
            ScriptReason.UNEXPECTED_SCREEN,
            f"挂起的是 {text.cursor!r}，本脚本要开的是 {target!r}；{_screen_state(run)}",
        )
    return True


def _open(run: ScriptRun, which: int, menu: tuple[str, ...]) -> None:
    """主菜单选第 `which` 台 PC 或沿用挂起的那个选择，推完 "Accessed …"，等它的菜单出现。"""
    if not _pending_selection_is_wanted(run, which):
        choose(run, run.screen().options[which])
    try:
        run.wait_for(
            lambda t: menu[0] in t.options,
            expect=f"{menu[0]} 菜单出现",
            advance=lambda t: bool(t.dialog_text) and menu[0] not in t.options,
        )
    except Abort as exc:
        raise Abort(exc.code, f"{exc.reason}；{_screen_state(run)}") from exc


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
