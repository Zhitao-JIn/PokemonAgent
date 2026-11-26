# PC0a 合成选择数据集 v20261125_2346

30 道题，run 11 题、episode 9 题、task 10 题。8 题应选空，其中 5 题有同主题干扰笔记，3 题的库无笔记。其余库各有 3–5 条笔记。答案按题 id 关联，可在对应库的笔记正文核对。所有题均为 reviewed。

| 覆盖格 | run | episode | task | 合计 |
|---|---:|---:|---:|---:|
| S1 | 2 | 2 | 1 | 5 |
| S2 | 1 | 1 | 1 | 3 |
| S3 | 1 | 1 | 1 | 3 |
| S4 | 2 | 1 | 2 | 5 |
| S5 | 1 | 1 | 1 | 3 |
| R1 | 1 | 1 | 1 | 3 |
| R2 | 1 | 1 | 1 | 3 |
| R3 | 1 | 0 | 0 | 1 |
| B1 | 1 | 1 | 1 | 3 |
| B2 | 1 | 1 | 1 | 3 |

run 和 episode 的 B1 各自也覆盖 S1，因为都有能从允许范围选出的直接答案。两题均计入 golden，因而 10 个不同题 id 覆盖三层的 S1、S4、S5 和 B1。覆盖格共 32 次登记，分层题数每题只计一次。

能力集和校准集均为全量，回归集为空。库记录沿用 memlab v3 种子格式，领域指纹取仓库中 `memlab_service.yaml` 原字节的 SHA-256。没有从模拟器回放导入事件。每个 R1 题可凭笔记正文中的试验次序和明确的更正辨认新结论。

题面和笔记为合成实例。对游戏版本、地图位置或队伍读数有精确要求的结论仍需回放验证。Fake 校准验证检索边界与评分链路，实际模型的选择表现留待下一检查点。

抽查指出的 8 处 situation 笔记选择措辞已移除。

## 静态校验流程

```plantuml
@startuml
start
:检查版本名和冻结文件哈希;
:加载题目、参考答案、覆盖格和笔记库;
:核对分集、作用域、笔记键与覆盖数量;
if (存在违规?) then (是)
  :汇总所有可检查的违规并退出;
else (否)
  :返回已校验的数据集;
endif
stop
@enduml
```

## 数据流

```plantuml
@startuml
file "MANIFEST.json" as manifest
file "tasks.jsonl + references.jsonl" as questions
file "coverage.json" as coverage
folder "libraries/" as libraries
component "verify_dataset" as verifier
component "Fake memlab + retrieve_background" as driver
component "937 评分器" as scorer
manifest --> verifier : 成员和哈希
questions --> verifier : 题 id 与答案
coverage --> verifier : 格到题的映射
libraries --> verifier : 元数据与笔记
verifier --> driver : 已校验题目和笔记
driver --> scorer : 检索结果和 trace
@enduml
```
