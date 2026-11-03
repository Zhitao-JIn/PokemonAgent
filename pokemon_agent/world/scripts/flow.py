"""对话推进与场合等待。

advance_dialog 显式选择地图操作的战斗、选项与换图中断；wait_until_scene 只推进帧，
以 transition 场合结束与时间预算为停止条件。"""

from __future__ import annotations

from typing import Any

from .engine import Halt, ScriptResult, ScriptRun, WorldConsole
from .movement import _run
from .timing import POLL_FRAMES

_WALK = "walk"
_TRANSITION = "transition"


def advance_dialog(console: WorldConsole, max_presses: int = 30) -> ScriptResult:
    """推进当前对话框到底：反复按 a 直到画面回野外（对话关闭）或出选项 / 进战斗。

    - 三框对话收完回野外 → `ok`；
    - 预算内推不完 → `still_talking`；
    - 中途出选项框 → `choice_presented`（冻结，绝不代选）；
    - 进战斗 → `battle_started`。
    """
    run = _run(console, budget=max_presses)
    presses = 0
    try:
        while presses < max_presses:
            if run.budget <= 0:
                return run.finish(
                    ok=False, code="still_talking", extra=_adv_extra(console, presses)
                )
            run.budget -= 1
            presses += 1
            run.press("a")
            text = console.read()
            # 对话结束：场合回野外且无对话文字、无光标（不该有光标，但兜底）
            if console.scene() == _WALK or (not text.dialog_text and not text.has_cursor):
                return run.finish(ok=True, code="ok", extra=_adv_extra(console, presses))
        return run.finish(ok=False, code="still_talking", extra=_adv_extra(console, presses))
    except Halt as halt:
        extra: dict[str, Any] = _adv_extra(console, presses)
        extra.update(halt.extra)
        if halt.code == "choice_presented":
            # 对话里嵌了选项：冻结，已收文本照带
            return run.finish(ok=False, code="choice_presented", extra=extra)
        return run.finish(ok=halt.ok, code=halt.code, extra=extra)


def _adv_extra(console: WorldConsole, presses: int) -> dict[str, Any]:
    return {
        "presses": presses,
        "final_screen_text": console.read().screen,
    }


def wait_until_scene(console: WorldConsole, timeout_s: int = 10) -> ScriptResult:
    """等待当前帧退出 `transition`：不按键、只 tick；超时 → `timeout`。

    约 60fps 估算帧预算。若调用时已经不在 transition，立即成功并返回当前场合。
    """
    frames_budget = max(timeout_s * 60, POLL_FRAMES)
    run = ScriptRun(
        console,
        budget=frames_budget,
        start_map_id=console.map_id(),
        start_pos=console.pos(),
    )
    waited = 0
    current_scene = console.scene()
    run.observe(settled=current_scene != _TRANSITION)
    if current_scene != _TRANSITION:
        return run.finish(
            ok=True,
            code="ok",
            extra={"waited_frames": waited, "scene": current_scene},
        )
    while waited < frames_budget:
        tick_frames = min(POLL_FRAMES, frames_budget - waited)
        console.tick(tick_frames)
        waited += tick_frames
        current_scene = console.scene()
        run.observe(settled=current_scene != _TRANSITION)
        if current_scene != _TRANSITION:
            return run.finish(
                ok=True,
                code="ok",
                extra={"waited_frames": waited, "scene": current_scene},
            )
    return run.finish(
        ok=False,
        code="timeout",
        extra={"waited_frames": waited, "scene": current_scene},
    )


__all__ = ["advance_dialog", "wait_until_scene"]
