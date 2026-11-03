"""settings：根目录全局 `config.json` 的类型化入口，支持显式运行时覆盖。

对外：`load_config()` 加载；`AppConfig` 是生效配置的类型；`ResolvedConfig` 带出处与摘要；
各配置段的类型（`ModelsConfig` / `RetryConfig` / …）供 tool 层工厂做类型标注。
"""

from .errors import ConfigFileError, ConfigValidationError, SettingsError
from .loader import load_config
from .paths import resolve_path, write_snapshot
from .schema import (
    ActionLimitsConfig,
    AppConfig,
    BudgetConfig,
    DebugSection,
    LoopConfig,
    MemoryConfig,
    ModelLink,
    ModelsConfig,
    PathsSection,
    PlanModelLink,
    ResolvedConfig,
    RetryConfig,
    ReviewConfig,
    RunSection,
    ServicesSection,
    TraceSection,
)

__all__ = [
    "ActionLimitsConfig",
    "AppConfig",
    "BudgetConfig",
    "ConfigFileError",
    "ConfigValidationError",
    "DebugSection",
    "LoopConfig",
    "MemoryConfig",
    "ModelLink",
    "ModelsConfig",
    "PathsSection",
    "PlanModelLink",
    "ResolvedConfig",
    "RetryConfig",
    "ReviewConfig",
    "RunSection",
    "ServicesSection",
    "SettingsError",
    "TraceSection",
    "load_config",
    "resolve_path",
    "write_snapshot",
]
