"""Prompt 网关与独立任务契约的公共出口。"""

from .errors import PromptRegistryError
from .gateway import PromptGateway, RenderedPrompt
from .harness_text import (
    EpisodeFacts,
    EpisodeFallbackInput,
    ErrorReasonInput,
    JudgeReasonInput,
    RunFallbackInput,
    TaskFacts,
    TaskFallbackInput,
    TaskMechanicalInput,
    render_text,
)
from .interfaces import PromptRenderer
from .menu_under_dialog import menu_under_dialog
from .records import BackgroundNoteRecord, BackgroundRecord, TreeNodeRecord
from .registry import active_versions
from .tasks.decide_action.params import DecideActionParams
from .tasks.decompose.params import DecomposeParams
from .tasks.fragments.distill_output.params import DistillOutputParams
from .tasks.fragments.goal.params import GoalParams
from .tasks.fragments.image_reading.params import ImageReadingParams
from .tasks.fragments.knowledge.params import KnowledgeParams
from .tasks.fragments.prompt_layout.params import PromptLayoutParams
from .tasks.judge_success.params import JudgeParams
from .tasks.output_retry.params import OutputRetryParams
from .tasks.run_plan.params import RunPlanParams
from .tasks.select_expansion.params import SelectExpansionParams
from .tasks.summarize.params import SummarizeParams
from .tasks.summarize_run.params import SummarizeRunParams
from .tasks.summarize_task.params import SummarizeTaskParams

__all__ = [
    "EpisodeFacts",
    "EpisodeFallbackInput",
    "ErrorReasonInput",
    "JudgeReasonInput",
    "RunFallbackInput",
    "TaskFacts",
    "TaskFallbackInput",
    "TaskMechanicalInput",
    "render_text",
    "PromptRenderer",
    "PromptGateway",
    "RenderedPrompt",
    "menu_under_dialog",
    "BackgroundNoteRecord",
    "BackgroundRecord",
    "TreeNodeRecord",
    "PromptRegistryError",
    "active_versions",
    "SummarizeParams",
    "SummarizeTaskParams",
    "SummarizeRunParams",
    "SelectExpansionParams",
    "JudgeParams",
    "DecomposeParams",
    "RunPlanParams",
    "DecideActionParams",
    "OutputRetryParams",
    "DistillOutputParams",
    "ImageReadingParams",
    "GoalParams",
    "KnowledgeParams",
    "PromptLayoutParams",
]
