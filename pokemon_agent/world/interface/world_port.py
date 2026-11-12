"""世界接口：用裸字段推进模拟器，读取确定性的内存观测。

模块不认识 harness 信封；双向转换由 tool 层完成。"""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from .domain import ActionSpace, StepOutcome, TaskPerceived


@runtime_checkable
class WorldPort(Protocol):
    """一个可推进、可观测的世界。"""

    def reset(
        self,
        *,
        start_state: bytes | None = None,
    ) -> None:
        """重置到初始状态。**不感知**——第一帧由调用方另调 `perceive_task()` 拿。

        start_state 非 None 时用该字节起点重置，不读 state_path、不走开机；
        不给则保留原来的起点行为。
        读档后不推进帧。
        前置条件：给了 start_state 则必须非空。
        """
        ...

    def get_action_space(self) -> ActionSpace:
        """按**当前这一帧**算此刻的能力掩码：原子键与脚本在同一命名空间。

        **为什么这一条从 tool 层搬进 world**（2026-09-29）：掩码的依据是当前帧的
        overlay 与场合，而"当前帧"只有 world 有——MCP 化之后 world 住在独立
        进程里，tool 层在另一个进程拿不到帧，算不出来。
        掩码由 world 按当前帧计算，用 `world/action_space.py::compute_action_space`
        这一个纯函数。

        返回 `ActionSpace`：`mask`（名字 → 此刻是否可用，覆盖全部键 + 本场合
        可用的脚本）、`entries`（各条目的参数签名与说明）、`scene`。

        前置条件：已 `reset()`（要读当前帧）。
        后置条件：至少有一个 enabled 的动作。
        """
        ...

    def all_actions(self) -> list[str]:
        """列出这个世界支持的全部动作名（**与状态无关**）。

        **P2 起不再是"掩码"的入口**——掩码走 `get_action_space()`。本方法只剩
        一个用途：给调用方枚举命名空间的全体（`mask` 里 False 的那些也要有名字）。
        """
        ...

    def step(self, key: str, *, settle: bool = True) -> StepOutcome:
        """按一个键并推进世界；之后那一帧由调用方另调 `perceive_task()` 拿。

        `settle` 决定按键后是否等待世界稳定；False 时立即在按键帧后返回。
        返回 StepOutcome；关闭等待时 settled=None 且 waited_frames=0。
        前置条件：`key` 在 `all_actions()` 中，当前 episode 未结束。
        失败：未知按键是调用方 bug，assert 拦下。
        """
        ...

    def perceive_task(self) -> TaskPerceived:
        """感知当前这一帧（task 层）：**不调视觉模型**，只读内存与屏幕缓冲。

        返回的 `FrameObservation` 带场合（`scene`），`perceived=False`；画面字段二选一——
        屏上有字只给 `screen`，没字只给 `walk_map`。
        前置条件：已 `reset()`。
        后置条件：不会失败；返回的是此刻的新观测。
        """
        ...

    def read_wram(self) -> bytes:
        """数据集冻结用的只读口：返回 0xC000–0xDFFF，不推进世界。

        后置条件：返回恰好 8192 字节；长度违约时实现断言失败。
        """
        ...

    def load_state(self, data: bytes) -> None:
        """用调用方提供的字节串把模拟器恢复到起点；读档后不推进帧。

        前置条件：`data` 是本世界兼容的非空状态。
        """
        ...
