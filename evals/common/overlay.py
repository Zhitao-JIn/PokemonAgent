"""evals 的配置覆盖文件构造：把全局 `config.json` 的 profile 与运行时事实翻成 settings 覆盖层。

被测系统（`build_real`）只认根目录 `config.json` 加运行时覆盖；评测线要改的
只有预算、型号、trace 后端，以及每条样本独有的 run_id / 分支 / 落盘目录 / 服务地址。
这些都写成覆盖 JSON 文件交给 `build_real(config=[…])`，跑完后文件原样留在工作目录里，
"这次评测到底用了什么值"一目了然。
"""

from __future__ import annotations

import hashlib
import json
import os
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from evals.agent_goal_run.dataset.schemas import EvalSample
from evals.common.budget import derive_sample_budget
from evals.runconfig import MODEL_LINKS, resolve_model_thinking, resolve_models

_LINK_OF_PARAM = {
    "text_model": "text",
    "judge_model": "judge",
    "summary_model": "summary",
    "plan_model": "plan",
}


def eval_overlay(cfg: Mapping[str, Any]) -> dict[str, Any]:
    """`config.json` → settings 覆盖层：预算、型号与逐链路 thinking、trace 后端与可选 registry。"""
    models = resolve_models(cfg["models"])
    thinking = resolve_model_thinking(cfg)
    overlay: dict[str, Any] = {
        "budget": dict(cfg["budget"]),
        "trace": {"backend": str(cfg.get("trace_backend", "local"))},
        "models": {
            _LINK_OF_PARAM[param]: {"model": models[param], "thinking": thinking[param]}
            for param in MODEL_LINKS
        },
    }
    prompt_registry = cfg.get("prompt_registry")
    if prompt_registry:
        overlay["prompt"] = {"registry": str(prompt_registry)}
    return overlay


def sample_overlay(
    *,
    run_id: str,
    work: Path,
    sample: EvalSample | None = None,
    config: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """一条样本的运行时事实：身份、落盘目录、服务地址（取自评测进程环境）。"""
    service_urls = {
        key: value
        for key, variable in (
            ("world_server_url", "MCP_WORLD_SERVER_URL"),
            ("memory_server_url", "MCP_MEMORY_SERVER_URL"),
        )
        if (value := os.environ.get(variable)) is not None
    }
    overlay: dict[str, Any] = {
        "run": {"run_id": run_id},
        "paths": {
            "runs_root": str(work),
            "trace": "trace",
            "memory": "memory",
            "config_snapshot": "config_snapshots",
        },
        "services": service_urls,
    }
    if sample is not None and config is not None:
        budget = derive_sample_budget(sample, config)
        overlay["budget"] = {
            key: budget[key] for key in ("max_total_actions", "wall_clock_s", "max_episodes")
        }
    return overlay


def write_overlay(path: Path, overlay: Mapping[str, Any]) -> tuple[Path, str]:
    """落成 JSON 覆盖文件，返回 `(路径, sha256)`。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    content = (json.dumps(dict(overlay), ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    path.write_bytes(content)
    return path, hashlib.sha256(content).hexdigest()


__all__ = ["eval_overlay", "sample_overlay", "write_overlay"]
