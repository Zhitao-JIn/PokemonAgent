"""全局 `config.json` 中 eval profiles 的读取与校验。"""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from pokemon_agent.settings import load_config as load_app_config

CONFIG_PATH = Path(__file__).resolve().parents[1] / "config.json"
"""全项目唯一配置文件；eval 档位作为其中的 profile。"""

REQUIRED_KEYS: tuple[str, ...] = (
    "version",
    "split",
    "samples",
    "budget",
    "times",
    "log_dir",
    "trace_backend",
    "ignore_initial_memory",
    "export_memory_dir",
    "models",
    "evaluation_models",
)
"""config.json 必须全填的键；缺一即错。"""

MODEL_LINKS: tuple[str, ...] = (
    "text_model",
    "judge_model",
    "summary_model",
    "plan_model",
)


class ResultGraderConfig(BaseModel):
    """独立结果评分员的完整配置；字段无缺省，不包含密钥值。"""

    model_config = ConfigDict(extra="forbid", frozen=True)

    model: str = Field(min_length=1)
    base_url: str = Field(min_length=1)
    api_key_env: str = Field(min_length=1)
    temperature: float = Field(ge=0)
    max_tokens: int = Field(gt=0)
    timeout_s: float = Field(gt=0)
    thinking: bool


def load_config(
    config_path: str | Path | None = None, *, profile: str | None = None
) -> dict[str, Any]:
    """读唯一配置中的 eval profile；缺少 profile 或必填键时明确报错。"""
    path = CONFIG_PATH if config_path is None else Path(config_path).resolve()
    app = load_app_config(None if path == CONFIG_PATH.resolve() else path)
    eval_config = app.config.eval or {}
    selected_profile = profile or eval_config.get("default_profile")
    profiles = eval_config.get("profiles")
    if not isinstance(profiles, dict) or not isinstance(selected_profile, str):
        raise ValueError("config.json eval 必须提供 default_profile 与 profiles")
    cfg = profiles.get(selected_profile)
    if not isinstance(cfg, dict):
        raise ValueError(f"config.json eval.profiles 缺少 profile: {selected_profile}")
    cfg = dict(cfg)
    missing = [key for key in REQUIRED_KEYS if key not in cfg]
    if missing:
        raise ValueError(f"config.json 缺键：{missing}（配置必须全填，无缺省）")
    return cfg


def resolve_models(models_cfg: dict[str, Any]) -> dict[str, str]:
    """链路型号表：四条链路必须**全部显式**给出型号，缺/空即 ValueError（不再回退）。"""
    missing = [link for link in MODEL_LINKS if not models_cfg.get(link)]
    if missing:
        raise ValueError(f"config.json models 缺链路型号：{missing}（不再做回退）")
    return {link: str(models_cfg[link]) for link in MODEL_LINKS}


def resolve_model_thinking(cfg: Mapping[str, Any]) -> dict[str, bool]:
    """链路思考开关表：四条链路必须**全部显式**给出布尔值，缺项或类型错即 ValueError。

    思考开与关不共用缓存，所以不给缺省、也不回退根配置——漏配一条链路就会让该链路
    的 prompt 前缀与同层另一条链路分叉，评测数字不可比。
    """
    table = cfg.get("model_thinking")
    if not isinstance(table, Mapping):
        raise ValueError(
            "config.json eval profile 缺 model_thinking 对象（四条链路必须显式给出布尔值）"
        )
    missing = [link for link in MODEL_LINKS if link not in table]
    not_bool = [link for link in MODEL_LINKS if link in table and not isinstance(table[link], bool)]
    if missing or not_bool:
        raise ValueError(
            f"config.json model_thinking 不合法：缺项 {missing}，非布尔 {not_bool}"
            "（四条链路必须显式给出布尔值，不回退根配置）"
        )
    return {link: bool(table[link]) for link in MODEL_LINKS}


def resolve_result_grader(evaluation_models: Mapping[str, Any]) -> ResultGraderConfig:
    """读取 result_grader；缺对象或任意字段时 ValueError 列出缺键，无缺省。"""
    values = evaluation_models.get("result_grader")
    if not isinstance(values, dict):
        raise ValueError("config.json evaluation_models 缺 result_grader 对象")
    missing = [key for key in ResultGraderConfig.model_fields if key not in values]
    if missing:
        raise ValueError(f"config.json result_grader 缺键：{missing}（无缺省）")
    return ResultGraderConfig.model_validate(values)


def resolve_grader(
    evaluation_models: Mapping[str, Any],
    grader_model: str | None = None,
) -> ResultGraderConfig | None:
    """解析本次生效的评分员配置；`none` 关闭，其他字符串只覆盖型号。"""
    grader = resolve_result_grader(evaluation_models)
    if grader_model is not None and grader_model.lower() == "none":
        return None
    if grader_model is not None:
        grader = ResultGraderConfig.model_validate({**grader.model_dump(), "model": grader_model})
    return grader


__all__ = [
    "CONFIG_PATH",
    "MODEL_LINKS",
    "REQUIRED_KEYS",
    "ResultGraderConfig",
    "load_config",
    "resolve_grader",
    "resolve_model_thinking",
    "resolve_models",
    "resolve_result_grader",
]
