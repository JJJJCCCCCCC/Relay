# Relay 交付记录 · 通过

<pre>帮我更快找到想要的待办</pre>

阶段 `done` · 来源 agent-bridge

基线 `6f1b9b97234483d5aab4bd6aab87c5ead8d2c59b`

清单摘要 <pre>97387cf1b5f147a18e5d03803fadc076c5f06db0285df367d47457919fece97a</pre>

## 需求澄清

<pre>你希望按标题关键词查找，还是按编号定位？如果按标题搜索，是否保留原顺序并忽略英文大小写？</pre>

<pre>只按标题搜索，忽略大小写和首尾空格，空关键词返回全部，没匹配就返回空列表。保持原顺序。</pre>

## 确认范围与方案

<pre>只在 todo.py 添加标题搜索，保留原数据和测试。</pre>

<pre>使用 strip 去除首尾空格，casefold 统一英文大小写，再按原顺序检查标题是否包含关键词。空关键词保留全部数据。</pre>

### 任务拆分

<pre>让 list_items 接受可选的关键词
增加命令行参数 --query 并保持 JSON 输出
运行原有测试和独立的搜索验收</pre>

### 验收标准

<pre>原有列表行为不变
中文标题按子串匹配
忽略英文大小写和首尾空格
空关键词返回全部
无匹配返回空列表</pre>

### 允许改动的文件

<pre>todo.py</pre>

## 代码变更

[查看补丁](changes.patch)

SHA-256 `021c071f0a5c411196ce95d0e63bee7488a6a813a5c9b049aa5bbfac0c5d241e`

<pre>todo.py | 13 ++++++++++---
 1 file changed, 10 insertions(+), 3 deletions(-)</pre>

### [第 1 版补丁](attempt-1.patch)

<pre>详见验收记录</pre>

## 验收证据

<pre>MATCHED  原有列表行为不变  test_original</pre>

<pre>MATCHED  中文标题按子串匹配  test_chinese</pre>

<pre>MATCHED  忽略英文大小写和首尾空格  test_english</pre>

<pre>MATCHED  空关键词返回全部  test_empty</pre>

<pre>MATCHED  无匹配返回空列表  test_missing</pre>

## 基线对照

<pre>退出码 1</pre>

<pre>test_chinese (__main__.Search.test_chinese) ... FAIL
test_empty (__main__.Search.test_empty) ... ok
test_english (__main__.Search.test_english) ... FAIL
test_missing (__main__.Search.test_missing) ... FAIL
FAIL: test_chinese (__main__.Search.test_chinese)
AssertionError: Lists differ: [1, 2, 3, 4] != [1, 4]
FAIL: test_english (__main__.Search.test_english)
AssertionError: Lists differ: [1, 2, 3, 4] != [1, 3]
FAIL: test_missing (__main__.Search.test_missing)
AssertionError: Lists differ: [1, 2, 3, 4] != []
Ran 4 tests in 0.362s
FAILED (failures=3)</pre>

## 实际验收

检查结果仅覆盖以下命令。

### 第 1 组 · 退出码 0 · 0.14 秒

<pre>python -m unittest -v</pre>

<pre>test_original (test_todo.Original.test_original) ... ok
Ran 1 test in 0.000s
OK</pre>

### 第 2 组 · 退出码 0 · 0.705 秒

<pre>python acceptance.py</pre>

<pre>test_chinese (__main__.Search.test_chinese) ... ok
test_empty (__main__.Search.test_empty) ... ok
test_english (__main__.Search.test_english) ... ok
test_missing (__main__.Search.test_missing) ... ok
Ran 4 tests in 0.570s
OK</pre>

## 时间线（UTC）

<pre>2026-12-16T04:48:57.513+00:00  snapshot  检查仓库并锁定基线
2026-12-16T04:48:58.440+00:00  plan  6f1b9b9723 · 4 个可读文件，跳过 0 项
2026-12-16T04:49:15.629+00:00  plan  只按标题搜索，忽略大小写和首尾空格，空关键词返回全部，没匹配就返回空列表。保持原顺序。
2026-12-16T04:49:26.409+00:00  plan  go
2026-12-16T04:49:26.412+00:00  implement  按已确认方案生成改动
2026-12-16T04:49:39.045+00:00  apply  第 1 版 · 校验修改范围
2026-12-16T04:49:39.431+00:00  review  第 1 版 · 待审阅
2026-12-16T04:49:43.853+00:00  review  test
2026-12-16T04:49:44.116+00:00  baseline_check  在干净副本执行指定的新增功能检查
2026-12-16T04:49:45.490+00:00  check  1/2  [&#x27;python&#x27;, &#x27;-m&#x27;, &#x27;unittest&#x27;, &#x27;-v&#x27;]
2026-12-16T04:49:45.867+00:00  check  2/2  [&#x27;python&#x27;, &#x27;acceptance.py&#x27;]
2026-12-16T04:49:46.815+00:00  finish  复核仓库基线
2026-12-16T04:49:47.314+00:00  done  检查通过，所有标准均有约定输出</pre>

[查看完整记录](report.json)
