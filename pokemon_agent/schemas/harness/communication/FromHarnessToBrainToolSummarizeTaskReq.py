"""`FromHarnessToBrainToolSummarizeTaskReq`：harness → `BrainTool` 的 task 蒸馏请求。

**`entries` 装本 task 区间的全部 ActMemory**；正/负判断由蒸馏那次调用自己做（
不再有单独的标注入参）。
`prompt` 不在这里：`TaskSummarizer.summarize_task()` 入口处自己拼。
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from pokemon_agent.schemas.harness.domain.termination import Settled, Termination
from pokemon_agent.schemas.memory import ActMemory, MemoryTreeNode

from .FromHarnessToMemlabToolRetrieveResp import RetrievedNote


class FromHarnessToBrainToolSummarizeTaskReq(Settled, BaseModel):
    """harness 侧组装、交给 `TaskSummarizer` 的 task 蒸馏请求。

    `success_criteria` / `knowledge` / `task_background` 与该层最后一次判定的取值同源
    （`state.goal.success_criteria` / `task_prompt_knowledge(state)` /
    `state.task_ctx.background`）——同层 judge 与 summarize 的前缀要逐字节相同，
    素材差一个字前缀就分叉。`goal` 字符串保留：记忆的来源章仍用它。
    """

    entries: list[ActMemory] = Field(
        min_length=1, description="本 task 区间的全部 ActMemory，按 step 升序"
    )
    task_goal_id: str
    task_id: str = Field(description="本 task 的标识（来源章）")
    episode_id: str = Field(description="所属 episode 的标识（来源章）")
    run_id: str = Field(description="所属 run 的标识（来源章）")
    goal: str = Field(description="本 task 的目标")
    success_criteria: str = Field(description="本 task 的成功判据（与判定同源）")
    knowledge: str = Field(description="本任务检索到的领域知识全文（与判定同源）")
    task_background: list[MemoryTreeNode | RetrievedNote] = Field(
        description="本 episode 内更早 task 的部分展开树，不含本 task（与判定同源）"
    )
    summary_source: Literal["llm"] = Field(default="llm", description="task 摘要来源")
    grounding_texts: list[str] = Field(default_factory=list)
    termination: Termination = Field(description="终止类别（`success` 由它推出）")
    judge_reason: str = Field(
        default="", description="判停时的判定依据——蒸馏写结论时的参考，不必复述"
    )
    steps_used: int = Field(description="本 task 消耗的键数")
    max_steps: int = Field(description="本 task 的键预算")
