"""trace 门面接收的请求类型。"""

from .FromHarnessToTraceToolAppendNoteReadReq import (
    FromHarnessToTraceToolAppendNoteReadReq,
)
from .TraceActionReq import (
    FromHarnessToTraceToolAppendActCallReq,
    FromHarnessToTraceToolAppendAdvanceStepReq,
    FromHarnessToTraceToolAppendCheckStallReq,
    FromHarnessToTraceToolAppendChooseVerdictReq,
    FromHarnessToTraceToolAppendGetActionSpaceReq,
    FromHarnessToTraceToolAppendSenseFrameReq,
    FromHarnessToTraceToolAppendWarningReq,
)
from .TraceCallReq import (
    FromHarnessToTraceToolAppendCallReq,
    FromHarnessToTraceToolAppendJudgeCallReq,
)
from .TraceDecisionReq import (
    FromHarnessToTraceToolAppendBudgetReq,
    FromHarnessToTraceToolAppendCallExhaustedReq,
    FromHarnessToTraceToolAppendDecomposeVerdictReq,
    FromHarnessToTraceToolAppendEpisodeFallbackReq,
    FromHarnessToTraceToolAppendJudgeVerdictReq,
    FromHarnessToTraceToolAppendPlanVerdictReq,
    FromHarnessToTraceToolAppendRunFallbackReq,
    FromHarnessToTraceToolAppendSettleGoalReq,
    FromHarnessToTraceToolAppendSettleTaskReq,
    FromHarnessToTraceToolAppendTaskFallbackReq,
)
from .TraceLifecycleReq import (
    FromHarnessToTraceToolAppendEpisodeEndReq,
    FromHarnessToTraceToolAppendEpisodeStartReq,
    FromHarnessToTraceToolAppendLifecycleErrorReq,
    FromHarnessToTraceToolAppendRunEndReq,
    FromHarnessToTraceToolAppendRunStartReq,
    FromHarnessToTraceToolAppendTaskEndReq,
    FromHarnessToTraceToolAppendTaskStartReq,
)
from .TraceMemoryReq import (
    FromHarnessToTraceToolAppendReadExpansionReq,
    FromHarnessToTraceToolAppendReadSelectionReq,
    FromHarnessToTraceToolAppendRetrieveReq,
    FromHarnessToTraceToolAppendWriteActReq,
    FromHarnessToTraceToolAppendWriteEpisodeReq,
    FromHarnessToTraceToolAppendWriteRunReq,
    FromHarnessToTraceToolAppendWriteTaskReq,
)

TraceRequestVariants = (
    FromHarnessToTraceToolAppendCallReq
    | FromHarnessToTraceToolAppendJudgeCallReq
    | FromHarnessToTraceToolAppendRunStartReq
    | FromHarnessToTraceToolAppendRunEndReq
    | FromHarnessToTraceToolAppendEpisodeStartReq
    | FromHarnessToTraceToolAppendEpisodeEndReq
    | FromHarnessToTraceToolAppendTaskStartReq
    | FromHarnessToTraceToolAppendTaskEndReq
    | FromHarnessToTraceToolAppendLifecycleErrorReq
    | FromHarnessToTraceToolAppendWarningReq
    | FromHarnessToTraceToolAppendSenseFrameReq
    | FromHarnessToTraceToolAppendChooseVerdictReq
    | FromHarnessToTraceToolAppendActCallReq
    | FromHarnessToTraceToolAppendCheckStallReq
    | FromHarnessToTraceToolAppendGetActionSpaceReq
    | FromHarnessToTraceToolAppendAdvanceStepReq
    | FromHarnessToTraceToolAppendRetrieveReq
    | FromHarnessToTraceToolAppendReadSelectionReq
    | FromHarnessToTraceToolAppendReadExpansionReq
    | FromHarnessToTraceToolAppendWriteActReq
    | FromHarnessToTraceToolAppendWriteTaskReq
    | FromHarnessToTraceToolAppendWriteEpisodeReq
    | FromHarnessToTraceToolAppendWriteRunReq
    | FromHarnessToTraceToolAppendBudgetReq
    | FromHarnessToTraceToolAppendCallExhaustedReq
    | FromHarnessToTraceToolAppendJudgeVerdictReq
    | FromHarnessToTraceToolAppendPlanVerdictReq
    | FromHarnessToTraceToolAppendDecomposeVerdictReq
    | FromHarnessToTraceToolAppendSettleGoalReq
    | FromHarnessToTraceToolAppendSettleTaskReq
    | FromHarnessToTraceToolAppendNoteReadReq
    | FromHarnessToTraceToolAppendTaskFallbackReq
    | FromHarnessToTraceToolAppendEpisodeFallbackReq
    | FromHarnessToTraceToolAppendRunFallbackReq
)
