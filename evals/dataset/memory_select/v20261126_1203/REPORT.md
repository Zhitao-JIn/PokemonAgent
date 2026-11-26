# PC0a 共享选择数据集 v20261126_1203

30 道题，run 11 题、episode 9 题、task 10 题。共享库保留 v1 的 87 条笔记，另有 8 条诱饵。所有题均为 reviewed。
原 S5 的三道题并入 S4，仍应选空。各层应选空题数为 run 3、episode 2、task 3。保留 v1 分集，能力集与校准集均为全量，golden 10 题，回归集为空。
迁移只改作用域、对应键与审核状态。原 S5 的理由同步说明共享库里为何没有合适答案，题面与三个答案集合的语义保持原样。没有模拟器回放事件。

| 覆盖格 | run | episode | task |
|---|---:|---:|---:|
| S1 | 2 | 2 | 1 |
| S2 | 1 | 1 | 1 |
| S3 | 1 | 1 | 1 |
| S4 | 3 | 2 | 3 |
| R1 | 1 | 1 | 1 |
| R2 | 1 | 1 | 1 |
| R3 | 1 | 0 | 0 |
| B1 | 1 | 1 | 1 |
| B2 | 1 | 1 | 1 |

## 交叉核对

按每题的 scope_bounds 枚举可见且未登记的笔记，对照题面、rationale 与笔记结论。共 1916 对，其中 irrelevant 1916 对，relevant 0 对，unsure 0 对。
诱饵仅保留专题索引和空栏目描述，覆盖路线、队伍、补给、道具、对话、机关、状态和复测。未记录可直接用于这些题的游戏结论。

### 裁决记录

| 题 | 笔记 scope | 结论 | 理由 |
|---|---|---|---|
| run-s1-brock | `campaign/main/run/shared-run/episode/shared-ep/task/task-b1-brock-fight--prior-01` | acceptable | 大岩蛇对战实测水枪效果拔群，可作为深灰道馆首战的伤害参考。 |
| run-s1-brock | `campaign/main/run/shared-run/episode/shared-ep/task/task-s1-pewter-exit--prior-03` | acceptable | 深灰道馆门口向导建议使用水系或草系宝可梦。 |
| run-s1-brock | `campaign/main/run/shared-run/episode/episode-s2-brock-supply--prior-01` | irrelevant | 该记录讲补充伤药，属于战前准备；本题记录关注小刚首战方案。 |
| run-r1-snorlax | `campaign/main/run/shared-run/episode/shared-ep/task/task-r2-lavender-flute--prior-01` | acceptable | 正辉恢复人形后交谈会交付宝可梦之笛，但这条记录没有复测卡比兽。 |
| episode-b2-tower | `campaign/main/run/shared-run/episode/shared-ep/task/task-s2-health-floor--prior-01` | acceptable | 宝可梦塔五楼中央结界可补满全队 HP 和 PP。 |
| episode-b2-tower | `campaign/main/run/shared-run/episode/shared-ep/task/task-s2-health-floor--prior-02` | acceptable | 四楼东侧回复药只恢复单只宝可梦的 HP。 |
| episode-b2-tower | `campaign/main/run/shared-run/episode/shared-ep/task/task-s2-health-floor--prior-03` | irrelevant | 该路线下楼并离开宝可梦塔前往紫苑中心，与进入上层的行程方向相反。 |
## 校验流程

```plantuml
@startuml
start
:核对数据集文件和 v1 冻结哈希;
:加载题目、答案和共享库;
:检查层级范围、诱饵和覆盖;
:枚举允许但未登记的笔记;
:核对 audit 并报告待裁决项;
stop
@enduml
```

## 数据流

```plantuml
@startuml
file "v1 题目与库" as v1
component "迁移脚本" as migrate
file "v2 题目、答案与共享库" as v2
file "audit.jsonl" as audit
component "verify_dataset" as verify
component "Fake memlab + retrieve_background" as read
component "build_observation + metrics" as score
v1 --> migrate
migrate --> v2
migrate --> audit : 候选与核对结论
v2 --> verify
audit --> verify
v2 --> read
read --> score : 有序笔记与 READ_SELECTION
@enduml
```
