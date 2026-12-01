# 原子知识写法对照：964 查询冻结资产

## 本轮范围与可解释结论

这份目录冻结同一套 150 条查询，供后续**只改变 25 个知识原子的标题具体度**的对照使用。查询目标、真值/标注、候选库规模、embedder、检索参数与运行顺序须在两臂相同；当前只有对照臂的查询、清单与黑名单，没有改写原子标题/正文、没有生成处理臂 manifest，也没有导入真实内容或 Wiki。

新增样本标签参与了选择目标原子，特别是 `items_and_pickups`（`a28e7c47`）原先在 946 的 136 条里没有标签。因此本集合是有针对性的标题具体度试验；即使写标题者盲写，也不能据此声称找到了最佳写法。最佳写法结论还需独立留出样本，并另行进行正文结构、正文粒度等单变量实验。当前不报告任何召回结果，也不声称某种写法更好。

## 查询来源、标注与去重

从 `v20261127_knowledge/queries.jsonl` 原始字节起始拷贝 136 行，逐字节、逐条顺序和原标注不变；在末尾追加 14 行。`sample_ref.sample_id` 原样取冻结评测/关键帧 ID，开发/验证仍按 `int(sha256(sample_id).hexdigest(), 16) % 10 < 6` 划分，不造 ID、不改 ID：946 原有 88/48，新增 12/2，合计开发 100、验证 50。类别与 relevance 由当前 25 个原子正文逐条确定，不看任何检索输出。

新增行按**同一来源引用（dataset、sample_id、layer）+ 同一目标原子**与旧 136 行及本批次交叉去重；无答案行按来源引用 + 缺失事实去重。相同来源只复用在目标事实不同的行上（如 party 操作说明与当前战斗 HP 数值），并在下表显式区分。原子 `b4e68608`（探索线索）和 `975b2118`（捕捉）仍为 `unverified`，本批次没有为它们新增 `must`。

| 新增查询 | 划分 | 来源（复用原 sample ID） | 查询目标 | 标注及依据 |
|---|---|---|---|---|
| `964-pickup-visible-item` | 开发 | `experiment/experiment_states/realcheck/viridian_forest_south_exit/keyframe`<br>真实检查冻结状态 experiment/experiment_states/realcheck/viridian_forest_south_exit.state；只读引用，不复制状态字节。 | 在这份森林南出口冻结起点看见地上道具图标后，怎样走到相邻格、面向道具按 A，并用拾取文字或图标/背包复核？ | a28e7c47 must、e208ed0a helpful<br>a28e7c47 must（原子直接写明相邻、面向、按 A、读拾取文字并复核图标/背包）；e208ed0a helpful（到相邻可走格）。 |
| `964-bag-toss-quantity` | 开发 | `v20261123_knowledge/kf_item_bag/keyframe`<br>946 冻结评测关键帧 v20261123_knowledge/kf_item_bag（场景字段沿用现存 Query）。 | 背包里要丢掉同一种道具的多件时，怎么在数量框调整件数、确认后核对剩余数量或整项消失？ | 58a90b17 must、43a3cb9d helpful<br>58a90b17 must（数量框与丢弃后数量核对）；43a3cb9d helpful（读箭头、移动并确认选择）。 |
| `964-buy-quantity-total` | 开发 | `v20261102_short_frozen_v4/knowledge_shop_open_buy_menu/run`<br>946 冻结评测 run 样本 v20261102_short_frozen_v4/knowledge_shop_open_buy_menu（场景字段沿用现存 Query）。 | 选中商品后在数量页怎样改变件数、根据 ×NN 和 ¥ 核对总价，再确认数量？ | 296cfa58 must<br>296cfa58 must（数量调整、×NN 与 ¥ 总价核对）；未重复给同一来源状态已有的 shop_purchase/menu 标签。 |
| `964-pc-wrong-option` | 开发 | `v20261123_knowledge/kf_pc_menu/keyframe`<br>946 冻结评测关键帧 v20261123_knowledge/kf_pc_menu（场景字段沿用现存 Query）。 | 如果刚选错了某台电脑并看到 Accessed 提示，等提示读完后如何退回 PC 四项主菜单并检查光标位置？ | 91c2ee6d must<br>91c2ee6d must（Accessed 提示、等子菜单出现后退回主菜单）；本关键帧原有 PC 主菜单标签不重复。 |
| `964-bag-choice-navigation` | 开发 | `v20261102_short_frozen_v4/script_bag_use/run`<br>946 冻结评测 run 样本 v20261102_short_frozen_v4/script_bag_use（场景字段沿用现存 Query）。 | 在野外背包的 USE/TOSS 或 YES/NO 选择框中，如何先查看箭头、移动到目标选项，并按后续画面确认选择完成？ | 43a3cb9d must<br>43a3cb9d must（观察箭头、移动选择、依据后续画面判断选择完成）。 |
| `964-encounter-confirmation` | 开发 | `v20261103_mid_composition/mid_find_capture_name/run`<br>946 冻结评测 run 样本 v20261103_mid_composition/mid_find_capture_name（场景字段沿用现存 Query）。 | 在 1 号道路草地走动后，哪些画面证据能确认野生遭遇已经开始？ | 14f6b066 must<br>14f6b066 must（切入 battle、野生对手出场提示或战斗行动菜单均可确认遭遇）。 |
| `964-party-reorder` | 开发 | `v20261102_short_frozen_v4/script_party_stats/run`<br>946 冻结评测 run 样本 v20261102_short_frozen_v4/script_party_stats（场景字段沿用现存 Query）。 | 队伍列表里把第二只队员移到首位，按 SWITCH 后怎样选择落点并检查交换结果？ | 929b4245 must<br>929b4245 must（选择 SWITCH、挑落点、核对两只队员换行）；不重复该来源已有的能力页字段标签。 |
| `964-start-menu-exit` | 开发 | `v20261102_short_frozen_v4/script_circle_walk/run`<br>946 冻结评测 run 样本 v20261102_short_frozen_v4/script_circle_walk（场景字段沿用现存 Query）。 | 野外暂停后怎样按 START 打开竖排菜单，再用 B 或 EXIT 回到可走动画面？ | e54b64d8 must<br>e54b64d8 must（START 打开菜单，B 或 EXIT 返回可走动画面）。 |
| `964-map-route` | 开发 | `v20261102_short_frozen_v4/knowledge_door_transition/run`<br>946 冻结评测 run 样本 v20261102_short_frozen_v4/knowledge_door_transition（场景字段沿用现存 Query）。 | 从真新镇地图 0 向北经 1 号道路地图 12 进入常青市地图 1，连接顺序和编号是什么？ | fbd62c6a must<br>fbd62c6a must（地图 0、12、1 的连接方向及编号）。 |
| `964-withdraw-use-item` | 开发 | `v20261102_short_frozen_v4/script_pc_withdraw_item_and_log_off/run`<br>946 冻结评测 run 样本 v20261102_short_frozen_v4/script_pc_withdraw_item_and_log_off（场景字段沿用现存 Query）。 | 从电脑取出恢复道具后，怎样选 HP 未满的队员使用，并复核恢复提示、当前 HP 和道具数量？ | d6a98398 must<br>d6a98398 must（选 HP 未满队员、读 recovered by 与 HP 变化、核对道具数）。 |
| `964-battle-hp-value-no-answer` | 开发 | `v20261102_short_frozen_v4/knowledge_battle_move_select/run`<br>946 冻结评测 run 样本 v20261102_short_frozen_v4/knowledge_battle_move_select（场景字段沿用现存 Query）。 | 当前这场战斗里对手的 HP 精确当前值是多少？ | 无答案（无相关 UUID）<br>无答案（当前知识库不保存本场战斗的具体 HP 数字；22e4 只给出读条与效果的判读方法）。 |
| `964-shop-sale-offer` | 开发 | `v20261102_mid_frozen/mid_shop_interaction/run`<br>946 冻结评测 run 样本 v20261102_mid_frozen/mid_shop_interaction（场景字段沿用现存 Query）。 | 在商店把背包里的可出售道具换成钱时，怎样查看店员回收报价、调整数量，并在 YES 成交后核对金额和件数？ | 8f762dec must<br>8f762dec must（SELL、回收报价、确认后核对余额与道具数量）。 |
| `964-post-transition-detour` | 验证 | `v20261123_knowledge/kf_door_transition/keyframe`<br>946 冻结评测关键帧 v20261123_knowledge/kf_door_transition（场景字段沿用现存 Query）。 | 切图完成后若前方路径被墙或建筑挡住，怎样绕开障碍、停下来重新观察，避免反复撞同一处？ | e208ed0a must<br>e208ed0a must（绕开不可通行格，停在岔路/事件点观察，连续不动时换路线）。 |
| `964-wild-encounter-rate-no-answer` | 验证 | `v20261102_short_frozen_v4/knowledge_wild_encounter/run`<br>946 冻结评测 run 样本 v20261102_short_frozen_v4/knowledge_wild_encounter（场景字段沿用现存 Query）。 | 地图 12 草地中的野生遭遇概率固定为百分之多少？ | 无答案（无相关 UUID）<br>无答案（e81cf4a7 只陈述随机遭遇可能性与走草地建议，不含概率值）。 |

唯一直接引用的新增冻结状态是 `experiment/experiment_states/realcheck/viridian_forest_south_exit.state`，SHA-256 `402c2e364799d3efe2735eed90f7d66d069552cdc1d003a42c9ba17f79c02997`。它没有复制进数据集；使用理由是 `a28e7c47` sidecar 的 world 核验来源即该文件，查询只用其来源身份与已核 pickup 原子的场景/叠加层范围，`map_id` 留空，不从文件名推地图编号。其余新增查询全部引用已有冻结评测 run 或 946 关键帧；query 的 `scene`、`overlay`、`map_id` 逐字段复用同一 `SampleRef` 在现有数据中的 Query，不运行模拟器取帧。

新增 `a28e7c47 must` 与 `e208ed0a helpful` 是本轮定向覆盖；其它标注来自表中所列 `world` 核验原子。两条无答案对照都不含 relevance：战斗对手当前 HP 是状态实例数值，草地遭遇概率原子没有精确百分比。它们测试空返回，不把通用“如何读数 / 有机会遭遇”误标成具体值答案。

## 原子快照与资产哈希

对照 manifest 原样复用 946 当前清单；它记录 25 个 UUID 的逐原子哈希（`.md` 原始字节后接配对 `.meta.json` 原始字节）。当前 worktree 逐原子重算后与清单完全相等，UUID 排序、紧凑 JSON UTF-8 的联合映射 SHA-256 为 `503e038d33b95576394d8813168d1ae86301aff18dc56d29b09d5d69bcf8997d`。manifest 的 `head` 和 `built_at` 保留来源清单的值；不把本次 worktree HEAD 冒充成原子快照生成时的 HEAD。

- `queries.jsonl` SHA-256：`00d6476e730da91fff745fa6ce9275b720b9437a12d23fb418de13487beec27d`
- `manifest.json` SHA-256：`3e4e9ab9a4954ef632b6ab25c0e9eb25eaec06db377c4046818ecf35d90b3aa3`（与冻结来源逐字节一致）
- `blacklist.json` SHA-256：`37517e5f3dc66819f61f5a7bb8ace1921282415f10551d2defa5c3eb0985b570`（与冻结来源逐字节一致；当前为空）
- 关键帧文件不复制；runner 不读取 `keyframes.json`。

处理臂如获后续放行，必须针对该臂实际 25 个原子**独立重算 manifest**；对照 manifest 不能用于处理臂。每臂仍共享这里的 queries 与 blacklist，并核验除标题实验变量以外的 25 个 UUID、正文、sidecar、模型、阈值、查询顺序与标注均一致。

## 将来获准运行时的安全入口

现有入口为 `python -m evals.memory_store_recall.knowledge_recall`：它读取 `--dataset` 下的 `manifest.json`、`queries.jsonl`，默认读取同目录 `blacklist.json`；`--knowledge-source` 指向 25 个 `.md`/`.meta.json` 原子目录，运行前逐 UUID 比较来源原子哈希与 manifest，不相等就失败。入口随后会为每条 query 启动隔离的本地 memlab/Meilisearch 检索实例并写 recall JSON 与相邻的 runtime JSON；临时实例根固定在 worktree 的 `.tmp/946/knowledge-recall`，因此只能在指定 D 盘 worktree、离线缓存可用且该目录属于同一 worktree 时执行。报告输出目录须预先存在并留在该 worktree 的 `.tmp/964/` 下。

正式运行前只查 key 是否存在，不打印或读取值：

```powershell
$hasKey964 = Test-Path Env:MEMLAB_MEILI_MASTER_KEY
if (-not $hasKey964) { throw 'MEMLAB_MEILI_MASTER_KEY is not configured' }
```

本机可用性只查布尔值：`memlab` 命令不存在；已知缓存路径 `memlab/.tmp/models/Qdrant/bge-small-zh-v1.5` 不存在；`FASTEMBED_CACHE_PATH`、`HF_HUB_OFFLINE`、`MEMLAB_MEILI_MASTER_KEY` 三个环境变量的 `Test-Path Env:...` 均返回 `False`。`evals/common/memlab_instance.py` 明确要求 search enabled 时 master key 存在，已知缓存也不可用，因此当前不得启动入口。它们是运行前置缺失的记录，不影响这份离线数据冻结；本轮没有执行入口、服务、Meilisearch、嵌入器、模型或模拟器。

在变量由用户环境自行配置、且两臂各自 manifest 已生成并复核后，使用项目根 `.venv` Python，但让当前工作目录保持这个 worktree，保证 import 解析到当前 checkout。控制臂的命令形状为：

```powershell
$py964 = 'D:\Users\GummiGu\PycharmProjects\Pokemon_Agent\.venv\Scripts\python.exe'
$dataset964 = 'D:\Users\GummiGu\PycharmProjects\Pokemon_Agent\.worktrees\knowledge-writing-experiment-964\evals\memory_store_recall\dataset\v20261128_964_knowledge'
$atoms964 = 'D:\Users\GummiGu\PycharmProjects\Pokemon_Agent\.worktrees\knowledge-writing-experiment-964\memory\knowledge_memory'
$out964 = 'D:\Users\GummiGu\PycharmProjects\Pokemon_Agent\.worktrees\knowledge-writing-experiment-964\.tmp\964\control\recall.json'
New-Item -ItemType Directory -Force -Path (Split-Path $out964) | Out-Null
if (-not (Test-Path Env:MEMLAB_MEILI_MASTER_KEY)) { throw 'MEMLAB_MEILI_MASTER_KEY is not configured' }
& $py964 -B -m evals.memory_store_recall.knowledge_recall --dataset $dataset964 --knowledge-source $atoms964 --output $out964
```

这只是可复核的入口说明，本轮未运行。处理臂要把 `--dataset` 与 `--knowledge-source` 指向各自冻结副本，并验证该臂的 manifest 匹配；禁止把输出写进主 checkout。运行后由既有 report/sweep 产物报告：仅对有 `must` 的可评分查询汇总 Recall@5 与 MRR；对无答案行报告空返回率和误返回数；逐查询列最高非空 score（无命中记 `null`）；汇总命中 UUID/topic 的 hub 频次；保留每条返回正文的 `knowledge_chars`。按 atom sidecar 的 `verified` 分层报告有证（`world`/`source`）与无证（`unverified`），不得把无证命中当成已证实答案。所有比较保持同一 query 文件、顺序、标签、过滤、embedder、阈值和配置；本轮无指标结果。
