# intent —— PC 作为地图专属地标

> 流程位置：intent.md（待确认）→ spec.md → plan.md → 派工
> 状态：草案（2026-11-03）

## 一、一句话意图

把宝可梦中心的 PC（存取道具/宝可梦的电脑）识别成地图上的专属格子类型 `P`，和门/招牌/人/物/石一样，
进 `TerrainMap`/`landmarks()`，让模型能在结构化数据里定位它、靠近它、朝向它交互，而不是只能靠记忆或瞎撞。

## 二、为什么

- 现状：`heal_at_center` 走到护士站位全靠 `pokecenter_layouts.json`（一张按 map_id 查护士/站位坐标的静态表），
  但 PC 没有对应的表——地图字符集里没有它的字符，`landmarks()` 也不产出它。
  模型想用 PC 时，既读不到它在哪，也分不出它和招牌/墙的区别。
- PC 不是精灵、不是 warp、不是 sign：它是**隐藏事件**（pret/pokered `data/events/hidden_events.asm`
  `OpenPokemonCenterPC`），靠"玩家在某个固定坐标、面朝北"触发，坐标本身不在任何运行时内存结构里，
  也不在当前读的碰撞表/精灵表/sign 表/warp 表这四路地图字符来源之内。
- 已对着项目自己的 ROM（`assets/rom`，sha1 `ea9bcae617fd…`，与反汇编版本一致）核验：
  每个已知宝可梦中心（Viridian/Pewter/Cerulean/Lavender/Vermilion/Celadon/Fuchsia/Cinnabar/
  Mt.Moon/Rock Tunnel/Saffron/三个 Safari Zone 驿站）的 PC 都在**地图内部坐标 `(13, 3)`**，
  这是 pret/pokered 反汇编直接给出、且与 ROM 内容逐字节核对过的坐标，不是从某一次运行里抄的。
  `CeladonMansion2F`、`Indigo Plateau Lobby`、`Cinnabar Lab`、`Silph Co 11F` 等"非中心"地图的
  `OpenPokemonCenterPC` 坐标不同，属于不同场景（大木研究所电脑、比尔电脑等），本次不纳入。
- 该格在 Pokecenter tileset 的通行表（`$52` 不在 `{0x11,0x1a,0x1c,0x3c,0x5e}` 里）中不可通行，
  和护士站位表的记录（柜台一排不可走）一致，符合"PC 是不可通行的交互背景物"的直觉。

## 三、识别来源与覆盖范围

- 新增一张按 map_id 查 PC 坐标的静态表，同 `pokecenter_layouts.json` 的形状、同样标注 `_source`
  （对应 pret/pokered 常量名与反汇编行号），只覆盖本项目已支持、且 PC 坐标已核验的地图
  （与 `pokecenter_layouts.json` 当前的 Viridian/Pewter/Cerulean 三家对齐，后续要扩哪张图就补哪条，
  不预先覆盖未验证的地图）。
- 识别不到（map_id 不在表里）就不产出 P，不伪造、不外推、不复用别的地图的坐标。

## 四、呈现方式

- `TerrainMap.cells`：新增专属字符 `P`（不与 `D`/`S`/`N`/`I`/`B` 混用），不可通行（和 `#`/`S`/`N`/`B` 同类，
  pathfinding 的 `next_button` 不把它当目标外的可达格）。
- `TerrainMap.landmarks()` / `Facts.Landmark`：新增 `KIND_PC`（"电脑"），与 `KIND_DOOR/SIGN/PERSON/ITEM/BOULDER`
  同一产出路径（全局坐标换算、同一次 `read_terrain` 调用产出，保证地图格与地标坐标一致）。
- `_INTERACTIVE`（`console_adapter.object_kind`，供 `facing_object` 用）加入 PC，使它能被世界脚本当交互目标
  识别（朝向 PC 时 `object_kind` 返回 PC 类型）；但不新增/不改 PC 操作脚本本身（`scenes/pc.py` 等），
  不改 `heal_at_center`、不改评测判据、不改 budget。
- `terrain_legend()` / `TERRAIN_MEANING`：补一条 `P` 的图例说明；同一份字典同时驱动 prompt 图例和校验，
  不另开一份文案。

## 五、不做

- 不改 PC 操作脚本、目标脚本、评测判据、budget。
- 不把这次验证用的某个地图坐标直接复制成所有宝可梦中心的坐标——新表按地图分别列、按地图分别核验。
- 不覆盖未核验的地图；不做"读屏猜 PC 位置"之类的识别兜底。
- 不处理大木研究所电脑、比尔电脑等其它"XXX's PC"变体（不同坐标、不同场合，后续如需要再单独立项）。

## 六、验收对应

- 能从静态表取出已支持地图的 PC 坐标；不在表里的地图不产出 P。
- 同一次 `read_terrain` 产出的地图字符与 `landmarks()` 里的 PC 条目位置一致。
- P 不可通行，但 `object_kind`/`facing_object` 能把它识别为交互目标。
- 现有墙、门、招牌、人、物、石分类不受影响。
- 新增测试：P 的格符号、地标类型/坐标一致性、不可通行性、非 PC 场景（如 Viridian 的办公桌/长椅格）不误标。
- 用真实模拟器在 Viridian/Pewter/Cerulean 宝可梦中心核对：走近 `(13,3)` 时地图显示 `P`、landmarks 给出同坐标的
  PC 条目、面朝它时 `facing_object`/`object_kind` 识别为 PC。
