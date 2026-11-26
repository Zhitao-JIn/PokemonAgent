# E2-1 界面操作类批次 · plan

日期 2026-11-25。依据 `e2_spec.md`、`coverage_map.md`（E2-1 一节）、`expansion_intent.md`、`atom_boundaries.md`。号由主 session 派发令给定（2026-11-25）。

## 号与检查点

| 号 | 检查点 | 执行方 | 依赖 | 状态 |
|---|---|---|---|---|
| 934 | E2-1-A 起草与 world 核实 | gpt（分支 `feat/knowledge-e2-1-a-934` · `.worktrees/knowledge-e2-1-a-934`） | 无 | 派工 |
| 935 | E2-1-B 独立模拟器复核 | 全新会话 | 934 验收 | 待派发 |
| 936 | E2-1-C 新数据集版本与评测 | gpt | 935 验收 | 待派发 |

## 本批主题（取自 coverage_map，7–8 个原子）

1. shop_quantity_and_receipt：买入数量页与确认页、扣款与背包变化核对。
2. shop_sell：出售流程、所得金额与库存核验。
3. start_menu_navigation：打开 START 菜单并进入队伍、背包等项的键序。
4. bag_use_item：野外背包使用恢复类物品、读数核对。
5. bag_toss_item：丢弃数量与余额核验。
6. party_menu_switch_stats：队伍列表里 SWITCH 两个槽位、STATS 显示（1–2 个）。
7. naming_keyboard：命名键盘的光标与提交。

topic 名是拟名，起草时可调，但须在 frontmatter 里单值、全库唯一，不得与现有 17 个重名。

## 934 允许清单

- 新增 `memory/knowledge_memory/<uuid>.md` 共 7–8 个（精确文件名在验收消息补报）。
- 修改 `tests/scripts/test_check_knowledge_atoms.py`，只改 `test_migrated_repository_atoms_load_as_meilisearch_documents` 的数量与 id 集合（随新增原子同步，922 同改过）。
- 临时产物 worktree 根下 `.out_e2_1/`（不入库）。
- 其余一律不碰；超出即停。

## 935、936

- 935：只修改 934 已有的那批原子文件；不改 uuid、不增删原子则 `test_check_knowledge_atoms.py` 不变，若增删须先报。
- 936：新增 `evals/memory_store_recall/dataset/v<构建日>_knowledge/` 下文件；旧 116 条按新库与 E2.6 复核标注，其中 925b 盲标分歧第 3、11、18、21 条的预裁定见 e2_spec E2.7；评测三组对照见 E2.5。

## 934、935 结果与遗留

- 934（`94c42ea`）起草 8 个原子，935（`c7822bf`）独立复核后修订：断言 56 条，43 通过、13 不符，原文读者任务 4/8 完成，修订后 8/8 完成。详见 `atom_lessons.md` 第二节。
- `naming_keyboard` 现覆盖**主角取名页（YOUR NAME?）与劲敌取名页（RIVAL's NAME?）**，**宝可梦昵称页未核实**，留给 `coverage_map.md` E2-2 的"捕获后起名"一行。

## 用户侧

合入前按 topic 抽检；合入后重启 memory 服务；用户本机全量测试。
