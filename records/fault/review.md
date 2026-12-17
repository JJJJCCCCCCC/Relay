# Relay 交付记录 · 失败

<pre>给列表加个筛选</pre>

阶段 `check` · 来源 replay

基线 `37a3ae516a467cbcd9bc849cc8c3b66ba1c37039`

清单摘要 <pre>4b4a27df3ddbf16e4d9a570902d2047701a1866402dd35a759ac9ef884f7a9c4</pre>

## 阻塞原因

<pre>验收 2/2 失败，退出码 1</pre>

## 需求澄清

<pre>仅做验收脚本定义的完成状态筛选，还是同时支持标题搜索？不传参数时是否显示全部待办？</pre>

<pre>只按完成状态筛选，默认全部。保留原顺序，无效参数报错，别动测试。</pre>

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

SHA-256 `3ad452640f027c8a92f804a408c0f2567a66611f6a1dfe0510e0c90b3ecbc9be`

<pre>todo.py | 15 ++++++++++++---
 1 file changed, 12 insertions(+), 3 deletions(-)</pre>

### [第 1 版补丁](attempt-1.patch)

<pre>详见验收记录</pre>

## 验收证据

<pre>MATCHED  保留原有顺序  test_order</pre>

<pre>CHECK_FAILED  无参数或 all 返回全部  test_default_and_all</pre>

<pre>CHECK_FAILED  open 只保留未完成项  test_open</pre>

<pre>CHECK_FAILED  done 只保留已完成项  test_done</pre>

<pre>CHECK_FAILED  非法参数非零退出  test_invalid</pre>

## 实际验收

检查结果仅覆盖以下命令。

### 第 1 组 · 退出码 0 · 0.22 秒

<pre>python -m unittest -v</pre>

<pre>test_copy (test_todo.ListTests.test_copy) ... ok
test_order (test_todo.ListTests.test_order) ... ok
Ran 2 tests in 0.000s
OK</pre>

### 第 2 组 · 退出码 1 · 0.819 秒

<pre>python acceptance.py</pre>

<pre>test_default_and_all (__main__.StatusContract.test_default_and_all) ... ok
test_done (__main__.StatusContract.test_done) ... ok
test_invalid (__main__.StatusContract.test_invalid) ... ok
test_open (__main__.StatusContract.test_open) ... FAIL
FAIL: test_open (__main__.StatusContract.test_open)
AssertionError: Lists differ: [1, 2, 3] != [1, 3]
Ran 4 tests in 0.663s
FAILED (failures=1)</pre>

## 时间线（UTC）

<pre>2026-12-15T14:05:04.016+00:00  snapshot  检查仓库并锁定基线
2026-12-15T14:05:05.004+00:00  plan  37a3ae516a · 4 个可读文件，跳过 0 项
2026-12-15T14:05:05.015+00:00  plan  只按完成状态筛选，默认全部。保留原顺序，无效参数报错，别动测试。
2026-12-15T14:05:05.026+00:00  plan  go
2026-12-15T14:05:05.028+00:00  implement  按已确认方案生成改动
2026-12-15T14:05:05.037+00:00  apply  第 1 版 · 校验修改范围
2026-12-15T14:05:05.366+00:00  review  第 1 版 · 待审阅
2026-12-15T14:05:05.368+00:00  review  test
2026-12-15T14:05:05.603+00:00  check  1/2  [&#x27;python&#x27;, &#x27;-m&#x27;, &#x27;unittest&#x27;, &#x27;-v&#x27;]
2026-12-15T14:05:05.993+00:00  check  2/2  [&#x27;python&#x27;, &#x27;acceptance.py&#x27;]
2026-12-15T14:05:07.030+00:00  check  失败 · 验收 2/2 失败，退出码 1</pre>

[查看完整记录](report.json)
