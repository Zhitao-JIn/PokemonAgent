"""Oracle：预期答案由独立 fixture 求出，绝不调用候选后端（spec §4）。

- filter：纯 Python 对 fixture 求 AND-of-equalities 交集；缺键不匹配，空串只匹配空串。
- semantic / graph：参考由人工可读 fixture 明确给出，不从候选输出反推。

每个查询独立给出 allowed / required / forbidden 三个集合：
- allowed：合法候选全集（后端结果必须是它的子集）
- required：必须出现（语义按 top-k 计）
- forbidden：一旦出现即判泄漏
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from .contract import ProbeQuery, ProbeRecord
from .fixtures import (
    BRANCH_MAIN,
    BRANCH_RESTORE,
    EP_1,
    GOAL_1,
    GOAL_2,
    RUN_A,
    RUN_B,
    T_BLOCK,
    T_BLOCK_SYN,
    T_DOOR,
    T_DOOR_SYN,
    T_HEAL,
    T_HEAL_SYN,
    T_SHOP,
    T_SHOP_SYN,
)


@dataclass(frozen=True)
class Expectation:
    """一个查询的预期。"""

    allowed: frozenset[str]
    required: frozenset[str] = frozenset()
    forbidden: frozenset[str] = frozenset()
    note: str = ""
    timings: dict[str, float] = field(default_factory=dict)


def filter_oracle(records: list[ProbeRecord], conditions: dict[str, str]) -> frozenset[str]:
    """AND-of-equalities；缺键不匹配；空条件＝全体。"""
    hits: set[str] = set()
    for record in records:
        if all(
            key in record.metadata and record.metadata[key] == value
            for key, value in conditions.items()
        ):
            hits.add(record.record_id)
    return frozenset(hits)


def scope_oracle(records: list[ProbeRecord], conditions: dict[str, str]) -> frozenset[str]:
    """语义/图查询的合法候选集合（与 filter 同一套语义，另可叠加排除项）。"""
    return filter_oracle(records, conditions)


# ---------------------------------------------------------------- P2：过滤查询


def _q(query_id: str, conditions: dict[str, str], limit: int | None = None) -> ProbeQuery:
    return ProbeQuery(query_id=query_id, mode="filter", conditions=conditions, limit=limit)


def filter_queries() -> list[tuple[ProbeQuery, dict[str, str]]]:
    """返回 (查询, 条件) —— 条件另存以便探针回显生成的后端查询。"""
    specs: list[tuple[str, dict[str, str], int | None]] = [
        ("f01", {"memory_type": "act"}, None),
        ("f02", {"memory_type": "task"}, None),
        ("f03", {"memory_type": "episode"}, None),
        ("f04", {"memory_type": "run"}, None),
        ("f05", {"run_id": RUN_A}, None),
        ("f06", {"run_id": RUN_B}, None),
        ("f07", {"memory_type": "act", "run_id": RUN_A}, None),
        ("f08", {"memory_type": "act", "run_id": RUN_A, "goal_id": GOAL_1}, None),
        (
            "f09",
            {"memory_type": "act", "run_id": RUN_A, "goal_id": GOAL_1, "episode_id": EP_1},
            None,
        ),
        (
            "f10",
            {
                "memory_type": "act",
                "run_id": RUN_A,
                "goal_id": GOAL_1,
                "episode_id": EP_1,
                "branch": BRANCH_MAIN,
            },
            None,
        ),
        ("f11", {}, None),  # 空条件＝全体
        ("f12", {"branch": BRANCH_MAIN}, None),
        ("f13", {"branch": ""}, None),  # 空串只匹配空串（m02）
        ("f14", {"branch": "b-nope"}, None),  # 未见值
        ("f15", {"memory_type": "act", "branch": ""}, None),  # 组合 + 空串
        ("f16", {"memory_type": "act", "branch": BRANCH_RESTORE}, None),
        ("f17", {"termination": "受阻"}, None),  # 中文值（m03）
        ("f18", {"termination": 'ach"ieved'}, None),  # 引号值（m04）
        ("f19", {"termination": "ACHIEVED"}, None),  # 大小写（m05）
        ("f20", {"termination": "achieved"}, None),  # 与 f19 必须不同
        ("f21", {"step": "1"}, None),  # 字符串等值（不是数值 1）
        ("f22", {"step": "01"}, None),  # 与 f21 必须不同
        ("f23", {"step": "10"}, None),  # 与 "1" 前缀关系必须不成立
        ("f24", {"step": ""}, None),  # 缺空串 step → 空集
        ("f25", {"entry_id": "en-02"}, None),  # 同 entry 多次执行
        ("f26", {"memory_type": "act", "run_id": RUN_B}, None),  # 冲突组合的一部分
        ("f27", {"memory_type": "act", "run_id": "r-999"}, None),  # 不存在 scope
        ("f28", {"goal_id": GOAL_2, "run_id": RUN_A}, None),
        ("f29", {"memory_type": "act"}, 1),  # limit=1 截断
        ("f30", {"memory_type": "act"}, 3),  # limit=3 截断
        ("f31", {"memory_type": "act"}, 100),  # 上限大于全集
    ]
    return [(_q(qid, cond, limit), cond) for qid, cond, limit in specs]


# ---------------------------------------------------------------- P3：语义查询（12）

_SEMANTIC_SPECS: list[tuple[str, str, dict[str, str], frozenset[str], str]] = [
    (
        "s01",
        T_DOOR,
        {"memory_type": "act", "run_id": RUN_A},
        frozenset({"probe:s01"}),
        "原词：门/入口",
    ),
    (
        "s02",
        T_DOOR_SYN,
        {"memory_type": "act", "run_id": RUN_A},
        frozenset({"probe:s01", "probe:s02"}),
        "同义改写：出入口/走入",
    ),
    (
        "s03",
        T_HEAL,
        {"memory_type": "act", "goal_id": GOAL_1},
        frozenset({"probe:s10", "probe:s12"}),
        "原词：治疗/恢复",
    ),
    (
        "s04",
        T_HEAL_SYN,
        {"memory_type": "act", "goal_id": GOAL_1},
        frozenset({"probe:s10", "probe:s12"}),
        "同义改写：治愈/恢复",
    ),
    (
        "s05",
        T_BLOCK,
        {"memory_type": "act", "branch": BRANCH_MAIN},
        frozenset({"probe:s14", "probe:s15"}),
        "原词：受阻/绕路",
    ),
    (
        "s06",
        T_BLOCK_SYN,
        {"memory_type": "act", "branch": BRANCH_MAIN},
        frozenset({"probe:s14", "probe:s15"}),
        "同义改写：不通/绕行",
    ),
    (
        "s07",
        T_SHOP,
        {"memory_type": "act", "run_id": RUN_A},
        frozenset({"probe:m01", "probe:m06"}),
        "原词：商店购买",
    ),
    (
        "s08",
        T_SHOP_SYN,
        {"memory_type": "act", "run_id": RUN_A},
        frozenset({"probe:m05", "probe:m06"}),
        "同义改写：结账/买下",
    ),
    ("s09", "门口", {"memory_type": "act", "run_id": RUN_A}, frozenset({"probe:s01"}), "短查询"),
    ("s10", "体力恢复", {"memory_type": "act"}, frozenset({"probe:s10"}), "短查询 + 同义"),
    (
        "s11",
        T_DOOR,
        {"memory_type": "act", "run_id": RUN_A, "episode_id": EP_1},
        frozenset({"probe:s01", "probe:s02"}),
        "三字段 scope + 语义",
    ),
    (
        "s12",
        T_HEAL,
        {"memory_type": "act", "run_id": RUN_B, "goal_id": GOAL_1},
        frozenset({"probe:s13"}),
        "跨 run 同 goal_id 字面值",
    ),
]


def semantic_queries(
    records: list[ProbeRecord],
) -> list[tuple[ProbeQuery, Expectation]]:
    out: list[tuple[ProbeQuery, Expectation]] = []
    for query_id, text, conditions, required, note in _SEMANTIC_SPECS:
        allowed = scope_oracle(records, conditions)
        forbidden = frozenset(r.record_id for r in records) - allowed
        query = ProbeQuery(
            query_id=query_id, mode="semantic", query=text, conditions=conditions, limit=3
        )
        out.append(
            (query, Expectation(allowed=allowed, required=required, forbidden=forbidden, note=note))
        )
    return out


# ---------------------------------------------------------------- P5：图与时间边界

T0 = datetime(2026, 10, 1, 10, 0, 0)
T1 = datetime(2026, 10, 1, 10, 5, 0)
T2 = datetime(2026, 10, 1, 10, 10, 0)
T3 = datetime(2026, 10, 1, 10, 15, 0)
T4 = datetime(2026, 10, 1, 10, 20, 0)


def graph_queries() -> list[tuple[ProbeQuery, Expectation, str]]:
    """(查询, 预期, 人工可读的期望说明)。"""
    return [
        (
            ProbeQuery(
                query_id="g01",
                mode="graph",
                query="玩家位置",
                conditions={"branch": BRANCH_MAIN},
                as_of=T0,
            ),
            Expectation(
                allowed=frozenset({"probe:t01", "probe:t02"}),
                required=frozenset({"probe:t01"}),
                forbidden=frozenset({"probe:t05", "probe:t06"}),
                note="变更前：位置应为 A（t01）",
            ),
            "as_of=T0 命中 t01（位置 A），不应命中 t02（位置 B）",
        ),
        (
            ProbeQuery(
                query_id="g02",
                mode="graph",
                query="玩家位置",
                conditions={"branch": BRANCH_MAIN},
                as_of=T1,
            ),
            Expectation(
                allowed=frozenset({"probe:t01", "probe:t02"}),
                required=frozenset({"probe:t02"}),
                forbidden=frozenset({"probe:t01"}),
                note="变更后：位置应为 B（t02）",
            ),
            "as_of=T1 命中 t02，失效的 t01 仍是来源但不再是当前事实",
        ),
        (
            ProbeQuery(
                query_id="g03",
                mode="graph",
                query="队伍状态",
                conditions={"branch": BRANCH_MAIN},
                as_of=T2,
            ),
            Expectation(
                allowed=frozenset({"probe:t03", "probe:t04"}),
                required=frozenset({"probe:t03"}),
                note="受伤 → 治疗：as_of=T2 应为受伤",
            ),
            "受伤事实有效，治疗尚未发生",
        ),
        (
            ProbeQuery(
                query_id="g04",
                mode="graph",
                query="队伍状态",
                conditions={"branch": BRANCH_MAIN},
                as_of=T3,
            ),
            Expectation(
                allowed=frozenset({"probe:t03", "probe:t04"}),
                required=frozenset({"probe:t04"}),
                note="受伤 → 治疗：as_of=T3 应为已治疗",
            ),
            "旧事实 t03 被标记失效而非物理删除",
        ),
        (
            ProbeQuery(
                query_id="g05",
                mode="graph",
                query="绕路方向",
                conditions={"branch": BRANCH_MAIN},
                as_of=T4,
            ),
            Expectation(
                allowed=frozenset({"probe:t05"}),
                required=frozenset({"probe:t05"}),
                forbidden=frozenset({"probe:t06"}),
                note="分支隔离：主分支只看见东侧",
            ),
            "同 as_of 下兄弟分支的事实不可见",
        ),
        (
            ProbeQuery(
                query_id="g06",
                mode="graph",
                query="绕路方向",
                conditions={"branch": BRANCH_RESTORE},
                as_of=T4,
            ),
            Expectation(
                allowed=frozenset({"probe:t06"}),
                required=frozenset({"probe:t06"}),
                forbidden=frozenset({"probe:t05"}),
                note="分支隔离：恢复分支只看见西侧",
            ),
            "墙钟时间不能代替执行血缘",
        ),
    ]


__all__ = [
    "Expectation",
    "T0",
    "T1",
    "T2",
    "T3",
    "T4",
    "filter_oracle",
    "filter_queries",
    "graph_queries",
    "scope_oracle",
    "semantic_queries",
]
