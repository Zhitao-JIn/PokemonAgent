# T1-a 测评集新版本（对 E1 后的 17 个原子重新标注）· intent / spec / plan

状态：已取号 925（2026-11-23，主 session 派发令；用户决定"只重标，不顺带扩充"）。
依据：`expansion_intent.md` 第 5 节（T1）、`e1_spec.md`、`atom_boundaries.md`、`v20261123_knowledge/README.md`、`scripts/build_knowledge_queries.py`（917）。

## T1a.1 为什么要做、做什么

- 922 合入后，库的快照与 `v20261123_knowledge` 的 manifest 不再对账，`knowledge_recall` 会拒绝运行。需要一个对账的新版本才能继续评测。
- 本号**只重标**：保留旧版 116 条查询（场景、覆盖层、地图、目标、关键帧、类别不变），按 17 个新原子的正文重新给出 `relevant`、`gaps`、`category`、`note`，重建 manifest，复核黑名单。**不新增查询，不新增关键帧。** 扩充查询随 E2 各批进行，这样每一步变化都能归因。
- 版本名定为 `v20261124_knowledge`（不随实际构建日改）。旧版保留不动。

## T1a.2 E1 对标注的实际影响（核对于 main）

旧版 116 条查询里，没有任何一条的金标引用已退役的 `48e48744`；所有金标 uuid 在新库里都存在，因此不会有"指向不存在原子"的硬错误。需要人工重看的是**语义变化**：

| 变化 | 受影响的标注 |
| --- | --- |
| `156c977b`（battle_actions，旧版 28 次引用）拆出 `22e4f200`（战斗结果证据） | 凡旧标注靠"成败证据"引用 156c977b 的，要判断应加 22e4f200 或改指向它 |
| 柜台识别从 `38eb5ece`（商店，25 次）、`f10a7bed`（中心，15 次）、`851e575b`（对话，15 次）移到新原子 `39eb9303` | 凡旧标注靠"隔着柜台说话"引用这三个的，要判断应加 39eb9303 |
| `dbf19ba5`（pc_menu，13 次）拆出 `91c2ee6d`（PC 选错恢复） | 凡旧标注靠"Accessed 提示 / 选错退回"引用的，要判断应加 91c2ee6d |
| `14f6b066` 吸收"确认遭遇"、`e81cf4a7` 删实验提示、`fbd62c6a`/`f10a7bed` 的地图 41 与出入口改正 | 重读相关查询的 must/helpful 是否仍成立 |
| 三处警示（SWITCH 二次确认、背包已满、店员剧情） | 旧版 gaps 里若有对应缺口，可能已被覆盖 |
| `975b2118`、`b4e68608` 仍 unverified | 标注规则不变，照常标 |

旧版 28 条无答案查询要全部重新核对：新增的三个原子可能使其中几条有了答案，须改标（类别改为专名/改写/变长，并给出 must）；仍无答案的在 note 里保留理由。旧版 51 条带 gaps（57 项）的查询逐项复核，已被新正文覆盖的从 gaps 移除，未覆盖的保留，作为 E2 的主题线索。

## T1a.3 标注规则（沿用 917，补三条）

1. 沿用 `v20261123_knowledge/README.md` 的类别构造与 must/helpful 判据：先看起点、目标、已有成功判据及新原子的正文与 scene/overlay/action/evidence。
2. **标注独立于检索结果**：不得先跑检索再按命中结果改标；执行过程中不运行 `knowledge_recall`，标完才跑。
3. **每条改动留痕**：汇报里另给统计——旧版 116 条里 relevant 改了几条、gaps 改了几条、category 改了几条；其中旧版 28 条无答案改标几条、51 条带 gaps 的逐项复核后关闭几项、保留几项。产出一份 `relabel_log`（放在 README 的附表，不新增文件），逐条列出 query_id、旧 relevant → 新 relevant、旧 gaps → 新 gaps、旧 category → 新 category、改动理由（引用新原子的哪句话）。未变的查询只写"未变"。
4. 开发集与验证集一视同仁地按同一规则标注；不得因为某条属于验证集而放宽或收紧。
5. 无答案类的"近似干扰"判定：相近主题但新原子仍没有该步骤或数值的，保留无答案；note 逐条说明。
6. 不依据任何一条查询的措辞去改原子（本号不改原子，若标注时发现原子有错，记录后停下汇报，不自行改）。

## T1a.4 黑名单与 manifest

- `blacklist.json`：逐条对"新原子正文 + 被引用的评测样本文本"重新跑机械检查（`check_knowledge_atoms.py` 的 EvalTextOverlap）。仍重叠的保留，原因不变；已不重叠的移除，并在 README 里列出移除了哪条、依据（检查输出）。理由：E1 把 9 个 legacy 原子改写成通过默认校验，旧条目的前提可能已不成立；留着只会把一个正常原子无谓地挡在评测外。
- 汇报与验收条目里逐项写出：移除了哪些 UUID（依据：检查输出）、保留了哪些 UUID（仍重叠的片段）。
- `manifest.json`：由构造器按新库重新生成 `library_snapshot`（17 个原子的 CRLF→LF SHA-256），不手写。

## T1a.5 构造与校验（沿用 917 的重建口径，不改脚本）

- 以 `v20261123_knowledge/queries.jsonl` 为底稿复制并编辑出新标注输入（放 scratch），通过 `--annotations`、`--base`（旧版 v20261122_knowledge 用于核对）、`--keyframes`、`--blacklist`、`--built-at`、`--dataset` 重建；关键帧 12 个 `.state` 与 `keyframes.json` 从旧版原样复制，字节与 SHA-256 不变（`freeze_knowledge_keyframes verify` 通过）。
- 构造器与 `check_knowledge_atoms.py` 的校验必须全部通过：类别与 must 数量、`category_literal` 出现在 `query_text`、引用的原子存在、黑名单格式。
- 若构造器无法在不改脚本的前提下产出（例如要求新增原子必须出现在某查询里、或 `--base` 与新标注冲突），立即停下汇报，不改 `scripts/`。

## T1a.6 本机评测（本号的最后一步；属本检查点范围，验收第 5 条核对其输出，但数字本身不作通过与否的门槛）

标注与构造全部通过后，在本机按 M-CP4 冻结配置运行一次 `knowledge_recall`：embedder small（revision `7999e1d3…`）、`semantic_ratio` 0.5、`ranking_score_threshold` 0.5，数据集为 `v20261124_knowledge`，输出开发集、验证集两套 Recall@5、MRR、无答案空返回率、hub 率、无答案与有答案的最高分分布、各原子被召回次数。

**关于"E1 前后对比"的说明（口径限制）**：新旧数据集的标注与库都不同，所以这次的数字是**新的基线**，不是和 M-CP4（开发集 .920 / 验证集 .941）的同口径前后对比。前后变化只能通过 `relabel_log` 看"哪些标注变了、为什么"，以及 E2 之后各批在同一数据集版本上的比较。数字写入 `docs/knowledge_recall/progress.md`（由设计 session 在验收后写）。

## T1a.7 检查点与允许清单

一个检查点，整体做完：重标 → 构造 → 校验 → 本机评测。

允许新增（均在 `evals/memory_store_recall/dataset/v20261124_knowledge/` 下，共 17 个）：`README.md`、`manifest.json`、`queries.jsonl`、`blacklist.json`、`keyframes.json`，以及 `keyframes/` 下 12 个 `.state`（与 `v20261123_knowledge/keyframes/` 同名同字节）。
临时产物：worktree 根下 `.out_t1a/`（评测报告、重建输出、scratch，不入库）。
不碰：`memory/knowledge_memory/`（原子）、旧数据集目录、`scripts/`、`tests/`、`evals/` 其余路径、`config.json`、`pokemon_agent/`、`docs/`、`changelog/`、`scripts/knowledge_legacy_uuids.txt`。超出即停。

## T1a.8 验收（设计 session 独立核对）

1. `scripts.build_knowledge_queries` 重建与交付目录逐字节一致；`check_knowledge_atoms` 默认校验 `Errors 0`；manifest 的 `library_snapshot` 与 main 上 17 个原子文件一一对账。
2. 查询条数 116 不变，query_id、`query_text`、`scene/overlay/map_id/goal`、关键帧 12 个存档字节均与旧版相同（机械比对）。
3. `relabel_log` 覆盖全部 116 条；抽查我指定的 24 条（分层：每类别 6 条，含全部发生类别变更的），由一个独立会话**不看 relabel_log、只按 README 的标注规则与 17 个新原子重新标注**，与交付结果比较，报告 must 一致率。低于 85% 则退回复核标注规则与分歧条目。
4. 黑名单移除项逐条有机械检查输出为证；保留项逐条仍重叠。
5. 评测输出完整：两套指标、无答案分数分布、hub 率、原子召回次数；`knowledge_recall` 运行无报错、无阈值或模型改动。
6. 用户本机全量 `3203 / 0 / 0 / 77`（纯数据新增，用例数与基线一致；`tests/scripts` 里涉及数据集的用例若按版本枚举，先报）。

## T1a.9 停止条件

**立即停**：需要改 `scripts/`、`tests/` 或原子；构造器不接受重标输入；`keyframes verify` 失败；`knowledge_recall` 需要改配置或阈值才能跑；任何模型请求（评测用的本地 embedder 与 Meilisearch loopback 除外）或非 loopback 外连；需要删除文件。
**记录后继续**：某条查询的新原子归属有分歧（写入 relabel_log 的"存疑"栏，由设计 session 裁决）；评测中某指标不好看（照实报告，不调参）。

## T1a.10 后续（不属于本号）

- E0 覆盖地图、E2 各批：每批合入后在 `v20261124_knowledge` 的后继版本上出新数据集（新增查询随批次进入）。
- rerank 评估输入：本号的无答案分数分布，与 M-CP4 一致，阈值仍不起作用。
