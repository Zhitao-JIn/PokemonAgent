"""CP1 分层上下文的测试包。

这里的 `__init__.py` 不是"本目录想当包"，而是 **pytest 的 prepend 导入方式按
basename 建模块名**：本目录的 `test_working_set.py` 与既有的
`tests/harness/memory_reads/test_working_set.py` 同名，两边都没有 `__init__.py` 时
收集阶段会撞成 `import file mismatch`（先收集到哪个，另一个就报错）。
加上这一件，模块名变成 `layered_context.test_working_set`，两个同名文件可以并存。
"""
