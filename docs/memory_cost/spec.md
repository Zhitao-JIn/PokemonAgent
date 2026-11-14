# 记忆读写代价收敛（L8）spec

补写说明（2026-11-14）：依据 903 的 changelog 记录与提交 `d2e19d1` 的代码补写。

## D1 索引快照与追加增量
`index.json` 是可重建快照，`index.jsonl` 是快照之后的追加增量（`memory/index_journal.py`：`IndexDelta`、`IndexSnapshot`、`append_delta`、`read_deltas`）。写入只追加一条增量，不重写快照。快照在重建或刷新时重写，增量随之清空（压实）；没有定期压实策略。

## D2 轻量字段与验证标记
`MemoryStorePort` 新增 `get_metadata(uuid) -> IndexMetadata | None` 与 `mark_verified(uuid) -> bool`，公开 `IndexMetadata`（`memory/index_metadata.py`）。目录行对 act 记录优先用索引里的轻量字段：文件 mtime 未变且已被标记验证时直接用索引生成目录行，不读正文；文件变化、未验证或索引与正文不一致时走完整校验，校验通过后 `mark_verified`。

## D3 子节点计数与批量刷新
子节点计数用过滤索引计数，不读正文；批量展开对每个 store 只 `refresh_changed()` 一次。

## D4 失败语义
- 索引缺字段、损坏或增量无法解码：记警告并从原始记录重建。
- `mark_verified` 的增量写入遇 `OSError`：记警告、返回 `False`，调用方继续用完整读取。
- 原始记录已写入后，必须的索引增量写入失败：向上抛出，不吞；重启时可从记录重建，调用方不得盲目重放非幂等写入。

## D5 评测导出
评测导出排除派生的 `index.jsonl`（`evals/common/eval_services.py`）。

## D6 不兼容
P-2：不迁移旧索引，旧索引按重建处理。

## 影响面（共享契约）
`MemoryStorePort.get_metadata`、`mark_verified`、`IndexMetadata`。实现该端口的替身与 reviewer 侧缓存名单须同步（903 已同步既有测试）。
