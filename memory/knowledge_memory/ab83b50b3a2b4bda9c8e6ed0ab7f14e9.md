---
{
  "uuid": "ab83b50b3a2b4bda9c8e6ed0ab7f14e9",
  "metadata": {
    "source": "doors_and_warps.md",
    "topic": "doors_and_warps",
    "scene": [
      "walk",
      "transition"
    ],
    "overlay": [
      "none"
    ],
    "action": [
      "move",
      "observe"
    ],
    "evidence": [
      "等画面稳定后比较 map_id"
    ],
    "verified": "world",
    "origin": [
      "world:knowledge_pokemon_center_enter.state",
      "world:knowledge_pokemon_center_heal.state",
      "world:viridian_forest_south_exit.state"
    ]
  },
  "payload": {}
}
---
## 门格与切图

地图上标出门格时，先看它是建筑入口还是贴着地图边界的出口。建筑外门常在踩上去时开始切图。用方向键走到门格后，等过场结束。

另一类门要先站上出口格，再朝边界外按一次方向键。宝可梦中心室内的出口和常青森林南出口都这样走。脚下已经是出口格时，朝外即使显示不可通行，也可以再按一次试出口。从一个出口格横移到旁边，仍可能留在室内。

成功的判据是画面稳定后 map_id 已改变。只站上门格、按 A 或看到过场都应再读下一帧，切换后按新地图的地形选路线。
