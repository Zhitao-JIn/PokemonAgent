"""中期真实 oracle 示例的只读加载；压缩只减少重复观察的文件体积。"""

import gzip
import json
from pathlib import Path

from evals.agent_goal_run.dataset.loader import load
from evals.agent_goal_run.dataset.schemas import EvalSample
from pokemon_agent.direct.trace.content import OtherContent
from pokemon_agent.direct.trace.parse import CONTENT_MODELS, ParsedEvent

ROOT = (
    Path(__file__).resolve().parents[3] / "evals/agent_goal_run/dataset/v20261103_mid_composition"
)


def example(number: int) -> tuple[EvalSample, list[ParsedEvent]]:
    """读取已验证的物理执行，不造模型结论或重新运行模拟器。"""
    sample = load("v20261103_mid_composition")[number - 1]
    data = gzip.decompress((ROOT / "oracle_evidence" / f"M{number:02d}.jsonl.gz").read_bytes())
    events = []
    for line in data.decode("utf-8").splitlines():
        value = json.loads(line)
        if value["kind"] == "sense_frame":
            value["content"].pop("status", None)
        model = CONTENT_MODELS.get(value["kind"], OtherContent)
        value["content"] = model.model_validate(value["content"])
        events.append(ParsedEvent.model_validate(value))
    return sample, events
