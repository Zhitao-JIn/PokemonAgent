"""PC 菜单的共用推进与列表判定，包括首屏没有 CANCEL 的长列表。"""

from collections.abc import Callable

from ...interface import ScreenText
from ...screen_text import overlay_of
from ..engine import Abort, ScriptRun
from ..execution_types import ScriptReason
from .common import choose


def _clear_leftover_dialog(run: ScriptRun) -> None:
    """入口清掉上一手留下的覆盖对话：干净入口一键不按，未知界面不按键直接失败。

    `dialog_over_menu` 为真时才按 A（只清认得出的叠层对话）；画面本来干净时
    `wait_for` 立即返回。清 30 次仍不干净、或入口是认不出的对话，抛 `Abort`
    并在消息里带上当前 scene / overlay / dialog / options / cursor。
    """
    text = run.screen()
    if text.dialog_text and not text.dialog_over_menu:
        raise Abort(ScriptReason.UNEXPECTED_SCREEN, f"未知界面：{_screen_state(run)}")
    try:
        run.wait_for(
            lambda t: not t.dialog_over_menu,
            expect="PC 残留对话清除",
            advance=lambda t: t.dialog_over_menu,
        )
    except Abort as exc:
        raise Abort(exc.code, f"{exc.reason}；{_screen_state(run)}") from exc


def _screen_state(run: ScriptRun) -> str:
    """排查用的当前画面：scene、overlay、dialog、options、cursor。"""
    text = run.screen()
    return (
        f"scene={run.scene_now().value} overlay={overlay_of(text).value} "
        f"dialog={text.dialog_text!r} options={text.options} cursor={text.cursor!r}"
    )


def _open(run: ScriptRun, which: int, menu: tuple[str, ...]) -> None:
    """主菜单选第 `which` 台 PC，推完 "Accessed …"，等它的菜单出现。"""
    _clear_leftover_dialog(run)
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
