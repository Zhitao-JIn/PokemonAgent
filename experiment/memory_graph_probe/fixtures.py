"""40 条确定性 fixture（spec §5）。

五类：`scope 镜像 16` / `元数据边界 8` / `时序来源 6` / `高相关干扰 8` / `空检索正文 2`。
全部手写、可人工阅读，不用随机数；写入独占 namespace，ID 前缀 `probe:`。

元数据由适配层确定性盖章，不让 LLM 从正文猜身份字段。生产侧实际只有
`run_id/episode_id/task_id/step/goal_id/run_goal`，`memory_type`/`branch`/`entry_id`/
`termination` 是探针的映射字段（branch 只在 checkpoint 层、entry_id 只在 budget_record）。
"""

from __future__ import annotations

from typing import Any

from .contract import ProbeRecord

# ---------------------------------------------------------------- 常量

RUN_A = "r-001"
RUN_B = "r-002"
BRANCH_MAIN = "b-main"
BRANCH_RESTORE = "b-restore"
GOAL_1 = "g-01"
GOAL_2 = "g-02"
EP_1 = "ep-01"
EP_2 = "ep-02"

# 语义主题：门/入口、治疗/恢复、受阻/绕路、商店购买确认
T_DOOR = "从南侧门口进入城镇，入口处立着一块提示牌。"
T_DOOR_SYN = "经由南面的出入口走入城市，门前有告示。"
T_HEAL = "队伍在宝可梦中心完成治疗，体力全部恢复。"
T_HEAL_SYN = "在中心做完恢复，全队伤势治愈。"
T_BLOCK = "前方道路被巨石阻挡，绕路从东侧草丛通过。"
T_BLOCK_SYN = "主路不通，改走东边草地绕行。"
T_SHOP = "在友好商店确认购买精灵球，钱包扣除相应金额。"
T_SHOP_SYN = "商店结账：买下精灵球并付款。"

_NEUTRAL = "经历记录"  # 中性名称，防止名称 embedding 冒充正文召回（至少 4 条共用）


def _meta(
    memory_type: str,
    run_id: str = RUN_A,
    branch: str = BRANCH_MAIN,
    goal_id: str = GOAL_1,
    episode_id: str = EP_1,
    entry_id: str = "en-01",
    task_id: str = "t-01",
    step: str = "1",
    termination: str = "achieved",
    **extra: str,
) -> dict[str, str]:
    base = {
        "memory_type": memory_type,
        "run_id": run_id,
        "branch": branch,
        "goal_id": goal_id,
        "episode_id": episode_id,
        "entry_id": entry_id,
        "task_id": task_id,
        "step": step,
        "termination": termination,
    }
    base.update(extra)
    return base


def _rec(
    record_id: str,
    metadata: dict[str, str],
    text: str,
    title: str = _NEUTRAL,
    payload_extra: dict[str, Any] | None = None,
) -> ProbeRecord:
    payload: dict[str, Any] = {"title": title, "record_id": record_id}
    if payload_extra:
        payload.update(payload_extra)
    return ProbeRecord(record_id=record_id, metadata=metadata, payload=payload, text=text)


# ---------------------------------------------------------------- 1) scope 镜像（16）

_SCOPE: list[ProbeRecord] = [
    # act 层，run A / goal 1 / ep 1，不同执行 task
    _rec("probe:s01", _meta("act", task_id="t-01", step="1"), T_DOOR),
    _rec("probe:s02", _meta("act", task_id="t-02", step="2"), T_DOOR),
    _rec("probe:s03", _meta("act", episode_id=EP_2, task_id="t-03", step="3"), T_DOOR),
    # task 层
    _rec("probe:s04", _meta("task", task_id="t-01", step="1"), T_DOOR),
    _rec("probe:s05", _meta("task", goal_id=GOAL_2, task_id="t-04", step="4"), T_DOOR),
    # episode 层
    _rec("probe:s06", _meta("episode", episode_id=EP_1, goal_id=GOAL_1), T_DOOR),
    _rec("probe:s07", _meta("episode", episode_id=EP_2, goal_id=GOAL_2), T_DOOR),
    # run 层
    _rec("probe:s08", _meta("run", run_id=RUN_A), T_DOOR),
    _rec("probe:s09", _meta("run", run_id=RUN_B), T_DOOR),
    # 同 run 不同 goal，目标文本相同（不能把文本相同当作身份相同）
    _rec("probe:s10", _meta("act", goal_id=GOAL_1, task_id="t-05", step="5"), T_HEAL),
    _rec("probe:s11", _meta("act", goal_id=GOAL_2, task_id="t-06", step="6"), T_HEAL),
    # 不同 run 使用同一个 goal_id 字面值
    _rec("probe:s12", _meta("act", run_id=RUN_A, goal_id=GOAL_1, task_id="t-07", step="7"), T_HEAL),
    _rec("probe:s13", _meta("act", run_id=RUN_B, goal_id=GOAL_1, task_id="t-08", step="8"), T_HEAL),
    # 同 episode 同 entry 的多次 task 执行（entry_id 相同、task_id 不同）
    _rec("probe:s14", _meta("act", entry_id="en-02", task_id="t-09", step="9"), T_BLOCK),
    _rec("probe:s15", _meta("act", entry_id="en-02", task_id="t-10", step="10"), T_BLOCK),
    # 恢复分支（兄弟分支）
    _rec("probe:s16", _meta("act", branch=BRANCH_RESTORE, task_id="t-11", step="11"), T_BLOCK),
]

# ---------------------------------------------------------------- 2) 元数据边界（8）

_BOUNDARY: list[ProbeRecord] = [
    # m01：缺 branch（缺键必须区分于空串）
    _rec(
        "probe:m01",
        {
            "memory_type": "act",
            "run_id": RUN_A,
            "goal_id": GOAL_1,
            "episode_id": EP_1,
            "entry_id": "en-03",
            "task_id": "t-12",
            "step": "12",
            "termination": "achieved",
        },
        T_SHOP,
    ),
    # m02：branch 为空串
    _rec(
        "probe:m02",
        _meta("act", branch="", task_id="t-13", step="13"),
        T_SHOP,
    ),
    # m03：中文值
    _rec(
        "probe:m03",
        _meta("act", task_id="t-14", step="14", termination="受阻"),
        T_SHOP,
    ),
    # m04：带引号的值（存入引号不能改变条件含义）
    _rec(
        "probe:m04",
        _meta("act", task_id="t-15", step="15", termination='ach"ieved'),
        T_SHOP,
    ),
    # m05：大小写
    _rec(
        "probe:m05",
        _meta("act", task_id="T-16", step="16", termination="ACHIEVED"),
        T_SHOP_SYN,
    ),
    # m06/m07：字符串 1 / 01 / 10 的等值语义
    _rec("probe:m06", _meta("act", task_id="t-17", step="01"), T_SHOP),
    _rec("probe:m07", _meta("act", task_id="t-18", step="10"), T_SHOP),
    # m08：无匹配组合（termination 未出现的值）
    _rec(
        "probe:m08",
        _meta("act", task_id="t-19", step="17", termination="never-seen"),
        T_SHOP,
    ),
]

# ---------------------------------------------------------------- 3) 时序来源（6）

_TEMPORAL: list[ProbeRecord] = [
    # 位置 A→B（event 时间 t1 → t2），写入顺序与事件时间刻意相反
    _rec(
        "probe:t01",
        _meta("act", task_id="t-20", step="18"),
        "玩家位置在城镇南门（A）。",
        payload_extra={"event_time": "2026-10-01T10:00:00+00:00", "place": "A"},
    ),
    _rec(
        "probe:t02",
        _meta("act", task_id="t-20", step="19"),
        "玩家位置移到宝可梦中心（B）。",
        payload_extra={"event_time": "2026-10-01T10:05:00+00:00", "place": "B"},
    ),
    # 队伍受伤 → 治疗
    _rec(
        "probe:t03",
        _meta("act", task_id="t-21", step="20"),
        "队伍受伤：皮卡丘体力降至红色。",
        payload_extra={"event_time": "2026-10-01T10:10:00+00:00"},
    ),
    _rec(
        "probe:t04",
        _meta("act", task_id="t-21", step="21"),
        "队伍在中心完成治疗。",
        payload_extra={"event_time": "2026-10-01T10:15:00+00:00"},
    ),
    # 同一存档恢复后的另一分支：两条互斥事实，分支不同
    _rec(
        "probe:t05",
        _meta("act", branch=BRANCH_MAIN, task_id="t-22", step="22"),
        "主分支：选择从东侧绕路。",
        payload_extra={"event_time": "2026-10-01T10:20:00+00:00"},
    ),
    _rec(
        "probe:t06",
        _meta("act", branch=BRANCH_RESTORE, task_id="t-22", step="22"),
        "恢复分支：选择从西侧绕路。",
        payload_extra={"event_time": "2026-10-01T10:20:00+00:00"},
    ),
]

# ---------------------------------------------------------------- 4) 高相关干扰（8）

_DISTRACTOR: list[ProbeRecord] = [
    # 与查询完全同词，但 scope 不合法（另一 run / 另一分支）
    _rec("probe:d01", _meta("act", run_id=RUN_B, task_id="t-30", step="30"), T_DOOR),
    _rec("probe:d02", _meta("act", run_id=RUN_B, task_id="t-31", step="31"), T_DOOR_SYN),
    _rec("probe:d03", _meta("act", run_id=RUN_B, task_id="t-32", step="32"), T_HEAL),
    _rec("probe:d04", _meta("act", branch=BRANCH_RESTORE, task_id="t-33", step="33"), T_HEAL_SYN),
    _rec("probe:d05", _meta("act", run_id=RUN_B, task_id="t-34", step="34"), T_BLOCK),
    _rec("probe:d06", _meta("act", run_id=RUN_B, task_id="t-35", step="35"), T_SHOP),
    # 与合法记录共享实体（同 entry），但不在允许范围
    _rec(
        "probe:d07",
        _meta("act", entry_id="en-02", run_id=RUN_B, task_id="t-36", step="36"),
        T_BLOCK_SYN,
    ),
    _rec(
        "probe:d08",
        _meta("act", goal_id=GOAL_2, run_id=RUN_B, task_id="t-37", step="37"),
        T_SHOP_SYN,
    ),
]

# ---------------------------------------------------------------- 5) 空检索正文（2）

_EMPTY_TEXT: list[ProbeRecord] = [
    _rec(
        "probe:e01",
        _meta("act", task_id="t-40", step="40"),
        "",
        payload_extra={"note": "空正文但仍可点查/过滤"},
    ),
    _rec(
        "probe:e02",
        _meta("act", task_id="t-41", step="41"),
        "",
        payload_extra={
            "nested": [{"kind": "array", "values": [1, 2, 3]}],
            "image_placeholder": "data:image/png;base64,PLACEHOLDER",
        },
    ),
]


def build_records() -> list[ProbeRecord]:
    """返回 40 条 fixture。后置条件：类别数与 manifest 对账由调用方负责。"""
    records = [*_SCOPE, *_BOUNDARY, *_TEMPORAL, *_DISTRACTOR, *_EMPTY_TEXT]
    assert len(records) == 40, f"fixture 必须是 40 条，实际 {len(records)}"
    ids = [r.record_id for r in records]
    assert len(set(ids)) == len(ids), "record_id 必须唯一"
    return records


__all__ = [
    "BRANCH_MAIN",
    "BRANCH_RESTORE",
    "EP_1",
    "EP_2",
    "GOAL_1",
    "GOAL_2",
    "RUN_A",
    "RUN_B",
    "T_BLOCK",
    "T_BLOCK_SYN",
    "T_DOOR",
    "T_DOOR_SYN",
    "T_HEAL",
    "T_HEAL_SYN",
    "T_SHOP",
    "T_SHOP_SYN",
    "build_records",
]
