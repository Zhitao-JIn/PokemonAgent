# 956｜知识迁移收尾对账

日期：2026-11-28。此文以固定基线 `4e3c704a2fea6b6f62fd2091bb1edfe9cd01e64b` 核对 `intent.md`、`spec.md` M1–M10、`plan.md` 与 11-27/11-28 台账。由于本检查点唯一允许写入此文件，迁移计划状态记在这里，未改写 `intent.md`、`spec.md` 或 `plan.md`；此文是计划中 K-A–K-E 状态的后续对账。

## 现状表

| 项目 | 状态 | 证据与结论 | 下游影响 |
|---|---|---|---|
| K-A（943）原子格式与解析 | 完成 | `97b9a9d`、`307731a`、`31007ea` 均为基线祖先；25 对 Markdown/sidecar 已入主线。 | 迁移实现前置完成。 |
| K-B（944）Memlab 知识检索 | 代码完成；正式凭据身份待确认 | 验收提交 `707bb1e` 为基线祖先。2026-11-27 本机隔离 smoke 通过，结果与来源见下方 944 条目；执行报告只证明当前用户范围的 `MEMLAB_MEILI_MASTER_KEY` 可用并用于 smoke，没有明确标注该值为“正式凭据”。 | 代码侧不阻塞；依赖正式凭据的本机运行仍待确认。 |
| K-C（945）删除旧知识路径 | 完成 | 验收提交 `dfbe675` 为基线祖先；945 报告记录旧 `MemoryTool` 边界零命中和整仓 JUnit。 | 不阻塞迁移主线。 |
| K-D（946）新评测基线 | 完成 | `f1e64d7` 为基线祖先；136 条查询、25 个原子、每样本独立 Memlab。正式评测无模型调用，报告的开发/验证 Recall@5 为 0.1546/0.3492。 | 新基线可供后续实验引用。 |
| K-E（947）独立复核 | 完成 | 真实 Memlab 导入与切块、topic 排除、失败映射均通过；原子存储正文按 Git blob 逐字节核对通过，只有 M1.1 允许的 `975b2118` 第二标题改为加粗。 | 独立复核完成。 |
| 940 本机整仓测试欠账 | 已由后续全量覆盖 | 947 在 `f1e64d7` 上的用户本机整仓 JUnit 为 `3085/0/0/78`；该提交已包含 940 代码。949 只准备运行交接，不是测试结果来源。 | 对代码健康检查而言无需重跑 940 旧基线；不代表重做 940 的召回实验。 |
| 950 旧 Meilisearch 索引核对 | 完成（当时无目标） | 2026-11-27 执行报告的 dry-run、no-op apply、post-run dry-run 均退出码 0，结果见下方 950 条目。此结论只对应当时核对的旧索引范围，不是当前服务状态重检。 | 无待删旧索引证据；不阻塞后续。 |
| 951 新基线文档 | 完成 | `05e2af7` 与集成提交 `b596b5e` 均为基线祖先；`02_迁移到memlab基线.md` 与 `knowledge_recall/progress.md` 已集成。 | 946 结果有正式文档承载。 |
| 本机覆盖配置与常驻服务重启 | 待用户本机核对 | 当前任务未读取本机配置，也未启动服务。11-27/11-28 看板仍列为本机事项；历史 smoke 的隔离进程已停止，不等于常驻服务已按新配置重启。 | 按 11-28 看板，956 是 968 与 972 的前置；未核对此项前，不把依赖本机配置的运行条件标为已满足。 |

### 可复核来源定位

- **944 本机隔离 smoke**：Codex 会话“预合入｜旧索引清理与 944 本机冒烟”，会话 ID `01a21cea-99fc-7171-8ceb-116ece756cd0`；最终 smoke 报告 turn ID `01a21cef-b35b-7de2-90c9-47074771510a`，报告的“Smoke”一节。该报告记载 smoke 退出码 0、25 个 chunks、检索 5 条、topic 排除与 enabled/disabled 检查通过，并说明使用 CurrentUser 范围可用的 `MEMLAB_MEILI_MASTER_KEY`。它没有将该值明确认定为正式凭据，因此本文件只认定为本机隔离 smoke 成功；正式凭据身份留待用户本机确认。未读取密钥值或服务日志。
- **950 清理流程**：同一会话 ID `01a21cea-99fc-7171-8ceb-116ece756cd0`；最终清理报告 turn ID `01a21d41-5a0f-7dc1-ac1f-5ae1ce5bdf52`，“清理流程完成”一节。报告记录 dry-run 退出码 0，`matched=[]`、`targets=[]`、`deleted=[]`；apply 是零目标 no-op，退出码 0、`deleted=[]`；post-run dry-run 退出码 0、`targets=[]`。不引用更早的凭据缺失/未完成快照，也未复查当前服务。
- **947 存储正文与呈现**：Codex 会话“947｜知识迁移独立复核”，会话 ID `01a21c92-9609-7b32-87e0-ce93398ba118`；最终独立复核报告 turn ID `01a21c92-97d1-7642-a1e3-fb22d3847061`，表格 b 项；报告文件 `D:/Users/GummiGu/PycharmProjects/Pokemon_Agent/.worktrees/knowledge-kb-944/.tmp/947/report.json` 的 `b` 节。该证据证明 25/25 存储正文 Git blob 字节匹配（仅 `975b2118` 的 M1.1 例外），并单独记录实时检索文本 0/25 与未修剪正文原始字节相等、差异仅为末尾一个 LF，按旧 loader `strip()` 口径符合。未读取原始服务日志。

## Git 对账与 JUnit

K-A–K-D 的实现提交 `97b9a9d`、`307731a`、`31007ea`、`707bb1e`、`dfbe675`、`f1e64d7` 均为本基线的祖先。944–946 通过集成提交 `13c3d76` 纳入，951 文档提交 `05e2af7` 经 `b596b5e` 纳入。947 是独立复核和用户本机测试证据，没有单独的代码提交；其复核工作树固定在 `f1e64d7`，忽略目录中的 JUnit 产物不属于 Git 树。主线随后经 953/954/955 到达本次基线，代码与迁移验收记录连续。

历史执行线程里有较早的凭据缺失、缓存覆盖顾虑和未完成 dry-run 快照；本表采用后续完成报告（944 smoke 成功，950 空目标 dry-run/no-op apply/post-run dry-run 完成）。本次没有重新读取凭据、服务日志或重跑外部操作。

按执行规则，本次从项目根 `.venv` 的 Python 只读取了 946、947 历史 XML 的 `<testsuite>` 四项属性与失败用例 ID，没有读取 traceback 或原始服务日志：

| 历史 XML | tests | failures | errors | skipped | 失败/错误 ID |
|---|---:|---:|---:|---:|---|
| `.worktrees/knowledge-kb-944/.tmp/946/final-all-continuation-timing.xml` | 3085 | 0 | 0 | 78 | 空 |
| `.worktrees/knowledge-kb-944/.tmp/947/user-full.xml` | 3085 | 0 | 0 | 78 | 空 |

947 与 946 四项计数相同，失败/错误 ID 差集为空。两条已知抖动测试均通过：`test_frame_dataset_import_does_not_load_build_tools_or_pyboy`、`test_timeout_discards_the_session_before_the_next_call`。949 没有独立 JUnit；其交接后由 947 产出的 XML 才是用户本机全量证据。本次文档任务未运行测试。

947 对实时检索呈现的边界也有记录：25/25 正文存储字节符合预期；返回文本与未修剪源文本逐字节相等为 0/25，差别仅为每条末尾一个 LF；按旧 loader 的 `strip()` 呈现口径均符合。`build_real` 的完整启动链未实跑，fail-fast 分支是代码核对；后续本机启动核验仍受上表配置/重启项约束。

## 交回用户的本机事项

不读取本机 `config.json` 覆盖层、`.env` 或凭据，不代替用户改配置或重启服务。用户可在本机按当前 `pokemon_agent/settings/schema` 核对合并后的配置：

- 删除已退役的 `services.memory_server_url` 与整个 `memory.meilisearch` 段；同时核对 929 退役的 `models.retrieve`、`run.select_expansion`、`memory.rrf_k`、`memory.fuse_multiplier`、`memory.fuse_floor`、`memory.embedding_model`、`memory.reranker_model`，以及 893 退役的 `action_limits`。
- 现行 `services` schema 要求非空的 `memlab_server_url`、`world_server_url`、`mcp_request_timeout_s`；`memory_space` 可空，`memlab_token_env` 有默认值。当前 `memory` schema 是 `recall_limit`、`scope_image_cap`、`embedder`、`semantic_ratio`、`ranking_score_threshold`。以本机采用的配置层和当前 schema 为准，勿保留旧段以触发严格字段校验。
- 944：本机隔离 smoke 已有成功报告，但正式凭据身份未证实。用户如需关闭此项，只需本机确认报告所用 CurrentUser 变量是否就是正式凭据；不提供密钥值.
- 配置核对后重启受影响的常驻记忆/MCP 服务，并确认新进程启动及健康状态。回报时只需给脱敏后的字段名、退出码/健康状态与重启时间，不提供任何密钥值。

历史 944 冒烟条目曾列出 `.tmp/944/smoke/` 下两个临时服务目录待处理；本次未检查其当前存在性、未读其中日志、未删除。11-28 看板也把 944 临时产物列为待用户决定的清理项。它们不阻塞迁移代码或评测，但清理前应由用户决定范围。

## 迁移完成判定

迁移实现、946 新基线、947 独立复核、950 当时无目标核对及 951 基线文档均有历史证据，且相关 Git 提交已进入固定基线。944 隔离 smoke 有成功报告，但“正式凭据”身份尚未证实；故 K-B 的代码交付完成，正式凭据验收仍待用户确认。后续本机运行前置还缺覆盖配置核对与常驻服务重启，按 11-28 看板是 968、972 的前置。944 临时目录当前存在性未核验，属于用户决定范围的清理项，不改变迁移代码验证结论。
