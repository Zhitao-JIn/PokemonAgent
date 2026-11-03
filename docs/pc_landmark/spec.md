# spec —— PC 作为地图专属地标

> 版本 v2（2026-11-03 改版：放弃 ROM 隐藏事件表 + 按地图查表的方案，改为按 tile id 认，
> 与草丛/台阶同构）。依据：`docs/pc_landmark/intent.md`（第三节"识别来源"以本版为准）。
> 基线：主线 `eb9e097`。
> 本 spec 里的函数与行为均由设计侧读代码核实；"待执行方核实"的项在检查点先核实，与此处不符就停下汇报。

## 零、v1 → v2 的变更说明

v1 打算新增 `pc_layouts.json`（按地图编号查 PC 坐标，数据来自解析 ROM 的隐藏事件表），
理由是"PC 的位置不在任何 WRAM 结构里"。这个前提没错，但找到了更简单的路径：

**PC 柜台在宝可梦中心贴图集里是一个专属的背景图块（tile id `0x52`，用现有 `SUB_TILE=(0,1)`
左下子图块采样），这个 id 在该贴图集里只出现在 PC 柜台这一格，其它家具/墙/地板都不是这个 id。**
核验：扫了 pret/pokered 仓库的宝可梦中心贴图集（`gfx/blocksets/pokecenter.bst`）与十一张不同城市
的宝可梦中心地图数据（`maps/*Pokecenter.blk`），tile id `0x52` 对应的 16×16 图块在每张图里都
恰好出现一次，且都在同一个相对格位。

所以识别规则和 `wGrassTile`/`LEDGE_TILES` 同构：**当前 tileset 是 `POKECENTER`（数字 6，
见 pret/pokered `constants/tileset_constants.asm`）时，某个 tile id 就是 PC**——不需要按地图编号
查表，不需要解析 ROM 隐藏事件表，不需要生成脚本，自动覆盖所有用这套贴图集的宝可梦中心。

## 一、决定表

| 编号 | 决定 | 取舍 |
|---|---|---|
| D1 | `ram.py` 新增常量 `POKECENTER_TILESET = 6`、`PC_DESK_TILE = 0x52`（都标注来源：pret/pokered `constants/tileset_constants.asm` 第 12 行、`gfx/blocksets/pokecenter.bst` 的图块数据，并注明已用项目 `assets/rom` 核验过图块数据） | 和 `LEDGE_TILES`/`OVERWORLD_TILESET` 同一写法（当前 tileset 等于某常量时，某 tile id 才有特殊含义），不引入新的数据来源类别 |
| D2 | `_terrain_cells()` 内，在现有"grass → ledge → passable/#"判断链的**同一个 `if/elif` 梯子**里加一支：`elif int(mem[W_CUR_MAP_TILESET]) == POKECENTER_TILESET and tile == PC_DESK_TILE: line.append(PC)`——放在 ledge 判断之后、passable 判断之前（和 grass/ledge 的优先级顺序一致：专属地形先于通行判定） | 不新增函数、不新增内存读取，复用已经读出来的 `tile`/`W_CUR_MAP_TILESET`；一次 tile 判断，零额外开销 |
| D3 | 不再新增 `pc_layouts.json`、`pc_layout.py`、`scripts/build_pc_layouts.py`（v1 的这三项作废） | 识别来源收窄为"tileset + tile id"，不需要任何静态表或生成脚本 |
| D4 | `screen_model.py`：`DOOR, SIGN, PERSON, ITEM, BOULDER, GRASS` 这行后新增 `PC = "P"`；`TERRAIN_MEANING` 在 `"B"` 条目后插入 `"P": "宝可梦中心的 PC，走不过去；面朝它按 A 可以用"`；`MAP_CHARS` 自动随 `TERRAIN_MEANING` 增量 | 不变（同 v1） |
| D5 | `Facts.Landmark` 新增 `KIND_PC: ClassVar[str] = "电脑"` | 不变（同 v1） |
| D6 | **`TerrainMap.landmarks()` 不处理 PC**——v1 原计划让 `landmarks()` 的 kind 映射字典新增 `PC` 这一支，但 `landmarks()` 现在的实现是遍历 sign/warp/sprite 这三路**对象层**数据产出地标，PC 不在这三路里（它是贴图层的格子，和 `_terrain_cells()` 产出 `#`/`G` 同一路）。所以改为：`landmarks()` 方法末尾单独加一段——扫 `self.cells` 找值为 `PC` 的格子，按已有的屏幕格→全局坐标公式（`place().x/y + (c - pc), place().y + (r - pr)`，与现有写法完全一致）各产出一条 `Facts.Landmark(kind=KIND_PC, ...)` | 保持"地图格与地标坐标一次产出、必然一致"这条硬约束（intent 第四节），只是产出路径从"对象表"换成"贴图格",这是 PC 本身的性质决定的,不是设计选择 |
| D7 | `console_adapter.py::_INTERACTIVE` 元组新增 `"电脑"` | 不变（同 v1） |
| D8 | `direct/brain_tool.py::_reflect_snapshot` 的 facing_object 过滤集合新增 `"电脑"` | 不变（同 v1） |
| D9 | 通行判定不变：`P` 不在 `.G@D` 里，`pathfinding`/`movement` 天然把它当不可通行、不可作直接目标 | 不变（同 v1） |

## 二、检查点

单检查点，编号 844（沿用 v1 的占位号，范围变小了）。

| 检查点 | 内容 | 验收核对点 |
|---|---|---|
| CP1（844） | D1–D9 | 1) 在 `POKECENTER` tileset 下、tile id 为 `0x52` 的格子产出 `P`；非 `POKECENTER` tileset 下即使采样到 `0x52` 也不产出 `P`（tileset 判定生效）；2) `landmarks()` 产出的 `KIND_PC` 条目坐标与地图格 `P` 的位置换算一致；3) `P` 不可通行，`walk_to`/`next_button` 不把它当直接可达目标；4) `object_kind`/`facing_object`/`_reflect_snapshot` 三处都能把面朝 `P` 的格子识别为 `KIND_PC`；5) 现有 `.`/`G`/台阶/墙的判断链不受影响（新分支插入点不改变既有分支的触发条件）；6) `terrain_legend()` 含新的 `P` 条目。 |

## 三、文件改动清单（允许范围）

- `pokemon_agent/world/ram.py`（新增两个常量、`_terrain_cells` 的判断链）
- `pokemon_agent/world/interface/domain/screen_model.py`
- `pokemon_agent/world/interface/domain/facts.py`
- `pokemon_agent/world/interface/domain/terrain_map.py`（`landmarks()` 新增扫 `cells` 找 `PC` 的一段）
- `pokemon_agent/world/interface/domain/__init__.py`、`pokemon_agent/world/interface/__init__.py`、`pokemon_agent/world/__init__.py`（若这三层聚合出口需要导出 `PC`，按现有 `BOULDER`/`SIGN` 的导出方式对齐）
- `pokemon_agent/world/scripts/console_adapter.py`（仅 `_INTERACTIVE`）
- `pokemon_agent/direct/brain_tool.py`（仅 `_reflect_snapshot` 的过滤集合）
- 新测试：`tests/world/test_world_pc_landmark.py`（新建）
- `tests/world/test_world_terrain_map.py`、`tests/world/test_world_ram_decode.py`（若需要，按需追加断言，不改既有断言期望值）
- `CHANGELOG.md`（顶部新增条目，编号 844）

不改：PC 操作脚本、`heal_at_center`、评测判据、budget、`pokecenter_layouts.json`。
**不新建**任何 `.json` 表或生成脚本（v1 计划的 `pc_layouts.json`/`pc_layout.py`/`scripts/build_pc_layouts.py` 全部作废,不要落地）。

## 四、待执行方先核实的事项（动手前必须核）

1. `_terrain_cells()` 现有判断链的确切形态（grass → ledge → passable 的 if/elif 顺序和变量名），新分支按本 spec D2 的位置插入；若现有代码结构和这里描述的不一致，停下汇报，不自行改判断顺序。
2. `W_CUR_MAP_TILESET` 读出的数值是否与 pret/pokered `tileset_constants.asm` 的编号体系一致（即这个工程用的 ROM 版本的 tileset 编号表与英文红版一致）——若发现不一致（比如游戏不是红版、或 tileset 编号表有自定义改动），停下汇报,不假设编号一致。
3. 用项目自己的 `assets/rom` 或已有存档，**实机核验**：走进 Viridian/Pewter/Cerulean 任一宝可梦中心，确认 PC 柜台格的屏幕 tile id 确实采样到 `0x52`、且 `wCurMapTileset` 确实读到 `6`——这是本次改版最关键的前置核实，v1 的 `(13,3)` 坐标只是辅助定位用的参考，不是识别依据,不能跳过这一步直接假设 tile id 对。
4. 三层聚合出口（`world/interface/domain/__init__.py` 等）`BOULDER`/`SIGN` 的具体导出写法，`PC` 按同样位置同样写法加入。

## 五、测试清单

- `_terrain_cells`/`read_terrain`：构造一份手写内存（`W_CUR_MAP_TILESET=6`、某格 tile id 为 `0x52`）→ 该格产出 `P`；同样的 tile id 但 `W_CUR_MAP_TILESET` 不等于 6 → 不产出 `P`（必须覆盖这条负例，证明 tileset 判定真的生效，不是只要见到 `0x52` 就标）。
- `landmarks()`：`P` 格的全局坐标与地标坐标一致。
- 不可通行：`TerrainMap.at()`/`neighbors()` 对 `P` 格返回 `P`；`WalkingMap.next_button` 以 `P` 为目标时走到相邻格而非穿过去。
- `object_kind`/`_INTERACTIVE`：面朝 `P` 返回 `KIND_PC`。
- `brain_tool._reflect_snapshot`：面朝 `P` 时 `facing_object.kind == KIND_PC`。
- 回归：既有草丛/台阶/墙判断、`test_world_terrain_map.py`、`test_world_ram_decode.py`、`test_world_task_perception.py` 全部不变。

## 六、验证方式

单元测试用手写替身内存，不启动 PyBoy。真实模拟器核验（第四节第 3 条）是前置核实的一部分，不是验收后补——必须先核实 tile id/tileset 数值对了，才能开始写代码,否则整个方案的地基就是错的。

## 七、停止条件

- 实机核验发现 PC 柜台格采样到的 tile id 不是 `0x52`，或 `wCurMapTileset` 读到的数值不是 `6`；
- `_terrain_cells` 现有判断链结构与本 spec 描述不符；
- 发现 `_INTERACTIVE`/`facing_object` 过滤集合之外还有第三处硬编码的交互地标集合需要同步；
- 发现同一 tileset 里 `0x52` 在 PC 柜台之外的别的位置也出现（说明"只出现一次"的核验在这个 ROM 版本下不成立）。
