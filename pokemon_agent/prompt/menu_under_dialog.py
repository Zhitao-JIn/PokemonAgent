"""叠层对话谓词：对话盖着菜单时，那一层菜单不持有按键。

**单一定义。** `task_frame` 与 `memory_records` 两个片段都只调这一处，
不在各自 assemble 里各写一份判据——判据一旦分叉，"哪个角色看到什么"就会
再次不一致，而这次要修的正是那件事。

**不新增字段。** 判据只用两个既有字段：`overlay == "dialog"` 且 `options` 非空。
普通对话没有 `options`；休眠菜单（屏上是空心 `▷`、decoder 仍切得出选项）在这一帧
`options` 为空——两者都不命中。加字段会改 `ActRecord.Observation.Facts`、评测存档
与已落盘记忆，按铁律 7 要整库清空重打，代价与收益不成比例。
"""

from __future__ import annotations

from .records import ActRecord


def menu_under_dialog(observation: ActRecord.Observation) -> bool:
    """这一帧是不是「对话盖在菜单上」：底部有对话，且底下还留着一份可选菜单。

    前置条件：`observation.facts` 是同一帧的结构化事实（`overlay` / `options`
    都从这一帧的 RAM 解码来，不是跨帧拼的）。
    后置条件：判据只看 `overlay == "dialog"` 与 `options` 非空两点；二者同时成立
    才返回 True。不读 `screen`、不看光标实心/空心，也不猜按键归属之外的东西。
    """
    facts = observation.facts
    return (facts.overlay or "") == "dialog" and bool(facts.options)
