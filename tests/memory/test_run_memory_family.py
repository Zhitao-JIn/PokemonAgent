"""假检索 provider 下的 run 落盘、等值召回和整库恢复。"""

from pathlib import Path

import pytest
from pydantic import ValidationError

from pokemon_agent.memory.recall import MemoryCapability
from pokemon_agent.schemas.memory import EpisodeMemory, RunMemory
from tests._doubles.meilisearch_server import fake_knowledge_store








def _run(run_id: str = "r1") -> RunMemory:
    return RunMemory(
        run_id=run_id,
        run_goal="通关 道馆｜目标",
        episodes=3,
        succeeded=2,
        summary="完成两局。",
        markdown="# 运行总结\n完成两局。",
        quality_score=0.5,
        quality_rationale="示例",

        index={"headline": "", "keys": [], "evidence": []},
        campaign_id="default",
        acts_used=0,
        termination="",
        reason="",
        summary_source="llm",
    )






def test_run_memory_requires_campaign_id() -> None:
    with pytest.raises(ValidationError, match="campaign_id"):
        RunMemory.model_validate(_run().model_dump(exclude={"campaign_id"}))
