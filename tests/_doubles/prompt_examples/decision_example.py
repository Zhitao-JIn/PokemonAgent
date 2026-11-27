"""从 harness 请求显式转换并渲染活动决策版本。"""

from pokemon_agent.direct.brain_tool import decide_prompt_params
from pokemon_agent.prompt import PromptGateway
from pokemon_agent.schemas.harness import FromHarnessToBrainToolChooseOnceReq
from tests._harness_fixtures.app_config import DEFAULT_PROMPT_REGISTRY


def build_prompt(req: FromHarnessToBrainToolChooseOnceReq) -> str:
    """渲染动作决策 prompt。"""
    return (
        PromptGateway(DEFAULT_PROMPT_REGISTRY)
        .render("decide_action", decide_prompt_params(req))
        .text
    )
