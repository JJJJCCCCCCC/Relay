# Relay 交付记录 · 通过

<pre>给列表加个筛选</pre>

阶段 `done` · 来源 agent-bridge

基线 `37a3ae516a467cbcd9bc849cc8c3b66ba1c37039`

清单摘要 <pre>d11456c00d81f9626def2e99361b2e597c3ff778f0e9e35d69c07cd27eb8d60c</pre>

## 确认范围与方案

<pre>仅改 todo.py 的列表函数和 CLI 入口，保留数据与测试原样。</pre>

<pre>将 list_items 扩展为带默认值的函数，显式区分 all、open、done。CLI 使用 argparse，禁止参数缩写。</pre>

### 任务拆分

<pre>按 done 布尔值保序筛选
解析 --status 并拒绝非法值
独立运行原测试与黑盒验收</pre>

### 验收标准

<pre>保留原有顺序
无参数或 all 返回全部
open 只保留未完成项
done 只保留已完成项
非法参数非零退出</pre>

### 允许改动的文件

<pre>todo.py</pre>

## 代码变更

[查看补丁](changes.patch)

SHA-256 `0068281e405b225759cddcbb9c7275135f1b6dfc528eafa93d051d145d1a4883`

<pre>todo.py | 15 ++++++++++++---
 1 file changed, 12 insertions(+), 3 deletions(-)</pre>

### [第 1 版补丁](attempt-1.patch)

<pre>详见验收记录</pre>

### [第 2 版补丁](attempt-2.patch)

<pre>详见验收记录</pre>

## 验收证据

<pre>MATCHED  保留原有顺序  test_order</pre>

<pre>MATCHED  无参数或 all 返回全部  test_default_and_all</pre>

<pre>MATCHED  open 只保留未完成项  test_open</pre>

<pre>MATCHED  done 只保留已完成项  test_done</pre>

<pre>MATCHED  非法参数非零退出  test_invalid</pre>

## 实际验收

检查结果仅覆盖以下命令。

### 第 1 组 · 退出码 0 · 0.193 秒

<pre>python -m unittest -v</pre>

<pre>test_copy (test_todo.ListTests.test_copy) ... ok
test_order (test_todo.ListTests.test_order) ... ok
Ran 2 tests in 0.000s
OK</pre>

### 第 2 组 · 退出码 0 · 1.129 秒

<pre>python acceptance.py</pre>

<pre>test_default_and_all (__main__.StatusContract.test_default_and_all) ... ok
test_done (__main__.StatusContract.test_done) ... ok
test_invalid (__main__.StatusContract.test_invalid) ... ok
test_open (__main__.StatusContract.test_open) ... ok
Ran 4 tests in 0.924s
OK</pre>

## 时间线（UTC）

<pre>2026-12-15T14:08:57.112+00:00  snapshot  检查仓库并锁定基线
2026-12-15T14:08:57.378+00:00  verify  核对历史清单、补丁及基线
2026-12-15T14:08:58.268+00:00  plan  37a3ae516a · 4 个可读文件，跳过 0 项
2026-12-15T14:09:04.630+00:00  plan  go
2026-12-15T14:09:05.823+00:00  apply  第 1 版 · 校验修改范围
2026-12-15T14:09:06.228+00:00  review  第 1 版 · 待审阅
2026-12-15T14:09:14.421+00:00  review  test
2026-12-15T14:09:14.692+00:00  check  1/2  [&#x27;python&#x27;, &#x27;-m&#x27;, &#x27;unittest&#x27;, &#x27;-v&#x27;]
2026-12-15T14:09:15.174+00:00  check  2/2  [&#x27;python&#x27;, &#x27;acceptance.py&#x27;]
2026-12-15T14:09:16.457+00:00  repair  验收 2/2 失败，退出码 1 · 反馈给模型，修复后需再次确认
2026-12-15T14:09:27.034+00:00  apply  第 2 版 · 校验修改范围
2026-12-15T14:09:27.436+00:00  review  第 2 版 · 待审阅
2026-12-15T14:09:36.901+00:00  review  test
2026-12-15T14:09:37.201+00:00  check  1/2  [&#x27;python&#x27;, &#x27;-m&#x27;, &#x27;unittest&#x27;, &#x27;-v&#x27;]
2026-12-15T14:09:37.673+00:00  check  2/2  [&#x27;python&#x27;, &#x27;acceptance.py&#x27;]
2026-12-15T14:09:39.087+00:00  finish  复核仓库基线
2026-12-15T14:09:39.742+00:00  done  检查通过，所有标准均有约定输出</pre>

[查看完整记录](report.json)
