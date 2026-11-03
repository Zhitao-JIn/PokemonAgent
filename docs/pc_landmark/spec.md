# spec —— PC 作为地图专属地标

> 版本 v1（2026-11-03）。依据：`docs/pc_landmark/intent.md`。基线：主线 `f5a2800`（含 intent 提交）。
> 本 spec 里的函数与行为均由设计侧读代码核实；"待执行方核实"的项在检查点先核实，与此处不符就停下汇报。

## 一、决定表

| 编号 | 决定 | 取舍 |
|---|---|---|
| D1 | 新增 `world/tables/pc_layouts.json`：按 map_id（字符串键）查 PC 坐标 `{"x":13,"y":3}`，只收录与 `pokecenter_layouts.json` 相同的三张图（41 Viridian、58 Pewter、64 Cerulean），`_source` 字段写 pret/pokered `data/events/hidden_events.asm` 的 `OpenPokemonCenterPC` 条目与已核验的 ROM sha1 前缀 | 不覆盖未核验地图；格式与现有 `pokecenter_layouts.json` 一致，便于以后逐图补表 |
| D2 | 新增同级模块 `world/pc_layout.py`，仿 `map_tilesets.py` 写法：`@lru_cache` 读表、返回 `Mapping[int, tuple[int,int]]`，缺表或某 map_id 不在表里返回 `None`（经 `.get()`），不报错也不外推 | `ram.py` 只能依赖 `world/` 同级模块，不下沉到 `world/scripts/`（`pokecenter_layouts.json` 走 `scripts/tables.py` 是脚本侧用表，PC 落点是感知侧产出，两条读取路径不交叉） |
| D3 | `screen_model.py`：`DOOR, SIGN, PERSON, ITEM, BOULDER, GRASS` 这行后新增 `PC = "P"`；`TERRAIN_MEANING` 在 `"B"` 条目后插入 `"P": "宝可梦中心的电脑，走不过去；面朝它按 A 可以用"`；`MAP_CHARS` 自动随 `TERRAIN_MEANING` 增量，不用改 | 新字符独立，不复用 S/N/I/B；图例顺序把它放在同类背景交互物（B）之后 |
| D4 | `ram.py::read_terrain`：在现有 sign/warp/sprite 覆盖循环之后，新增一步——`pc_layout.pc_position(map_id)` 命中则 `place(x, y, PC)`。覆盖顺序放在最后（sprite 之后），因为 PC 落点和任何精灵/招牌/门都不会重叠，不存在覆盖冲突，放最后只是保持"游戏变量最先、静态表最后"的可读顺序 | 不新增判定逻辑，只多一次表查询；`map_settled`/`ambiguous_cells` 等既有行为不变 |
| D5 | `Facts.Landmark` 新增 `KIND_PC: ClassVar[str] = "电脑"` | 两字符，和 `KIND_SIGN="招牌"` 同长度量级，不与单字的门/人/物/石混淆 |
| D6 | `TerrainMap.landmarks()` 的 `kind` 映射字典新增 `PC: Facts.Landmark.KIND_PC`，从 `screen_model` 的 import 列表加入 `PC` | 和 D/S/N/I/B 同一条产出路径、同一次 `read_terrain()` 调用，保证地图字符与地标坐标一致（intent 第四节的硬约束） |
| D7 | `console_adapter.py::_INTERACTIVE` 元组新增 `"电脑"`（`("人", "招牌", "门", "物", "电脑")`），使 `object_kind()`/`facing_object` 能把面朝 PC 识别为交互目标 | 与门/招牌/人/物同组（可按 A 交互），不与石（不可对话）混在一起 |
| D8 | `direct/brain_tool.py::_reflect_snapshot` 里 `facing_object` 的 landmark 过滤集合 `{"人", "门", "招牌", "物"}` 同步新增 `"电脑"` | 这是另一处独立维护的交互集合（供记忆快照用），和 D7 的 `_INTERACTIVE` 是两个不同文件里各自的硬编码元组，都要改，否则两边口径不一致 |
| D9 | `TerrainMap.at()`/`neighbors()`/`pathfinding.WalkingMap`/`movement.py` 的通行判定全部走 `MAP_CHARS` 和"等于 `.`/`G`/`@`/`D` 才算可走或可作目标"这条既有规则，`P` 不在其中，天然不可通行、不可作 `walk_to` 的直接目标（只能在相邻格停下再交互，同 `S`/`N`/`B` 现状） | 不改 `pathfinding.py`/`movement.py` 任何代码；验收靠测试钉死现状 |

## 二、检查点

单检查点，不拆分（改动点集中、文件数少、互不冲突）。

| 检查点 | 内容 | 验收核对点 |
|---|---|---|
| CP1（编号 844） | D1–D9 全部 | 1) `pc_layouts.json` 只有三条，字段形状与 `pokecenter_layouts.json` 一致；2) 三张已覆盖地图在 `(13,3)` 产出 `P`，`landmarks()` 同时给出同坐标的 `KIND_PC` 条目；3) 不在表里的 map_id（含同 tileset 的其它宝可梦中心、及任意野外/室内图）不产出 `P`，哪怕该格有精灵或招牌；4) `P` 不在可通行字符集合里，`walk_to` 不把它当可达目标，`next_button` 对 `P` 目标返回 `None`（除非作为邻格交互）；5) `object_kind`/`facing_object`/`_reflect_snapshot` 三处都能把面朝 `P` 的格子识别为 `KIND_PC`；6) 现有 D/S/N/I/B 分类与既有测试全部不受影响；7) `terrain_legend()` 渲染含新的 `P` 条目，顺序符合 D3。 |

## 三、文件改动清单（允许范围）

- `pokemon_agent/world/tables/pc_layouts.json`（新建）
- `pokemon_agent/world/pc_layout.py`（新建）
- `pokemon_agent/world/interface/domain/screen_model.py`
- `pokemon_agent/world/interface/domain/facts.py`
- `pokemon_agent/world/interface/domain/terrain_map.py`
- `pokemon_agent/world/interface/domain/__init__.py`（若 `PC` 需要加进 `__all__`/顶层 import 列表）
- `pokemon_agent/world/interface/__init__.py`、`pokemon_agent/world/__init__.py`（同上，若这两层聚合出口也导出 `PC`/`pc_layout`，按现有 `BOULDER`/`SIGN` 的导出方式对齐）
- `pokemon_agent/world/ram.py`
- `pokemon_agent/world/scripts/console_adapter.py`（仅 `_INTERACTIVE`）
- `pokemon_agent/direct/brain_tool.py`（仅 `_reflect_snapshot` 的过滤集合）
- 新测试：`tests/world/test_world_pc_landmark.py`（新建）
- `tests/world/test_world_terrain_map.py`、`tests/world/test_world_ram_decode.py`（若既有用例的 fixture 需要确认新增字符不破坏断言，按需追加断言而非改动既有断言的期望值）
- `CHANGELOG.md`（顶部新增条目，编号 844）

不改：PC 操作脚本（`world/scripts/scenes/pc*.py`）、`heal_at_center`、任何评测判据/数据集、budget 相关文件、`pokecenter_layouts.json`。

## 四、待执行方先核实的事项（动手前必须核）

1. `world/interface/domain/__init__.py`、`world/interface/__init__.py`、`world/__init__.py` 三层聚合出口里 `BOULDER`/`SIGN` 具体是怎么导出的（`__all__` 列表 + 顶层 import），`PC` 按同样位置同样写法加入；若发现导出方式与 `ram.py` 当前 import 列表不一致，停下汇报，不自行改导出结构。
2. `ram.py` 当前对 `.map_tilesets` 的 import 方式（模块级 `from .map_tilesets import map_tilesets`），`pc_layout.py` 照抄这个引用形状；确认 `pc_layout.py` 不反向被 `world/scripts/` 引用（只能是 `ram.py` 单向用它）。
3. `tests/world/test_world_terrain_map.py` 的 `Mem` 替身写法能否直接复用于新测试（同样手写字典内存，不需要真实 PyBoy）；若该文件的 fixture 不便扩展，新测试文件自己写一份更小的替身即可，不强行复用。
4. 真实模拟器核对（验收第七条，intent 第六节）需要 `assets/rom` + 已有存档（`rom.state`/`rom_indoor.state` 等）能否直接定位到 Viridian/Pewter/Cerulean 宝可梦中心内部；没有现成存档落在店内时，由谁在本机跑一次定位，设计侧不代执行方跑模拟器。

## 五、测试清单

- `pc_layout.pc_position`：表内 map_id 返回坐标；表外返回 `None`；表文件缺失时不报错、全部返回 `None`（同 `_load_table` 现有的"缺表不报错"约定）。
- `read_terrain`：三张已覆盖地图在 PC 落点产出 `P`；任意不在表里的 map_id（含构造一个假的"同 tileset 但未覆盖"的 map_id）在同一坐标不产出 `P`，即使该格本来是空地或恰好有精灵/招牌（验证不会和现有覆盖顺序打架、不会误标）。
- `landmarks()`：产出的 `KIND_PC` 条目全局坐标与地图格 `P` 的位置换算一致（复用 intent 第二节提到的"全局 = 主角全局坐标 + (屏幕格 - PLAYER_CELL)"这套既有换算,不需要新逻辑，只需断言结果）。
- 不可通行：`TerrainMap.at()`/`neighbors()` 对 `P` 格返回 `P`（不是 `.`），`pathfinding.WalkingMap.next_button` 以 `P` 为目标时只在相邻格停下（同现有 `N`/`S` 的 `blocked`/`adjacent_to_target` 行为路径），不会被当成直接可达终点。
- `object_kind`/`console_adapter._INTERACTIVE`：面朝 `P` 格返回 `KIND_PC`。
- `brain_tool._reflect_snapshot`：面朝 `P` 时 `facing_object.kind == KIND_PC`。
- 回归：现有 `test_world_terrain_map.py`、`test_world_ram_decode.py`、`test_world_task_perception.py`、`tests/world/scripts/` 下涉及 `landmarks()`/`_INTERACTIVE` 的用例全部不变。

## 六、验证方式

默认用手写替身（`Mem` 字典内存），不启动 PyBoy。真实模拟器核对是验收第七条的独立一步，用项目已有的 `assets/rom` 与存档，在 Viridian/Pewter/Cerulean 宝可梦中心内部手动核对 `P`/`landmarks`/`facing_object`，不代替单元测试。

## 七、停止条件

- 发现 `screen_model.py`/`facts.py`/`terrain_map.py`/`__init__.py` 聚合出口的实际写法与本 spec 描述不符；
- 发现 `pokecenter_layouts.json` 当前覆盖的三张图之外还有别的图已经被其它代码路径假设"有 PC"；
- 发现 `_INTERACTIVE`/`facing_object` 过滤集合之外还有第三处硬编码的交互地标集合需要同步；
- 真实模拟器核对发现某张图的 PC 实际落点与 `(13,3)` 不一致（说明该图的内部坐标系或 ROM 版本有出入）。
