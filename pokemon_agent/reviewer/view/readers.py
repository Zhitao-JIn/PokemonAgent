"""Reviewer 查询门面：只调用窄读端口，取帧与文本展示分开。"""

import json
from typing import Protocol

from pokemon_agent.schemas.harness import (
    FromHarnessToMemoryToolExpandReq,
    FromHarnessToMemoryToolExpandResp,
    FromHarnessToMemoryToolIndexReq,
    FromHarnessToMemoryToolIndexResp,
    FromHarnessToMemoryToolRecallItem,
    FromHarnessToMemoryToolRecallReq,
    FromHarnessToMemoryToolRecallResp,
    TraceEvent,
)
from pokemon_agent.schemas.reviewer import FrameQuery, RecallQuery, TraceQuery, ViewAnswer

from .ports import TraceReader
from .render import event_line, image_uri, text_without_frames


class _MemoryCatalogReader(Protocol):
    def index(self, req: FromHarnessToMemoryToolIndexReq) -> FromHarnessToMemoryToolIndexResp: ...

    def expand(
        self, req: FromHarnessToMemoryToolExpandReq
    ) -> FromHarnessToMemoryToolExpandResp: ...

    def recall(
        self, req: FromHarnessToMemoryToolRecallReq
    ) -> FromHarnessToMemoryToolRecallResp: ...


class ViewReaders:
    """查询不会写 trace 或记忆正文；recall 的派生缓存刷新沿用服务端行为。"""

    def __init__(
        self,
        trace: TraceReader | None,
        memory: _MemoryCatalogReader | None,
        *,
        trace_delayed: bool = False,
    ) -> None:
        self._trace = trace
        self._memory = memory
        self._trace_delayed = trace_delayed

    def read_trace(self, q: TraceQuery, *, default_run_id: str) -> ViewAnswer:
        """等值筛选后按当前事件契约排序，从尾部翻页；读取失败返回可展示的失败结果。"""
        if self._trace is None:
            return ViewAnswer(ok=False, text="读端口未接入")
        meta = {"run_id": q.run_id or default_run_id}
        meta.update(
            {
                key: getattr(q, key)
                for key in ("episode_id", "task_id", "source")
                if getattr(q, key) is not None
            }
        )
        try:
            events = self._events(meta)
        except (OSError, RuntimeError, ValueError) as exc:
            return _failure(exc)
        if q.kind is not None:
            events = [event for event in events if event.kind == q.kind]
        end = max(0, len(events) - q.offset)
        page = events[max(0, end - q.last_n) : end]
        header = (
            f"trace run_id={meta['run_id']}：共 {len(events)} 条，"
            f"返回 {len(page)} 条，offset={q.offset}"
        )
        if self._trace_delayed:
            header += "（可能不含最近几秒）"
        lines = [header, *(event_line(event, q.content_limit) for event in page), "--- 结束 ---"]
        return ViewAnswer(ok=True, text="\n".join(text_without_frames(line) for line in lines))

    def recall(self, q: RecallQuery) -> ViewAnswer:
        """原样传 query/hint/limit，不强加 run_id；正文及 payload 的画面全部省略。"""
        if self._memory is None:
            return ViewAnswer(ok=False, text="读端口未接入")
        try:
            if len(q.conditions) == 1:
                scope_key, scope_value = next(iter(q.conditions.items()))
                if scope_key in {"campaign_id", "run_id", "episode_id", "task_id"}:
                    response = self._expand_scope({scope_key: scope_value})
                    items = response[: q.limit]
                    return _render_recall(q, items)
            if q.query.strip() and q.conditions != {"runs": "all"}:
                response = self._memory.recall(
                    FromHarnessToMemoryToolRecallReq(query=q.query, limit=q.limit)
                )
                return _render_recall(q, response.items[: q.limit])
            return ViewAnswer(ok=False, text="查询条件无法映射到单一记忆 scope")
        except (OSError, RuntimeError, ValueError) as exc:
            return _failure(exc)

    def read_frame(self, q: FrameQuery, *, default_run_id: str) -> ViewAnswer:
        """latest 读 sense_frame，其余从不限量的本局 act 结果按 step 精确取一帧。"""
        try:
            if q.which == "latest":
                return self._latest_frame(default_run_id)
            return self._act_frame(q)
        except (OSError, RuntimeError, ValueError) as exc:
            return _failure(exc)

    def _events(self, meta: dict[str, str]) -> list[TraceEvent]:
        """不修改端口返回的列表，统一按当前 ended_at / seq 排序。"""
        assert self._trace is not None
        return sorted(self._trace.read_events(meta), key=lambda event: (event.ended_at, event.seq))

    def _latest_frame(self, run_id: str) -> ViewAnswer:
        """只认最新 sense_frame；最新账缺帧时不冒充返回更老的画面。"""
        if self._trace is None:
            return ViewAnswer(ok=False, text="读端口未接入")
        events = [
            event for event in self._events({"run_id": run_id}) if event.kind == "sense_frame"
        ]
        if not events:
            return ViewAnswer(ok=False, text="没有 sense_frame 画面")
        content = json.loads(events[-1].content)
        uri = image_uri(content.get("frame")) if isinstance(content, dict) else None
        label = f"run_id={run_id} latest · {events[-1].uuid}"
        if self._trace_delayed:
            label += "（可能不含最近几秒）"
        return _frame_answer(uri, label)

    def _act_frame(self, q: FrameQuery) -> ViewAnswer:
        """limit=None 避免超过默认八条后静默丢掉目标步。"""
        assert q.episode_id is not None and q.step is not None
        if self._memory is None:
            return ViewAnswer(ok=False, text="读端口未接入")
        task_rows = self._memory.index(
            FromHarnessToMemoryToolIndexReq(scope={"episode_id": q.episode_id})
        ).rows
        task_items = self._expand_ids([row.id for row in task_rows])
        act_items: list[FromHarnessToMemoryToolRecallItem] = []
        for task_item in task_items:
            task_id = str(task_item.payload["task_id"])
            act_rows = self._memory.index(
                FromHarnessToMemoryToolIndexReq(scope={"task_id": task_id})
            ).rows
            act_items.extend(self._expand_ids([row.id for row in act_rows]))
        for item in sorted(act_items, key=lambda row: row.payload.get("step", 0)):
            payload = item.payload
            if (
                item.kind == "act"
                and payload.get("episode_id") == q.episode_id
                and payload.get("step") == q.step
            ):
                uri = image_uri(payload.get(f"{q.which}_frame"))
                return _frame_answer(uri, f"{q.episode_id} step={q.step} {q.which}")
        return ViewAnswer(ok=False, text="未找到该步 act 记忆")

    def _expand_scope(self, scope: dict[str, str]) -> list[FromHarnessToMemoryToolRecallItem]:
        assert self._memory is not None
        rows = self._memory.index(FromHarnessToMemoryToolIndexReq(scope=scope)).rows
        return self._expand_ids([row.id for row in rows])

    def _expand_ids(self, ids: list[str]) -> list[FromHarnessToMemoryToolRecallItem]:
        assert self._memory is not None
        response = self._memory.expand(FromHarnessToMemoryToolExpandReq(ids=ids))
        assert not response.missing, f"memory index rows missing during expand: {response.missing}"
        by_id = {item.uuid: item for item in response.items}
        return [by_id[uuid] for uuid in ids if uuid in by_id]


def _frame_answer(uri: str | None, label: str) -> ViewAnswer:
    """图片仅经 images 返回；文字只展示来源。"""
    if uri is None:
        return ViewAnswer(ok=False, text="该条目没有有效画面")
    return ViewAnswer(ok=True, text=text_without_frames(label), images=[uri])


def _render_recall(q: RecallQuery, items: list[FromHarnessToMemoryToolRecallItem]) -> ViewAnswer:
    lines = [f"recall query={q.query!r} conditions={q.conditions}：返回 {len(items)} 条"]
    for item in items:
        lines.extend(
            (
                f"{item.kind} · {item.uuid} · score={item.score}",
                text_without_frames(item.content),
                text_without_frames(item.payload),
            )
        )
    lines.append("--- 结束 ---")
    return ViewAnswer(ok=True, text="\n".join(text_without_frames(line) for line in lines))


def _failure(exc: OSError | RuntimeError | ValueError) -> ViewAnswer:
    """正常读取失败可展示；异常消息也不能泄露内嵌图片。"""
    return ViewAnswer(ok=False, text=text_without_frames(f"查询失败：{exc}"))
