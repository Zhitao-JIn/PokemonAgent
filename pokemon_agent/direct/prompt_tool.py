"""按配置装配 harness 文案渲染器。"""

from pathlib import Path

from pokemon_agent.prompt import PromptGateway, PromptRenderer


def build_prompt_renderer(registry: str) -> PromptRenderer:
    """使用仓库相对路径或显式绝对路径加载 prompt 注册表。"""
    path = Path(registry)
    if not path.is_absolute():
        path = Path(__file__).resolve().parents[2] / path
    return PromptGateway(path)
