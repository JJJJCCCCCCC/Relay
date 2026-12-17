# Relay 交付记录 · 通过

<pre>帮我找到快没货的商品</pre>

阶段 `done` · 来源 api/deepseek-flash

基线 `8db2bfa21933577779f2bff12ab6b4f248db1267`

清单摘要 <pre>7e561b3c5e46d22ac34d6affeedfcd5ba224d0531f5788ac26a1d38a9908f942</pre>

## 确认范围与方案

<pre>实现低库存商品筛选：low_stock(rows, threshold=5) 返回库存小于等于阈值（含边界）的商品字典，保持原顺序和输入不变；保留 list_goods 原有行为。非目标：不修改库存数据、不做排序或去重、不新增其他接口。</pre>

<pre>仅修改 app.py。继续使用 list_goods(rows) 与 low_stock(rows, threshold=5)：list_goods 保持返回 list(rows) 的浅拷贝。low_stock 先校验 threshold：仅接受非负 int 且非 bool（因 bool 是 int 子类，True/False 均应视为非法），否则抛出 ValueError。随后遍历 rows，跳过非 dict、缺少 stock、stock 不是 int（排除 bool）或 stock 为负数的记录，并返回 stock &lt;= threshold 的原字典引用，保持输入关联结构和顺序。test_feature.py 已覆盖相关验收行为，无需改动；原 test_base.py 亦不改动。</pre>

### 任务拆分

<pre>保留 app.py 中 list_goods 与 low_stock 的现有签名和文件结构
在 low_stock 中校验阈值并过滤无效记录
完善已有特征测试以覆盖默认阈值、自定义阈值、非法记录和非法阈值</pre>

### 验收标准

<pre>保留原商品列表接口
预警默认阈值为5且含边界并保持原顺序和输入
跳过非字典与非有效库存记录
非法阈值抛出ValueError</pre>

### 允许改动的文件

<pre>app.py</pre>

## 代码变更

[查看补丁](changes.patch)

SHA-256 `8385c3ecfd6febe2ea66342aeb3f48e439db1790161513d3ca68f5faf150d7a6`

<pre>app.py | 15 +++++++++++++--
 1 file changed, 13 insertions(+), 2 deletions(-)</pre>

### [第 1 版补丁](attempt-1.patch)

<pre>详见验收记录</pre>

## 验收证据

<pre>MATCHED  保留原商品列表接口  test_original</pre>

<pre>MATCHED  预警默认阈值为5且含边界并保持原顺序和输入  test_threshold</pre>

<pre>MATCHED  跳过非字典与非有效库存记录  test_bad_rows</pre>

<pre>MATCHED  非法阈值抛出ValueError  test_bad_limit</pre>

## 基线对照

<pre>退出码 1</pre>

<pre>test_bad_limit (test_feature.Feature.test_bad_limit) ... 
test_bad_rows (test_feature.Feature.test_bad_rows) ... FAIL
test_threshold (test_feature.Feature.test_threshold) ... FAIL
FAIL: test_bad_limit (test_feature.Feature.test_bad_limit) (limit=-1)
FAIL: test_bad_limit (test_feature.Feature.test_bad_limit) (limit=&#x27;5&#x27;)
FAIL: test_bad_limit (test_feature.Feature.test_bad_limit) (limit=0.5)
FAIL: test_bad_limit (test_feature.Feature.test_bad_limit) (limit=False)
FAIL: test_bad_limit (test_feature.Feature.test_bad_limit) (limit=None)
FAIL: test_bad_rows (test_feature.Feature.test_bad_rows)
AssertionError: Lists differ: [None, &#x27;5&#x27;, {}, [], {&#x27;stock&#x27;: -1}, {&#x27;stock[67 chars]: 2}] != [{&#x27;stock&#x27;: 2}]
FAIL: test_threshold (test_feature.Feature.test_threshold)
AssertionError: Lists differ: [{&#x27;stock&#x27;: 5}, {&#x27;stock&#x27;: 7}, {&#x27;stock&#x27;: 0}, {&#x27;stock&#x27;: 3}, {&#x27;stock&#x27;: 6}] != [{&#x27;stock&#x27;: 5}, {&#x27;stock&#x27;: 0}, {&#x27;stock&#x27;: 3}]
Ran 3 tests in 0.002s
FAILED (failures=7)</pre>

## 实际验收

检查结果仅覆盖以下命令。

### 第 1 组 · 退出码 0 · 0.09 秒

<pre>python -m unittest -v test_base</pre>

<pre>test_original (test_base.Original.test_original) ... ok
Ran 1 test in 0.000s
OK</pre>

### 第 2 组 · 退出码 0 · 0.1 秒

<pre>python -m unittest -v test_feature</pre>

<pre>test_bad_limit (test_feature.Feature.test_bad_limit) ... ok
test_bad_rows (test_feature.Feature.test_bad_rows) ... ok
test_threshold (test_feature.Feature.test_threshold) ... ok
Ran 3 tests in 0.000s
OK</pre>

## 时间线（UTC）

<pre>2026-12-17T01:21:03.582+00:00  snapshot  检查仓库并锁定基线
2026-12-17T01:21:04.952+00:00  plan  8db2bfa219 · 3 个可读文件，跳过 0 项
2026-12-17T01:21:06.841+00:00  plan  send
2026-12-17T01:21:09.273+00:00  plan  方案校验失败，重新规划 1/1 · 路径不合法或命中保护规则
2026-12-17T01:21:22.530+00:00  plan  go
2026-12-17T01:21:22.533+00:00  implement  按已确认方案生成改动
2026-12-17T01:21:23.990+00:00  apply  第 1 版 · 校验修改范围
2026-12-17T01:21:24.332+00:00  review  第 1 版 · 待审阅
2026-12-17T01:21:26.242+00:00  review  test
2026-12-17T01:21:26.480+00:00  baseline_check  在干净副本执行指定的新增功能检查
2026-12-17T01:21:27.366+00:00  check  1/2  [&#x27;python&#x27;, &#x27;-m&#x27;, &#x27;unittest&#x27;, &#x27;-v&#x27;, &#x27;test_base&#x27;]
2026-12-17T01:21:27.703+00:00  check  2/2  [&#x27;python&#x27;, &#x27;-m&#x27;, &#x27;unittest&#x27;, &#x27;-v&#x27;, &#x27;test_feature&#x27;]
2026-12-17T01:21:28.041+00:00  finish  复核仓库基线
2026-12-17T01:21:28.352+00:00  done  检查通过，所有标准均有约定输出</pre>

[查看完整记录](report.json)
