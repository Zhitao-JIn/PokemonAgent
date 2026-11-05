"""直接读屏幕文字：把 20×18 的 tile 缓冲（`wTileMap`）按《宝可梦 红》英文字表解码，"""

from __future__ import annotations

from .interface import Facts, Memory
from .interface.domain.screen_text import ScreenText
from .ram import SCREEN_COLS, SCREEN_ROWS, W_TILEMAP
from .screen_glyphs import graphic_only, has_text_neighbor, title_logo
from .screen_layout import is_keyboard, keyboard_screen
from .screen_menu import read_menu

W_IS_IN_BATTLE = 0xD057


def overlay_of(text: ScreenText) -> Facts.Overlay:
    """按键控制模式：盖在菜单上的对话与严格对话为 DIALOG，光标、数量框或完整价格列表为 CHOICE。"""
    if text.dialog_over_menu:
        return Facts.Overlay.DIALOG
    if text.has_cursor or text.quantity_box or (text.options and any(text.option_details)):
        return Facts.Overlay.CHOICE
    if text.strict_dialog:
        return Facts.Overlay.DIALOG
    return Facts.Overlay.NONE


"""战斗标志：0 = 不在战斗；1 = 野生战；2 = 训练师战。"""

CURSOR = 0xED
HOLLOW_CURSOR = 0xEC
"""实心光标 `▶` 与空心光标 `▷`：菜单把输入让给盖在上面的对话框时，游戏把光标画成空心。"""
BOX_TOP_LEFT, BOX_HORIZONTAL, BOX_TOP_RIGHT = 0x79, 0x7A, 0x7B
BOX_VERTICAL, BOX_BOTTOM_LEFT, BOX_BOTTOM_RIGHT = 0x7C, 0x7D, 0x7E
_BORDERS = {
    BOX_TOP_LEFT,
    BOX_HORIZONTAL,
    BOX_TOP_RIGHT,
    BOX_VERTICAL,
    BOX_BOTTOM_LEFT,
    BOX_BOTTOM_RIGHT,
}
SPACE = 0x7F
DIALOG_TOP = 12
"""底部对话框上边所在的行。"""
DEX_TOP = 9
DEX_LEFT, DEX_RIGHT = 0x66, 0x67
DEX_CORNERS = {(DEX_TOP, 0): 0x68, (DEX_TOP, 19): 0x6A, (17, 0): 0x6C, (17, 19): 0x6E}
"""图鉴条目页说明框的边：分隔线两端、底边两角、左右竖边（图鉴专用图形，不是普通框线）。"""

CHARMAP: dict[int, str] = {
    SPACE: " ",
    0x9A: "(",
    0x9B: ")",
    0x9C: ":",
    0x9D: ";",
    0x9E: "[",
    0x9F: "]",
    0xBA: "é",
    0xBB: "'d",
    0xBC: "'l",
    0xBD: "'s",
    0xBE: "'t",
    0xBF: "'v",
    0xE0: "'",
    0xE1: "PK",
    0xE2: "MN",
    0xE3: "-",
    0xE4: "'r",
    0xE5: "'m",
    0xE6: "?",
    0xE7: "!",
    0xE8: ".",
    0xEC: "▷",
    CURSOR: "▶",
    0xEE: "▼",
    0xEF: "♂",
    0xF0: "¥",
    0xF1: "×",
    0xF2: ".",
    0xF3: "/",
    0xF4: ",",
    0xF5: "♀",
    **{0x80 + i: chr(ord("A") + i) for i in range(26)},
    **{0xA0 + i: chr(ord("a") + i) for i in range(26)},
    **{0xF6 + i: str(i) for i in range(10)},
}
"""tile id → 字符（英文版《红》字表）。不在表里的 tile 不是文字。"""

LEVEL, HP_LABEL, BAR_LEFT = 0x6E, 0x71, 0x62
BAR_EMPTY, BAR_FULL = 0x63, 0x6B
BAR_RIGHT = frozenset({0x6C, 0x6D})
QUANTITY_DIGITS = 2
_BAR = {BAR_EMPTY + i: " ▏▎▍▌▋▊▉█"[i] for i in range(BAR_FULL - BAR_EMPTY + 1)}
_LINES = {
    BOX_TOP_LEFT: "┌",
    BOX_HORIZONTAL: "─",
    BOX_TOP_RIGHT: "┐",
    BOX_VERTICAL: "│",
    BOX_BOTTOM_LEFT: "└",
    BOX_BOTTOM_RIGHT: "┘",
    0x6F: "└",
    0x76: "─",
    0x77: "┘",
    0x78: "│",
}
"""只在渲染整屏时用的图块：边框（含战斗 HUD 的框线 0x6F / 0x76–0x78）、等级、血条。"""


def read_tiles(mem: Memory) -> list[list[int]]:
    """屏幕 20×18 个 tile id，按行。"""
    return [
        [mem[W_TILEMAP + row * SCREEN_COLS + col] for col in range(SCREEN_COLS)]
        for row in range(SCREEN_ROWS)
    ]


def read_screen_text(mem: Memory) -> ScreenText:
    """读这一帧的对话、选项（含附注）、光标、叠加层判据、覆盖判定与整屏渲染。"""
    tiles = read_tiles(mem)
    in_battle = mem[W_IS_IN_BATTLE] != 0
    menu = read_menu(tiles, CHARMAP, _text, in_battle=in_battle)
    dialog = _read_dialog(tiles)
    has_cursor = any(CURSOR in row for row in tiles)
    quantity = _quantity_box(tiles)
    dex = _read_dex_text(tiles)
    if dex is not None:
        dialog = dex  # 图鉴说明按对话处理（用户 1007 裁决）
    dialog_box = tiles[DIALOG_TOP][0] == BOX_TOP_LEFT or dex is not None
    options = [item for row in menu.grid for item in row]
    return ScreenText(
        dialog_text=dialog,
        has_cursor=has_cursor,
        quantity_box=quantity,
        strict_dialog=dialog_box and not has_cursor and not quantity and _only_dialog_box(tiles),
        dialog_over_menu=_dialog_over_menu(
            tiles,
            options,
            has_cursor=has_cursor,
            has_hollow=any(HOLLOW_CURSOR in row for row in tiles),
            quantity=quantity,
            dex_page=dex is not None,
        ),
        screen=render_screen(tiles, in_battle=in_battle),
        options=options,
        cursor=menu.grid[menu.cell[0]][menu.cell[1]] if menu.cell is not None else "",
        option_grid=menu.grid,
        cursor_cell=menu.cell,
        option_details=menu.details,
        covered=menu.covered,
        in_battle=in_battle,
    )


def _dialog_over_menu(
    tiles: list[list[int]],
    options: list[str],
    *,
    has_cursor: bool,
    has_hollow: bool,
    quantity: bool,
    dex_page: bool,
) -> bool:
    """盖在菜单上的对话此刻是否持有输入（单帧结构判据，不用推进箭头、不匹配台词）。

    前置条件：底部对话框画着、没有数量框、不是图鉴页。
    R-A（主菜单）：实心 `▶` 还在，`options` 同时含 `LOG OFF` 与至少一项以 `PC` 结尾的选项。
        主菜单稳定时底部没有对话框，所以主菜单上方出现对话框就是消息在等 A；
        `LOG OFF` 单独不够——物品菜单的第四项也是它。
    R-B（休眠菜单）：没有实心 `▶`，但屏上有空心 `▷`，说明菜单把输入让给了对话。
    """
    if tiles[DIALOG_TOP][0] != BOX_TOP_LEFT or quantity or dex_page:
        return False
    if has_cursor:
        return "LOG OFF" in options and any(option.endswith("PC") for option in options)
    return has_hollow


def render_screen(tiles: list[list[int]], *, in_battle: bool) -> str:
    """整屏逐行渲成文字；行尾空白去掉，行数不变（空行留着，保住上下位置关系）。"""
    if title_logo(tiles) or graphic_only(tiles):
        return ""
    keyboard = is_keyboard(tiles)
    text = "\n".join(_render_row(row, in_battle, keyboard=keyboard).rstrip() for row in tiles)
    text = keyboard_screen(text, tiles)
    return text if text.strip("·\n ") else ""


def _render_row(row: list[int], in_battle: bool, *, keyboard: bool = False) -> str:
    """一行图块渲成文字。"""
    hud = _hud_positions(row, in_battle)
    return "".join(
        "_"
        if keyboard and t in (0x76, 0x77)
        else "No"
        if t == 0x74 and i + 1 < len(row) and row[i + 1] == 0xF2
        else "·"
        if t == 0xFF and not has_text_neighbor(row, i)
        else _glyph(t)
        if t in CHARMAP or t in _LINES or i in hud
        else "·"
        for i, t in enumerate(row)
    )


def _hud_positions(row: list[int], in_battle: bool) -> set[int]:
    """这一行里成形的 HUD 图块的位置。"""
    digits = set(range(0xF6, 0x100))
    after = [*row[1:], SPACE]
    ok: set[int] = set()
    for i, (tile, nxt) in enumerate(zip(row, after, strict=True)):
        if tile == HP_LABEL and nxt == BAR_LEFT:
            end = i + 2
            while end < len(row) and row[end] in _BAR:
                end += 1
            if end > i + 2 and end < len(row) and row[end] in BAR_RIGHT:
                ok.update(range(i, end + 1))
        level = tile == LEVEL and nxt in digits
        id_no = (
            (tile == 0x74 and nxt == 0xF2)
            or not in_battle
            and (
                (tile == 0x73 and nxt == 0x74) or (tile == 0x74 and (nxt in digits or nxt == 0xF2))
            )
        )
        if level or id_no:
            ok.add(i)
    return ok


def _glyph(tile: int) -> str:
    """一个图块在整屏渲染里的样子（调用方已判过它该不该按 HUD 渲）。"""
    if tile in CHARMAP:
        return CHARMAP[tile]
    if tile in _LINES:
        return _LINES[tile]
    if tile in _BAR:
        return _BAR[tile]
    if tile in BAR_RIGHT:
        return "]"
    return {LEVEL: ":L", HP_LABEL: "HP:", BAR_LEFT: "[", 0x73: "ID", 0x74: "No."}.get(tile, "·")


def _quantity_box(tiles: list[list[int]]) -> bool:
    """屏幕上有数量框：框的左边线后紧跟 `×` 与两位数字（`│×01`）。"""
    digits = {0xF6 + i for i in range(10)}
    return any(
        row[c - 1] == BOX_VERTICAL
        and row[c] == 0xF1
        and all(row[c + 1 + k] in digits for k in range(QUANTITY_DIGITS))
        for row in tiles
        for c in range(1, SCREEN_COLS - QUANTITY_DIGITS)
    )


def _only_dialog_box(tiles: list[list[int]]) -> bool:
    """屏幕上唯一的框是底部对话框：对话框自己的边之外，任何地方都没有框线图块。"""
    top, bottom, right = 12, SCREEN_ROWS - 1, SCREEN_COLS - 1
    for r, row in enumerate(tiles):
        for c, tile in enumerate(row):
            if tile not in _BORDERS:
                continue
            on_dialog_edge = top <= r <= bottom and (r in (top, bottom) or c in (0, right))
            if not on_dialog_edge:
                return False
    return True


def _text(tiles: list[int]) -> str:
    """一段 tile → 文字；非文字 tile 当空格，最后压掉多余空白。"""
    raw = "".join(CHARMAP.get(tile, " ") if tile not in _BORDERS else " " for tile in tiles)
    return " ".join(raw.replace("▼", " ").split())


def _read_dialog(tiles: list[list[int]]) -> str:
    """左下角 (12, 0) 为 `┌` 的底部框里的文字；没有这个框返回空串。"""
    top = DIALOG_TOP
    if tiles[top][0] != BOX_TOP_LEFT:
        return ""
    lines = []
    for row in range(top + 1, SCREEN_ROWS - 1):
        segment = tiles[row][1 : SCREEN_COLS - 1]
        end = next((i for i, tile in enumerate(segment) if tile in _BORDERS), len(segment))
        lines.append(_text(segment[:end]))
    return " ".join(line for line in lines if line)


def _read_dex_text(tiles: list[list[int]]) -> str | None:
    """图鉴条目页下半的说明文字；不是图鉴条目页返回 None（说明还没打出来时为空串）。"""
    framed = all(tiles[r][c] == tile for (r, c), tile in DEX_CORNERS.items()) and all(
        tiles[r][0] == DEX_LEFT and tiles[r][SCREEN_COLS - 1] == DEX_RIGHT
        for r in range(DEX_TOP + 1, SCREEN_ROWS - 1)
    )
    if not framed:
        return None
    lines = [_text(tiles[r][1 : SCREEN_COLS - 1]) for r in range(DEX_TOP + 1, SCREEN_ROWS - 1)]
    return " ".join(line for line in lines if line)


__all__ = ["CHARMAP", "W_IS_IN_BATTLE", "read_screen_text", "read_tiles", "render_screen"]
