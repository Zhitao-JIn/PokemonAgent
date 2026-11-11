"""世界执行一个动作段后的结算结果。"""

from pydantic import BaseModel, ConfigDict


class StepOutcome(BaseModel):
    """按键后的稳定状态与等待帧数。"""

    model_config = ConfigDict(frozen=True)

    settled: bool | None
    waited_frames: int
