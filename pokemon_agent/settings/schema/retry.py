"""重试预算与退避间隔。"""

from pydantic import Field

from .base import Section


class RetryConfig(Section):
    """重试预算与退避。

    `brain_max_attempts` 含首次；`backoff_s` 用于非超时失败，`timeout_backoff_s` 是超时后的
    退避起点（逐次翻倍）。
    """

    eval_grader_format_attempts: int = Field(gt=0)
    brain_max_attempts: int = Field(gt=0)
    perception_max_retries: int = Field(gt=0)
    backoff_s: float = Field(ge=0, allow_inf_nan=False)
    timeout_backoff_s: float = Field(ge=0, allow_inf_nan=False)
