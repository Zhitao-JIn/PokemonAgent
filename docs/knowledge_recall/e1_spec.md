# E1 整顿现有知识原子 · spec 与 plan

状态：已取号 922（2026-11-23，主 session 派发令）。日期 2026-11-23。
依据：`docs/knowledge_recall/expansion_intent.md`（用户 2026-11-23 确认）、`spec.md` K2 / K6 / K7、`atom_boundaries.md`（原子边界说明）。
对应阶段：expansion_intent 第 3 节的 E1。测评集换新版本（T1 的第一次）不在本号，另取号，排在本号合入之后。

## E1.1 范围与前置事实（核对于 main 6e1aba4）

- 知识库 `memory/knowledge_memory/` 现有 15 个原子，`verified` 全为 `unverified`；`scripts/knowledge_legacy_uuids.txt` 登记了 9 个因正文与评测样本文本重合（≥12 字符）而降级的原子，重写后要让它们通过默认校验并从清单移出。
- 本号只改知识库文件与 legacy 清单，不改任何代码、测试、数据集与配置。
- 数据集 `v20261123_knowledge` 的 manifest 对库做了快照，库一改它就不再对账。这是预期的：旧数据集保留不动，新版本由后续号产出。
- 执行方只能在本机做 world 核实（PyBoy 与 ROM）。核实用脚本化按键，不调用模型；用 `scripts/freeze_knowledge_keyframes.py` 已有的 replay 能力或等价的只读读取，不新增脚本。

## E1.2 目标状态（整顿后 17 个原子）

保留原 uuid 的 14 个、新增 3 个、退役 1 个（14 + 3 = 17，15 − 1 = 14）。

| uuid | topic | 处理 |
|---|---|---|
| `156c977b07474cbb8522b76abab20f31` | battle_actions | 保留 uuid，只写行动菜单：外层是 2×2、下层是竖排；每层换层后重新按新画面数；选 FIGHT/PKMN/ITEM/RUN 各自的下一层。成败证据部分移出 |
| `22e4f200f87140a0a0bb6d25817261a7` | battle_result_evidence | **新增**：招式打出去的证据、逃跑成功与失败的两种痕迹、选单确认后界面转换的证据 |
| `14f6b066e1af4f30a08811a643d75ac6` | battle_confirmation | 保留 uuid，充实：进入战斗必须由画面证据确认（场景字段、野生宝可梦名称、固定提示、战斗菜单），进入战斗后不再用野外移动策略；并吸收野生遭遇原子里"确认遭遇而不是确认草丛"一段 |
| `e81cf4a76f6d40a6897fdfff334e7a0f` | wild_encounters | 保留 uuid，只写草丛遭遇的机制：概率事件、连续多步、往返链、别走出草丛。**删除**"实验提示"两段（重复实验、失败不能推出规则失效） |
| `38eb5ece657148e19a8fb92bdce07dff` | shop_purchase | 保留 uuid，写购买流程、成交证据、买不起怎么办；认店员的内容移出 |
| `f10a7bed36784749927d40a6c9c4bf56` | pokemon_center | 保留 uuid，写治疗流程、完成证据、离开中心；认护士的内容移出；"地图 41"一条按核实结果改正后保留 |
| `851e575bde874f39ba1bfb5247a0858f` | dialogue_interaction | 保留 uuid，写 NPC 对话基础：面向并按确认、一次推进一句、对话完成的证据；柜台部分移出 |
| `39eb9303079e48cfb611461375079d5a` | counter_interaction | **新增**：柜台里的人如何识别（四邻都不可走）、如何隔着一格柜台说话、说了商店或中心的话不等于对方就是店员或护士、重复同一句台词就换人。商店、中心、对话原子不再写这些。`scene` / `overlay` 要覆盖商店、中心、对话三类画面，使这三类查询同时能召回它；召回情况由后续的数据集新版本与评测核对 |
| `dbf19ba560724d2e892bcfab9f3b7078` | pc_menu | 保留 uuid，写 PC 主菜单四项各管什么、存取宝可梦与存取道具走哪一项 |
| `91c2ee6d605841e688e4662df910592e` | pc_accessed_recovery | **新增**：选中后出现的 `Accessed …` 对话是待确认状态，此时方向键不响应；选错如何退回主菜单；现成脚本的限制改写成不含脚本名的说法 |
| `ab83b50b3a2b4bda9c8e6ed0ab7f14e9` | doors_and_warps | 保留 uuid，精简到 ≤600 字，两种门的区分与"成功只看 `map_id`"保留 |
| `43a3cb9d8d8d4320afa0ee37991b7ebb` | menu_and_choices | 保留 uuid，充实：选择框出现的画面特征、光标默认位置与确认键取消键的含义、选择完成的证据；写不进核实过的事实就不写 |
| `a28e7c47a369468badd1fffd526bed02` | items_and_pickups | 保留 uuid，充实：地上道具如何触发拾取、成功证据、没有文字时怎么办；同上，核实不了的不写 |
| `fbd62c6a37cc5d7c819798f0f1597156` | map_connections | 保留 uuid，地图编号、出口与中心位置逐条核实，核实不了的删去 |
| `e208ed0ad8ce4301836aee27c347e074` | movement_and_obstacles | 保留 uuid，改写成不含工具名的说法，≤600 字 |
| `975b211879254c41b3b17cf57d62e3b3` | catching_pokemon | 保留 uuid，改写正文，使其通过默认校验（原文与评测样本文本重合，属 legacy 豁免项），并去掉工具名；不含工具名也要改写 |
| `b4e68608cece42e3b2746712ea4b3651` | explore_and_read | **正文与 topic 一字不改**：`tests/evals/agent_goal_run/test_long_knowledge_atom.py` 逐字节断言它；确需修改先报，由主 session 裁决是否追加放行该测试 |
| `48e48744e23346eeb638eab10db293ae` | pokemon_center_and_shop | **退役（删除）**：91 字，内容被中心流程与商店流程原子完整覆盖 |

## E1.2a 主 session 核对出的约束

1. `b4e68608`（explore_and_read）正文与 topic 不得变（见上表）。
2. topic `map_connections`（`fbd62c6a`）与 `shop_purchase`（`38eb5ece`）被评测数据集的 `knowledge_exclude_topics` 引用（`evals/agent_goal_run/dataset/build/long_dataset.py`、`mid_composition.py`）：这两个原子必须保留，topic 不得改名或拆掉。其余 topic 若拆分或合并，须核对没有数据集引用。
3. 退役 `48e48744`（topic `pokemon_center_and_shop`）前，先 grep 确认没有评测数据集引用该 topic，再删除；有引用则停下汇报。
4. 本批不动 `config.json`、`pokemon_agent/`、`tests/`、`evals/` 下任何文件。`memory/knowledge_memory/index.json`、`index.jsonl` 是本机生成物，不入库、不暂存。
5. 旧数据集 `v20261123_knowledge` 与库不再对账、manifest 对账失效是预期后果；不得为让旧数据集通过而回改原子。

## E1.3 写作与核实规则

1. 原子边界按 `atom_boundaries.md`：一个主题、一个决策点；同一事实只住一处；≤600 字；不含评测方法、一次性结论、样本特定措辞。
2. **不含工具名与工具参数。** 现有原子里的各类移动、连按、脚本类工具名和参数形状，全部改写成"游戏里的动作加画面"的说法。完整的工具名清单由执行方从工具注册处取得，写进验收核对。
3. **事实核实。** 地图编号、门位置、菜单项顺序、选择框光标默认位置、道具拾取的画面文字，凡写进原子的都要在游戏里核实：`verified` 设为 `world`，`origin` 写 `world:<存档名或关键帧名>`。核实不了的事实**删去，不凭记忆保留**，并在汇报里列出删了什么。纯操作经验类可保持 `unverified`，汇报里单列数量。
4. **不依据评测查询措辞写。** 不读 `queries.jsonl`；改写依据是原子现有内容、游戏事实与边界说明。
5. 正文重写后必须通过 `python scripts/check_knowledge_atoms.py` 默认校验（不带 `--legacy-uuid`、不读 legacy 清单）；9 个 legacy 原子全部过关后，从 `scripts/knowledge_legacy_uuids.txt` 移出对应行，保留文件头注释。
6. 新增原子的 `topic` 取上表的值；`scene` / `overlay` / `action` 取值必须在合法集合内，以脚本校验为准；格式照抄一个已迁移的现有原子。

## E1.4 检查点与允许清单

一个检查点，整体做完才算完成，能独立全绿。

允许清单（精确路径，超出即停）：

修改（14 个；`975b2118…` 仅在含工具名时才改，`b4e68608…` 只核对、不改；清单里列出它是为了在核对出意外时有放行口径）：
`memory/knowledge_memory/` 下 `156c977b07474cbb8522b76abab20f31.md`、`14f6b066e1af4f30a08811a643d75ac6.md`、`e81cf4a76f6d40a6897fdfff334e7a0f.md`、`38eb5ece657148e19a8fb92bdce07dff.md`、`f10a7bed36784749927d40a6c9c4bf56.md`、`851e575bde874f39ba1bfb5247a0858f.md`、`dbf19ba560724d2e892bcfab9f3b7078.md`、`ab83b50b3a2b4bda9c8e6ed0ab7f14e9.md`、`43a3cb9d8d8d4320afa0ee37991b7ebb.md`、`a28e7c47a369468badd1fffd526bed02.md`、`fbd62c6a37cc5d7c819798f0f1597156.md`、`e208ed0ad8ce4301836aee27c347e074.md`、`975b211879254c41b3b17cf57d62e3b3.md`、`b4e68608cece42e3b2746712ea4b3651.md`；另有 `scripts/knowledge_legacy_uuids.txt`。

新增（3 个）：`memory/knowledge_memory/22e4f200f87140a0a0bb6d25817261a7.md`、`39eb9303079e48cfb611461375079d5a.md`、`91c2ee6d605841e688e4662df910592e.md`。

删除（1 个，需派工写明授权）：`memory/knowledge_memory/48e48744e23346eeb638eab10db293ae.md`。

追加放行（2026-11-23，设计 session 裁决）：`tests/scripts/test_check_knowledge_atoms.py` 中 `test_migrated_repository_atoms_load_as_meilisearch_documents` 一条用例（数量与核实状态断言随 E1 交付状态调整），文件其余部分不动。

不碰：`index.jsonl`（派生文件）、`config.json`、数据集目录、`evals/`、`tests/`、`pokemon_agent/`、`scripts/` 下除 legacy 清单以外的一切、`docs/`、`changelog/`。

## E1.5 验收（设计 session 独立核对）

1. `python scripts/check_knowledge_atoms.py` 默认读取清单：退出码 0、`Errors 0`、`Legacy downgraded 0`（9 个全部移出；汇报里写明移出的 UUID 与剩余项）。
2. 17 个文件的 frontmatter 字段齐全；所有正文 ≤600 字；`topic` 单值；新增 3 个 uuid 与文件名一致。
3. 对全部原子 grep 工具名与脚本名（清单由执行方给出）：0 命中。
4. 柜台说法只在 `counter_interaction` 一处；商店、中心、对话原子里没有"四邻全是 `#`"之类重复；用 5-gram 重复检测核对。
5. 实验提示两段已删；`pokemon_center` 里"地图 41"的表述与核实结果一致，与 `map_connections` 里关于常青市中心的表述不矛盾。
6. 每个 `verified=world` 的原子，汇报里有对应的核实记录（存档名、读到的 `map_id` 或画面字段）；删去的未核实事实逐条列出。
7. 改动文件集合恰为上面的清单（含删除 1、新增 3）；`b4e68608` 的字节与基线一致。
7a. 用户本机全量 `3203 / 0 / 0 / 77`（无代理变量终端；用例数与基线一致）。
8. 旧数据集与新库不再对账属预期，汇报里写明，不要去改数据集。

## E1.6 停止条件

**立即停**：需要改清单外任何文件；需要删除清单之外的文件；任何模型请求或非 loopback 外连；PyBoy 或 ROM 不可用；需要改原子才能让某条评测查询有解（本号不看查询）；`tests/` 里有用例依赖被改动原子的具体内容（先报）。

**记录后继续**：某个事实核实不了（删去并列出）；某个原子比预期更难压到 600 字以内（报告字数，由设计 session 判断是否拆分）。

## E1.7 后续（不属于本号）

- T1-a：数据集新版本，对 E1 后的库重新标注（金标 uuid 以保留原 uuid 为主，新增的 3 个与退役的 1 个需要处理）。
- E2：P0 内容批（补缺口主题），在 T1-a 合入后开。
- 用户抽检：本号合入前由用户按 topic 抽检，抽检清单由设计 session 在验收时给出。
